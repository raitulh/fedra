"""One request at a time. The same link drives simulated and physical ports."""

from struct import pack, pack_into, unpack, unpack_from

from .compiler import decode, image, reference, unpack_result


class Link:
    def __init__(self, incoming, outgoing=None):
        self.rx = incoming
        self.tx = outgoing if outgoing is not None else incoming
        self.packets = 0
        self.cached_model = None

    def request(self, op, index=0, value=0, expected=0):
        packet = pack("<BcHI", 0xA5, op.encode("ascii"), index, value)
        if self.tx.write(packet) != 8:
            raise IOError("Incomplete packet")
        self.tx.flush()
        response = self.rx.read(6)
        if len(response) != 6:
            raise TimeoutError("Incomplete UART response")
        magic, status, data = unpack("<BBI", response)
        self.packets += 1
        if magic != 0x5A or status != expected:
            self.cached_model = None
            raise IOError((op, index, hex(magic), status, expected))
        if op == "W" and index < 818:
            self.cached_model = None
        return data

    def run(self, m, features, fmt=0, dual=True, warm=False):
        n = len(features)
        if not 1 <= n <= 16:
            raise ValueError("Board staging RAM holds 1 to 16 samples")
        raw = bytearray(image(m, features, fmt))
        params = bytes(raw[: 818 * 4])
        if self.request("I") != 0x58340102:
            raise IOError("Wrong board signature")
        if warm and (params != self.cached_model or self.request("S", 5) != 1):
            raise ValueError("Load these weights on this connection first")
        words = [] if warm else list(range(818))
        for i in range(n):
            start = 1024 + 32 * i
            words.extend(range(start, start + (32 if fmt else 16)))
        for idx in words:
            (word,) = unpack_from("<I", raw, 4 * idx)
            if self.request("W", idx, word) != word:
                raise IOError("Write echo mismatch")
        for idx in words:
            (word,) = unpack_from("<I", raw, 4 * idx)
            if self.request("R", idx) != word:
                raise IOError(f"Readback mismatch at word {idx}")
        elapsed = self.request(
            "G", 0, (n - 1) | (fmt << 4) | (int(dual) << 6) | (int(warm) << 7)
        )
        keys = ["cycles", "reads", "writes", "stalls", "compute", "resident"]
        stats = {k: self.request("S", i) for i, k in enumerate(keys)}
        if elapsed != stats["cycles"] or stats["resident"] != 1:
            raise IOError("Board status mismatch")
        self.cached_model = params
        predictions = []
        for i in range(n):
            start = 1024 + (n + i) * 32
            for idx in range(start, start + 26):
                pack_into("<I", raw, idx * 4, self.request("R", idx))
            obs = unpack_result(raw, n, i, len(m["b1"]), len(m["b2"]))
            x = decode(raw[4096 + i * 128 : 4096 + (i + 1) * 128], fmt)
            if obs != reference(m, x):
                raise IOError(f"Incorrect output at sample {i}")
            predictions.append(obs)
        return stats, predictions
