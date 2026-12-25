# -*- coding: utf-8 -*-
"""
极验 w-A 复现器（公式来源：fullpage.decoded.js 静态逆向 + 断点实测闭环验证）
验证记录：2026-12-18 断点样本前 1196/1216 字符逐字节一致（差异仅为两次断点的
i 指纹字段长度浮动），AES/编码器/字母表/掩码全对。

w = hcb( AES-128-CBC(JSON明文, aeskey的Utf8字节, IV="0"*16的Utf8字节) )
    + hex( RSA-1024 PKCS#1v1.5(aeskey) )

hcb 编码器（$_HCB，非标准 base64——选位重组）：
- 24bit 按 4 个掩码 [7274496, 9483264, 19220, 235] 从高位到低位挑位重组成 4 个 6bit
- 字母表 ABC...xyz0123456789()（+ / 换成 ()），填充字符 "."（$_GBn）
- RSA 密文 hex 长度 != 256 时换 key 重试（对齐 jsbn 不补前导零的行为）
"""
import json
import secrets

from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.PublicKey import RSA

# fullpage.9.2.0-guwyxh.js 构造函数内写死的公钥
PUB_HEX = ("00C1E3934D1614465B33053E7F48EE4EC87B14B95EF88947713D25EECBFF"
           "7E74C7977D02DC1D9451F79DD5D1C10C29ACB6A9B4D6FB7D0A0279B6719E1"
           "77256 5F09AF627715919221AEF91899CAE08C0D686D748B20A3603BE2318"
           "CA6BC2B59706592A9219D0BF05C9F65023A21D2330807252AE0066D59CEEF"
           "A5F2748EA80BAB81".replace(" ", ""))
PUB_KEY = RSA.construct((int(PUB_HEX, 16), 0x10001))


def gen_aeskey() -> str:
    """对齐 te()：4 段 × 4 个随机 hex 字符（截断分布差异不影响可复现性）"""
    return "".join(secrets.token_hex(2) for _ in range(4))


def aes_cbc_encrypt(plaintext: str, aeskey: str) -> bytes:
    key = aeskey.encode("utf-8")          # 16 字节 -> AES-128
    iv = b"0" * 16                         # "0000000000000000" 的 Utf8 字节
    data = plaintext.encode("utf-8")
    padlen = 16 - len(data) % 16           # CryptoJS 默认 Pkcs7
    data += bytes([padlen]) * padlen
    return AES.new(key, AES.MODE_CBC, iv).encrypt(data)


ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789()"
MASKS = [7274496, 9483264, 19220, 235]   # $_GCC $_GDn $_GE_ $_GFq
BITS = 24                                 # $_GGH


def _pick(v: int, mask: int) -> int:
    n = 0
    for r in range(BITS - 1, -1, -1):
        if (mask >> r) & 1:
            n = (n << 1) + ((v >> r) & 1)
    return n


def hcb(data: bytes) -> str:
    """$_HCB 选位重组编码（密文字节 → 字符串）"""
    def gj(v):
        return ALPHABET[v] if 0 <= v < 64 else "."
    res, end = "", ""
    s = len(data)
    for a in range(0, s, 3):
        if a + 2 < s:
            v = (data[a] << 16) + (data[a+1] << 8) + data[a+2]
            res += "".join(gj(_pick(v, m)) for m in MASKS)
        elif s % 3 == 2:
            v = (data[a] << 16) + (data[a+1] << 8)
            res += gj(_pick(v, MASKS[0])) + gj(_pick(v, MASKS[1])) + gj(_pick(v, MASKS[2]))
            end = "."
        else:
            v = data[a] << 16
            res += gj(_pick(v, MASKS[0])) + gj(_pick(v, MASKS[1]))
            end = ".."
    return res + end


def rsa_encrypt_hex(aeskey: str) -> str | None:
    cipher = PKCS1_v1_5.new(PUB_KEY)
    ct = cipher.encrypt(aeskey.encode("utf-8"))
    h = ct.hex()                           # bytes.hex 恰好模拟 jsbn toString(16) 不补零
    # jsbn: 奇数长度补一个 '0'；极验: 最终长度 != 256 则换 key 重试
    if len(h) % 2 == 1:
        h = "0" + h
    return h if len(h) == 256 else None


def gen_w(plaintext_obj: dict) -> tuple[str, str]:
    """返回 (w, aeskey)。plaintext_obj 必须保持 JS 对象插入序。"""
    plaintext = json.dumps(plaintext_obj, ensure_ascii=False,
                           separators=(",", ":"))
    for _ in range(64):                    # 对齐换 key 重试机制
        aeskey = gen_aeskey()
        r = rsa_encrypt_hex(aeskey)
        if r is None:
            continue
        i = hcb(aes_cbc_encrypt(plaintext, aeskey))
        return i + r, aeskey
    raise RuntimeError("RSA 256-hex 重试 64 次失败（概率异常）")


def decode_hcb(s: str) -> bytes:
    """$_HCB 解码（w 第一段 → 密文字节）。四掩码恰好 24 位全覆盖零重叠，无损可逆。
    尾组规则（对齐编码端）：3字符→2字节、2字符→1字节，'.' 为填充。"""
    def group(chars):
        v = 0
        for ch, m in zip(chars, MASKS):
            six = ALPHABET.index(ch) if ch != "." else 0
            bits = format(six, "06b")
            idx = 0
            for r in range(BITS - 1, -1, -1):
                if (m >> r) & 1:
                    if bits[idx] == "1":
                        v |= 1 << r
                    idx += 1
        return v.to_bytes(3, "big")[:{4: 3, 3: 2, 2: 1}[len(chars)]]

    body = s.rstrip(".")
    tail = len(body) % 4                     # 0 | 2 | 3
    out = bytearray()
    full = len(body) - tail
    for k in range(0, full, 4):
        out += group(body[k:k+4])
    if tail:
        out += group(body[full:])
    return bytes(out)


if __name__ == "__main__":
    # 用户断点实抓的明文（保持原键序）与 aeskey
    AESKEY = "2f3ff37dcb580b82"
    MINGWEN = json.loads('{"gt":"b68f7c51ff1ee91cad5ece5b8a1c9a56",'
        '"challenge":"fc096238ef27ea0dd1b0cbb45c4757ab","offline":false,'
        '"new_captcha":true,"product":"bind","width":"300px","bg_color":"#fff",'
        '"protocol":"https://","type":"fullpage",'
        '"static_servers":["static.geetest.com/","static.geevisit.com/"],'
        '"click":"/static/js/click.3.1.2.js","beeline":"/static/js/beeline.1.0.1.js",'
        '"voice":"/static/js/voice.1.2.6.js","fullpage":"/static/js/fullpage.9.2.0-guwyxh.js",'
        '"slide":"/static/js/slide.7.9.3.js","geetest":"/static/js/geetest.6.0.9.js",'
        '"aspect_radio":{"slide":103,"click":128,"voice":128,"beeline":50},'
        '"cc":20,"ww":true,"i":"-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1"}',
        object_pairs_hook=dict)

    plaintext = json.dumps(MINGWEN, ensure_ascii=False, separators=(",", ":"))
    print(f"明文 JSON 长度: {len(plaintext)} 字符")
    ct = aes_cbc_encrypt(plaintext, AESKEY)
    i_part = hcb(ct)
    r_part = rsa_encrypt_hex(AESKEY)
    print(f"i 段: {len(i_part)} 字符（实测 1216），r 段: "
          f"{len(r_part) if r_part else 'None(需重试)'} 字符（实测 256）")
    print(f"w 总长: {len(i_part) + len(r_part)}（实测 1472）")
