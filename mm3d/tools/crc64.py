"""LUS path hash: CRC-64/ECMA-182 table, MSB first, init all ones, no final xor."""
M = (1 << 64) - 1
_T = []
for i in range(256):
    c = i << 56
    for _ in range(8):
        c = ((c << 1) ^ 0x42F0E1EBA9EA3693) & M if c >> 63 else (c << 1) & M
    _T.append(c)


def crc64(s):
    c = M
    for b in s.encode():
        c = _T[(c >> 56) ^ b] ^ ((c << 8) & M)
    return c
