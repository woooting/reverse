# -*- coding: utf-8 -*-
"""w-A 结构解剖：验证两段式（hcb 段 + hex 段）"""
import sys
sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")

W = "iJOp1(jq5G2kdF3h)94U6HpYt2DPwS6D6v3pprUjTS694MLyydXuTBasXZkrJGoWs8c3kpZSN58z2zphMtjx5YXsZtPAgwiqqlawd)VHCT)mi4)43B0QPN)ZgolxgoJVsaoCmewVFVyEu7rD)FN2g)sRwUnoXrMbVPFnqrgnh(jKYxOD0TBdKmx)cEYvfTbypmIvLVm6m80rC4Xk0GYV0fq83yICAqBsAFMni2756jPsJA1(FOM)iMzyCz4NcG7j)(u(nvysZuaU7Yl()1glGioZIupX4oKZe7aUVk5S7iXwo0ArhG00UuKw1LT6vtb619bLidmmaVnU38bpdg9EwU9Zh4TARQCvANLk(sXnM22TiiwfKuMt0hkDx9oHXLCHcoNx0Yx00zfSH4ru(QooqyC5X0WXx3fikqh0MVmZNe9wpkweJeGP9VctiMGV3JKbKUXO9R6qbhyJgq6GioAvUen0ovwAyJcljYxE(7tIk4jxW49rs8a3Bp8Adn11N(525J8U4rrh5OqZv)aJLQuA7)Ix)dV7WaoK5VL2B67oXSBOWbb4ffebnB999rtclHILUmSA7gu7nx6t3cec9S6hQo2N9Ck)4h04J8)8kSUicbgrjf71yhvFmZtMV3mxfhvqoph4dLJvtKpnFmHWqEVZr4ii0QGaszU4qxaSqGN(lhAV5lWJFkDFj92TXw1BVB0lYXTLev7YIeaiZLzmTRQurWNGngGvGR6HsaniagryWOktAzXFSZzdN5)2xrrrLFgrzpDEn14)WtZUwW(yWpqNQhJFYAOPT3sANwX1teRvmGaHYzYuGBQJzRQhm1RsGLapujAKxTvOYXRohYabwtGynL8k6gaNu7OU6xPWb00ZAvyfz4XQiLfJPpVNQE4T44mfBSIkMxRUppduIWhbuIQQbjPp9VgerzSdkPDG9PhPBaJQszEmRmlhdqa(CXBWXOipbEhI)nwLJ3cPh7TTHil54tBRV1cvjl0hzrZ(an0cXEutxZ4TTMIbwbFJyeZrYqMACG9fR(DLK2zbys2OLZAyufwS)lx55CxcDAAuq3d2WlqIFm9p(XHh(44Snr)KNIhvuqgLGd7ClhQr22NLYPlcZBrBmcbEzd)Ucuf9QbAu7cpiIFUqlTAPzh9IqBDnC8NfY945XxH2ECEA1tK7s6QdqUxGyXJX9exaa)gxYOV4YjznrKsE0Z)fHSD5ATJf7ZQi223d46786fec0d800fc74984dc4e08d86f0eab409853d76273353f3522efb767315f4197a194d712f7f05a5a921add97f2c97eb9017d7f7201d7396bd4398473961b9ed5d3976c2ea937b675c4647a0567b158fac7ed62b0b22fa8208b72f0cffdb4f3e9862fd6708b26d18f036ca61f6fe1e27d6490b2a646bb4b45995feb28"

print(f"[1] 总长: {len(W)}  (理论 1472 = 1216 + 256)")

# 找分界：从尾往前扫，最后一个非 [0-9a-f] 字符的位置
HEX = set("0123456789abcdef")
i = len(W) - 1
while W[i] in HEX:
    i -= 1
print(f"[2] 最后一个非hex字符: {W[i]!r} @ {i} → 前段长 {i+1}, 后段长 {len(W)-i-1}")

seg1, seg2 = W[:i+1], W[i+1:]
ch1 = sorted(set(seg1))
print(f"[3] 前段字符集: {''.join(ch1)}")
print(f"    含'('和')'而无'+'/'/': {'(' in ch1 and ')' in ch1 and '+' not in ch1 and '/' not in ch1}")
print(f"    含'.'(自定义填充符): {'.' in ch1}")

# 长度互证
print(f"[4] 后段 hex → {len(seg2)//2} 字节 ({'RSA-1024密文长度 ✓' if len(seg2)//2 == 128 else '?'})")
if (len(seg1)) % 4 == 0:
    print(f"    前段 {len(seg1)} 字符 → 解码约 {len(seg1)//4*3} 字节 (AES 分组 {len(seg1)//4*3/16:.0f} 块)")
