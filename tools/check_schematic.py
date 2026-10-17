#!/usr/bin/env python3
"""Reads hardware/16mb_cd32x.kicad_sch back (independently of the generator) and rebuilds the netlist
the way KiCad does: a pin belongs to the net whose label sits exactly on the pin's end point.
Compares it with tools/design.py and runs simple electrical checks.

  python3 tools/check_schematic.py"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import design as D

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
s = open(os.path.join(ROOT, 'hardware', '16mb_cd32x.kicad_sch')).read()

def blocks(text, tag):
    out, i = [], 0
    while True:
        j = text.find(tag, i)
        if j < 0:
            return out
        d, k, ins = 0, j, False
        while True:
            c = text[k]
            if ins:
                if c == '"' and text[k - 1] != '\\':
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
        out.append(text[j:k + 1])
        i = k + 1

libpart = s[s.find('(lib_symbols'):]
libpart = blocks(libpart, '(lib_symbols')[0]
lib = {}
for sym in blocks(libpart, '(symbol "'):
    name = re.match(r'\(symbol "([^"]+)"', sym).group(1)
    if ':' not in name:
        continue
    pins = {}
    for typ, x, y, a, num in re.findall(r'\(pin (\w+) \w+\s*\(at ([\d.-]+) ([\d.-]+) (\d+)\)[\s\S]*?\(number "([^"]*)"', sym):
        pins[num] = (float(x), float(y), typ)
    lib[name] = pins

body = s.replace(libpart, '')
labels = {}
for x, y, net in [(m.group(2), m.group(3), m.group(1)) for m in re.finditer(r'\(label "([^"]+)" \(at ([\d.-]+) ([\d.-]+) \d+\)', body)]:
    labels.setdefault((round(float(x), 3), round(float(y), 3)), set()).add(net)
ncs = set((round(float(x), 3), round(float(y), 3)) for x, y in re.findall(r'\(no_connect \(at ([\d.-]+) ([\d.-]+)\)', body))

got, types, errors = {}, {}, []
for inst in blocks(body, '(symbol (lib_id'):
    lid = re.search(r'\(lib_id "([^"]+)"\)', inst).group(1)
    X, Y = map(float, re.search(r'\(at ([\d.-]+) ([\d.-]+) 0\)', inst).groups())
    ref = re.search(r'\(property "Reference" "([^"]+)"', inst).group(1)
    for num, (px, py, typ) in lib[lid].items():
        pt = (round(X + px, 3), round(Y - py, 3))
        nets = labels.get(pt, set())
        if len(nets) > 1:
            errors.append(f'{ref}.{num}: two labels {nets}')
        if nets:
            net = next(iter(nets))
            got.setdefault(net, set()).add(f'{ref}.{num}')
            types.setdefault(net, []).append((ref, num, typ))
        elif pt not in ncs:
            errors.append(f'{ref}.{num}: neither a label nor a no-connect at {pt}')

# expected from design.py
want = {}
parts = dict(D.PARTS)
parts['J1'] = ('MD_CART_EDGE', None, D.EDGE)
for ref, (_, _, conn) in parts.items():
    for num, net in conn.items():
        want.setdefault(net, set()).add(f'{ref}.{num}')
for i, net in enumerate(D.PWR_FLAGS):
    want.setdefault(net, set()).add(f'#FLG0{i + 1}.1')
if got != want:
    for net in sorted(set(got) | set(want)):
        if got.get(net) != want.get(net):
            errors.append(f'net {net}: schematic {sorted(got.get(net, []))} vs design {sorted(want.get(net, []))}')

# electrical checks (what the KiCad ERC would complain about first)
for net, pins in types.items():
    t = [p[2] for p in pins]
    drivers = [p for p in pins if p[2] in ('output', 'power_out', 'bidirectional', 'tri_state', 'passive')]
    if 'power_in' in t and not any(p[2] == 'power_out' for p in pins):
        errors.append(f'net {net}: power inputs but no power output / PWR_FLAG')
    if t.count('output') + t.count('power_out') > 1 and net not in ('+5V', 'GND'):
        errors.append(f'net {net}: more than one output {[p for p in pins if p[2] in ("output", "power_out")]}')
    if 'input' in t and not drivers:
        errors.append(f'net {net}: inputs only, nothing drives it')

print(f'{sum(len(v) for v in got.values())} pin connections in {len(got)} nets, {len(ncs)} no-connects')
if errors:
    print('ERRORS:\n  ' + '\n  '.join(errors))
    sys.exit(1)
print('schematic matches tools/design.py; no electrical problems found')
