#!/usr/bin/env python3
"""Writes the KiCad 9 schematic, the symbol library and the review reports from tools/design.py.

  python3 tools/gen_schematic.py

Outputs (all in hardware/ unless noted):
  16mb_cd32x.kicad_sch   one sheet; every pin carries a net label, unused pins a no-connect flag
  16MB_CD32X.kicad_sym   the project symbols (same as the ones embedded in the schematic)
  ../docs/NETLIST.md     net -> pins, for review against the datasheets
  ../BOM.csv             parts list
The edge connector symbol is MiGeRA's from the v01 project (tools/edge_connector_symbol.sexpr)."""
import os, re, sys, uuid, csv
sys.path.insert(0, os.path.dirname(__file__))
import design as D

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
HW = os.path.join(ROOT, 'hardware')
PROJECT = '16mb_cd32x'
LIB = '16MB_CD32X'
SHEET_UUID = str(uuid.uuid5(uuid.NAMESPACE_URL, 'micronut99/16mb-pcb-cd32x/root'))
_n = [0]

def uid(tag=''):
    _n[0] += 1
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f'16mb-pcb-cd32x/{_n[0]}/{tag}'))

def natkey(s):
    return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', s)]

def overbar(name):
    return '~{' + name[1:] + '}' if re.match(r'^n[A-Z]', name) else name

def fmt(v):
    return ('%.4f' % v).rstrip('0').rstrip('.')

def font(size=1.27, hide=False, justify=None):
    j = f' (justify {justify})' if justify else ''
    h = ' (hide yes)' if hide else ''
    return f'(effects (font (size {size} {size})){j}{h})'

def prop(name, value, x, y, hide=False, justify=None):
    return f'(property "{name}" "{value}" (at {fmt(x)} {fmt(y)} 0) {font(hide=hide, justify=justify)})'

# ---------- symbol geometry ----------
PITCH = 2.54
PLEN = 2.54

class Sym:
    def __init__(self, name, pins, footprint, value, prefix, descr):
        self.name, self.pins, self.fp, self.value, self.prefix, self.descr = name, pins, footprint, value, prefix, descr
        left = sorted([p for p in pins if p[3] == 'L'], key=lambda p: natkey(p[1]))
        right = sorted([p for p in pins if p[3] == 'R'], key=lambda p: (p[2] == 'power_in', natkey(p[1])))
        longest = max([len(p[1]) for p in pins] + [4])
        self.w = max(10.16, round((longest * 2 * 1.0 + 6) / 2.54) * 2.54)
        if len(pins) <= 2:
            self.w = 5.08
        rows = max(len(left), len(right))
        self.h = (rows + 1) * PITCH
        top = (rows - 1) * PITCH / 2
        top = round(top / 1.27) * 1.27
        self.pinpos = {}   # number -> (x, y, angle, side) in library coordinates (y up)
        for i, p in enumerate(left):
            self.pinpos[p[0]] = (-self.w / 2 - PLEN, top - i * PITCH, 0, 'L')
        for i, p in enumerate(right):
            self.pinpos[p[0]] = (self.w / 2 + PLEN, top - i * PITCH, 180, 'R')
        self.top = top + PITCH
        self.bottom = top - rows * PITCH

    def lib_text(self, with_lib_prefix=True):
        nm = f'{LIB}:{self.name}' if with_lib_prefix else self.name
        out = [f'(symbol "{nm}" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes)',
               prop('Reference', self.prefix, 0, self.top + 1.27),
               prop('Value', self.name, 0, self.bottom - 1.27),
               prop('Footprint', self.fp, 0, 0, hide=True),
               prop('Datasheet', '', 0, 0, hide=True),
               prop('Description', self.descr, 0, 0, hide=True),
               f'(symbol "{self.name}_0_1" (rectangle (start {fmt(-self.w / 2)} {fmt(self.top)}) '
               f'(end {fmt(self.w / 2)} {fmt(self.bottom)}) (stroke (width 0.254) (type default)) (fill (type background))))',
               f'(symbol "{self.name}_1_1"']
        for num, name, typ, side in self.pins:
            x, y, a, _ = self.pinpos[num]
            out.append(f'(pin {typ} line (at {fmt(x)} {fmt(y)} {a}) (length {PLEN}) '
                       f'(name "{overbar(name)}" {font()}) (number "{num}" {font()}))')
        out.append(')')
        out.append('(embedded_fonts no))')
        return '\n'.join(out)

class EdgeSym:
    """the v01 edge connector symbol, renamed into this project's library"""
    def __init__(self):
        txt = open(os.path.join(os.path.dirname(__file__), 'edge_connector_symbol.sexpr')).read()
        txt = txt.replace('MegaDriveCart:smd_cart_connector_edge', f'{LIB}:MD_CART_EDGE')
        txt = txt.replace('"smd_cart_connector_edge_', '"MD_CART_EDGE_')
        txt = re.sub(r'\(property "Footprint" "[^"]*"', '(property "Footprint" "MegaDriveCart:md_cart_edge_conn"', txt)
        self.text = txt
        self.name = 'MD_CART_EDGE'
        self.prefix = 'J'
        self.fp = 'MegaDriveCart:md_cart_edge_conn'
        self.value = 'MD cart edge'
        self.pinpos = {}
        for typ, x, y, a, name, num in re.findall(r'\(pin (\w+) \w+\s*\(at ([\d.-]+) ([\d.-]+) (\d+)\)[\s\S]*?\(name "([^"]*)"[\s\S]*?\(number "([^"]*)"', txt):
            self.pinpos[num] = (float(x), float(y), int(a), 'L' if int(a) == 0 else 'R')
        ys = [p[1] for p in self.pinpos.values()]
        self.top, self.bottom = max(ys) + 5, min(ys) - 5
        self.h = self.top - self.bottom
        self.w = 33.02

    def lib_text(self, with_lib_prefix=True):
        if with_lib_prefix:
            return self.text
        return self.text.replace(f'"{LIB}:MD_CART_EDGE"', '"MD_CART_EDGE"', 1)

PWR_FLAG_LIB = '''(symbol "power:PWR_FLAG" (power) (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes)) (exclude_from_sim no) (in_bom yes) (on_board yes)
(property "Reference" "#FLG" (at 0 1.905 0) (effects (font (size 1.27 1.27)) (hide yes)))
(property "Value" "PWR_FLAG" (at 0 3.81 0) (effects (font (size 1.27 1.27))))
(property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
(property "Datasheet" "~" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
(property "Description" "Special symbol for telling ERC where power comes from" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
(symbol "PWR_FLAG_0_0" (pin power_out line (at 0 0 90) (length 0) (name "~" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27))))))
(symbol "PWR_FLAG_0_1" (polyline (pts (xy 0 0) (xy 0 1.27) (xy -1.016 1.905) (xy 0 2.54) (xy 1.016 1.905) (xy 0 1.27)) (stroke (width 0) (type default)) (fill (type none))))
(embedded_fonts no))'''

def main():
    syms = {n: Sym(n, *v) for n, v in D.SYMBOLS.items()}
    syms['MD_CART_EDGE'] = EdgeSym()
    parts = dict(D.PARTS)
    parts['J1'] = ('MD_CART_EDGE', None, dict(D.EDGE))

    # ---- placement: big parts in columns, small parts in a grid below
    order_big = ['J1', 'U3', 'U4', 'U5', 'U1', 'U2', 'U6', 'U7', 'U8', 'U9', 'BT1', 'SW1', 'J2']
    pos = {}
    x, y, colw = 40.64, 30.48, 0
    for ref in order_big:
        s = syms[parts[ref][0]]
        if y + s.h > 380:
            x += colw + 50.8
            y, colw = 30.48, 0
        pos[ref] = (round(x / 2.54) * 2.54, round((y + s.top) / 2.54) * 2.54)
        y += s.h + 20.32
        colw = max(colw, s.w)
    small = [r for r in parts if r not in pos]
    small.sort(key=natkey)
    sx0 = x + colw + 50.8
    for i, ref in enumerate(small):
        cx = sx0 + (i % 4) * 40.64
        cy = 30.48 + (i // 4) * 15.24
        pos[ref] = (round(cx / 2.54) * 2.54, round(cy / 2.54) * 2.54)

    used_syms = sorted(set(p[0] for p in parts.values()))
    lib_block = '\n'.join(syms[s].lib_text() for s in used_syms) + '\n' + PWR_FLAG_LIB

    items = []
    nets = {}
    for ref in sorted(parts, key=natkey):
        sname, value, conn = parts[ref]
        s = syms[sname]
        X, Y = pos[ref]
        val = value or s.value
        pins_txt = ' '.join(f'(pin "{num}" (uuid "{uid(ref + num)}"))' for num in s.pinpos)
        items.append(
            f'(symbol (lib_id "{LIB}:{sname}") (at {fmt(X)} {fmt(Y)} 0) (unit 1) (exclude_from_sim no) (in_bom yes) '
            f'(on_board yes) (dnp no) (uuid "{uid(ref)}")\n'
            f'{prop("Reference", ref, X, Y - s.top - 1.27)}\n{prop("Value", val, X, Y - s.bottom + 1.27)}\n'
            f'{prop("Footprint", s.fp, X, Y, hide=True)}\n{prop("Datasheet", "", X, Y, hide=True)}\n'
            f'{prop("Description", "", X, Y, hide=True)}\n{pins_txt}\n'
            f'(instances (project "{PROJECT}" (path "/{SHEET_UUID}" (reference "{ref}") (unit 1)))))')
        for num, (px, py, a, side) in s.pinpos.items():
            ex, ey = X + px, Y - py
            net = conn.get(num)
            if net is None:
                items.append(f'(no_connect (at {fmt(ex)} {fmt(ey)}) (uuid "{uid("nc" + ref + num)}"))')
                continue
            nets.setdefault(net, []).append(f'{ref}.{num}')
            if side == 'L':
                items.append(f'(label "{net}" (at {fmt(ex)} {fmt(ey)} 180) {font(justify="right bottom")} (uuid "{uid("l" + ref + num)}"))')
            else:
                items.append(f'(label "{net}" (at {fmt(ex)} {fmt(ey)} 0) {font(justify="left bottom")} (uuid "{uid("l" + ref + num)}"))')
    # PWR_FLAGs
    fx = sx0
    fy = 30.48 + (len(small) // 4 + 2) * 15.24
    for i, net in enumerate(D.PWR_FLAGS):
        X, Y = round((fx + i * 20.32) / 2.54) * 2.54, round(fy / 2.54) * 2.54
        ref = f'#FLG0{i + 1}'
        items.append(
            f'(symbol (lib_id "power:PWR_FLAG") (at {fmt(X)} {fmt(Y)} 0) (unit 1) (exclude_from_sim no) (in_bom yes) '
            f'(on_board yes) (dnp no) (uuid "{uid(ref)}")\n{prop("Reference", ref, X, Y - 1.905, hide=True)}\n'
            f'{prop("Value", "PWR_FLAG", X, Y - 3.81)}\n{prop("Footprint", "", X, Y, hide=True)}\n'
            f'{prop("Datasheet", "~", X, Y, hide=True)}\n{prop("Description", "", X, Y, hide=True)}\n'
            f'(pin "1" (uuid "{uid(ref + "p")}"))\n'
            f'(instances (project "{PROJECT}" (path "/{SHEET_UUID}" (reference "{ref}") (unit 1)))))')
        items.append(f'(label "{net}" (at {fmt(X)} {fmt(Y)} 0) {font(justify="left bottom")} (uuid "{uid("lf" + net)}"))')
        nets.setdefault(net, []).append(f'{ref}.1')

    title = ('(title_block (title "16MB SRAM cart for Sega CD32X / Mega Drive") (rev "0.1")\n'
             '(comment 1 "Based on Mega RAM-Cart 4MB by MiGeRA (aka Th.K), CERN OHL v1.2; remixed by MicroNut99")\n'
             '(comment 2 "Generated by tools/gen_schematic.py from tools/design.py - edit design.py, not this file")\n'
             '(comment 3 "UNROUTED DRAFT - check against the datasheets before ordering"))')
    sch = (f'(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") (uuid "{SHEET_UUID}")\n'
           f'(paper "A2")\n{title}\n(lib_symbols\n{lib_block}\n)\n' + '\n'.join(items) +
           '\n(sheet_instances (path "/" (page "1")))\n(embedded_fonts no)\n)\n')
    open(os.path.join(HW, f'{PROJECT}.kicad_sch'), 'w').write(sch)

    lib = ('(kicad_symbol_lib (version 20241209) (generator "kicad_symbol_editor") (generator_version "9.0")\n' +
           '\n'.join(syms[s].lib_text(with_lib_prefix=False) for s in used_syms) + '\n)\n')
    open(os.path.join(HW, f'{LIB}.kicad_sym'), 'w').write(lib)

    # ---- reports and checks
    problems = []
    for net, pins in nets.items():
        if len(pins) < 2:
            problems.append(f'net {net} has only {pins}')
    for ref, (sname, _, conn) in parts.items():
        for num in conn:
            if num not in syms[sname].pinpos:
                problems.append(f'{ref}: pin {num} does not exist on {sname}')
    with open(os.path.join(ROOT, 'docs', 'NETLIST.md'), 'w') as f:
        f.write('# Netlist (generated by tools/gen_schematic.py)\n\n| Net | Pins |\n|---|---|\n')
        for net in sorted(nets, key=natkey):
            f.write(f'| {net} | {" ".join(sorted(nets[net], key=natkey))} |\n')
    with open(os.path.join(ROOT, 'BOM.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Reference', 'Value', 'Footprint', 'Description'])
        for ref in sorted(parts, key=natkey):
            sname, value, _ = parts[ref]
            s = syms[sname]
            w.writerow([ref, value or s.value, s.fp, getattr(s, 'descr', 'cart edge (v01)')])
    print(f'{len(parts)} parts, {len(nets)} nets')
    if problems:
        print('PROBLEMS:\n  ' + '\n  '.join(problems))
        sys.exit(1)

main()
