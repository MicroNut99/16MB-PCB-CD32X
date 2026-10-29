#!/usr/bin/env python3
"""Writes hardware/16mb_cd32x.kicad_pcb: the v01 board outline, mounting holes and cart edge, a
4-layer stack-up (F.Cu / In1.Cu GND plane / In2.Cu signals + a +3V3 zone / B.Cu), every footprint placed with its nets,
plane zones (unfilled: press B in KiCad), no tracks yet.

  python3 tools/gen_schematic.py && python3 tools/gen_pcb.py

Footprints: tools/kicad_lib_snapshot/ (KiCad standard library, CC-BY-SA 4.0 with the KiCad design
exception; KiCad 5 format, converted here), hardware/16MB_CD32X.pretty (BGA), and the v01 board
(edge connector, holes, outline). After opening, Tools > Update Footprints from Library refreshes
them from your installed KiCad 9 libraries without moving them.

Each footprint is linked to its schematic symbol (path = symbol uuid), so Tools > Update PCB from
Schematic (F8) works from here on."""
import os, re, sys, math, uuid
sys.path.insert(0, os.path.dirname(__file__))
import design as D

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
HW = os.path.join(ROOT, 'hardware')
SNAP = os.path.join(os.path.dirname(__file__), 'kicad_lib_snapshot')
V01 = os.path.join(os.path.dirname(__file__), 'v01_board_parts.kicad_pcb')   # outline, holes, edge from v01
_n = [0]

def uid(tag=''):
    _n[0] += 1
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f'16mb-pcb-cd32x/pcb/{_n[0]}/{tag}'))

def f(v):
    return ('%.4f' % v).rstrip('0').rstrip('.')

# ---------------- tiny s-expression reader
def parse(text):
    tok = re.findall(r'"(?:\\.|[^"\\])*"|\(|\)|[^\s()"]+', text)
    stack, cur = [], []
    for t in tok:
        if t == '(':
            stack.append(cur)
            cur = []
        elif t == ')':
            done = cur
            cur = stack.pop()
            cur.append(done)
        else:
            cur.append(t[1:-1].replace('\\"', '"') if t.startswith('"') else t)
    return cur[0]

def find(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]

def one(node, key, default=None):
    r = find(node, key)
    return r[0] if r else default

def q(s):
    return '"' + str(s).replace('"', '\\"') + '"'

FLIP = {'F.Cu': 'B.Cu', 'B.Cu': 'F.Cu', 'F.SilkS': 'B.SilkS', 'B.SilkS': 'F.SilkS', 'F.Fab': 'B.Fab',
        'B.Fab': 'F.Fab', 'F.CrtYd': 'B.CrtYd', 'B.CrtYd': 'F.CrtYd', 'F.Paste': 'B.Paste', 'B.Paste': 'F.Paste',
        'F.Mask': 'B.Mask', 'B.Mask': 'F.Mask', 'F.Adhes': 'B.Adhes', 'B.Adhes': 'F.Adhes'}

class Footprint:
    """a library footprint (KiCad 5 'module' or KiCad 6+ 'footprint' file) in local coordinates"""
    def __init__(self, path):
        t = parse(open(path).read())
        self.name = t[1]
        self.descr = (one(t, 'descr') or [None, ''])[1]
        self.attr = (one(t, 'attr') or ['attr', 'smd'])[1]
        self.lines, self.circles, self.arcs, self.pads = [], [], [], []
        for c in t:
            if not isinstance(c, list):
                continue
            k = c[0]
            layer = (one(c, 'layer') or [None, None])[1]
            width = float((one(c, 'width') or one(one(c, 'stroke') or [], 'width') or [None, 0.1])[1]) if k.startswith('fp_') else 0
            if k == 'fp_line':
                s, e = one(c, 'start'), one(c, 'end')
                self.lines.append((float(s[1]), float(s[2]), float(e[1]), float(e[2]), layer, width))
            elif k == 'fp_circle':
                ce, e = one(c, 'center'), one(c, 'end')
                self.circles.append((float(ce[1]), float(ce[2]), float(e[1]), float(e[2]), layer, width))
            elif k == 'fp_arc':
                s, e, a = one(c, 'start'), one(c, 'end'), one(c, 'angle')
                if a is not None:   # KiCad 5: start = centre, end = arc start, angle (clockwise on screen)
                    cx, cy, sx, sy, ang = float(s[1]), float(s[2]), float(e[1]), float(e[2]), math.radians(float(a[1]))
                    def rot(t):
                        dx, dy = sx - cx, sy - cy
                        return cx + dx * math.cos(t) - dy * math.sin(t), cy + dx * math.sin(t) + dy * math.cos(t)
                    m, en = rot(ang / 2), rot(ang)
                    self.arcs.append(((sx, sy), m, en, layer, width))
                else:
                    mid = one(c, 'mid')
                    self.arcs.append(((float(s[1]), float(s[2])), (float(mid[1]), float(mid[2])), (float(e[1]), float(e[2])), layer, width))
            elif k == 'pad':
                num, typ, shape = c[1], c[2], c[3]
                at = one(c, 'at')
                size = one(c, 'size')
                drill = one(c, 'drill')
                layers = one(c, 'layers')[1:]
                extra = []
                for key in ('roundrect_rratio', 'solder_mask_margin', 'solder_paste_margin'):
                    v = one(c, key)
                    if v:
                        extra.append((key, v[1]))
                self.pads.append(dict(num=num, typ=typ, shape=shape, x=float(at[1]), y=float(at[2]),
                                      a=float(at[3]) if len(at) > 3 else 0.0, size=(float(size[1]), float(size[2])),
                                      drill=drill[1:] if drill else None, layers=layers, extra=extra))

    def text(self, ref, value, X, Y, rot, side, nets, path, fpid, ref_off):
        back = side == 'B'
        L = (lambda l: FLIP.get(l, l)) if back else (lambda l: l)
        my = -1 if back else 1
        o = [f'(footprint {q(fpid)} (layer {q("B.Cu" if back else "F.Cu")}) (uuid {q(uid(ref))}) (at {f(X)} {f(Y)}{(" " + f(rot)) if rot else ""})']
        o.append(f'(descr {q(self.descr)})') if self.descr else None
        mir = ' (justify mirror)' if back else ''
        rx, ry = ref_off
        o.append(f'(property "Reference" {q(ref)} (at {f(rx)} {f(ry * my)} {f(rot)}) (layer {q(L("F.SilkS"))}) (uuid {q(uid())}) '
                 f'(effects (font (size 1 1) (thickness 0.16)){mir}))')   # place_refs sets the final size
        o.append(f'(property "Value" {q(value)} (at 0 0 {f(rot)}) (layer {q(L("F.Fab"))}) (hide yes) (uuid {q(uid())}) (effects (font (size 0.8 0.8) (thickness 0.12)){mir}))')
        o.append(f'(property "Footprint" {q(fpid)} (at 0 0 0) (layer {q(L("F.Fab"))}) (hide yes) (uuid {q(uid())}) (effects (font (size 1.27 1.27) (thickness 0.15)){mir}))')
        o.append(f'(property "Datasheet" "" (at 0 0 0) (layer {q(L("F.Fab"))}) (hide yes) (uuid {q(uid())}) (effects (font (size 1.27 1.27) (thickness 0.15)){mir}))')
        o.append(f'(property "Description" "" (at 0 0 0) (layer {q(L("F.Fab"))}) (hide yes) (uuid {q(uid())}) (effects (font (size 1.27 1.27) (thickness 0.15)){mir}))')
        if path:
            o.append(f'(path {q(path)}) (sheetname "/") (sheetfile "16mb_cd32x.kicad_sch")')
        o.append(f'(attr {self.attr})')
        for x1, y1, x2, y2, layer, w in self.lines:
            o.append(f'(fp_line (start {f(x1)} {f(y1 * my)}) (end {f(x2)} {f(y2 * my)}) (stroke (width {f(w)}) (type solid)) (layer {q(L(layer))}) (uuid {q(uid())}))')
        for cx, cy, ex, ey, layer, w in self.circles:
            o.append(f'(fp_circle (center {f(cx)} {f(cy * my)}) (end {f(ex)} {f(ey * my)}) (stroke (width {f(w)}) (type solid)) (fill no) (layer {q(L(layer))}) (uuid {q(uid())}))')
        for (sx, sy), (mx, my_), (ex, ey), layer, w in self.arcs:
            o.append(f'(fp_arc (start {f(sx)} {f(sy * my)}) (mid {f(mx)} {f(my_ * my)}) (end {f(ex)} {f(ey * my)}) (stroke (width {f(w)}) (type solid)) (layer {q(L(layer))}) (uuid {q(uid())}))')
        for p in self.pads:
            net = nets.get(p['num'])
            ang = (p['a'] * my + rot) % 360
            layers = ' '.join(q(L(l)) for l in p['layers'])
            drill = f' (drill {" ".join(p["drill"])})' if p['drill'] else ''
            extra = ''.join(f' ({k} {v})' for k, v in p['extra'])
            nettxt = f' (net {NETNUM[net]} {q(net)})' if net else ''
            o.append(f'(pad {q(p["num"])} {p["typ"]} {p["shape"]} (at {f(p["x"])} {f(p["y"] * my)}{(" " + f(ang)) if ang else ""}) '
                     f'(size {f(p["size"][0])} {f(p["size"][1])}){drill} (layers {layers}){extra}{nettxt} (uuid {q(uid())}))')
        o.append(')')
        return '\n'.join(o)

def blocks(s, tag):
    out, i = [], 0
    while True:
        j = s.find(tag, i)
        if j < 0:
            return out
        d, k, ins = 0, j, False
        while True:
            c = s[k]
            if ins:
                if c == '"' and s[k - 1] != '\\':
                    ins = False
            elif c == '"':
                ins = True
            elif c == '(':
                d += 1
            elif c == ')':
                d -= 1
                if d == 0:
                    break
            k += 1
        out.append(s[j:k + 1])
        i = k + 1

# ---------------- placement (board coordinates of v01: outline x 63.68..147.48, y 136.01..185.01)
# side F = top, B = bottom. rot in degrees.
PCB_PLACE = {
    # top: the v01 position for the battery. The address fingers are on the left half of
    # the edge and the data fingers on the right, so the address buffers U3/U4 sit on the left and
    # the data buffer U5 with BGA U1 on the right; only the SA bus crosses the board (on the back).
    'BT1': (105.5, 163.25, 0, 'F'),
    'U3': (69.2, 166.0, 0, 'F'), 'U4': (80.2, 166.0, 0, 'F'),
    'U1': (128.6, 165.0, 0, 'F'),
    # rev 0.5: the data bus through two SN74LVC4245A, 5 V on the console side
    'U5': (139.6, 162.15, 0, 'F'), 'U12': (139.6, 170.6, 0, 'F'),
    # top strip between the mounting holes
    'U9': (80.5, 145.0, 0, 'F'), 'U7': (90.5, 147.0, 90, 'F'), 'U6': (119.0, 147.0, 90, 'F'), 'U8': (128.0, 146.5, 0, 'F'),
    'J2': (77.0, 139.2, 90, 'F'),
    'U10': (139.6, 156.2, 0, 'F'),
    'U11': (113.0, 147.0, 0, 'F'),   # rev 0.4: /WE qualified by /CAS2
    # bottom: U2 under the coin cell, apart from U1 (rev 0.5: the BGAs no longer overlap, so both can
    # be X-rayed); decoupling and pulls under the parts they belong to
    'U2': (105.5, 163.25, 0, 'B'),
}
SMALL_B = {  # 0603 parts on the back (C1/C2 0402, see design.FP_OVERRIDE): ref -> (x, y, rot)
    # SRAM decoupling just outside the BGA escape fans (tools/autoroute.py bga_escape_paths)
    'C1': (127.1, 167.4, 270), 'C2': (130.1, 162.6, 90), 'C3': (111.0, 165.0, 90), 'C4': (100.0, 161.5, 90),   # C1/C2 U1 (rev 0.5 review: under U1, next to its VSRAM vias), C3/C4 U2 (as design.py)
    'C5': (66.0, 160.5, 0), 'C6': (72.4, 160.5, 0), 'C7': (66.0, 171.5, 0), 'C8': (72.4, 171.5, 0),
    'C9': (77.0, 160.5, 0), 'C10': (83.4, 160.5, 0), 'C11': (77.0, 171.5, 0), 'C12': (83.4, 171.5, 0),
    'C13': (136.4, 159.6, 0), 'C14': (142.8, 159.6, 0), 'C15': (136.4, 167.6, 0), 'C16': (142.8, 167.6, 0), 'R14': (139.6, 166.4, 0), 'C29': (139.6, 175.3, 0),
    'R6': (113.0, 158.0, 90), 'R7': (113.0, 172.0, 90), 'R8': (115.0, 158.0, 90), 'R9': (115.0, 172.0, 90),
    'R10': (117.0, 158.0, 90), 'R11': (117.0, 172.0, 90), 'R12': (119.0, 158.0, 90),
    'C25': (121.1, 165.0, 90), 'C26': (139.6, 156.2, 0),
}
SMALL_F = {  # 0603 parts on the top strip
    'C24': (96.0, 147.0, 90), 'C17': (123.0, 147.0, 90), 'C18': (86.0, 147.0, 90), 'C19': (132.5, 146.5, 90), 'C20': (128.0, 150.5, 0),
    'C21': (77.0, 145.0, 90), 'C22': (84.0, 145.0, 90), 'C23': (80.5, 149.5, 0),
    'R1': (146.0, 174.2, 90), 'C27': (144.4, 174.2, 90), 'C28': (113.0, 144.5, 180), 'R13': (109.8, 147.0, 90), 'R2': (124.0, 142.5, 0), 'R3': (128.0, 142.5, 0), 'R4': (88.5, 140.6, 90), 'R5': (90.5, 140.6, 90),
}

FP_FILES = {
    'Package_SO:TSSOP-48_6.1x12.5mm_P0.5mm': 'Package_SO.pretty/TSSOP-48_6.1x12.5mm_P0.5mm',
    'Package_SO:TSSOP-14_4.4x5mm_P0.65mm': 'Package_SO.pretty/TSSOP-14_4.4x5mm_P0.65mm',
    'Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm': 'Package_SO.pretty/TSSOP-20_4.4x6.5mm_P0.65mm',
    'Package_SO:MSOP-10_3x3mm_P0.5mm': 'Package_SO.pretty/MSOP-10_3x3mm_P0.5mm',
    'Package_TO_SOT_SMD:SOT-23-5': 'Package_TO_SOT_SMD.pretty/SOT-23-5',
    'Resistor_SMD:R_0603_1608Metric': 'Resistor_SMD.pretty/R_0603_1608Metric',
    'Capacitor_SMD:C_0603_1608Metric': 'Capacitor_SMD.pretty/C_0603_1608Metric',
    'Capacitor_SMD:C_0402_1005Metric': 'Capacitor_SMD.pretty/C_0402_1005Metric',
    'Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical': 'Connector_PinHeader_2.54mm.pretty/PinHeader_1x04_P2.54mm_Vertical',
}

NETNUM = {}

def place_refs(body, first=()):
    """Puts each reference designator where its silkscreen box clears every pad, the other references,
    the mounting holes, the board edge and the finger strip: inside the part (between pad rows), else
    above, below, left or right of its courtyard, horizontal or vertical. A reference with no free spot
    is hidden (it stays on the Fab layer). Returns the new board text and the hidden ones."""
    OUT, HOLES, FT = (63.68, 136.01, 147.48, 185.01), [(70.580827, 149.513838), (140.580827, 149.513838)], 177.6
    def xf(X, Y, t, x, y):
        t = math.radians(t)
        return X + x * math.cos(t) + y * math.sin(t), Y - x * math.sin(t) + y * math.cos(t)
    fps = []
    for b in blocks(body, '(footprint "'):
        side = 'B' if b.startswith('(footprint') and '(layer "B.Cu")' in b[:200] else 'F'
        at = re.search(r'\(at ([\d.-]+) ([\d.-]+)(?: ([\d.-]+))?\)', b)
        X, Y, rot = float(at.group(1)), float(at.group(2)), float(at.group(3) or 0)
        ref = re.search(r'\(property "Reference" "([^"]+)"', b).group(1)
        pads, crt = [], []
        for p in blocks(b, '(pad "'):
            a2 = re.search(r'\(at ([\d.-]+) ([\d.-]+)(?: ([\d.-]+))?\)', p)
            sz = re.search(r'\(size ([\d.]+) ([\d.]+)\)', p)
            lay = re.search(r'\(layers ([^)]*)\)', p).group(1)
            px, py = xf(X, Y, rot, float(a2.group(1)), float(a2.group(2)))
            w, h = float(sz.group(1)), float(sz.group(2))
            if round(float(a2.group(3) or 0)) % 180 == 90:
                w, h = h, w
            sides = ('F' if '"F.Cu"' in lay or '*.Cu' in lay else '') + ('B' if '"B.Cu"' in lay or '*.Cu' in lay else '')
            pads.append((px - w / 2, py - h / 2, px + w / 2, py + h / 2, sides))
        for m in re.finditer(r'\(fp_(?:line|rect) \(start ([\d.-]+) ([\d.-]+)\) \(end ([\d.-]+) ([\d.-]+)\)[^\n]*?\(layer "[FB].CrtYd"\)', b):
            crt += [xf(X, Y, rot, float(m.group(1)), float(m.group(2))), xf(X, Y, rot, float(m.group(3)), float(m.group(4)))]
        for m in re.finditer(r'\(fp_circle \(center ([\d.-]+) ([\d.-]+)\) \(end ([\d.-]+) ([\d.-]+)\)[^\n]*?\(layer "[FB].CrtYd"\)', b):
            cx, cy, ex, ey = map(float, m.groups())
            r = math.hypot(ex - cx, ey - cy)
            crt += [xf(X, Y, rot, cx - r, cy - r), xf(X, Y, rot, cx + r, cy + r)]
        fps.append(dict(b=b, side=side, X=X, Y=Y, rot=rot, ref=ref, pads=pads, crt=crt))
    allpads = [(p, fp['side']) for fp in fps for p in fp['pads']]
    def cbox(fp):
        xs, ys = [p[0] for p in fp['crt']], [p[1] for p in fp['crt']]
        return min(xs), min(ys), max(xs), max(ys)
    bodies = [(fp['ref'], fp['side'], cbox(fp)) for fp in fps if fp['crt'] and fp['ref'] != 'J1' and not fp['ref'].startswith('DRL')]
    placed, hidden, small, new = [], [], [], body
    hit = lambda a, b: a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
    for fp in sorted(fps, key=lambda d: (d['ref'] not in first, d['ref'])):   # `first`: placed before the rest
        if fp['ref'] in ('J1',) or fp['ref'].startswith('DRL') or not fp['crt']:
            continue
        xs, ys = [p[0] for p in fp['crt']], [p[1] for p in fp['crt']]
        x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        # JLC's minimum silkscreen text is 1.0 mm high, 0.153 mm line: try that first, and fall back to
        # 0.8 mm (prints, just thin) rather than hide a reference where 1.0 mm has no room
        for fs, lw in ((1.0, 0.16), (0.8, 0.12)):
            L = len(fp['ref']) * 0.9 * fs + 0.16   # stroke font: ~0.9 x height per character
            H = 1.2 * fs
            cands = [(cx, cy, 0), (cx, cy, 90), (cx, y1 - H / 2 - 0.15, 0), (cx, y2 + H / 2 + 0.15, 0),
                     (x1 - L / 2 - 0.15, cy, 0), (x2 + L / 2 + 0.15, cy, 0),
                     (x1 - H / 2 - 0.15, cy, 90), (x2 + H / 2 + 0.15, cy, 90)]
            for tx, ty, ang in cands:
                w, h = (L, H) if ang == 0 else (H, L)
                box = (tx - w / 2, ty - h / 2, tx + w / 2, ty + h / 2)
                grow = (box[0] - 0.1, box[1] - 0.1, box[2] + 0.1, box[3] + 0.1)
                if box[0] < OUT[0] + 0.4 or box[2] > OUT[2] - 0.4 or box[1] < OUT[1] + 0.4 or box[3] > FT - 0.2:
                    continue
                if any(math.hypot(min(max(hx, box[0]), box[2]) - hx, min(max(hy, box[1]), box[3]) - hy) < 4.2 for hx, hy in HOLES):
                    continue
                if any(fp['side'] in sd and hit(grow, p) for p, sd0 in allpads for sd in [p[4]]):
                    continue
                if any(sd == fp['side'] and hit(grow, b2) for b2, sd in placed):
                    continue
                # not on another part's body (it would be covered once assembled); BT1's courtyard is
                # mostly empty board, only its tabs and the cell circle count
                if any(r != fp['ref'] and sd == fp['side'] and r != 'BT1' and hit(box, bx) for r, sd, bx in bodies):
                    continue
                if fp['side'] == 'F' and math.hypot(min(max(105.5, box[0]), box[2]) - 105.5, min(max(163.25, box[1]), box[3]) - 163.25) < 10.2:
                    continue
                break
            else:
                continue
            break
        else:
            hidden.append(fp['ref'])
            nb = re.sub(r'(\(property "Reference" "[^"]+" \(at [^)]*\) \(layer "[^"]+"\))', r'\1 (hide yes)', fp['b'], count=1)
            new = new.replace(fp['b'], nb, 1)
            continue
        placed.append((box, fp['side']))
        t = math.radians(fp['rot'])
        dx, dy = tx - fp['X'], ty - fp['Y']
        lx, ly = dx * math.cos(t) - dy * math.sin(t), dx * math.sin(t) + dy * math.cos(t)
        nb = re.sub(r'\(property "Reference" "([^"]+)" \(at [^)]*\)', lambda m: f'(property "Reference" "{m.group(1)}" (at {f(lx)} {f(ly)} {ang})', fp['b'], count=1)
        i = nb.index('(property "Reference"')
        j = nb.index('(effects (font (size', i)
        nb = nb[:j] + re.sub(r'\(size [\d.]+ [\d.]+\) \(thickness [\d.]+\)', f'(size {fs:g} {fs:g}) (thickness {lw:g})', nb[j:], count=1)
        if fs < 1:
            small.append(fp['ref'])
        new = new.replace(fp['b'], nb, 1)
    return new, hidden, small

def main():
    sch = open(os.path.join(HW, '16mb_cd32x.kicad_sch')).read()
    sym_uuid = {}
    for blk in blocks(sch, '(symbol (lib_id'):
        ref = re.search(r'\(property "Reference" "([^"]+)"', blk).group(1)
        sym_uuid[ref] = re.search(r'\(uuid "([^"]+)"\)', blk).group(1)
    parts = dict(D.PARTS)
    parts['J1'] = ('MD_CART_EDGE', None, dict(D.EDGE))
    nets = sorted({n for _, _, c in parts.values() for n in c.values()})
    for i, n in enumerate(nets, 1):
        NETNUM[n] = i
    v01 = open(V01).read()
    out_fp = []
    for ref in sorted(parts, key=lambda r: [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', r)]):
        sname, value, conn = parts[ref]
        if ref == 'J1':
            con = [b for b in blocks(v01, '(footprint "') if '"CON1"' in b][0]
            con = con.replace('"CON1"', '"J1"').replace('"smd_cart_connector_edge"', '"MD cart edge"')
            con = re.sub(r'\(path "[^"]*"\)', f'(path "/{sym_uuid["J1"]}")', con)
            con = con.replace('(sheetfile "4m_cy62167e_x2.kicad_sch")', '(sheetfile "16mb_cd32x.kicad_sch")')
            def fixpad(m):
                pad = m.group(0)
                num = re.match(r'\(pad "([^"]*)"', pad).group(1)
                pad = re.sub(r'\s*\(net \d+ "[^"]*"\)', '', pad)
                # gold fingers get no solder paste: v01's pads carried the paste layers (hand-built),
                # and JLC cuts the stencil from them (final review)
                pad = pad.replace('"F.Mask" "F.Paste"', '"F.Mask"').replace('"B.Mask" "B.Paste"', '"B.Mask"')
                net = conn.get(num)
                if net:
                    pad = pad.replace('(pintype', f'(net {NETNUM[net]} {q(net)})\n\t\t\t(pintype', 1)
                return pad
            con = re.sub(r'\(pad "[^"]*" smd[\s\S]*?\(uuid "[^"]*"\)\s*\)', fixpad, con)
            out_fp.append(con)
            continue
        fpid = D.FP_OVERRIDE.get(ref, D.SYMBOLS[sname][1])
        if ref in PCB_PLACE:
            X, Y, rot, side = PCB_PLACE[ref]
        elif ref in SMALL_B:
            X, Y, rot = SMALL_B[ref]
            side = 'B'
        else:
            X, Y, rot = SMALL_F[ref]
            side = 'F'
        if fpid.startswith('16MB_CD32X:'):
            path = os.path.join(HW, '16MB_CD32X.pretty', fpid.split(':')[1] + '.kicad_mod')
        else:
            path = os.path.join(SNAP, FP_FILES[fpid] + '.kicad_mod')
        fp = Footprint(path)
        missing = [p for p in conn if p not in {pd['num'] for pd in fp.pads}]
        if missing:
            raise SystemExit(f'{ref}: pins {missing} have no pad in {fpid}')
        big = sname not in ('R', 'C')
        out_fp.append(fp.text(ref, value or D.SYMBOLS[sname][2], X, Y, rot, side, conn, f'/{sym_uuid[ref]}', fpid,
                              (0, -1.6) if not big else (0, 0)))
    # the two mounting holes of v01
    for b in blocks(v01, '(footprint "Connect:1pin"'):
        out_fp.append(b)
    edge = [b for b in blocks(v01, '(gr_') if '"Edge.Cuts"' in b]

    head = open(V01).read().split('(net 0 "")')[0]   # v01 header: general, paper, layers, setup
    head = head.replace('(2 "B.Cu" signal)', '(4 "In1.Cu" signal "GND")\n\t\t(6 "In2.Cu" signal)\n\t\t(2 "B.Cu" signal)')
    stack_old = blocks(head, '(stackup')[0]
    stack_new = '''(stackup
			(layer "F.SilkS" (type "Top Silk Screen"))
			(layer "F.Paste" (type "Top Solder Paste"))
			(layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))
			(layer "F.Cu" (type "copper") (thickness 0.035))
			(layer "dielectric 1" (type "prepreg") (thickness 0.2104) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))
			(layer "In1.Cu" (type "copper") (thickness 0.0152))
			(layer "dielectric 2" (type "core") (thickness 1.065) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))
			(layer "In2.Cu" (type "copper") (thickness 0.0152))
			(layer "dielectric 3" (type "prepreg") (thickness 0.2104) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))
			(layer "B.Cu" (type "copper") (thickness 0.035))
			(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))
			(layer "B.Paste" (type "Bottom Solder Paste"))
			(layer "B.SilkS" (type "Bottom Silk Screen"))
			(copper_finish "ENIG")
			(dielectric_constraints no)
		)'''
    head = head.replace(stack_old, stack_new)
    # Gerbers and drill files from the board's lower-left corner, the same origin as tools/gen_pos.py
    head = head.replace('(useauxorigin no)', '(useauxorigin yes)')
    head = head.replace('\t\t(pcbplotparams', '\t\t(aux_axis_origin 63.680827 185.013838)\n\t\t(pcbplotparams', 1)
    tb = blocks(head, '(title_block')[0]
    head = head.replace(tb, '(title_block (title "16MB SRAM cart for Sega CD32X / Mega Drive") (rev "0.5") '
                            '(comment 1 "Based on Mega RAM-Cart 4MB by MiGeRA (CERN OHL v1.2), remixed by MicroNut99") '
                            '(comment 2 "Not built, not tested"))')
    nettxt = '\t(net 0 "")\n' + ''.join(f'\t(net {NETNUM[n]} {q(n)})\n' for n in nets)
    # GND plane on In1; +3V3 zone on In2 (a signal layer: the zone fills around the tracks), 0.5 mm inside the outline
    x1, y1, x2, y2 = 64.18, 136.51, 146.98, 177.5
    def zone(net, layer):
        return (f'(zone (net {NETNUM[net]}) (net_name {q(net)}) (layer {q(layer)}) (uuid {q(uid())}) (hatch edge 0.5) '
                f'(connect_pads (clearance 0.2)) (min_thickness 0.2) (filled_areas_thickness no) '
                f'(fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3)) '
                f'(polygon (pts (xy {f(x1)} {f(y1)}) (xy {f(x2)} {f(y1)}) (xy {f(x2)} {f(y2)}) (xy {f(x1)} {f(y2)}))))')
    # no top tracks under the coin cell (rev 0.5: a tabbed CR2450 lying on the board, insulated
    # sleeve, its tabs soldered to the two pads; 12.25 mm radius + 0.5). Tented vias are allowed:
    # U2's come up there.
    bx, by = PCB_PLACE['BT1'][:2]
    pts = ' '.join(f'(xy {f(bx + 12.75 * math.cos(math.radians(a)))} {f(by + 12.75 * math.sin(math.radians(a)))})' for a in range(0, 360, 15))
    keep = (f'(zone (net 0) (net_name "") (layer "F.Cu") (uuid {q(uid())}) (name "no top copper under the coin cell") (hatch edge 0.5) '
            f'(connect_pads (clearance 0)) (min_thickness 0.25) (filled_areas_thickness no) '
            f'(keepout (tracks not_allowed) (vias allowed) (pads allowed) (copperpour not_allowed) (footprints allowed)) '
            f'(placement (enabled no) (sheetname "")) (fill (thermal_gap 0.5) (thermal_bridge_width 0.5)) (polygon (pts {pts})))')
    body = head + nettxt + '\n'.join(out_fp) + '\n' + '\n'.join(edge) + '\n' + zone('GND', 'In1.Cu') + '\n' + \
        zone('+3V3', 'In2.Cu') + '\n' + keep + '\n(embedded_fonts no)\n)\n'
    body0 = body
    body, hidden, small = place_refs(body0)
    if hidden:   # give the ones that found no room first pick, if that hides nothing else
        b2, h2, s2 = place_refs(body0, first=hidden)
        if len(h2) < len(hidden):
            body, hidden, small = b2, h2, s2
    open(os.path.join(HW, '16mb_cd32x.kicad_pcb'), 'w').write(body)
    print(f'{len(out_fp)} footprints, {len(nets)} nets' + (f'; references hidden (no room on the silkscreen): {" ".join(hidden)}' if hidden else '')
          + (f'; references at 0.8 mm (no room at 1.0 mm): {" ".join(small)}' if small else ''))

main()
