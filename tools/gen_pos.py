#!/usr/bin/env python3
"""Writes hardware/16mb_cd32x-pos.csv, the pick-and-place file, from hardware/16mb_cd32x.kicad_pcb.

JLCPCB CPL style: Designator, Val, Package, Mid X, Mid Y, Rotation, Layer. X/Y in mm from the board
outline's lower-left corner (63.680827, 185.013838), y up. Bottom parts are not mirrored and keep
KiCad's stored rotation, which is what KiCad's own .pos export does and what JLCPCB expects. J1 (the
cart-edge fingers), the two mounting holes, J2 (a through-hole header) and BT1 (a tabbed CR2450),
both fitted by hand, are left out. Gerbers must be plotted with "Use auxiliary axis as origin" (set in the board file). Check rotations in the
fab's placement preview (SOT-23-5 and MSOP-10 especially); J2's anchor is its pin 1.

  python3 tools/gen_pos.py"""
import os, re, csv

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
X0, Y0 = 63.680827, 185.013838

def blocks(t, tag):
    out, i = [], 0
    while True:
        j = t.find(tag, i)
        if j < 0:
            return out
        d, k = 0, j
        while True:
            c = t[k]
            if c == '(':
                d += 1
            elif c == ')':
                d -= 1
                if d == 0:
                    break
            k += 1
        out.append(t[j:k + 1])
        i = k + 1

s = open(os.path.join(ROOT, 'hardware', '16mb_cd32x.kicad_pcb')).read()
rows = []
for b in blocks(s, '(footprint "'):
    ref = re.search(r'\(property "Reference" "([^"]+)"', b).group(1)
    if ref.startswith('DRL') or ref in ('J1', 'J2', 'BT1'):   # J2: through-hole header; BT1: tabbed cell, both fitted by hand
        continue
    fp = re.match(r'\(footprint "([^"]+)"', b).group(1)
    at = re.search(r'\(at ([\d.-]+) ([\d.-]+)(?: ([\d.-]+))?\)', b)
    x, y, rot = float(at.group(1)), float(at.group(2)), float(at.group(3) or 0)
    side = 'Bottom' if '(layer "B.Cu")' in b[:300] else 'Top'
    val = re.search(r'\(property "Value" "([^"]+)"', b).group(1)
    rows.append((ref, val, fp.split(':')[-1], x, y, rot, side))

def key(r):
    m = re.match(r'([A-Z]+)(\d+)', r[0])
    return (m.group(1), int(m.group(2)))

rows.sort(key=key)
with open(os.path.join(ROOT, 'hardware', '16mb_cd32x-pos.csv'), 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['Designator', 'Val', 'Package', 'Mid X', 'Mid Y', 'Rotation', 'Layer'])
    for ref, val, pkg, x, y, rot, side in rows:
        w.writerow([ref, val, pkg, f'{x - X0:.4f}mm', f'{Y0 - y:.4f}mm', f'{rot:.1f}', side])
print(f'{len(rows)} parts placed; {sum(r[6] == "Top" for r in rows)} top, {sum(r[6] == "Bottom" for r in rows)} bottom')
