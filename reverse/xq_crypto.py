# -*- coding: utf-8 -*-
"""
雪球 encryptData 加密组件（main.fe9657b7e1.js 静态逆向复现）
体系：SM4-CBC(iv=key, pkcs7, hex输出) + SM2 ECDH 协商 + SM3
defaultKey 硬编码于 main.js @991742
"""
import binascii
import os

from gmssl import sm2, sm4 as _sm4
from gmssl.sm3 import sm3_hash

DEFAULT_KEY = "0123456789abcdeffedcba9876543210"


# ---------- SM4：CBC、iv=key、pkcs7、hex 小写输出（sm-crypto 语义） ----------
def sm4_encrypt(plaintext: str, key_hex: str = DEFAULT_KEY) -> str:
    key = binascii.unhexlify(key_hex)
    crypt = _sm4.CryptSM4()
    crypt.set_key(key, _sm4.SM4_ENCRYPT)
    return crypt.crypt_cbc(key, plaintext.encode("utf-8")).hex()


def sm4_decrypt(cipher_hex: str, key_hex: str = DEFAULT_KEY) -> str:
    key = binascii.unhexlify(key_hex)
    crypt = _sm4.CryptSM4()
    crypt.set_key(key, _sm4.SM4_DECRYPT)
    return crypt.crypt_cbc(key, binascii.unhexlify(cipher_hex)).decode("utf-8")


# ---------- SM3 ----------
def sm3_hex(data: bytes) -> str:
    return sm3_hash(list(data))


# ---------- SM2 密钥对 + ECDH ----------
def sm2_keypair() -> tuple:
    """返回 (publicKey_hex, privateKey_hex)，公钥 04||x||y 未压缩格式"""
    private = os.urandom(32).hex()
    c = sm2.CryptSM2(public_key="", private_key=private)
    public = "04" + c._kg(int(private, 16), sm2.default_ecc_table["g"]).upper()
    return public.lower(), private.lower()


def ecdh_shared(private_hex: str, public_hex: str) -> str:
    """ECDH：返回共享点 x||y（128 hex，小写）——sm-crypto ECDHSM2 语义"""
    pub = public_hex[2:] if public_hex.startswith("04") else public_hex
    c = sm2.CryptSM2(public_key="", private_key=private_hex)
    return c._kg(int(private_hex, 16), pub).lower()


def negotiate_secret(private_hex: str, server_public_hex: str) -> str:
    """secret = SM3(共享点 x||y 的 UTF-8 字节).hex[:32]"""
    shared = ecdh_shared(private_hex, server_public_hex)
    return sm3_hex(shared.encode("utf-8"))[:32]


if __name__ == "__main__":
    # 自测：加解密往返
    pt = '{"hello":"雪球","n":123}'
    ct = sm4_encrypt(pt)
    assert sm4_decrypt(ct) == pt, "SM4 往返失败"
    print("SM4 往返 OK:", ct[:40], "...")
    # 自测：ECDH 对称性
    pub1, priv1 = sm2_keypair()
    pub2, priv2 = sm2_keypair()
    s1 = negotiate_secret(priv1, pub2)
    s2 = negotiate_secret(priv2, pub1)
    print("ECDH 对称:", s1 == s2, "secret =", s1)
