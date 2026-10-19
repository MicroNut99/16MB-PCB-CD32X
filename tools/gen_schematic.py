#!/usr/bin/env python3
"""Writes the KiCad 9 schematic and symbol library from tools/design.py (rev 0.5).

  python3 tools/gen_schematic.py && python3 tools/check_schematic.py

One A2 sheet in seven framed blocks. ICs have their signal pins on the sides in functional order and
their power pins on the top / bottom edge, bussed with a wire to one power symbol. Signals between
blocks are net labels; power nets are power symbols (+5V, +3V3, VSRAM, VBAT, GND). Resistors and
capacitors are drawn upright with their power symbol or label directly on the pin.
Outputs: hardware/16mb_cd32x.kicad_sch, hardware/16MB_CD32X.kicad_sym, docs/NETLIST.md, BOM.csv."""
import os, re, sys, uuid, csv
sys.path.insert(0, os.path.dirname(__file__))
import design as D

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
HW = os.path.join(ROOT, 'hardware')
PROJECT, LIB = '16mb_cd32x', '16MB_CD32X'
SHEET_UUID = str(uuid.uuid5(uuid.NAMESPACE_URL, 'micronut99/16mb-pcb-cd32x/root'))
G = 2.54
_n = [0]

def uid(tag=''):
    _n[0] += 1
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f'16mb-pcb-cd32x/v2/{_n[0]}/{tag}'))

def natkey(s):
    return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', s)]

def overbar(name):
    return '~{' + name[1:] + '}' if re.match(r'^n[A-Z]', name) else name

def fmt(v):
    return ('%.4f' % v).rstrip('0').rstrip('.')

def snap(v, g=1.27):
    return round(v / g) * g

def eff(size=1.27, hide=False, justify=None, bold=False):
    j = f' (justify {justify})' if justify else ''
    h = ' (hide yes)' if hide else ''
    b = ' (bold yes)' if bold else ''
    return f'(effects (font (size {size} {size}){b}){j}{h})'

def prop(name, value, x, y, hide=False, justify=None, size=1.27, angle=0):
    return f'(property "{name}" "{value}" (at {fmt(x)} {fmt(y)} {angle}) {eff(size, hide, justify)})'

def pin_txt(typ, x, y, a, length, name, num, hide_name=False):
    return (f'(pin {typ} line (at {fmt(x)} {fmt(y)} {a}) (length {length}) '
            f'(name "{name}" {eff(1.016 if hide_name else 1.27, hide_name)}) (number "{num}" {eff(1.016)}))')

# ---------------------------------------------------------------- symbols
class BoxSym:
    """IC: box, signal pins left/right, power pins on the top/bottom edge"""
    def __init__(self, name):
        pins, self.fp, self.value, self.prefix, self.descr = D.SYMBOLS[name]
        self.name = name
        self.info = {p[0]: p for p in pins}
        lay = D.LAYOUT[name]
        self.left, self.right, self.topp, self.botp = lay['left'], lay['right'], lay['top'], lay['bottom']
        listed = [p for p in self.left + self.right + self.topp + self.botp if p]
        missing = set(self.info) - set(listed)
        if missing or len(listed) != len(set(listed)):
            raise SystemExit(f'{name}: layout misses pins {sorted(missing)} or lists one twice')
        def lab(p):
            return len(self.info[p][1]) if p else 0
        lw = max([lab(p) for p in self.left] + [0])
        rw = max([lab(p) for p in self.right] + [0])
        w_text = (lw + rw) * 1.35 + 5
        w_pins = (max(len(self.topp), len(self.botp)) + 1) * G
        self.w = max(snap(max(w_text, w_pins, 10.16), G), 10.16)
        rows = max(len(self.left), len(self.right), 1)
        self.y0 = snap((rows - 1) * G / 2, G)            # first row (library y, up positive)
        self.top = self.y0 + G
        self.bottom = self.y0 - rows * G
        self.pos = {}   # pin -> (x, y, angle)   library coordinates, (x, y) = connection point
        for i, p in enumerate(self.left):
            if p:
                self.pos[p] = (-self.w / 2 - G, self.y0 - i * G, 0)
        for i, p in enumerate(self.right):
            if p:
                self.pos[p] = (self.w / 2 + G, self.y0 - i * G, 180)
        for j, p in enumerate(self.topp):
            self.pos[p] = ((j - (len(self.topp) - 1) / 2) * G, self.top + G, 270)
        for j, p in enumerate(self.botp):
            self.pos[p] = ((j - (len(self.botp) - 1) / 2) * G, self.bottom - G, 90)

    def lib_text(self, prefix=True):
        nm = f'{LIB}:{self.name}' if prefix else self.name
        o = [f'(symbol "{nm}" (pin_names (offset 0.762)) (exclude_from_sim no) (in_bom yes) (on_board yes)',
             prop('Reference', self.prefix, -self.w / 2, self.top + 1.27, justify='left bottom'),
             prop('Value', self.name, 0, self.bottom + 1.27, justify='bottom'),
             prop('Footprint', self.fp, 0, 0, hide=True), prop('Datasheet', '', 0, 0, hide=True),
             prop('Description', self.descr, 0, 0, hide=True),
             f'(symbol "{self.name}_0_1" (rectangle (start {fmt(-self.w / 2)} {fmt(self.top)}) (end {fmt(self.w / 2)} '
             f'{fmt(self.bottom)}) (stroke (width 0.254) (type default)) (fill (type background))))',
             f'(symbol "{self.name}_1_1"']
        for p, (x, y, a) in self.pos.items():
            num, name, typ, _ = self.info[p]
            o.append(pin_txt(typ, x, y, a, G, overbar(name), num, hide_name=a in (90, 270)))
        o.append(')')
        o.append('(embedded_fonts no))')
        return '\n'.join(o)

class TwoPin:
    """upright resistor / capacitor / battery: pin 1 at the top (y +3.81), pin 2 at the bottom"""
    def __init__(self, name):
        pins, self.fp, self.value, self.prefix, self.descr = D.SYMBOLS[name]
        self.name, self.info = name, {p[0]: p for p in pins}
        self.pos = {'1': (0, 3.81, 270), '2': (0, -3.81, 90)}
        self.top, self.bottom, self.w = 2.54, -2.54, 2.54

    def lib_text(self, prefix=True):
        nm = f'{LIB}:{self.name}' if prefix else self.name
        if self.name == 'R':
            g = ('(rectangle (start -0.762 2.032) (end 0.762 -2.032) (stroke (width 0.254) (type default)) (fill (type none)))')
        elif self.name == 'C':
            g = ('(polyline (pts (xy -1.524 0.508) (xy 1.524 0.508)) (stroke (width 0.3048) (type default)) (fill (type none)))'
                 '(polyline (pts (xy -1.524 -0.508) (xy 1.524 -0.508)) (stroke (width 0.3048) (type default)) (fill (type none)))'
                 '(polyline (pts (xy 0 2.54) (xy 0 0.508)) (stroke (width 0) (type default)) (fill (type none)))'
                 '(polyline (pts (xy 0 -2.54) (xy 0 -0.508)) (stroke (width 0) (type default)) (fill (type none)))')
        else:  # battery cell
            g = ('(polyline (pts (xy -2.032 0.762) (xy 2.032 0.762)) (stroke (width 0.3048) (type default)) (fill (type none)))'
                 '(polyline (pts (xy -1.016 -0.254) (xy 1.016 -0.254)) (stroke (width 0.508) (type default)) (fill (type none)))'
                 '(polyline (pts (xy 0 2.54) (xy 0 0.762)) (stroke (width 0) (type default)) (fill (type none)))'
                 '(polyline (pts (xy 0 -2.54) (xy 0 -0.254)) (stroke (width 0) (type default)) (fill (type none)))'
                 '(polyline (pts (xy 1.27 2.286) (xy 2.286 2.286)) (stroke (width 0.2) (type default)) (fill (type none)))'
                 '(polyline (pts (xy 1.778 2.794) (xy 1.778 1.778)) (stroke (width 0.2) (type default)) (fill (type none)))')
        o = [f'(symbol "{nm}" (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes)) (exclude_from_sim no) (in_bom yes) (on_board yes)',
             prop('Reference', self.prefix, 2.54, 1.27, justify='left'), prop('Value', self.name, 2.54, -1.27, justify='left'),
             prop('Footprint', self.fp, 0, 0, hide=True), prop('Datasheet', '', 0, 0, hide=True),
             prop('Description', self.descr, 0, 0, hide=True),
             f'(symbol "{self.name}_0_1" {g})', f'(symbol "{self.name}_1_1"']
        for p, (x, y, a) in self.pos.items():
            num, name, typ, _ = self.info[p]
            o.append(pin_txt(typ, x, y, a, 1.27, name, num, hide_name=True))
        o.append(')')
        o.append('(embedded_fonts no))')
        return '\n'.join(o)

class EdgeSym:
    """the v01 edge connector symbol (MiGeRA), renamed into this library"""
    def __init__(self):
        txt = open(os.path.join(os.path.dirname(__file__), 'edge_connector_symbol.sexpr')).read()
        txt = txt.replace('MegaDriveCart:smd_cart_connector_edge', f'{LIB}:MD_CART_EDGE')
        txt = txt.replace('"smd_cart_connector_edge_', '"MD_CART_EDGE_')
        txt = re.sub(r'\(property "Footprint" "[^"]*"', '(property "Footprint" "MegaDriveCart:md_cart_edge_conn"', txt)
        self.text, self.name, self.prefix = txt, 'MD_CART_EDGE', 'J'
        self.fp, self.value, self.descr = 'MegaDriveCart:md_cart_edge_conn', 'MD cart edge', 'cart edge (v01, MiGeRA)'
        self.pos, self.info = {}, {}
        for typ, x, y, a, name, num in re.findall(r'\(pin (\w+) \w+\s*\(at ([\d.-]+) ([\d.-]+) (\d+)\)[\s\S]*?\(name "([^"]*)"[\s\S]*?\(number "([^"]*)"', txt):
            self.pos[num] = (float(x), float(y), int(a))
            self.info[num] = (num, name, typ, 'L' if int(a) == 0 else 'R')
        ys = [p[1] for p in self.pos.values()]
        self.top, self.bottom, self.w = max(ys) + 5, min(ys) - 5, 25.4

    def lib_text(self, prefix=True):
        return self.text if prefix else self.text.replace(f'"{LIB}:MD_CART_EDGE"', '"MD_CART_EDGE"', 1)

def power_lib(name):
    """power symbol: a global net named `name`. GND points down, the rest up."""
    gnd = name == 'GND'
    flag = name == 'PWR_FLAG'
    if gnd:
        g = '(polyline (pts (xy 0 0) (xy 0 -1.27) (xy 1.27 -1.27) (xy 0 -2.54) (xy -1.27 -1.27) (xy 0 -1.27)) (stroke (width 0) (type default)) (fill (type none)))'
        pin = '(pin power_in line (at 0 0 270) (length 0) (name "~" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))'
        vy, ref = -3.81, '#PWR'
    elif flag:
        g = '(polyline (pts (xy 0 0) (xy 0 1.27) (xy -1.016 1.905) (xy 0 2.54) (xy 1.016 1.905) (xy 0 1.27)) (stroke (width 0) (type default)) (fill (type none)))'
        pin = '(pin power_out line (at 0 0 90) (length 0) (name "~" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))'
        vy, ref = 3.81, '#FLG'
    else:
        g = ('(polyline (pts (xy -0.762 1.27) (xy 0 2.54)) (stroke (width 0) (type default)) (fill (type none)))'
             '(polyline (pts (xy 0 0) (xy 0 2.54)) (stroke (width 0) (type default)) (fill (type none)))'
             '(polyline (pts (xy 0 2.54) (xy 0.762 1.27)) (stroke (width 0) (type default)) (fill (type none)))')
        pin = '(pin power_in line (at 0 0 90) (length 0) (name "~" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))'
        vy, ref = 3.556, '#PWR'
    pw = '' if flag else ' (power)'
    base = name.replace('+', 'P')
    return (f'(symbol "{LIB}:{name}"{" (power)" if True else ""} (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes)) '
            f'(exclude_from_sim no) (in_bom yes) (on_board yes)\n'
            f'{prop("Reference", ref, 0, -6.35 if gnd else 6.35, hide=True)}\n{prop("Value", name, 0, vy)}\n'
            f'{prop("Footprint", "", 0, 0, hide=True)}\n{prop("Datasheet", "", 0, 0, hide=True)}\n'
            f'{prop("Description", "power net " + name, 0, 0, hide=True)}\n'
            f'(symbol "{name}_0_1" {g})\n(symbol "{name}_1_1" {pin})\n(embedded_fonts no))')

# ---------------------------------------------------------------- sheet items
class Sheet:
    def __init__(self):
        self.items, self.nets, self.pwr = [], {}, 0

    def symbol(self, lib_id, ref, value, fp, X, Y, pins, rot=0, ref_xy=None, val_xy=None, hide_val=False, power=False,
               ref_just='left', val_just='left'):
        rx, ry = ref_xy or (X, Y)
        vx, vy = val_xy or (X, Y)
        pins_txt = ' '.join(f'(pin "{n}" (uuid "{uid(ref + n)}"))' for n in pins)
        self.items.append(
            f'(symbol (lib_id "{lib_id}") (at {fmt(X)} {fmt(Y)} {rot}) (unit 1) (exclude_from_sim no) (in_bom {"no" if power else "yes"}) '
            f'(on_board {"no" if power else "yes"}) (dnp no) (uuid "{uid(ref)}")\n'
            f'{prop("Reference", ref, rx, ry, hide=power, justify=None if power else ref_just)}\n'
            f'{prop("Value", value, vx, vy, hide=hide_val, justify=None if power else val_just)}\n'
            f'{prop("Footprint", fp, X, Y, hide=True)}\n{prop("Datasheet", "", X, Y, hide=True)}\n'
            f'{prop("Description", "", X, Y, hide=True)}\n{pins_txt}\n'
            f'(instances (project "{PROJECT}" (path "/{SHEET_UUID}" (reference "{ref}") (unit 1)))))')

    def power(self, net, x, y, direction):
        """power symbol at (x, y); direction = where its graphic points: up/down/left/right"""
        self.pwr += 1
        ref = f'#PWR{self.pwr:03d}'
        base_up = net != 'GND'
        # rotation (CCW degrees) that turns the default graphic (up, or down for GND) to `direction`
        rot = {('up', True): 0, ('down', True): 180, ('left', True): 90, ('right', True): 270,
               ('down', False): 0, ('up', False): 180, ('left', False): 270, ('right', False): 90}[(direction, base_up)]
        off = {'up': (0, -4.2), 'down': (0, 4.4), 'left': (-5.0, -1.0), 'right': (5.0, -1.0)}[direction]
        self.symbol(f'{LIB}:{net}', ref, net, '', x, y, ['1'], rot=rot, ref_xy=(x, y), val_xy=(x + off[0], y + off[1]),
                    power=True)
        self.nets.setdefault(net, []).append(f'{ref}.1')

    def label(self, net, x, y, side):
        a, j = {'L': (180, 'right bottom'), 'R': (0, 'left bottom'), 'T': (90, 'left bottom'),
                'B': (270, 'right bottom')}[side]
        self.items.append(f'(label "{net}" (at {fmt(x)} {fmt(y)} {a}) {eff(justify=j)} (uuid "{uid("l" + net)}"))')

    def wire(self, x1, y1, x2, y2):
        self.items.append(f'(wire (pts (xy {fmt(x1)} {fmt(y1)}) (xy {fmt(x2)} {fmt(y2)})) (stroke (width 0) (type default)) (uuid "{uid("w")}"))')

    def nc(self, x, y):
        self.items.append(f'(no_connect (at {fmt(x)} {fmt(y)}) (uuid "{uid("nc")}"))')

    def text(self, s, x, y, size=1.27, bold=False):
        s = s.replace('"', '\\"')
        self.items.append(f'(text "{s}" (exclude_from_sim no) (at {fmt(x)} {fmt(y)} 0) {eff(size, justify="left top", bold=bold)} (uuid "{uid("t")}"))')

    def frame(self, x1, y1, x2, y2):
        self.items.append(f'(rectangle (start {fmt(x1)} {fmt(y1)}) (end {fmt(x2)} {fmt(y2)}) (stroke (width 0.254) (type dash) (color 72 72 72 1)) (fill (type none)) (uuid "{uid("r")}"))')

def place_part(sh, ref, sym, value, conn, X, Y, skip=()):
    is_two = isinstance(sym, TwoPin)
    if is_two:
        sh.symbol(f'{LIB}:{sym.name}', ref, value, D.FP_OVERRIDE.get(ref, sym.fp), X, Y, list(sym.pos), ref_xy=(X + 2.0, Y - 0.6), val_xy=(X + 2.0, Y + 1.9))
    else:
        sh.symbol(f'{LIB}:{sym.name}', ref, value, D.FP_OVERRIDE.get(ref, sym.fp), X, Y, list(sym.pos),
                  ref_xy=(X - sym.w / 2, Y - sym.top - 1.27), val_xy=(X, Y - sym.bottom - 1.27),
                  ref_just='left bottom', val_just='bottom')
    # power pins on the top / bottom edge: bus them with a wire, one power symbol at the end
    edges = {'top': [], 'bottom': []}
    for p, (px, py, a) in sym.pos.items():
        ex, ey = X + px, Y - py
        net = conn.get(p)
        if not is_two and a in (270, 90) and net in D.POWER_NETS:
            edges['top' if a == 270 else 'bottom'].append((ex, ey, net, p))
            continue
        if net is None:
            sh.nc(ex, ey)
            continue
        sh.nets.setdefault(net, []).append(f'{ref}.{p}')
        side = {0: 'L', 180: 'R', 270: 'T', 90: 'B'}[a]
        if f'{ref}.{p}' in skip:
            continue
        if net in D.POWER_NETS:
            d = {'L': 'left', 'R': 'right', 'T': 'up', 'B': 'down'}[side]
            if net == 'GND' and d == 'up':
                d = 'up'
            sh.power(net, ex, ey, d)
        else:
            sh.label(net, ex, ey, side if is_two else ('L' if side in ('L', 'T') else 'R'))
    for edge, lst in edges.items():
        bynet = {}
        for ex, ey, net, p in lst:
            bynet.setdefault(net, []).append((ex, ey, p))
            sh.nets.setdefault(net, []).append(f'{ref}.{p}')
        for net, pts in bynet.items():
            pts.sort()
            for (x1, y1, _), (x2, y2, _) in zip(pts, pts[1:]):
                sh.wire(x1, y1, x2, y2)
            x0, y0, _ = pts[0]
            sh.power(net, x0, y0, 'up' if edge == 'top' else 'down')

def main():
    syms = {}
    for n in D.SYMBOLS:
        syms[n] = TwoPin(n) if n in ('R', 'C', 'BATTERY') else BoxSym(n)
    syms['MD_CART_EDGE'] = EdgeSym()
    parts = dict(D.PARTS)
    parts['J1'] = ('MD_CART_EDGE', None, dict(D.EDGE))
    missing = [r for r in parts if r not in D.PLACE and r not in D.PLACE_SMALL]
    if missing:
        raise SystemExit(f'no position for {missing}')

    sh = Sheet()
    for title, x1, y1, x2, y2, note in D.BLOCKS:
        sh.frame(x1, y1, x2, y2)
        sh.text(title, x1 + 2, y1 + 2, size=2.0, bold=True)
        sh.text(note, x1 + 2, y1 + 6, size=1.27)
    def pin_end(rp):
        r, p = rp.split('.')
        X, Y = D.PLACE.get(r) or D.PLACE_SMALL[r]
        px, py, _ = syms[parts[r][0]].pos[p]
        return snap(X) + px, snap(Y) - py
    count = {}
    for r, (_, _, conn) in parts.items():
        for p, net in conn.items():
            count[net] = count.get(net, 0) + 1
    skip = set()
    for a, b in D.WIRES:
        ra, pa = a.split('.')
        rb, pb = b.split('.')
        net = parts[ra][2][pa]
        assert parts[rb][2][pb] == net, (a, b)
        skip.add(b)
        if count[net] == 2:
            skip.add(a)
        (x1, y1), (x2, y2) = pin_end(a), pin_end(b)
        if x1 != x2 and y1 != y2:
            sh.wire(x1, y1, x2, y1)
            sh.wire(x2, y1, x2, y2)
        else:
            sh.wire(x1, y1, x2, y2)
    for ref in sorted(parts, key=natkey):
        sname, value, conn = parts[ref]
        X, Y = D.PLACE.get(ref) or D.PLACE_SMALL[ref]
        place_part(sh, ref, syms[sname], value or syms[sname].value, conn, snap(X), snap(Y), skip)
    for i, net in enumerate(D.PWR_FLAGS):   # PWR_FLAG next to the battery
        bx, by = D.PLACE['BT1']
        x, y = snap(bx - 7.62), snap(by - 3.81)
        sh.symbol(f'{LIB}:PWR_FLAG', f'#FLG0{i + 1}', 'PWR_FLAG', '', x, y, ['1'], ref_xy=(x, y), val_xy=(x, y - 4.2), power=True)
        sh.nets.setdefault(net, []).append(f'#FLG0{i + 1}.1')
        sh.power(net, x, y, 'down')
        sh.nets[net].pop()   # the label-like power symbol, not a part pin

    used = sorted(set(p[0] for p in parts.values()))
    libtxt = '\n'.join(syms[s].lib_text() for s in used) + '\n' + \
        '\n'.join(power_lib(n) for n in D.POWER_NETS + ['PWR_FLAG'])
    title = ('(title_block (title "16MB SRAM cart for Sega CD32X / Mega Drive") (rev "0.5")\n'
             '(comment 1 "Based on Mega RAM-Cart 4MB by MiGeRA (aka Th.K), CERN OHL v1.2; remixed by MicroNut99")\n'
             '(comment 2 "Generated by tools/gen_schematic.py from tools/design.py")\n'
             '(comment 3 "DRAFT - not built, not tested"))')
    sch = (f'(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") (uuid "{SHEET_UUID}")\n'
           f'(paper "A3")\n{title}\n(lib_symbols\n{libtxt}\n)\n' + '\n'.join(sh.items) +
           '\n(sheet_instances (path "/" (page "1")))\n(embedded_fonts no)\n)\n')
    open(os.path.join(HW, f'{PROJECT}.kicad_sch'), 'w').write(sch)
    lib = ('(kicad_symbol_lib (version 20241209) (generator "kicad_symbol_editor") (generator_version "9.0")\n' +
           '\n'.join(syms[s].lib_text(prefix=False) for s in used) + '\n' +
           '\n'.join(power_lib(n).replace(f'(symbol "{LIB}:{n}"', f'(symbol "{n}"', 1) for n in D.POWER_NETS + ['PWR_FLAG']) + '\n)\n')
    open(os.path.join(HW, f'{LIB}.kicad_sym'), 'w').write(lib)

    nets = {}
    for ref, (sname, _, conn) in parts.items():
        for num, net in conn.items():
            nets.setdefault(net, []).append(f'{ref}.{num}')
    with open(os.path.join(ROOT, 'docs', 'NETLIST.md'), 'w') as f:
        f.write('# Netlist (generated by tools/gen_schematic.py)\n\n| Net | Pins |\n|---|---|\n')
        for net in sorted(nets, key=natkey):
            f.write(f'| {net} | {" ".join(sorted(nets[net], key=natkey))} |\n')
    with open(os.path.join(ROOT, 'BOM.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Reference', 'Value', 'Footprint', 'Description', 'Rating / part'])
        caps = {c[0]: c[2] for c in D.CAPS}
        for ref in sorted(parts, key=natkey):
            sname, value, _ = parts[ref]
            s = syms[sname]
            w.writerow([ref, value or s.value, D.FP_OVERRIDE.get(ref, s.fp), s.descr, bom_rating(ref, value or s.value, caps.get(ref))])
    print(f'{len(parts)} parts, {len(nets)} nets')

def bom_rating(ref, value, net):
    """what to order beyond the value: voltage and dielectric for the capacitors (10 V or more on
    anything at +5V; the 10u parts lose most of their capacitance at a low rating), tolerance for the
    resistors, the exact part for the rest"""
    if ref.startswith('C'):
        v = {'10u': '10 V X5R', '4.7u': '16 V X5R', '2.2u': '16 V X5R', '1u': '16 V X7R'}.get(value, '16 V X7R')
        return f'{v} {"0402" if "0402" in D.FP_OVERRIDE.get(ref, "") else "0603"} ({net})'
    if ref.startswith('R'):
        return '1 % 0603 0.1 W'
    return {'BT1': 'CR2450 with solder tabs, fit by hand after assembly', 'J2': '1x4 2.54 mm pin header, fit by hand',
            'J1': 'board edge, no part'}.get(ref, value)

main()
