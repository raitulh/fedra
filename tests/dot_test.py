"""Oracle uses exact binary64 products and integer ratios, then a single rounding."""
import math
import random
import struct
import subprocess

QNAN=0x7FC00000
def decode(bf,bits):
    if bf:
        return struct.unpack("<f", struct.pack("<I",bits<<16))[0]
    return struct.unpack("<e",struct.pack("<H",bits))[0]

def oracle(dot):
    total=0
    infinities=set()
    for bf,a,b in dot:
        # Each finite product fits exactly in binary64, even at BF16 extremes.
        v=decode(bf,a)*decode(bf,b)
        if math.isnan(v): return QNAN
        if math.isinf(v):
            infinities.add(v)
        else:
            num,den=v.as_integer_ratio()
            total+=(num<<266)//den
    if len(infinities)>1:return QNAN
    if infinities:return 0xff800000 if -math.inf in infinities else 0x7f800000
    sign=(total<0)<<31
    val=abs(total)
    unit=1<<max(117,val.bit_length()-24)
    whole,rem=divmod(val,unit)
    if 2*rem>unit or (2*rem==unit and whole%2):
        whole+=1
    rounded=whole*unit
    exponent=rounded.bit_length()-1-266
    if exponent>127:return sign|0x7f800000
    if exponent< -126:return sign|(rounded>>117)
    fraction=rounded>>(exponent+266-23)
    return sign|((exponent+127)<<23)|(fraction&0x7fffff)

def cases():
    for bf,one,inf,maxf in ((0,0x3c00,0x7c00,0x7bff),(1,0x3f80,0x7f80,0x7f7f)):
        edge=[0,1,2,one,one-1,one+1,inf,inf+1,0x7fff,maxf,0x8000,0x8001,one+32768,inf+32768,maxf+32768]
        for a in edge:
            for b in edge:yield [(bf,a,b)]
        yield [(bf,inf,one),(bf,inf,one+32768)]
        yield [(bf,inf,one),(bf,inf+1,one)]
        yield [(bf,one,one),(bf,one+32768,one)]
        yield [(bf,maxf,maxf),(bf,1,one),(bf,maxf+32768,maxf)]
    # Halfway values at 1.0, min subnormal and overflow, plus mixed exponents.
    for reps in range(1,8):
        yield [(0,0x3c00,0x3c00)]+[(0,1,0x3c00)]*reps
        yield [(1,1,0x3700)]*reps
        yield [(1,0x8001,0x3700)]*reps
    yield [(1,0x7f7f,0x7f7f),(0,0x3c00,0x3c00),(1,0xff7f,0x7f7f)]
    yield [(1,0x7f7f,0x3f80)]+[(1,0x7b7f,0x3b80)]*2
    rng=random.Random(404)
    for i in range(5000):
        pairs=[]
        for _ in range(rng.choice([1,2,3,8,16,32,64])):
            bf=int(i%3==1 or (i%3==2 and rng.choice([True,False])))
            pairs.append((bf,rng.getrandbits(16),rng.getrandbits(16)))
        yield pairs
    yield [(1,0x7f7f,0x7f7f)]*65535

def test_dot():
    vectors=list(cases())
    inputs=[]
    expected=[]
    for v in vectors:
        inputs.append(str(len(v)))
        inputs.extend(f"{bf} {a} {b} {int(i==len(v)-1)}" for i,(bf,a,b) in enumerate(v))
        expected.append((oracle(v),0))
    inputs.extend(["65535"]+["0 15360 15360 0"]*65535)
    expected.append((QNAN,1))
    inputs.extend(["1","0 15360 15360 1"])
    expected.append((0x3f800000,0))
    out=subprocess.check_output(["build/dot/Vx4_dot"],input="\n".join(inputs)+"\n",text=True,timeout=100)
    for i,(line,(val,err)) in enumerate(zip(out.splitlines(),expected,strict=True)):
        got,status=map(int,line.split())
        if got!=val or err!=status:
            raise AssertionError((i,hex(got),hex(val),status,err,vectors[i][:10] if i<len(vectors) else "length guard"))
    print("PASS",len(expected),"dot transactions including nonfinite data, mixed formats, ties, length guard, backpressure and recovery")
if __name__=="__main__":test_dot()
