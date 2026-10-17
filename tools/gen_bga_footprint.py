#!/usr/bin/env python3
"""Footprint of the CY62187EV30 48-ball FBGA (Infineon 001-48998 Rev *N, Figure 10, outline 001-50044 *D):
body 8.00 x 9.5 mm (+-0.10), 6 x 8 balls, pitch 0.75 mm, ball 0.30 mm (+-0.05), array 3.75 x 5.25 mm centred.
Top view: column 1 on the left, row A at the top, A1 at the top-left (the PIN 1 DOT corner).
Pads: 0.30 mm copper (= nominal ball, non-solder-mask-defined), mask opening 0.40 mm, paste 0.30 mm.
  python3 tools/gen_bga_footprint.py  -> hardware/16MB_CD32X.pretty/FBGA-48_8x9.5mm_6x8_P0.75mm.kicad_mod"""
import os
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
NAME = 'FBGA-48_8x9.5mm_6x8_P0.75mm'
BW, BH, P, PAD = 8.0, 9.5, 0.75, 0.30
f = lambda v: ('%.4f' % v).rstrip('0').rstrip('.')
def line(x1, y1, x2, y2, layer, w):
    return f'\t(fp_line (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)}) (stroke (width {w}) (type solid)) (layer "{layer}"))'
o = [f'(footprint "{NAME}" (version 20241229) (generator "pcbnew") (generator_version "9.0") (layer "F.Cu")',
     '\t(descr "Infineon/Cypress CY62187EV30 48-ball FBGA BK48L 8x9.5x1.4mm, 0.75mm pitch (outline 001-50044)")',
     '\t(tags "BGA-48 FBGA 0.75mm CY62187")',
     '\t(property "Reference" "REF**" (at 0 -5.8 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))',
     f'\t(property "Value" "{NAME}" (at 0 5.8 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))',
     '\t(property "Footprint" "" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 1.27 1.27) (thickness 0.15))))',
     '\t(property "Datasheet" "" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 1.27 1.27) (thickness 0.15))))',
     '\t(property "Description" "" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 1.27 1.27) (thickness 0.15))))',
     '\t(attr smd)']
hx, hy = BW / 2, BH / 2
# fab outline with the A1 chamfer
c = 1.0
o += [line(-hx + c, -hy, hx, -hy, 'F.Fab', 0.1), line(hx, -hy, hx, hy, 'F.Fab', 0.1), line(hx, hy, -hx, hy, 'F.Fab', 0.1),
      line(-hx, hy, -hx, -hy + c, 'F.Fab', 0.1), line(-hx, -hy + c, -hx + c, -hy, 'F.Fab', 0.1)]
# silk just outside the body, corners only, and an A1 mark
s, L = 0.11, 1.5
sx, sy = hx + s, hy + s
for ax, ay in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
    o.append(line(ax * sx, ay * sy, ax * (sx - L), ay * sy, 'F.SilkS', 0.12))
    o.append(line(ax * sx, ay * sy, ax * sx, ay * (sy - L), 'F.SilkS', 0.12))
o.append(f'\t(fp_circle (center {f(-hx - 0.6)} {f(-hy - 0.6)}) (end {f(-hx - 0.45)} {f(-hy - 0.6)}) (stroke (width 0.3) (type solid)) (fill no) (layer "F.SilkS"))')
cy = 0.25
o += [line(-hx - cy, -hy - cy, hx + cy, -hy - cy, 'F.CrtYd', 0.05), line(hx + cy, -hy - cy, hx + cy, hy + cy, 'F.CrtYd', 0.05),
      line(hx + cy, hy + cy, -hx - cy, hy + cy, 'F.CrtYd', 0.05), line(-hx - cy, hy + cy, -hx - cy, -hy - cy, 'F.CrtYd', 0.05)]
o.append('\t(fp_text user "${REFERENCE}" (at 0 0 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))')
for r, row in enumerate('ABCDEFGH'):
    for col in range(1, 7):
        x, y = (col - 3.5) * P, (r - 3.5) * P
        o.append(f'\t(pad "{row}{col}" smd circle (at {f(x)} {f(y)}) (size {PAD} {PAD}) (layers "F.Cu" "F.Paste" "F.Mask") (solder_mask_margin 0.05))')
o.append(')')
path = os.path.join(ROOT, 'hardware', '16MB_CD32X.pretty', NAME + '.kicad_mod')
open(path, 'w').write('\n'.join(o) + '\n')
print(path)
