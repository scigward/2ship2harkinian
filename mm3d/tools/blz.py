"""3DS .code backward LZ77 (BLZ) decompression"""
import struct


def decompress(data):
    top_bottom, grow = struct.unpack_from('<II', data, len(data) - 8)
    dest = bytearray(len(data) + grow); dest[:len(data)] = data
    src = len(data) - (top_bottom >> 24)
    end = len(data) - (top_bottom & 0xFFFFFF)
    out = len(dest)
    while src > end:
        src -= 1; flags = dest[src]
        for _ in range(8):
            if src <= end: break
            if flags & 0x80:
                src -= 2
                seg = dest[src] | dest[src + 1] << 8
                n, off = (seg >> 12) + 3, (seg & 0xFFF) + 3
                for _ in range(n):
                    out -= 1; dest[out] = dest[out + off]
            else:
                src -= 1; out -= 1; dest[out] = dest[src]
            flags = flags << 1 & 0xFF
    return bytes(dest)


if __name__ == '__main__':
    import sys
    b = decompress(open(sys.argv[1], 'rb').read()); open(sys.argv[2], 'wb').write(b)
    assert b.find(b'zelda2_') > 0, 'no archive names in the output'
    print(len(b), 'bytes')
