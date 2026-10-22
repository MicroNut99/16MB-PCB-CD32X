#!/usr/bin/env python3
"""Writes the JLCPCB assembly files from hardware/16mb_cd32x.kicad_pcb and BOM.csv:
  hardware/jlc/16mb_cd32x-cpl.csv  pick-and-place, JLC's CPL template:
                                   Designator, Comment, Footprint, Mid X, Mid Y, Rotation, Layer
  hardware/jlc/16mb_cd32x-bom.csv  JLC's BOM template, one row per part type:
                                   Comment, Designator, Footprint, JLCPCB Part #
(JLC rejected KiCad's own .pos export headers, "File processing failed", Oct 2026.)

CPL: X/Y in mm from the board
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
OUT = os.path.join(ROOT, 'hardware', 'jlc')
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, '16mb_cd32x-cpl.csv'), 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['Designator', 'Comment', 'Footprint', 'Mid X', 'Mid Y', 'Rotation', 'Layer'])
    for ref, val, pkg, x, y, rot, side in rows:
        w.writerow([ref, val, pkg, f'{x - X0:.4f}mm', f'{Y0 - y:.4f}mm', f'{rot:g}', side])

# LCSC numbers, checked on lcsc.com / jlcpcb.com (Oct 2026). Blank = not found at LCSC or not confirmed:
# JLC sources it (global sourcing) or you pick it in their parts-selection page.
LCSC = {
    ('100n', 'C_0402_1005Metric'): 'C1525',     # Samsung CL05B104KO5NNNC 16 V X7R
    ('100n', 'C_0603_1608Metric'): 'C14663',    # Yageo CC0603KRX7R9BB104 50 V X7R
    ('1u', 'C_0603_1608Metric'): 'C59782',      # Samsung CL10B105KO8NNNC 16 V X7R
    ('2.2u', 'C_0603_1608Metric'): 'C23630',    # Samsung CL10A225KO8NNNC 16 V X5R
    ('10u', 'C_0603_1608Metric'): 'C19702',     # Samsung CL10A106KP8NNNC 10 V X5R
    ('10n', 'C_0603_1608Metric'): 'C1589',      # Samsung CL10B103KB8NNNC 50 V X7R
    ('4.7u', 'C_0603_1608Metric'): 'C19666',    # Samsung CL10A475KO8NNNC 16 V X5R
    ('4.7k', 'R_0603_1608Metric'): 'C23162',    # UNI-ROYAL 0603WAF4701T5E 1 %
    ('330k', 'R_0603_1608Metric'): 'C23137',    # 0603WAF3303T5E
    ('100k', 'R_0603_1608Metric'): 'C25803',    # 0603WAF1003T5E
    ('47k', 'R_0603_1608Metric'): 'C25819',     # 0603WAF4702T5E
    ('10k', 'R_0603_1608Metric'): 'C25804',     # 0603WAF1002T5E
    ('120k', 'R_0603_1608Metric'): '',          # 0603WAF1203T5E: number not confirmed
    ('SN74LVC16244ADGGR', None): 'C7822',
    ('SN74LVC4245APWR', None): 'C7859',
    ('SN74LVC08APWR', None): 'C465737',
    ('SLG46826G', None): 'C3281959',            # blank GreenPAK; program it through J2
    ('TLV75533PDBVR', None): 'C404027',
    ('SN74LVC1G32DBVR', None): 'C10096',
    ('TPS3613-01DGSR', None): '',               # not found at LCSC
    ('CY62187EV30LL-55BAXI', None): '',         # not at LCSC: global sourcing or supply them
}
groups = {}
for ref, val, pkg, *_ in rows:
    groups.setdefault((val, pkg), []).append(ref)
with open(os.path.join(OUT, '16mb_cd32x-bom.csv'), 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['Comment', 'Designator', 'Footprint', 'JLCPCB Part #'])
    for (val, pkg), refs in groups.items():
        part = LCSC.get((val, pkg), LCSC.get((val, None)))
        if part is None:
            raise SystemExit(f'no LCSC entry for {val} {pkg}')
        w.writerow([val, ','.join(refs), pkg, part])
print(f'{len(groups)} BOM lines; {len(rows)} parts placed; {sum(r[6] == "Top" for r in rows)} top, {sum(r[6] == "Bottom" for r in rows)} bottom')
