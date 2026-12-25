# -*- coding: utf-8 -*-
"""
w-A 正向验证：明文 → AES → $_HCB 选位重组编码 → 与实测 i 逐字符比对
常量全部来自 fullpage.decoded.js 的 p 对象（$_GAF/$_GBn/$_GCC/$_GDn/$_GE_/$_GFq/$_GGH）
"""
import json
from Crypto.Cipher import AES

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789()"
MASKS = [7274496, 9483264, 19220, 235]   # $_GCC $_GDn $_GE_ $_GFq
BITS = 24                                 # $_GGH

AESKEY = b"2f3ff37dcb580b82"
IV = b"0" * 16

MINGWEN = json.loads('{"gt":"b68f7c51ff1ee91cad5ece5b8a1c9a56",'
    '"challenge":"fc096238ef27ea0dd1b0cbb45c4757ab","offline":false,'
    '"new_captcha":true,"product":"bind","width":"300px","bg_color":"#fff",'
    '"protocol":"https://","type":"fullpage",'
    '"static_servers":["static.geetest.com/","static.geevisit.com/"],'
    '"click":"/static/js/click.3.1.2.js","beeline":"/static/js/beeline.1.0.1.js",'
    '"voice":"/static/js/voice.1.2.6.js","fullpage":"/static/js/fullpage.9.2.0-guwyxh.js",'
    '"slide":"/static/js/slide.7.9.3.js","geetest":"/static/js/geetest.6.0.9.js",'
    '"aspect_radio":{"slide":103,"click":128,"voice":128,"beeline":50},'
    '"cc":20,"ww":true,"i":"-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1!!-1"}',
    object_pairs_hook=dict)

USER_I = "P9GN)QSc1vkJWGKAuUhkPmj8ru7DzQsRx9AiZqhv4aZvgt(AJTkTztf19fmYRPorvSA4WMWHceSF8MkYNs7Pghcb0ilPMF88NclNOcSaCz0hRw4ZBxzVufanMxwD5NWynFNmrAnbFGq9Fgst8wsx7l8KVQFtKBaDVzkrz2V70hacYfTCN3WHhtoJH1Ionh48d(NkR5(gvPuS1E9Q3JFqqFtkScTbvQz8zlWiv1vznSZ5BKWW2NHLynC87RzexjX(mgb2l3YqDSZRlM3A4bdsYjFWhaKR1YCZciWKOYUi(8E8l6A5EuffRM0lqkEBJGTqsRnyc)8OqENK)0U4zVQhvyDBh)XkJQD9vlJxmtB934WmLgUR)iPayDvSA6Tj9ac9lRzg4PE7EX93DQf9aVwzO1j4R1EjFtdjCl1n4Oxb59a8qH2Zac)DqQpQrYWO(2LRnqEVkax86WRizJMsnE(gx(8hlBkmwpdT6vhTmLSvqe0rtHrN5GpAZXgxZ4bhBF(v7hDRZuhiu2eKfoc4sDAz7zz8B4tdqE4NGTmdGgb6MWs(W41vW9PMRDaXAjRvFcq(nEJSaXtpyB0IEKSYcJQG(eLB(x9IfsCMK1c8zJOi7XuYuH6hfxMit4lI0NrE)9wC)T7CZJCWUDsz3OEojjT0WwBZwwvIsVJs5I02GsWkINbMAT1(r0u7uCQIUDJW4NPUq6T0NElzLLBAaxOgF0)S0vYvzqjygPpsKZIDgl2m9mTP83SfZxdxKXN))IxL4aECLUAJF5czkhXFKxv0MAyBnEQEHvTaiO0EOZaWgytG2oT9lbbGZ6z1ILP)fe(JshR5n(Mi8C6h4WqlTiT(Y4rhuekyxfsnbmsaRuAPN)P(gSHzOafcagQWNzjpKAypb3nn(YePzw5(VooEiAwBZaTNETHN9UojDR5MXVnoAFh4JH6bW7lilGILsHMznxpLBXFGQFkDeYfwlnF1tGBZJkIrM8RHUFpFYX8FtugofgSeJm3nMoDK3QX)GUoaxBmb3n8(sTyd22jtGq6Ux2LRZNABtP1kosXKKcqYSVNRsk7S4scFiQOb0anvRbbtmvzuYBX6ZGUKlwd9P(sPxV1dDo223qNgIfHnIWUWnnReij2yOjlKPjD6cTG18VRQm6tEFHfzVr1XrPJg0bvB5A4Ta)5Ai)n7qbN0pTb85tYWtCevD(rWgXDGF6NcTqp4m0YY38oH"


def pick(v: int, mask: int) -> int:
    """JS t(e,t)：r 从 23 到 0，掩码位为 1 时取 e 的第 r 位顺序左移入 n"""
    n = 0
    for r in range(BITS - 1, -1, -1):
        if (mask >> r) & 1:
            n = (n << 1) + ((v >> r) & 1)
    return n


def gj(v: int) -> str:
    return ALPHABET[v] if 0 <= v < 64 else "."


def hcb(data: bytes) -> str:
    res, end = "", ""
    s = len(data)
    for a in range(0, s, 3):
        if a + 2 < s:
            v = (data[a] << 16) + (data[a+1] << 8) + data[a+2]
            res += gj(pick(v, MASKS[0])) + gj(pick(v, MASKS[1])) + \
                   gj(pick(v, MASKS[2])) + gj(pick(v, MASKS[3]))
        elif s % 3 == 2:
            v = (data[a] << 16) + (data[a+1] << 8)
            res += gj(pick(v, MASKS[0])) + gj(pick(v, MASKS[1])) + gj(pick(v, MASKS[2]))
            end = "."
        else:
            v = data[a] << 16
            res += gj(pick(v, MASKS[0])) + gj(pick(v, MASKS[1]))
            end = ".."
    return res + end


def main():
    plaintext = json.dumps(MINGWEN, ensure_ascii=False, separators=(",", ":"))
    print(f"明文 JSON: {len(plaintext)} 字符")

    data = plaintext.encode("utf-8")
    padlen = 16 - len(data) % 16
    data += bytes([padlen]) * padlen
    ct = AES.new(AESKEY, AES.MODE_CBC, IV).encrypt(data)
    print(f"AES 密文: {len(ct)} 字节")

    pred = hcb(ct)
    print(f"预测 i: {len(pred)} 字符")
    print(f"实测 i: {len(USER_I)} 字符")

    if pred == USER_I:
        print("\n★ 完全一致 —— w-A 公式 100% 闭环！")
    else:
        same = sum(1 for a, b in zip(pred, USER_I) if a == b)
        print(f"\n不一致：前缀相同 {same}/{min(len(pred), len(USER_I))} 字符")
        diff_at = next((k for k, (a, b) in enumerate(zip(pred, USER_I)) if a != b), -1)
        if diff_at >= 0:
            print(f"首个差异 @ {diff_at}: 预测 {pred[diff_at-5:diff_at+10]} vs 实测 {USER_I[diff_at-5:diff_at+10]}")
        print("预测前100:", pred[:100])
        print("实测前100:", USER_I[:100])


if __name__ == "__main__":
    main()
