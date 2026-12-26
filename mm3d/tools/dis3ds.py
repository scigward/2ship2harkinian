"""disassemble the 3DS program: python dis3ds.py start [end or size]"""
import sys, struct
B = open('../out/code.bin', 'rb').read(); BASE = 0x100000
def dis(a, e):
    import capstone      # only for reading code by hand
    cs = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM); o = a
    while o < e:
        got = False
        for i in cs.disasm(B[o - BASE:e - BASE], o):
            t = ''
            if '[pc' in i.op_str:
                try: p = i.address + 8 + int(i.op_str.split('#')[1].rstrip(']'), 0); w = struct.unpack_from('<I', B, p - BASE)[0]; t = '; =%08x' % w
                except Exception: pass
            print('%06x %-8s %s %s' % (i.address, i.mnemonic, i.op_str, t)); o = i.address + 4; got = True
        if o < e: print('%06x .word %08x' % (o, struct.unpack_from('<I', B, o - BASE)[0])); o += 4
if __name__ == '__main__':
    a = int(sys.argv[1], 16); e = int(sys.argv[2], 16) if len(sys.argv) > 2 else a + 0x200; dis(a, e if e > a else a + e)
