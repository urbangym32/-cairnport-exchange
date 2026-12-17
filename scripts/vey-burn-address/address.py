#!/usr/bin/env python3
"""Base58 VEY address from prefix + spend key + view key (Monero's block base58, keccak checksum).

  address.py BURN_BINARY make PREFIX SPEND_HEX VIEW_HEX
  address.py BURN_BINARY parse ADDRESS      -> prefix, spend, view, checksum ok
"""
import subprocess
import sys

ALPHABET = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
BLOCK_CHARS = [0, 2, 3, 5, 6, 7, 9, 10, 11]  # base58 characters for 0..8 bytes


def keccak(burn, data):
    return bytes.fromhex(subprocess.check_output([burn, '-k', data.hex()]).decode().strip())


def encode(data):
    out = ''
    for i in range(0, len(data), 8):
        block = data[i:i + 8]
        n = int.from_bytes(block, 'big')
        chars = ''
        for _ in range(BLOCK_CHARS[len(block)]):
            n, r = divmod(n, 58)
            chars = ALPHABET[r] + chars
        out += chars
    return out


def decode(text):
    out = b''
    for i in range(0, len(text), 11):
        chunk = text[i:i + 11]
        n = 0
        for ch in chunk:
            n = n * 58 + ALPHABET.index(ch)
        out += n.to_bytes(BLOCK_CHARS.index(len(chunk)), 'big')
    return out


def varint(n):
    out = b''
    while n >= 0x80:
        out += bytes([(n & 0x7f) | 0x80])
        n >>= 7
    return out + bytes([n])


def make(burn, prefix, spend, view):
    body = varint(prefix) + bytes.fromhex(spend) + bytes.fromhex(view)
    return encode(body + keccak(burn, body)[:4])


def parse(burn, address):
    data = decode(address)
    body, checksum = data[:-4], data[-4:]
    prefix, shift, i = 0, 0, 0
    while True:
        prefix |= (body[i] & 0x7f) << shift
        shift += 7
        i += 1
        if body[i - 1] < 0x80:
            break
    return prefix, body[i:i + 32].hex(), body[i + 32:i + 64].hex(), keccak(burn, body)[:4] == checksum


if __name__ == '__main__':
    burn, cmd = sys.argv[1], sys.argv[2]
    if cmd == 'make':
        print(make(burn, int(sys.argv[3]), sys.argv[4], sys.argv[5]))
    else:
        print(parse(burn, sys.argv[3]))
