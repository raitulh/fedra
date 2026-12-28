"""X4 dense layer compiler, runtime layout, and independent integer reference."""

import math
import struct

FORMATS = ("int8", "fp16", "bf16")
MAGIC = 0x58344D4C01
SLOT = 16
HEADER_WORDS = 512


def checked_int(x, lo, hi, field):
    if type(x) is not int or not lo <= x <= hi:
        raise ValueError(f"Invalid {field}")
    return x


def validate(m):
    h, n = len(m["b1"]), len(m["b2"])
    if h not in (8, 16, 24, 32) or not 1 <= n <= 16:
        raise ValueError("Unsupported layer sizes")
    checked_int(m["shift"], 0, 31, "requantization shift")
    for key, rows, cols in (("w1", 64, h), ("w2", h, n)):
        data = m[key]
        if len(data) != rows or any(len(x) != cols for x in data):
            raise ValueError("Matrix shape differs from layer shape")
        for row in data:
            for w in row:
                checked_int(w, -128, 127, "weight")
    for b in m["b1"] + m["b2"]:
        checked_int(b, -(1 << 31), (1 << 31) - 1, "bias")
    return h, n


def compile_model(m):
    """Lower two input-major matrices into six vector tiles and a descriptor."""
    h, n = validate(m)
    out = bytearray(HEADER_WORDS * 8)
    struct.pack_into("<Q", out, 0, (MAGIC << 24) | (n << 16) | (h << 8) | m["shift"])
    for layer, (w, b) in enumerate(((m["w1"], m["b1"]), (m["w2"], m["b2"]))):
        for j in range(0, len(b), 8):
            tile = 4 * layer + j // 8
            off = 8 * (1 + 68 * tile)
            biases = b[j : j + 8]
            struct.pack_into("<8i", out, off, *(biases + [0] * (8 - len(biases))))
            for i, row in enumerate(w):
                lanes = row[j : j + 8]
                struct.pack_into(
                    "<8b", out, off + 32 + 8 * i, *(lanes + [0] * (8 - len(lanes)))
                )
    return bytes(out)


def wrap32(v):
    return (v + 2**31) % 2**32 - 2**31


def reference(m, x):
    def dense(w, b, x):
        return [
            wrap32(v + sum(i * j for i, j in zip(x, c))) for v, c in zip(b, zip(*w))
        ]

    s = m["shift"]
    z = dense(m["w1"], m["b1"], x)
    h = [min(127, max(0, (v + ((1 << (s - 1)) if s else 0)) >> s)) for v in z]
    logits = dense(m["w2"], m["b2"], h)
    return h, logits, logits.index(max(logits))


def bfloat_bits(x):
    """Round a binary32 input into BF16 with ties to even."""
    u = struct.unpack("<I", struct.pack("<f", x))[0]
    if (u & 0x7FFFFFFF) > 0x7F800000:
        return 0x7FC0
    return ((u + 0x7FFF + ((u >> 16) & 1)) >> 16) & 0xFFFF


def quantized(bits, mode):
    if mode == 1:
        v = struct.unpack("<e", struct.pack("<H", bits))[0]
    elif mode == 2:
        v = struct.unpack("<f", struct.pack("<I", bits << 16))[0]
    else:
        raise ValueError("Select fp16 or bf16")
    if math.isnan(v):
        return 0
    return round(max(-128, min(127, v)))


def encode(x, mode):
    if len(x) != 64:
        raise ValueError("An example needs 64 features")
    if mode == 0:
        for v in x:
            checked_int(v, -128, 127, "feature")
        return struct.pack("<64b", *x) + bytes(64)
    if mode == 1:
        return struct.pack("<64e", *x)
    if mode == 2:
        return struct.pack("<64H", *(bfloat_bits(v) for v in x))
    raise ValueError("Reserved format")


def decode(raw, mode):
    if mode == 0:
        return list(struct.unpack("<64b", raw[:64]))
    return [quantized(v, mode) for v in struct.unpack("<64H", raw)]


def image(model, features, mode=0):
    if not 1 <= len(features) <= 65535:
        raise ValueError("Frame count outside hardware range")
    return (
        compile_model(model)
        + b"".join(encode(x, mode) for x in features)
        + b"\xa5" * (len(features) * 128)
    )


def unpack_result(raw, n, i, h, c):
    offset = 4096 + 128 * (n + i)
    scores = list(struct.unpack_from("<16i", raw, offset))
    pred = struct.unpack_from("<Q", raw, offset + 64)[0]
    hidden = list(raw[offset + 72 : offset + 104])
    if (
        any(scores[c:])
        or any(hidden[h:])
        or raw[offset + 104 : offset + 128] != b"\xa5" * 24
    ):
        raise ValueError("Unexpected result padding or memory overwrite")
    return hidden[:h], scores[:c], pred


def transform(pixels):
    return [4 * checked_int(v, 0, 16, "digit pixel") - 32 for v in pixels]
