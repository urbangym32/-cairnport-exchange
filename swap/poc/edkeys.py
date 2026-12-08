"""Minimal ed25519 + Monero-style address helpers for the Cairnport VEY swap proof of concept (test use only)."""
import secrets
from Crypto.Hash import keccak

q = 2**255 - 19
l = 2**252 + 27742317777372353535851937790883648493
d = (-121665 * pow(121666, q - 2, q)) % q
I = pow(2, (q - 1) // 4, q)

def inv(x): return pow(x, q - 2, q)
def xrecover(y):
    xx = (y * y - 1) * inv(d * y * y + 1)
    x = pow(xx, (q + 3) // 8, q)
    if (x * x - xx) % q != 0: x = (x * I) % q
    if x % 2 != 0: x = q - x
    return x
By = 4 * inv(5) % q
Bx = xrecover(By)
G = (Bx, By, 1, Bx * By % q)

def add(P, Q):
    x1, y1, z1, t1 = P; x2, y2, z2, t2 = Q
    A = (y1 - x1) * (y2 - x2) % q; B = (y1 + x1) * (y2 + x2) % q
    C = t1 * 2 * d * t2 % q; D = z1 * 2 * z2 % q
    E, F, Gg, H = B - A, D - C, D + C, B + A
    return (E * F % q, Gg * H % q, F * Gg % q, E * H % q)
def mul(s, P):
    R = (0, 1, 1, 0)
    while s:
        if s & 1: R = add(R, P)
        P = add(P, P); s >>= 1
    return R
def enc(P):
    x, y, z, _ = P; zi = inv(z); x = x * zi % q; y = y * zi % q
    return (y | ((x & 1) << 255)).to_bytes(32, 'little')
def dec(b):
    v = int.from_bytes(b, 'little'); y = v & ((1 << 255) - 1); x = xrecover(y)
    if (x & 1) != (v >> 255): x = q - x
    return (x, y, 1, x * y % q)

def rand_scalar(): return secrets.randbelow(l - 1) + 1
def sc_hex(s): return (s % l).to_bytes(32, 'little').hex()
def pub(s): return enc(mul(s % l, G))
def keccak256(b): h = keccak.new(digest_bits=256); h.update(b); return h.digest()

ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
FULL = [0, 2, 3, 5, 6, 7, 9, 10, 11]
def b58(data):
    out = ""
    for i in range(0, len(data), 8):
        blk = data[i:i + 8]; n = int.from_bytes(blk, 'big'); s = ""
        for _ in range(FULL[len(blk)]): n, r = divmod(n, 58); s = ALPH[r] + s
        out += s
    return out
def varint(n):
    o = b""
    while n >= 0x80: o += bytes([(n & 0x7f) | 0x80]); n >>= 7
    return o + bytes([n])
def address(spend_pub, view_pub, prefix):
    data = varint(prefix) + spend_pub + view_pub
    return b58(data + keccak256(data)[:4])
