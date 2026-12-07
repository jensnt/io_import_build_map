#!/usr/bin/env python3
"""Generate synthetic BUILD v7 regression fixtures; standard library only."""
from pathlib import Path
import struct
import zlib

ROOT = Path(__file__).resolve().parent
SECTOR = struct.Struct('<hhii3Hhb3BHhb5B3h')
WALL = struct.Struct('<iiHhh3Hb5B3h')


def write_map(name, points, *, slope=False):
    n = len(points)
    # Header: v7, spawn in the room, angle 0, current sector 0.
    data = bytearray(struct.pack('<iiiihhH', 7, 2048, 2048, -16384, 0, 0, 1))
    # One sector, ceiling -32768, floor 0, tile 0 throughout.
    # Sloped cases additionally use first-wall relative texture alignment.
    data += SECTOR.pack(0, n, -32768, 0, 0, 66 if slope else 0,
                        0, 0, 0, 0, 0, 0,
                        0, 1024 if slope else 0, 0, 0, 0, 0,
                        0, 0, 0, 0, -1)
    data += struct.pack('<H', n)
    for i, (x, y) in enumerate(points):
        data += WALL.pack(x, y, (i+1) % n, -1, -1, 0, 0, 0,
                          0, 0, 8, 8, 0, 0, 0, 0, -1)
    data += struct.pack('<H', 0)  # No sprites.
    (ROOT / name).write_bytes(data)


def write_texture():
    # Original 64x64 RGB diagnostic grid, no game assets or dependencies.
    def chunk(tag, payload):
        return (struct.pack('>I', len(payload)) + tag + payload
                + struct.pack('>I', zlib.crc32(tag + payload) & 0xffffffff))
    rows = bytearray()
    for y in range(64):
        rows.append(0)  # PNG filter: None
        for x in range(64):
            if x % 16 == 0 or y % 16 == 0:
                color = (42, 48, 56)
            elif x < 8 and y < 8:
                color = (220, 100, 65)
            else:
                color = (154, 179, 193) if (x//16+y//16)%2 else (208, 221, 225)
            rows.extend(color)
    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 64,64,8,2,0,0,0))
           + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))
    (ROOT / 'textures').mkdir(exist_ok=True)
    (ROOT / 'textures' / 'tile0000.png').write_bytes(png)


if __name__ == '__main__':
    normal = [(0,0), (2048,0), (4096,0), (4096,4096), (0,4096)]
    zero_nonfirst = [(0,0), (4096,0), (4096,0), (4096,4096), (0,4096)]
    zero_first = [(0,0), (0,0), (4096,0), (4096,4096), (0,4096)]
    write_map('ZV_CONTROL.MAP', normal)
    write_map('ZV_WALL.MAP', zero_nonfirst)
    write_map('ZV_FIRST.MAP', zero_first)
    write_map('ZV_SLOPE_CONTROL.MAP', normal, slope=True)
    write_map('ZV_FIRST_SLOPE.MAP', zero_first, slope=True)
    write_texture()
