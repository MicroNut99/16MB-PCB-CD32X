#!/usr/bin/env python3
"""Draws the diagrams for hardware/README.md as SVG files in hardware/img/.

Pinouts are drawn in the manufacturers' top views (TI, Infineon and Renesas datasheet pinout
figures: pin 1 top-left, pins counted down the left side and up the right side; the FBGA as the
CY62187EV30 datasheet's Figure 1, top view). Pin numbers and names come from tools/design.py, the
same data the schematic and board are generated from, so the board nets shown are exact.

  python3 tools/gen_hw_diagrams.py"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
import design as D

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OUT = os.path.join(ROOT, 'hardware', 'img')
os.makedirs(OUT, exist_ok=True)

FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'DejaVu Sans Mono', monospace"
SANS = "-apple-system, 'Segoe UI', Helvetica, Arial, 'DejaVu Sans', sans-serif"
COL = dict(addr='#1f6feb', data='#1a7f37', ctrl='#bf5700', power='#cf222e', gnd='#57606a',
           page='#8250df', nc='#8c959f', ink='#1f2328', body='#f6f8fa', line='#424a53', soft='#d0d7de')

def kind(net):
    if net is None:
        return 'nc'
    if net.startswith(('SA', 'CA')):
        return 'addr'
    if net.startswith(('SD', 'CD')):
        return 'data'
    if net == 'GND':
        return 'gnd'
    if net in ('+5V', '+3V3', 'VSRAM', 'VBAT'):
        return 'power'
    if net.startswith(('PG', 'PCS', 'S_CE2')):
        return 'page'
    return 'ctrl'

def esc(t):
    return str(t).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

class SVG:
    def __init__(self, w, h):
        self.w, self.h, self.o = w, h, []
    def add(self, s):
        self.o.append(s)
    def rect(self, x, y, w, h, fill='none', stroke=COL['line'], sw=1.5, rx=0, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ''
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')
    def line(self, x1, y1, x2, y2, stroke=COL['line'], sw=1.5, dash=None, arrow=False):
        d = f' stroke-dasharray="{dash}"' if dash else ''
        a = ' marker-end="url(#arr)"' if arrow else ''
        self.add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{sw}"{d}{a}/>')
    def poly(self, pts, stroke=COL['line'], sw=1.5, fill='none', arrow=False, dash=None):
        a = ' marker-end="url(#arr)"' if arrow else ''
        d = f' stroke-dasharray="{dash}"' if dash else ''
        p = ' '.join(f'{x:.1f},{y:.1f}' for x, y in pts)
        self.add(f'<polyline points="{p}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"{a}{d}/>')
    def circle(self, x, y, r, fill='none', stroke=COL['line'], sw=1.5):
        self.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
    def text(self, x, y, t, size=12, anchor='start', fill=COL['ink'], weight='normal', font=FONT, rot=None, italic=False):
        r = f' transform="rotate({rot} {x:.1f} {y:.1f})"' if rot is not None else ''
        st = ' font-style="italic"' if italic else ''
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{font}" font-size="{size}" text-anchor="{anchor}" '
                 f'fill="{fill}" font-weight="{weight}" xml:space="preserve"{st}{r}>{esc(t)}</text>')
    def save(self, name):
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}">'
                f'<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                f'<path d="M0,0 L10,5 L0,10 z" fill="{COL["line"]}"/></marker></defs>'
                f'<rect width="100%" height="100%" fill="#ffffff"/>')
        open(os.path.join(OUT, name), 'w').write(head + '\n'.join(self.o) + '</svg>\n')

def legend(s, x, y, kinds=('addr', 'data', 'ctrl', 'page', 'power', 'gnd', 'nc')):
    names = dict(addr='address', data='data', ctrl='control', page='page / chip select', power='power',
                 gnd='ground', nc='not connected')
    for k in kinds:
        s.rect(x, y - 9, 12, 12, fill=COL[k], stroke=COL[k], sw=1)
        s.text(x + 17, y + 1, names[k], 12, font=SANS)
        x += 30 + len(names[k]) * 7

def pins(ref):
    sym, val, conn = D.PARTS[ref]
    return [(num, name, conn.get(num)) for num, name, _, _ in D.SYMBOLS[sym][0]], sym

# ---------------------------------------------------------------- dual in-line packages (top view)
def dil(fname, refs, title, package, source, n_left=None, notes=(), sot5=False, extra_nets=None):
    plist, sym = pins(refs[0])
    byn = {p[0]: p for p in plist}
    n = len(plist)
    if sot5:   # SOT-23-5 (DBV) top view: 1, 2, 3 down the left; 5 top right, 4 bottom right
        left = ['1', '2', '3']
        right = ['5', None, '4']
    else:
        h = n // 2
        left = [str(i) for i in range(1, h + 1)]
        right = [str(i) for i in range(n, h, -1)]
    rows = len(left)
    pitch = 22
    nets = [D.PARTS[r][2] for r in refs]
    netw = max(len(str(c.get(p, ''))) for c in nets for p in byn) * 7.3 + 14
    colw = netw * len(refs)
    namew = max(len(p[1]) for p in plist) * 7.3 + 16
    bodyw = max(2 * namew + 150, 230)
    x0 = 20 + colw + 56
    top = 92
    W = int(max(x0 + bodyw + 56 + colw + 20, 40 + max([len(t) for t in notes] + [0]) * 6.4, 760))
    H = int(top + rows * pitch + 40 + 22 * len(notes) + 40)
    s = SVG(W, H)
    s.text(20, 28, title, 17, weight='bold', font=SANS)
    s.text(20, 48, f'{package} · top view · {source}', 12, fill=COL['gnd'], font=SANS)
    bh = rows * pitch + 16
    s.rect(x0, top, bodyw, bh, fill=COL['body'], stroke=COL['line'], sw=2, rx=6)
    s.circle(x0 + 12, top + 12, 4, fill=COL['line'], stroke=COL['line'])
    s.text(x0 + bodyw / 2, top + bh / 2 + 4, refs and ' / '.join(refs), 15, anchor='middle', weight='bold', font=SANS)
    s.text(x0 + bodyw / 2, top + bh / 2 + 22, D.SYMBOLS[sym][2], 11, anchor='middle', fill=COL['gnd'], font=SANS)
    # column headers for multiple refs
    for k, r in enumerate(refs):
        s.text(20 + colw - (k + 0.5) * netw, top - 12, r, 12, anchor='middle', weight='bold', font=SANS)
        s.text(x0 + bodyw + 56 + (k + 0.5) * netw, top - 12, r, 12, anchor='middle', weight='bold', font=SANS)
    for side, lst in (('L', left), ('R', right)):
        for i, pn in enumerate(lst):
            if pn is None:
                continue
            y = top + 8 + pitch * (i + 0.5)
            num, name, _ = byn[pn]
            if side == 'L':
                s.line(x0 - 26, y, x0, y, sw=2)
                s.text(x0 - 30, y + 4, num, 11, anchor='end', fill=COL['gnd'])
                s.text(x0 + 8, y + 4, name, 12, weight='bold')
                for k, c in enumerate(nets):
                    net = c.get(pn)
                    s.text(20 + colw - k * netw - 8, y + 4, net if net else 'n.c.', 12, anchor='end', fill=COL[kind(net)])
            else:
                s.line(x0 + bodyw, y, x0 + bodyw + 26, y, sw=2)
                s.text(x0 + bodyw + 30, y + 4, num, 11, fill=COL['gnd'])
                s.text(x0 + bodyw - 8, y + 4, name, 12, anchor='end', weight='bold')
                for k, c in enumerate(nets):
                    net = c.get(pn)
                    s.text(x0 + bodyw + 64 + k * netw, y + 4, net if net else 'n.c.', 12, fill=COL[kind(net)])
    y = top + bh + 30
    for t in notes:
        s.text(20, y, t, 12, font=SANS)
        y += 20
    legend(s, 20, y + 10)
    s.save(fname)

# ---------------------------------------------------------------- the FBGA-48 ball map (top view)
def bga(fname, ref, title):
    plist, sym = pins(ref)
    byn = {p[0]: p for p in plist}
    cw, ch = 118, 62
    x0, y0 = 70, 110
    W, H = x0 + 6 * cw + 40, y0 + 8 * ch + 110
    s = SVG(W, H)
    s.text(20, 28, title, 17, weight='bold', font=SANS)
    s.text(20, 48, 'FBGA-48, 8 x 9.5 x 1.4 mm, 0.75 mm pitch · top view (balls down), as datasheet Figure 1 · '
           'Infineon CY62187EV30 001-48998 Rev *N', 12, fill=COL['gnd'], font=SANS)
    s.rect(x0 - 20, y0 - 20, 6 * cw + 40, 8 * ch + 40, fill=COL['body'], stroke=COL['line'], sw=2, rx=8)
    s.circle(x0 - 6, y0 - 6, 5, fill=COL['line'], stroke=COL['line'])
    for c in range(6):
        s.text(x0 + c * cw + cw / 2, y0 - 28, str(c + 1), 13, anchor='middle', weight='bold')
    for r, row in enumerate('ABCDEFGH'):
        s.text(x0 - 34, y0 + r * ch + ch / 2 + 5, row, 13, anchor='middle', weight='bold')
        for c in range(6):
            num = f'{row}{c + 1}'
            _, name, net = byn[num]
            cx, cy = x0 + c * cw + cw / 2, y0 + r * ch + ch / 2
            k = kind(net)
            s.circle(cx, cy - 8, 13, fill='#ffffff', stroke=COL[k], sw=2.5)
            s.text(cx, cy - 4, num, 10, anchor='middle', fill=COL['gnd'])
            s.text(cx, cy + 16, name.replace('n', '/') if name.startswith('n') else name, 12, anchor='middle', weight='bold')
            s.text(cx, cy + 29, net, 11, anchor='middle', fill=COL[k])
    legend(s, 20, H - 26, ('addr', 'data', 'ctrl', 'page', 'power', 'gnd'))
    s.save(fname)

# ---------------------------------------------------------------- cart edge
def edge():
    W, H = 1460, 450
    s = SVG(W, H)
    s.text(20, 28, 'J1 · Mega Drive cart edge: the fingers this board uses', 17, weight='bold', font=SANS)
    s.text(20, 48, "B row on the front (F.Cu), A row on the back (B.Cu); pads as MiGeRA's v01 MegaDriveCart footprint. "
           'Grey fingers are not connected.', 12, fill=COL['gnd'], font=SANS)
    pitch = 40
    x0 = 160
    for row, y, lab1, lab2 in (('B', 150, 'front, B row', 'seen from the front'), ('A', 320, 'back, A row', 'seen from the back')):
        s.text(20, y + 2, lab1, 13, weight='bold', font=SANS)
        s.text(20, y + 18, lab2, 11, fill=COL['gnd'], font=SANS)
        for i in range(32):
            pad = f'{row}{i + 1:02d}'
            net = D.EDGE.get(pad)
            # seen from the back, the A row reads the other way round
            x = x0 + (i if row == 'B' else 31 - i) * pitch
            k = kind(net)
            s.rect(x, y - 30, 28, 60, fill=COL[k] if net else '#eaeef2', stroke=COL[k] if net else COL['soft'], sw=1, rx=3)
            s.text(x + 14, y + 46, pad, 10, anchor='middle', fill=COL['gnd'])
            if net:
                s.text(x + 14, y - 36, net.replace('n', '/', 1) if net.startswith('n') else net, 11, anchor='start',
                       fill=COL[k], rot=-60)
    s.line(x0 - 10, 385, x0 + 32 * pitch, 385, stroke=COL['soft'], sw=1)
    s.text(x0, 402, 'card edge: this side goes into the console slot', 11, fill=COL['gnd'], font=SANS)
    legend(s, 20, H - 14, ('addr', 'data', 'ctrl', 'power', 'gnd', 'nc'))
    s.save('edge.svg')

# ---------------------------------------------------------------- block diagram
def box(s, x, y, w, h, title, sub='', fill=COL['body'], stroke=COL['line']):
    s.rect(x, y, w, h, fill=fill, stroke=stroke, sw=2, rx=6)
    s.text(x + w / 2, y + h / 2 - (6 if sub else -5), title, 14, anchor='middle', weight='bold', font=SANS)
    if sub:
        for i, t in enumerate(sub.split('\n')):
            s.text(x + w / 2, y + h / 2 + 12 + 14 * i, t, 11, anchor='middle', fill=COL['gnd'], font=SANS)

def wire(s, pts, col, label=None, lx=None, ly=None, arrow=True, sw=2.2, anchor='middle'):
    s.poly(pts, stroke=col, sw=sw, arrow=arrow)
    if label:
        x = lx if lx is not None else (pts[0][0] + pts[1][0]) / 2
        y = ly if ly is not None else pts[0][1] - 6
        s.text(x, y, label, 11, anchor=anchor, fill=col)

def block():
    W, H = 1400, 870
    s = SVG(W, H)
    s.text(20, 30, '16MB-PCB-CD32X · block diagram (rev 0.5)', 18, weight='bold', font=SANS)
    s.text(20, 50, 'Left: 5 V cart edge. Middle: 3.3 V logic (the GreenPAK and the A ports of U5/U12 run at 5 V). Right: VSRAM, battery-backed.', 12, fill=COL['gnd'], font=SANS)
    s.rect(15, 70, 225, 785, fill='#fff8f0', stroke=COL['soft'], sw=1, rx=8)
    s.text(127, 90, 'cart edge J1 (5 V)', 12, anchor='middle', weight='bold', font=SANS)
    s.rect(1090, 70, 295, 785, fill='#f3f0ff', stroke=COL['soft'], sw=1, rx=8)
    s.text(1237, 90, 'VSRAM domain (battery-backed)', 12, anchor='middle', weight='bold', font=SANS)
    A, Dt, C, P, Pw = COL['addr'], COL['data'], COL['ctrl'], COL['page'], COL['power']
    box(s, 1110, 110, 240, 430, 'U1 + U2', 'CY62187EV30 × 2, 4M × 16 each\nU1 front (pages 0-3)\nU2 back (pages 4-7)\nunder the coin cell\n\nstandby pulls R6-R12:\nCE2, A20, A21 low\n/BLE, /BHE, /WE high')
    box(s, 520, 110, 200, 60, 'U3 74LVC16244', 'CA1-CA16 → SA0-SA15')
    box(s, 520, 200, 200, 150, 'U4 74LVC16244', 'CA17-20 → SA16-19\nPG20/21 → SA20/21\nPCS0/1 → CE2 (U1/U2)\n/CE → CEIN\n/OE → SRAM /OE')
    box(s, 270, 390, 190, 100, 'U7 SLG46826', 'GreenPAK mapper (5 V)\n2 page registers\n+ page mux', fill='#f6f0ff', stroke=P)
    box(s, 790, 262, 200, 70, 'U8 TPS3613-01', 'CE gating +\nbattery switch-over', fill='#fff0f0', stroke=Pw)
    box(s, 520, 520, 200, 70, 'U6 08 + U11 1G32', '/WE (needs /CAS2) /BLE /BHE, nACC')
    box(s, 790, 520, 150, 70, 'U10 74LVC1G32', 'nXCVR = /CE OR nACC')
    box(s, 520, 640, 200, 50, 'U5 74LVC4245A', 'D0-D7 · A 5 V / B 3.3 V')
    box(s, 520, 700, 200, 50, 'U12 74LVC4245A', 'D8-D15 · A 5 V / B 3.3 V')
    box(s, 520, 790, 200, 55, 'U9 TLV75533', '+5V → +3V3, 500 mA', fill='#fff0f0', stroke=Pw)
    box(s, 1110, 775, 240, 60, 'BT1 CR2450', 'VBAT ≈ 3.0 V, 540-620 mAh', fill='#fff0f0', stroke=Pw)
    def lab(t, y, k):
        s.text(30, y + 4, t, 12, fill=COL[k], weight='bold')
        return 30 + len(t) * 7.3 + 6
    # edge → U3, U4
    wire(s, [(lab('CA1-CA16', 140, 'addr'), 140), (520, 140)], A)
    wire(s, [(lab('CA17-CA20', 220, 'addr'), 220), (520, 220)], A)
    xce = lab('/CE (B17)', 300, 'ctrl')
    wire(s, [(xce, 300), (520, 300)], C)
    wire(s, [(lab('/OE (B16)', 325, 'ctrl'), 325), (520, 325)], C)
    # edge → U7
    wire(s, [(lab('CA21, CA1, CA2', 410, 'addr'), 410), (270, 410)], A)
    wire(s, [(lab('/TIME /UWR /RESET', 440, 'ctrl'), 440), (270, 440)], C)
    wire(s, [(lab('CD8-CD10', 470, 'data'), 470), (270, 470)], Dt)
    wire(s, [(460, 420), (490, 420), (490, 260), (520, 260)], P, 'PG20/21, PCS0/1', 492, 380, anchor='start')
    # edge → U6, U5, U9
    wire(s, [(lab('/LWR /UWR /OE /CAS2', 555, 'ctrl'), 555), (520, 555)], C)
    wire(s, [(lab('CD0-CD7', 665, 'data'), 665), (520, 665)], Dt, arrow=False)
    s.text(380, 660, '↔', 14, fill=Dt)
    wire(s, [(lab('CD8-CD15', 725, 'data'), 725), (520, 725)], Dt, arrow=False)
    s.text(380, 720, '↔', 14, fill=Dt)
    wire(s, [(lab('+5V (A02, A31)', 818, 'power'), 818), (520, 818)], Pw)
    s.text(300, 810, 'also → U5/U12 VCCA, U7, R14', 11, fill=Pw)
    s.text(30, 846, 'GND: A01, A18, A32 → In1.Cu plane', 12, fill=COL['gnd'], weight='bold')
    # /CE branch to U10
    s.circle(250, 300, 3, fill=C, stroke=C)
    wire(s, [(250, 300), (250, 605), (865, 605), (865, 590)], C)
    s.text(400, 599, '/CE also → U10', 11, fill=C)
    # U3/U4 → SRAM
    wire(s, [(720, 140), (1110, 140)], A, 'SA0-SA15', 915)
    wire(s, [(720, 215), (1110, 215)], A, 'SA16-SA21', 915)
    wire(s, [(720, 235), (1110, 235)], P, 'S_CE2_0 → U1 CE2, S_CE2_1 → U2 CE2', 915, 230)
    wire(s, [(720, 300), (790, 300)], C, 'S_CEIN', 755, 294)
    wire(s, [(720, 345), (1110, 345)], C, 'S_nOE → /OE', 1050, 339)
    wire(s, [(990, 285), (1110, 285)], C, 'S_nCE1 → /CE1', 1050, 279)
    s.text(890, 256, '+5V → R2/R3 → SENSE', 11, anchor='middle', fill=Pw)
    # U6
    wire(s, [(720, 535), (760, 535), (760, 450), (1110, 450)], C, 'S_nWE, S_nBLE, S_nBHE', 940, 444)
    wire(s, [(720, 570), (790, 570)], C, 'nACC', 755, 564)
    wire(s, [(900, 590), (900, 628), (620, 628), (620, 640)], C, 'nXCVR → U5, U12 /OE (R14 to +5V)', 760, 622)
    s.line(620, 690, 620, 700, stroke=C, sw=2.2)
    s.text(732, 690, 'A 5 V (console) ↔ B 3.3 V (SRAM)', 11, fill=Dt)
    s.text(732, 706, 'DIR = cart /OE, /OE = nXCVR', 11, fill=C)
    # U5, U12 data
    wire(s, [(720, 665), (1210, 665), (1210, 540)], Dt, 'SD0-SD7', 1000, 659)
    wire(s, [(720, 725), (1250, 725), (1250, 540)], Dt, 'SD8-SD15', 1000, 719)
    # power
    wire(s, [(990, 318), (1040, 318), (1040, 505), (1110, 505)], Pw, 'VOUT = VSRAM', 1046, 490, anchor='start')
    wire(s, [(1110, 805), (970, 805), (970, 332)], Pw, 'VBAT', 1040, 799)
    wire(s, [(720, 818), (760, 818)], Pw)
    s.text(766, 822, '+3V3 → U3, U4, U5/U12 VCCB, U6, U10, U11, U8 VDD', 11, fill=Pw)
    s.save('block.svg')

# ---------------------------------------------------------------- strobe logic (U6, U10)
def gate(s, x, y, kind_, label, ins, out):
    # AND / OR gate body 70 x 50 at (x, y), inputs at y+15 / y+35, output at y+25
    if kind_ == 'AND':
        s.add(f'<path d="M{x},{y} h35 a25,25 0 0 1 0,50 h-35 z" fill="{COL["body"]}" stroke="{COL["line"]}" stroke-width="2"/>')
        ox = x + 60
    else:
        s.add(f'<path d="M{x - 5},{y} q55,0 75,25 q-20,25 -75,25 q15,-25 0,-50 z" fill="{COL["body"]}" stroke="{COL["line"]}" stroke-width="2"/>')
        ox = x + 70
    s.text(x + 25, y + 30, label, 11, anchor='middle', weight='bold', font=SANS)
    for (t, col), yy in zip(ins, (y + 15, y + 35)):
        s.line(x - 120, yy, x + (3 if kind_ == 'OR' else 0), yy, stroke=col, sw=2)
        s.text(x - 124, yy + 4, t, 12, anchor='end', fill=col, weight='bold')
    t, col = out
    s.line(ox, y + 25, ox + 90, y + 25, stroke=col, sw=2, arrow=True)
    s.text(ox + 96, y + 29, t, 12, fill=col, weight='bold')
    return ox + 90, y + 25

def strobes():
    W, H = 1420, 700
    s = SVG(W, H)
    s.text(20, 30, 'SRAM strobe logic: U6 74LVC08 (4 x AND), U11 and U10 74LVC1G32 (OR)', 18, weight='bold', font=SANS)
    s.text(20, 50, 'All signals are active low, so each AND gate works as an active-low OR. Inputs straight from the '
           '5 V cart edge (5 V tolerant); outputs 3.3 V.', 12, fill=COL['gnd'], font=SANS)
    C = COL['ctrl']
    gate(s, 260, 90, 'AND', 'U6-1', [('/LWR (1)', C), ('/UWR (2)', C)], ('S_nWR (3) → U11 pin 1', C))
    gate(s, 1000, 90, 'OR', 'U11', [('S_nWR (1)', C), ('/CAS2 (2), edge B21', C)], ('S_nWE (4) → SRAM /WE, U6 pin 13', C))
    gate(s, 260, 175, 'AND', 'U6-2', [('/LWR (4)', C), ('/OE (5)', C)], ('S_nBLE (6) → SRAM /BLE  (IO0-IO7)', C))
    gate(s, 260, 260, 'AND', 'U6-3', [('/UWR (9)', C), ('/OE (10)', C)], ('S_nBHE (8) → SRAM /BHE  (IO8-IO15)', C))
    gate(s, 260, 345, 'AND', 'U6-4', [('/OE (12)', C), ('S_nWE (13)', C)], ('nACC (11) → U10 pin 2', C))
    gate(s, 780, 430, 'OR', 'U10', [('/CE (1), cart edge B17', C), ('nACC (2), from U6-4', C)], ('nXCVR (4) → U5, U12 /OE (R14 10k to +5V)', C))
    rows = ['S_nWR = /LWR · /UWR       low when either write strobe is low',
            '/WE  = S_nWR + /CAS2      low only while a strobe AND /CAS2 (cart access) are low (rev 0.4)',
            '/BLE = /LWR · /OE         low on a low-byte write or on any read',
            '/BHE = /UWR · /OE         low on a high-byte write or on any read',
            'nACC = /OE · /WE          low during any read or write strobe',
            'nXCVR = /CE + nACC        low only while the cart is selected AND a strobe is low']
    for i, t in enumerate(rows):
        s.text(40, 545 + 22 * i, t, 12)
    s.text(40, 523, 'Equations (· = AND, + = OR, on active-low signals):', 12, weight='bold', font=SANS)
    s.text(20, 680, 'Pin numbers in brackets. U6 pulses on every 68000 write; U11 lets a write through only while /CAS2 is low, '
           'and the SRAMs act on it only while /CE1 is low.', 12, font=SANS)
    s.save('strobes.svg')

# ---------------------------------------------------------------- mapper logic
def mapper():
    W, H = 1300, 640
    s = SVG(W, H)
    s.text(20, 30, 'U7 GreenPAK SLG46826: page mapper logic (to be built in GreenPAK Designer)', 18, weight='bold', font=SANS)
    s.text(20, 50, 'Two 3-bit page registers, written by the 68000 at 0xA130F0 / 0xA130F2 (even byte, /UWR, D8-D10); '
           'CA21 picks which register drives the page lines on every cart access.', 12, fill=COL['gnd'], font=SANS)
    C, P, A, Dt = COL['ctrl'], COL['page'], COL['addr'], COL['data']
    # inputs
    ins = [('/TIME  IO0 (19)', 110, C), ('CA2    IO3 (16)', 135, A), ('CA1    IO2 (17)', 160, A), ('/UWR   IO1 (18)', 185, C)]
    for t, y, col in ins:
        s.text(20, y + 4, t, 12, fill=col, weight='bold')
        s.line(160, y, 230, y, stroke=col, sw=2)
    box(s, 230, 95, 150, 50, 'LUT: clk0', 'NOR(/UWR,/TIME,CA2,CA1)', fill='#ffffff', stroke=P)
    box(s, 230, 160, 150, 50, 'LUT: clk1', 'NOR(/UWR,/TIME,CA2,!CA1)', fill='#ffffff', stroke=P)
    for y in (110, 135, 160, 185):
        s.line(215, y, 215, y)
    # data inputs
    s.text(20, 300, 'D8   IO8 (8)', 12, fill=Dt, weight='bold')
    s.text(20, 320, 'D9   IO9 (6)', 12, fill=Dt, weight='bold')
    s.text(20, 340, 'D10  IO10 (5)', 12, fill=Dt, weight='bold')
    s.line(130, 320, 440, 320, stroke=Dt, sw=3)
    s.text(270, 314, 'D10..D8', 11, fill=Dt)
    s.line(440, 160, 440, 400, stroke=Dt, sw=3)
    # registers
    box(s, 470, 90, 190, 110, 'W0[2:0]', '3 rising-edge DFFs\nwindow 0 page\nreset → 000', fill='#ffffff', stroke=P)
    box(s, 470, 360, 190, 110, 'W1[2:0]', '3 rising-edge DFFs\nwindow 1 page\nreset → 001', fill='#ffffff', stroke=P)
    s.poly([(380, 120), (470, 120)], stroke=P, sw=2, arrow=True)
    s.text(420, 114, 'clk', 11, fill=P)
    s.poly([(380, 185), (410, 185), (410, 440), (470, 440)], stroke=P, sw=2, arrow=True)
    s.text(415, 430, 'clk', 11, fill=P)
    s.poly([(440, 160), (470, 160)], stroke=Dt, sw=2, arrow=True)
    s.poly([(440, 400), (470, 400)], stroke=Dt, sw=2, arrow=True)
    s.text(20, 540, '/RESET IO5 (14) + POR', 12, fill=C, weight='bold')
    s.poly([(200, 536), (565, 536), (565, 470)], stroke=C, sw=2, arrow=True)
    s.text(575, 530, 'asynchronous reset of both registers', 11, fill=C)
    s.text(565, 222, 'reset ← /RESET + POR (same line)', 11, anchor='middle', fill=C)
    # mux
    box(s, 780, 220, 160, 150, '3 x 2:1 mux', 'sel = CA21 ? W1 : W0\n(three 3-input LUTs)', fill='#ffffff', stroke=P)
    s.poly([(660, 145), (720, 145), (720, 260), (780, 260)], stroke=P, sw=2.5, arrow=True)
    s.poly([(660, 415), (720, 415), (720, 330), (780, 330)], stroke=P, sw=2.5, arrow=True)
    s.text(20, 610, 'CA21  IO4 (15)', 12, fill=A, weight='bold')
    s.poly([(130, 606), (860, 606), (860, 370)], stroke=A, sw=2, arrow=True)
    s.text(870, 600, 'window select, every access (in the read path: LUTs only)', 11, fill=A)
    # outputs
    outs = [('sel[0] → PG20   IO11 (4) → U4 → SRAM A20', 240), ('sel[1] → PG21   IO12 (3) → U4 → SRAM A21', 280),
            ('sel[2] → PCS1   IO14 (1) → U4 → U2 CE2', 320), ('!sel[2] → PCS0  IO13 (2) → U4 → U1 CE2', 360)]
    for t, y in outs:
        s.line(940, y, 975, y, stroke=P, sw=2, arrow=True)
        s.text(980, y + 4, t, 12, fill=P, weight='bold')
    s.rect(975, 400, 310, 92, fill='#fff8f0', stroke=COL['ctrl'], sw=1.5, rx=6, dash='6,4')
    s.text(985, 422, '8 MB build (U1 only):', 12, weight='bold', font=SANS)
    s.text(985, 442, 'PCS0 = 1 always, PCS1 = 0 always', 12)
    s.text(985, 462, 'pages 4-7 then mirror pages 0-3', 12, font=SANS)
    s.text(985, 482, '(or: software writes pages 0-3 only)', 12, font=SANS)
    s.text(20, 80, 'Inputs (pin)', 12, weight='bold', font=SANS)
    s.save('mapper.svg')

# ---------------------------------------------------------------- battery circuit
def resistor_v(s, x, y1, y2, label):
    s.line(x, y1, x, y1 + 12, sw=2)
    s.rect(x - 8, y1 + 12, 16, y2 - y1 - 24, fill='#ffffff', stroke=COL['line'], sw=1.8)
    s.line(x, y2 - 12, x, y2, sw=2)
    s.text(x + 14, (y1 + y2) / 2 + 4, label, 12)

def ground(s, x, y):
    s.line(x, y, x, y + 8, stroke=COL['gnd'], sw=2)
    for i, w in enumerate((16, 10, 4)):
        s.line(x - w / 2, y + 8 + 4 * i, x + w / 2, y + 8 + 4 * i, stroke=COL['gnd'], sw=2)

def battery():
    W, H = 1260, 640
    s = SVG(W, H)
    s.text(20, 30, 'Battery-backup circuit: U8 TPS3613-01 (TI), CR2450 and the standby pulls', 18, weight='bold', font=SANS)
    s.text(20, 50, 'VOUT = VDD (0.6 Ω) while power is good; VOUT = VBAT (8 Ω) once reset is active and VBAT > VDD. '
           'CEOUT follows CEIN only while reset is inactive.', 12, fill=COL['gnd'], font=SANS)
    Pw, C, G, P, A = COL['power'], COL['ctrl'], COL['gnd'], COL['page'], COL['addr']
    # U8
    s.rect(520, 140, 230, 320, fill=COL['body'], stroke=COL['line'], sw=2, rx=6)
    s.text(635, 166, 'U8 TPS3613-01', 15, anchor='middle', weight='bold', font=SANS)
    s.text(635, 183, 'MSOP-10 (DGS)', 11, anchor='middle', fill=G, font=SANS)
    for t, y in (('2 VDD', 200), ('10 VBAT', 250), ('8 SENSE', 330), ('5 CEIN', 380), ('4 /MR', 430)):
        s.line(490, y, 520, y, sw=2)
        s.text(528, y + 4, t, 12, weight='bold')
    for t, y in (('1 VOUT', 200), ('6 CEOUT', 380), ('3 GND', 430)):
        s.line(750, y, 780, y, sw=2)
        s.text(742, y + 4, t, 12, anchor='end', weight='bold')
    s.text(635, 262, 'switch VDD ⇄ VBAT', 11, anchor='middle', fill=G, font=SANS)
    s.text(635, 300, 'reset while SENSE < 1.15 V', 11, anchor='middle', fill=G, font=SANS)
    s.text(635, 315, 'and 60-140 ms after', 11, anchor='middle', fill=G, font=SANS)
    s.text(635, 345, 'CE gate off in reset', 11, anchor='middle', fill=G, font=SANS)
    ground(s, 790, 430)
    s.line(780, 430, 790, 430, stroke=G, sw=2)
    # +5V, LDO
    s.text(20, 204, '+5V', 13, fill=Pw, weight='bold')
    s.line(55, 200, 160, 200, stroke=Pw, sw=2.2)
    s.circle(90, 200, 3, fill=Pw, stroke=Pw)
    box(s, 160, 175, 160, 50, 'U9 TLV75533', 'C21 / C22 2.2 µF')
    s.line(320, 200, 490, 200, stroke=Pw, sw=2.2)
    s.text(405, 194, '+3V3 (VDD)', 12, fill=Pw, anchor='middle', weight='bold')
    s.text(405, 216, 'C19 100 nF', 11, fill=G, anchor='middle')
    # SENSE divider from the +5V node
    resistor_v(s, 90, 200, 300, 'R2 330k')
    s.circle(90, 330, 3, fill=COL['line'], stroke=COL['line'])
    s.line(90, 300, 90, 330, sw=2)
    resistor_v(s, 90, 330, 440, 'R3 120k')
    ground(s, 90, 440)
    s.line(90, 330, 490, 330, sw=2)
    s.text(300, 324, 'SENSE = +5V × 120k / 450k', 11, anchor='middle')
    # battery
    s.line(420, 250, 490, 250, stroke=Pw, sw=2.2)
    s.text(455, 244, 'VBAT', 12, fill=Pw, anchor='middle', weight='bold')
    s.line(420, 250, 420, 266, stroke=Pw, sw=2)
    s.line(400, 266, 440, 266, stroke=Pw, sw=3)
    s.line(408, 274, 432, 274, stroke=Pw, sw=3)
    s.line(420, 274, 420, 282, stroke=G, sw=2)
    ground(s, 420, 282)
    s.text(392, 270, 'BT1', 12, anchor='end', weight='bold', font=SANS)
    s.text(392, 286, 'CR2450', 11, anchor='end', fill=G, font=SANS)
    # CEIN and MR
    s.text(200, 384, '/CE (B17) → U4 → S_CEIN', 12, fill=C, weight='bold')
    s.line(390, 380, 490, 380, stroke=C, sw=2)
    s.text(200, 434, '+3V3 (manual reset unused)', 12, fill=Pw)
    s.line(400, 430, 490, 430, stroke=Pw, sw=1.5, dash='4,3')
    # outputs to the SRAMs
    s.line(780, 200, 930, 200, stroke=Pw, sw=2.6)
    s.text(855, 194, 'VSRAM', 13, fill=Pw, anchor='middle', weight='bold')
    s.text(855, 218, 'C20 1 µF, C25 10 µF,', 11, fill=G, anchor='middle')
    s.text(855, 232, 'C1-C4 100 nF', 11, fill=G, anchor='middle')
    s.line(780, 380, 930, 380, stroke=C, sw=2.2)
    s.text(855, 374, 'S_nCE1', 12, fill=C, anchor='middle', weight='bold')
    s.text(855, 398, '= VOUT during reset', 11, fill=G, anchor='middle')
    s.rect(930, 140, 310, 320, fill='#f3f0ff', stroke=P, sw=2, rx=6)
    s.text(1085, 166, 'U1, U2 CY62187EV30', 14, anchor='middle', weight='bold', font=SANS)
    rows = [('VCC (D6, E1) ← VSRAM', 204, Pw), ('CE2 (A6): R6 / R7 100k to GND', 250, P),
            ('A20 (H6), A21 (E3): R8 / R9 100k', 274, A), ('   to GND', 290, A),
            ('/BLE (A1), /BHE (B2): R10 / R11', 316, C), ('   47k to VSRAM', 332, C), ('/WE (G5): R12 47k to VSRAM', 356, C),
            ('/CE1 (B5) ← S_nCE1', 384, C), ('VSS (D1, E6) → GND', 430, G)]
    for t, y, col in rows:
        s.text(944, y, t, 12, fill=col, weight='bold')
    s.text(944, 410, 'data retention: VCC ≥ 1.5 V', 11, fill=G, font=SANS)
    notes = ['Trip point: reset while SENSE < 1.15 V (1.13-1.17 V), i.e. +5V below 4.31 V (4.24-4.39 V); hysteresis 12 mV at SENSE ≈ 45 mV at +5V.',
             'Power-off: /CE1 is forced high first (a write already under way may finish, ≤ 15 µs); VOUT moves to the cell only once VDD < VBAT.',
             'Power-on: VOUT returns to VDD; /CE1 stays blocked for 60-140 ms after +5V is back above the trip point.',
             'Standby (console off): buffers and GreenPAK are unpowered with high-impedance outputs (Ioff). The pulls hold CE1, CE2, A20, A21,',
             '/BLE and /BHE at CMOS levels, as the datasheet requires for ISB2 = 8 µA typ / 48 µA max per chip. U8 itself: 0.5 µA max from VBAT.']
    for i, t in enumerate(notes):
        s.text(20, 510 + 22 * i, t, 12, font=SANS)
    s.save('battery.svg')

# ---------------------------------------------------------------- timing diagrams
def wave(s, x0, y, w, name, segs, col=COL['ink'], h=18):
    """segs: list of (t0, t1, level) with level 0/1 or ('bus', text) or 'z'; t in 0..1 of width"""
    s.text(x0 - 10, y + h / 2 + 4, name, 12, anchor='end', weight='bold', fill=col)
    for t0, t1, lev in segs:
        a, b = x0 + t0 * w, x0 + t1 * w
        if lev == 1:
            s.line(a, y, b, y, stroke=col, sw=2)
        elif lev == 0:
            s.line(a, y + h, b, y + h, stroke=col, sw=2)
        elif lev == 'z':
            s.line(a, y + h / 2, b, y + h / 2, stroke=COL['nc'], sw=2, dash='4,3')
        else:
            s.add(f'<path d="M{a + 4},{y} L{b - 4},{y} L{b},{y + h / 2} L{b - 4},{y + h} L{a + 4},{y + h} L{a},{y + h / 2} z" '
                  f'fill="{col}22" stroke="{col}" stroke-width="1.5"/>')
            s.text((a + b) / 2, y + h / 2 + 4, lev[1], 11, anchor='middle', fill=col)
    for (t0, t1, l0), (u0, u1, l1) in zip(segs, segs[1:]):
        if l0 in (0, 1) and l1 in (0, 1) and l0 != l1:
            s.line(x0 + t1 * w, y, x0 + t1 * w, y + h, stroke=col, sw=2)

def vline(s, x, y0, y1, label=None):
    s.line(x, y0, x, y1, stroke=COL['soft'], sw=1, dash='3,3')
    if label:
        s.text(x, y0 - 4, label, 10, anchor='middle', fill=COL['gnd'])

def power_timing():
    W, H = 1240, 540
    s = SVG(W, H)
    s.text(20, 30, 'Power-on and power-off sequence (not to scale)', 18, weight='bold', font=SANS)
    s.text(20, 50, 'U8 TPS3613-01 with SENSE on +5V (trip 4.31 V), VDD = +3V3, VBAT = CR2450 ≈ 3.0 V', 12, fill=COL['gnd'], font=SANS)
    x0, w = 200, 960
    Pw, C, P = COL['power'], COL['ctrl'], COL['page']
    # +5V and +3V3 as analog ramps
    def ramp(y, pts, name, col):
        s.text(x0 - 10, y + 14, name, 12, anchor='end', weight='bold', fill=col)
        s.poly([(x0 + a * w, y + 30 - b * 30) for a, b in pts], stroke=col, sw=2)
    ramp(80, [(0, 0), (0.05, 0), (0.12, 1), (0.82, 1), (0.9, 0.55), (0.97, 0), (1, 0)], '+5V', Pw)
    s.line(x0, 80 + 30 - 0.86 * 30, x0 + w, 80 + 30 - 0.86 * 30, stroke=Pw, sw=1, dash='2,4')
    s.text(x0 + w + 4, 88 + 30 - 0.86 * 30, '4.31 V', 10, fill=Pw)
    ramp(140, [(0, 0), (0.07, 0), (0.12, 1), (0.88, 1), (0.95, 0.4), (0.99, 0), (1, 0)], '+3V3 (VDD)', Pw)
    wave(s, x0, 200, w, 'U8 reset', [(0, 0.11, 1), (0.11, 0.34, 1), (0.34, 0.86, 0), (0.86, 1, 1)], C)
    wave(s, x0, 250, w, 'CE gate', [(0, 0.34, ('bus', 'blocked: /CE1 = VOUT')), (0.34, 0.86, ('bus', '/CE1 follows /CE')),
                                     (0.86, 1, ('bus', 'blocked'))], C)
    wave(s, x0, 300, w, 'VSRAM source', [(0, 0.115, ('bus', 'VBAT')), (0.115, 0.92, ('bus', 'VDD = +3V3')),
                                          (0.92, 1, ('bus', 'VBAT'))], Pw)
    wave(s, x0, 350, w, 'SRAM state', [(0, 0.34, ('bus', 'standby (retains data)')), (0.34, 0.86, ('bus', 'read / write')),
                                        (0.86, 1, ('bus', 'standby'))], P)
    for t, lab, dy in ((0.11, '+5V > 4.31 V', 0), (0.34, '+60-140 ms', 0), (0.86, '+5V < 4.31 V', 0), (0.92, 'VDD < VBAT', 14)):
        vline(s, x0 + t * w, 72, 380 + dy, None)
        s.text(x0 + t * w, 398 + dy, lab, 11, anchor='middle', fill=COL['gnd'])
    notes = ['1  At power-on the SRAMs stay deselected until 60-140 ms after +5V passes 4.31 V: bus noise while the console starts cannot reach them.',
             '2  At power-off U8 forces /CE1 high as soon as +5V drops below 4.31 V (a write already under way may finish, ≤ 15 µs).',
             '3  Only then, once +3V3 falls below the cell voltage, does VSRAM move to the battery: chip deselect comes before the supply change.',
             '4  VSRAM never drops below about 3.0 V in the change-over; the SRAMs keep data down to 1.5 V.']
    for i, t in enumerate(notes):
        s.text(20, 446 + 20 * i, t, 12, font=SANS)
    s.save('power_timing.svg')

def bus_timing():
    W, H = 1240, 760
    s = SVG(W, H)
    s.text(20, 30, 'Bus cycles at the board (not to scale; delays are datasheet maxima or estimates)', 18, weight='bold', font=SANS)
    x0, w = 210, 980
    C, A, Dt, P = COL['ctrl'], COL['addr'], COL['data'], COL['page']
    s.text(20, 66, 'Word read', 14, weight='bold', font=SANS)
    wave(s, x0, 80, w, 'CA1-CA21', [(0, 0.08, ('bus', '')), (0.08, 0.9, ('bus', 'address valid')), (0.9, 1, ('bus', ''))], A)
    wave(s, x0, 110, w, '/CE', [(0, 0.14, 1), (0.14, 0.86, 0), (0.86, 1, 1)], C)
    wave(s, x0, 140, w, '/OE = U5/U12 DIR', [(0, 0.16, 1), (0.16, 0.86, 0), (0.86, 1, 1)], C)
    wave(s, x0, 170, w, '/BLE /BHE', [(0, 0.18, 1), (0.18, 0.87, 0), (0.87, 1, 1)], C)
    wave(s, x0, 200, w, 'nXCVR (U5/U12 on)', [(0, 0.19, 1), (0.19, 0.88, 0), (0.88, 1, 1)], C)
    wave(s, x0, 230, w, 'SD (3.3 V, SRAM out)', [(0, 0.2, 'z'), (0.2, 0.35, ('bus', '…')), (0.35, 0.87, ('bus', 'data (tAA/tACE/tDBE 55 ns)')), (0.87, 1, 'z')], Dt)
    wave(s, x0, 260, w, 'CD (5 V, to 68000)', [(0, 0.2, 'z'), (0.2, 0.37, ('bus', '…')), (0.37, 0.88, ('bus', 'data valid ≈ 65-100 ns after address')), (0.88, 1, 'z')], Dt)
    vline(s, x0 + 0.37 * w, 76, 284, '≈ 65 ns (≈ 100 ns via CA21 → GreenPAK)')
    s.text(20, 330, 'Byte or word write (/LWR = odd byte D0-D7, /UWR = even byte D8-D15)', 14, weight='bold', font=SANS)
    wave(s, x0, 344, w, 'CA1-CA21', [(0, 0.08, ('bus', '')), (0.08, 0.9, ('bus', 'address valid')), (0.9, 1, ('bus', ''))], A)
    wave(s, x0, 374, w, '/CE', [(0, 0.14, 1), (0.14, 0.86, 0), (0.86, 1, 1)], C)
    wave(s, x0, 404, w, 'CD (5 V, from 68000)', [(0, 0.24, 'z'), (0.24, 0.9, ('bus', 'data valid from S3')), (0.9, 1, 'z')], Dt)
    wave(s, x0, 434, w, '/LWR, /UWR', [(0, 0.36, 1), (0.36, 0.8, 0), (0.8, 1, 1)], C)
    wave(s, x0, 464, w, '/WE, /BLE|/BHE', [(0, 0.37, 1), (0.37, 0.805, 0), (0.805, 1, 1)], C)
    wave(s, x0, 494, w, 'nXCVR (U5/U12 A→B)', [(0, 0.38, 1), (0.38, 0.82, 0), (0.82, 1, 1)], C)
    wave(s, x0, 524, w, 'SD (3.3 V, to SRAM)', [(0, 0.39, 'z'), (0.39, 0.83, ('bus', 'data (setup tSD ≥ 25 ns before /WE rises)')), (0.83, 1, 'z')], Dt)
    vline(s, x0 + 0.805 * w, 340, 548, 'write ends: /WE rises two gates before U5/U12 turn off (tHD = 0)')
    s.text(20, 594, 'Page-register write (68000 move.b #p,$A130F0 or $A130F2)', 14, weight='bold', font=SANS)
    wave(s, x0, 608, w, '/TIME, CA1, CA2', [(0, 0.12, ('bus', '')), (0.12, 0.9, ('bus', '/TIME low, CA2 = 0, CA1 = register')), (0.9, 1, ('bus', ''))], P)
    wave(s, x0, 638, w, 'D8-D10', [(0, 0.24, 'z'), (0.24, 0.9, ('bus', 'page number 0-7')), (0.9, 1, 'z')], Dt)
    wave(s, x0, 668, w, '/UWR', [(0, 0.36, 1), (0.36, 0.8, 0), (0.8, 1, 1)], C)
    wave(s, x0, 698, w, 'W0 or W1', [(0, 0.365, ('bus', 'old page')), (0.365, 1, ('bus', 'new page (latched on the /UWR falling edge, ≈ 65 ns after the data)'))], P)
    vline(s, x0 + 0.36 * w, 604, 724, None)
    s.save('bus_timing.svg')

# ---------------------------------------------------------------- page maps
def pages():
    W, H = 1340, 640
    s = SVG(W, H)
    s.text(20, 30, 'How the 68000 sees the memory: two 2 MB windows onto eight 2 MB pages', 18, weight='bold', font=SANS)
    s.text(20, 50, 'Cart area offset 0x000000-0x3FFFFF (at 0x400000 in Sega CD mode). CA21 picks the window; '
           'the window\'s register (0xA130F0 / 0xA130F2) picks the page.', 12, fill=COL['gnd'], font=SANS)
    P, A = COL['page'], COL['addr']
    # windows
    box(s, 40, 115, 230, 125, 'Window 0', 'cart +0x000000-0x1FFFFF\nCA21 = 0\nregister 0xA130F0\nreset: page 0', fill='#ffffff', stroke=A)
    box(s, 40, 265, 230, 125, 'Window 1', 'cart +0x200000-0x3FFFFF\nCA21 = 1\nregister 0xA130F2\nreset: page 1', fill='#ffffff', stroke=A)
    for title, x, eight in (('16 MB build: U1 + U2', 400, False), ('8 MB build: U1 only', 850, True)):
        s.text(x + 195, 100, title, 14, anchor='middle', weight='bold', font=SANS)
        for p in range(8):
            y = 115 + p * 46
            chip = 'U1' if p < 4 else 'U2'
            empty = eight and p >= 4
            s.rect(x, y, 390, 38, fill='#f3f0ff' if not empty else '#f6f8fa', stroke=P if not empty else COL['soft'], sw=1.5, rx=4,
                   dash='5,4' if empty else None)
            lab = (f'page {p} · {chip} quarter {p % 4} · A21 A20 = {(p >> 1) & 1}{p & 1} · '
                   f'0x{p * 0x200000:06X}') if not empty else f'page {p} → mirrors page {p - 4} (U1 quarter {p - 4})'
            s.text(x + 12, y + 24, lab, 12, fill=COL['ink'] if not empty else COL['gnd'])
        if eight:
            for p in range(4, 8):
                y1, y2 = 115 + p * 46 + 19, 115 + (p - 4) * 46 + 19
                s.poly([(x + 390, y1), (x + 412 + (p - 4) * 8, y1), (x + 412 + (p - 4) * 8, y2), (x + 392, y2)], stroke=COL['gnd'], sw=1.2, arrow=True, dash='4,3')
    s.poly([(270, 175), (330, 175), (330, 134), (400, 134)], stroke=A, sw=2, arrow=True)
    s.poly([(270, 325), (345, 325), (345, 180), (400, 180)], stroke=A, sw=2, arrow=True)
    s.text(300, 112, 'after reset', 11, fill=A, font=SANS)
    s.text(40, 530, '16 MB linear address = page × 0x200000 + (68000 address & 0x1FFFFF).', 12, font=SANS)
    s.text(40, 552, 'PCS0 = NOT page bit 2 → U1 CE2;  PCS1 = page bit 2 → U2 CE2;  page bits 1:0 → SRAM A21:A20 on both chips.', 12, font=SANS)
    s.text(40, 574, '8 MB build: GreenPAK image with PCS0 = 1 and PCS1 = 0 always, so page bit 2 is ignored and pages 4-7 mirror 0-3', 12, font=SANS)
    s.text(40, 596, '(or keep the 16 MB image and only ever write pages 0-3).', 12, font=SANS)
    s.save('pages.svg')

def stacking():
    W, H = 1240, 420
    s = SVG(W, H)
    s.text(20, 30, 'U1 / U2 stacking and U2\'s pin swap', 18, weight='bold', font=SANS)
    s.text(20, 50, 'U2 is on the back directly under U1. Seen through the board, U2\'s row r lies under U1\'s row 9 − r (A under H), same column.',
           12, fill=COL['gnd'], font=SANS)
    _, _, c1 = D.PARTS['U1']
    _, _, c2 = D.PARTS['U2']
    names = {num: name for num, name, _, _ in D.SYMBOLS['CY62187EV30'][0]}
    cw, ch = 64, 36
    for k, (lab, x0) in enumerate((('U1 (front) balls A1-H6, top view', 40), ('U2 (back), as seen through the board from the top', 640))):
        s.text(x0, 80, lab, 13, weight='bold', font=SANS)
        for r, row in enumerate('ABCDEFGH'):
            for c in range(6):
                if k == 0:
                    num = f'{row}{c + 1}'
                    net = c1[num]
                else:
                    num = f'{"HGFEDCBA"[r]}{c + 1}'
                    net = c2[num]
                cx, cy = x0 + c * cw + cw / 2, 100 + r * ch + ch / 2
                kk = kind(net)
                shared = c1[f'{row}{c + 1}'] == c2[f'{"HGFEDCBA"[r]}{c + 1}']
                s.rect(cx - cw / 2 + 2, cy - ch / 2 + 2, cw - 4, ch - 4, fill='#eef6ff' if shared else '#ffffff', stroke=COL['soft'], sw=1, rx=4)
                s.text(cx, cy - 2, num, 10, anchor='middle', fill=COL['gnd'])
                s.text(cx, cy + 12, net, 10, anchor='middle', fill=COL[kk], weight='bold')
    s.text(470, 200, 'same', 12, anchor='middle', font=SANS)
    s.text(470, 216, 'position', 12, anchor='middle', font=SANS)
    s.line(430, 230, 620, 230, arrow=True)
    s.text(40, 410, 'Shaded = the two stacked balls carry the same net (32 pairs: 16 address, 16 data), joined by one via. '
           'A20/A21, control and power keep their pins.', 12, font=SANS)
    s.save('stacking.svg')

# ---------------------------------------------------------------- run
dil('u3_u4_lvc16244.svg', ['U3', 'U4'], 'U3, U4 · TI SN74LVC16244A 16-bit buffer/driver', 'TSSOP-48 (DGG)', 'pinout per TI datasheet',
    notes=['All four /OE tied low (always driving). VCC +3V3 on 7, 18, 31, 42; GND on 4, 10, 15, 21, 28, 34, 39, 45.',
           'Inputs 5 V tolerant; outputs 3.3 V; Ioff: outputs high-impedance when unpowered (battery mode).',
           'U4: unused inputs 3A3, 3A4, 4A1-4A4 grounded; their outputs left open.'])
dil('u5_u12_lvc4245.svg', ['U5', 'U12'], 'U5, U12 · TI SN74LVC4245A 8-bit dual-supply bus transceiver', 'TSSOP-24 (PW)',
    'pinout per TI datasheet SCAS375',
    notes=['A port = console side on VCCA = +5V (U5 CD0-CD7, U12 CD8-CD15): TTL inputs, 5 V CMOS outputs.',
           'B port = SRAM side on VCCB = +3V3 (SD0-SD7, SD8-SD15). DIR and /OE are TTL inputs referenced to VCCA.',
           'DIR = cart /OE: low (read) B→A, high (write) A→B. /OE = nXCVR (U10): on only while /CE and a strobe are low.',
           'R14 10k pulls /OE to +5V, so the outputs stay off while +3V3 and U10 come up. C13/C15 on VCCA, C14/C16 on VCCB.'])
dil('u6_lvc08.svg', ['U6'], 'U6 · TI SN74LVC08A quad 2-input AND', 'TSSOP-14 (PW)', 'pinout per TI datasheet',
    notes=['VCC +3V3 on 14, GND on 7. Inputs from the 5 V cart edge (5 V tolerant).'])
dil('u7_slg46826.svg', ['U7'], 'U7 · Renesas SLG46826 GreenPAK (the page mapper)', 'TSSOP-20', 'pinout per Renesas datasheet',
    notes=['VDD (20) and VDD2 (7) on +5V; GND 10. IO6, IO7 unused. SDA/SCL to J2 for programming (pull-ups R4, R5).'])
dil('u8_tps3613.svg', ['U8'], 'U8 · TI TPS3613-01 battery-backup supervisor with chip-enable gating', 'MSOP-10 (DGS)',
    'pinout per TI datasheet', notes=['RESET (7) and /RESET (9) are not used: the chip-enable gate and the supply switch are what this board needs.'])
dil('u11_lvc1g32.svg', ['U11'], 'U11 · TI SN74LVC1G32 single 2-input OR (rev 0.4)', 'SOT-23-5 (DBV)', 'pinout per TI datasheet', sot5=True,
    notes=['S_nWE = S_nWR OR /CAS2 → SRAM /WE: a write needs /CAS2 (edge B21) low, as on MD-32X-RAM-Cart-32Bit. C28 on VCC.'])
dil('u9_tlv75533.svg', ['U9'], 'U9 · TI TLV75533P 3.3 V 500 mA LDO', 'SOT-23-5 (DBV)', 'pinout per TI datasheet', sot5=True,
    notes=['C21 2.2 µF on IN, C22 2.2 µF on OUT (datasheet minimum 1 µF effective).'])
dil('u10_lvc1g32.svg', ['U10'], 'U10 · TI SN74LVC1G32 single 2-input OR', 'SOT-23-5 (DBV)', 'pinout per TI datasheet', sot5=True,
    notes=['nXCVR = /CE OR nACC → U5, U12 /OE (pin 22); R14 10k pull-up to +5V. C26 on VCC.'])
bga('u1_cy62187.svg', 'U1', 'U1 · Infineon CY62187EV30 64 Mbit (4M × 16) SRAM · nets of U1 (front)')
bga('u2_cy62187.svg', 'U2', 'U2 · Infineon CY62187EV30 · nets of U2 (back), in the chip\'s own top view')
edge()
block()
strobes()
mapper()
battery()
power_timing()
bus_timing()
pages()
print('diagrams written to', OUT, ':', ' '.join(sorted(os.listdir(OUT))))
