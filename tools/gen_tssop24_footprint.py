#!/usr/bin/env python3
"""TSSOP-24 footprint (4.4 x 7.8 mm body, 0.65 mm pitch: TI PW package) for U5/U12, the SN74LVC4245A
pair. Same pad geometry as KiCad's Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm (1.475 x 0.4 mm pads at
x = +-2.8625 mm), written here because that file isn't in tools/kicad_lib_snapshot.
  python3 tools/gen_tssop24_footprint.py  -> hardware/16MB_CD32X.pretty/TSSOP-24_4.4x7.8mm_P0.65mm.kicad_mod"""
import os
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
NAME = 'TSSOP-24_4.4x7.8mm_P0.65mm'
N, P, PX, PW, PH, BW, BL = 24, 0.65, 2.8625, 1.475, 0.4, 4.4, 7.8
f = lambda v: ('%.4f' % v).rstrip('0').rstrip('.')
def line(x1, y1, x2, y2, layer, w):
    return f'\t(fp_line (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)}) (stroke (width {w}) (type solid)) (layer "{layer}"))'
o = [f'(footprint "{NAME}" (version 20241229) (generator "pcbnew") (generator_version "9.0") (layer "F.Cu")',
     '\t(descr "TSSOP, 24 Pin (JEDEC MO-153), 4.4x7.8 mm body, 0.65 mm pitch (TI PW)")',
     '\t(tags "TSSOP SO")',
     '\t(property "Reference" "REF**" (at 0 -4.85 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))',
     f'\t(property "Value" "{NAME}" (at 0 4.85 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))',
     '\t(property "Footprint" "" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 1.27 1.27) (thickness 0.15))))',
     '\t(property "Datasheet" "" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 1.27 1.27) (thickness 0.15))))',
     '\t(property "Description" "" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 1.27 1.27) (thickness 0.15))))',
     '\t(attr smd)']
hx, hy = BW / 2, BL / 2
o += [line(-hx + 1, -hy, hx, -hy, 'F.Fab', 0.1), line(hx, -hy, hx, hy, 'F.Fab', 0.1), line(hx, hy, -hx, hy, 'F.Fab', 0.1),
      line(-hx, hy, -hx, -hy + 1, 'F.Fab', 0.1), line(-hx, -hy + 1, -hx + 1, -hy, 'F.Fab', 0.1)]
s = hy + 0.11
o += [line(-hx, -s, hx, -s, 'F.SilkS', 0.12), line(-hx, s, hx, s, 'F.SilkS', 0.12), line(-hx, -s, -PX - PW / 2, -s, 'F.SilkS', 0.12)]
cx, cy = 3.85, 4.15
o += [line(-cx, -cy, cx, -cy, 'F.CrtYd', 0.05), line(cx, -cy, cx, cy, 'F.CrtYd', 0.05),
      line(cx, cy, -cx, cy, 'F.CrtYd', 0.05), line(-cx, cy, -cx, -cy, 'F.CrtYd', 0.05)]
o.append('\t(fp_text user "${REFERENCE}" (at 0 0 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))')
half = N // 2
y0 = -(half - 1) * P / 2
for k in range(half):   # 1..12 down the left, 13..24 up the right
    o.append(f'\t(pad "{k + 1}" smd roundrect (at {f(-PX)} {f(y0 + k * P)}) (size {f(PW)} {f(PH)}) (layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.25))')
    o.append(f'\t(pad "{N - k}" smd roundrect (at {f(PX)} {f(y0 + k * P)}) (size {f(PW)} {f(PH)}) (layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.25))')
o.append(')')
p = os.path.join(ROOT, 'hardware', '16MB_CD32X.pretty', NAME + '.kicad_mod')
open(p, 'w').write('\n'.join(o) + '\n')
print(p)
