"""Decode/encode RCD330 *_ovg.bin images (NXP AN4339-style RLE over RGBA pixels)."""
import struct, sys
from PIL import Image

def decode(buf, w, h):
    out = bytearray(); i = 0; n = w * h * 4
    while i < len(buf) and len(out) < n:
        c = buf[i]; i += 1
        cnt = (c & 0x7F) + 1
        if c & 0x80:
            px = buf[i:i+4]; i += 4
            out += px * cnt
        else:
            out += buf[i:i+4*cnt]; i += 4*cnt
    return Image.frombytes("RGBA", (w, h), bytes(out[:n]).ljust(n, b"\0")), i, len(out)//4

def encode(img):
    img = img.convert("RGBA"); px = img.tobytes(); n = len(px)//4
    p = [px[4*k:4*k+4] for k in range(n)]
    out = bytearray(); k = 0
    while k < n:
        run = 1
        while k + run < n and run < 128 and p[k+run] == p[k]:
            run += 1
        if run >= 2:
            out.append(0x80 | (run-1)); out += p[k]; k += run; continue
        lit = 1
        while k + lit < n and lit < 128 and not (k+lit+1 < n and p[k+lit] == p[k+lit+1]):
            lit += 1
        out.append(lit-1)
        for j in range(lit): out += p[k+j]
        k += lit
    return bytes(out)

if __name__ == "__main__":
    f, w, h, o = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    data = open(f, "rb").read()
    im, used, npx = decode(data, w, h)
    print(f, "bytes used", used, "/", len(data), "pixels", npx, "/", w*h)
    im.save(o)
