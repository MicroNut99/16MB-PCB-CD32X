#!/usr/bin/env python3
"""Footprint for BT1, a CR2450 with solder tabs (24.5 mm cell, insulated sleeve), mounted the way the
original Sega CD Backup RAM cart does it: the cell lies on the board and its own tabs, bent down and
soldered, are the mount. The two pads sit where the CR2032 holder's were (Keystone 1058, +-14.68 mm),
3.0 x 5.0 mm so tabs of different lengths still land; no paste (fitted by hand after assembly).
Pad 1 = + (VBAT), pad 2 = - (GND). The silkscreen shows the cell outline and the polarity.
  python3 tools/gen_battery_footprint.py  -> hardware/16MB_CD32X.pretty/BT_CR2450_Tabbed.kicad_mod"""
import os
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
NAME = 'BT_CR2450_Tabbed'
R, PX, PW, PH = 12.25, 14.68, 3.0, 5.0
f = lambda v: ('%.4f' % v).rstrip('0').rstrip('.')
def line(x1, y1, x2, y2, layer, w):
    return f'\t(fp_line (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)}) (stroke (width {w}) (type solid)) (layer "{layer}"))'
def circle(r, layer, w):
    return f'\t(fp_circle (center 0 0) (end {f(r)} 0) (stroke (width {w}) (type solid)) (fill no) (layer "{layer}"))'
o = [f'(footprint "{NAME}" (version 20241229) (generator "pcbnew") (generator_version "9.0") (layer "F.Cu")',
     '\t(descr "CR2450 coin cell with solder tabs, lying on the board, tabs soldered to two pads (as the Sega CD Backup RAM cart)")',
     '\t(tags "CR2450 coin cell tabbed")',
     '\t(property "Reference" "REF**" (at 0 -13.5 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))',
     f'\t(property "Value" "CR2450" (at 0 0 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))',
     '\t(property "Footprint" "" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 1.27 1.27) (thickness 0.15))))',
     '\t(property "Datasheet" "" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 1.27 1.27) (thickness 0.15))))',
     '\t(property "Description" "" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 1.27 1.27) (thickness 0.15))))',
     '\t(attr smd exclude_from_pos_files)',
     circle(R, 'F.Fab', 0.1), circle(R + 0.15, 'F.SilkS', 0.12), circle(R + 0.5, 'F.CrtYd', 0.05)]
# courtyard boxes round the pads
for sx in (-1, 1):
    x1, x2 = sx * (PX - PW / 2 - 0.25), sx * (PX + PW / 2 + 0.25)
    y = PH / 2 + 0.25
    o += [line(x1, -y, x2, -y, 'F.CrtYd', 0.05), line(x2, -y, x2, y, 'F.CrtYd', 0.05), line(x2, y, x1, y, 'F.CrtYd', 0.05)]
# polarity: + beside pad 1 (left), - beside pad 2 (right)
o += [line(-PX - 0.75, -PH / 2 - 1.2, -PX + 0.75, -PH / 2 - 1.2, 'F.SilkS', 0.2), line(-PX, -PH / 2 - 1.95, -PX, -PH / 2 - 0.45, 'F.SilkS', 0.2),
      line(PX - 0.75, -PH / 2 - 1.2, PX + 0.75, -PH / 2 - 1.2, 'F.SilkS', 0.2)]
o.append('\t(fp_text user "${REFERENCE}" (at 0 2 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))')
for n, x in (('1', -PX), ('2', PX)):
    o.append(f'\t(pad "{n}" smd rect (at {f(x)} 0) (size {f(PW)} {f(PH)}) (layers "F.Cu" "F.Mask"))')
o.append(')')
p = os.path.join(ROOT, 'hardware', '16MB_CD32X.pretty', NAME + '.kicad_mod')
open(p, 'w').write('\n'.join(o) + '\n')
print(p)
