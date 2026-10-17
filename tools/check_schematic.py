#!/usr/bin/env python3
"""Reads hardware/16mb_cd32x.kicad_sch back, independently of the generator, and rebuilds the netlist
the way KiCad connects things: pins, wires, labels and power symbols that share an exact point are one
net; labels and power symbols give the net its name (power symbols are global). Compares the result
with tools/design.py and runs the first checks KiCad's ERC would make.

  python3 tools/check_schematic.py"""
import os, re, sys, math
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

libpart = blocks(s, '(lib_symbols')[0]
lib = {}
for sym in blocks(libpart, '(symbol "'):
    name = re.match(r'\(symbol "([^"]+)"', sym).group(1)
    if ':' not in name:
        continue
    pins = {}
    for typ, x, y, a, num in re.findall(r'\(pin (\w+) \w+\s*\(at ([\d.-]+) ([\d.-]+) (\d+)\)[\s\S]*?\(number "([^"]*)"', sym):
        pins[num] = (float(x), float(y), typ)
    lib[name] = (pins, '(power)' in sym[:200])
body = s.replace(libpart, '')
R = lambda x, y: (round(x, 3), round(y, 3))

parent = {}
def find(a):
    parent.setdefault(a, a)
    while parent[a] != a:
        parent[a] = parent[parent[a]]
        a = parent[a]
    return a
def union(a, b):
    parent[find(a)] = find(b)

errors = []
pins_at = {}      # point -> [(ref, num, type)]
names_at = {}     # point -> set(names)
wires = []
for inst in blocks(body, '(symbol (lib_id'):
    lid = re.search(r'\(lib_id "([^"]+)"\)', inst).group(1)
    X, Y, rot = map(float, re.search(r'\(at ([\d.-]+) ([\d.-]+) ([\d.-]+)\)', inst).groups())
    ref = re.search(r'\(property "Reference" "([^"]+)"', inst).group(1)
    val = re.search(r'\(property "Value" "([^"]+)"', inst).group(1)
    pins, is_power = lib[lid]
    th = math.radians(rot)
    for num, (px, py, typ) in pins.items():
        x = X + px * math.cos(th) - py * math.sin(th)
        y = Y - (px * math.sin(th) + py * math.cos(th))
        pt = R(x, y)
        find(pt)
        if is_power:
            if val != 'PWR_FLAG':
                names_at.setdefault(pt, set()).add(val)
            pins_at.setdefault(pt, []).append((ref, num, 'power_out' if val == 'PWR_FLAG' else 'power_sym'))
        else:
            pins_at.setdefault(pt, []).append((ref, num, typ))
for m in re.finditer(r'\(label "([^"]+)" \(at ([\d.-]+) ([\d.-]+) [\d.]+\)', body):
    pt = R(float(m.group(2)), float(m.group(3)))
    find(pt)
    names_at.setdefault(pt, set()).add(m.group(1))
for m in re.finditer(r'\(wire \(pts \(xy ([\d.-]+) ([\d.-]+)\) \(xy ([\d.-]+) ([\d.-]+)\)\)', body):
    a, b = R(float(m.group(1)), float(m.group(2))), R(float(m.group(3)), float(m.group(4)))
    union(a, b)
    wires.append((a, b))
ncs = set(R(float(x), float(y)) for x, y in re.findall(r'\(no_connect \(at ([\d.-]+) ([\d.-]+)\)', body))

# a pin or label in the middle of a wire is a trap (KiCad needs it at an end or a junction)
for (a, b) in wires:
    for pt in list(pins_at) + list(names_at):
        if pt in (a, b):
            continue
        if a[0] == b[0] == pt[0] and min(a[1], b[1]) < pt[1] < max(a[1], b[1]) or \
           a[1] == b[1] == pt[1] and min(a[0], b[0]) < pt[0] < max(a[0], b[0]):
            errors.append(f'{pt} sits in the middle of a wire {a}-{b}')

groups = {}
for pt in list(parent):
    groups.setdefault(find(pt), set()).add(pt)
nets = {}   # name -> set of 'REF.PIN' (parts only)
types = {}
for root, pts in groups.items():
    names = set().union(*[names_at.get(p, set()) for p in pts])
    members = [m for p in pts for m in pins_at.get(p, [])]
    parts_pins = {f'{r}.{n}' for r, n, t in members if not r.startswith('#')}
    if len(names) > 1:
        errors.append(f'one net with two names {names}: {sorted(parts_pins)}')
    if not names and len(members) == 1 and pts & ncs:
        continue   # a single pin with its no-connect flag
    name = next(iter(names)) if names else f'(unnamed {sorted(parts_pins)})'
    nets.setdefault(name, set()).update(parts_pins)
    types.setdefault(name, []).extend(members)

# every part pin: connected or no-connect
for pt, members in pins_at.items():
    for r, n, t in members:
        if r.startswith('#'):
            continue
        g = groups[find(pt)]
        others = [m for p in g for m in pins_at.get(p, []) if m != (r, n, t)]
        named = any(names_at.get(p) for p in g)
        if not others and not named and pt not in ncs:
            errors.append(f'{r}.{n}: not connected and no no-connect flag')

want = {}
parts = dict(D.PARTS)
parts['J1'] = ('MD_CART_EDGE', None, D.EDGE)
for ref, (_, _, conn) in parts.items():
    for num, net in conn.items():
        want.setdefault(net, set()).add(f'{ref}.{num}')
got = {}
for name, pp in nets.items():
    if name.startswith('(unnamed'):
        match = [n for n, w in want.items() if w == pp]
        if match:
            got[match[0]] = pp
        elif pp:
            errors.append(f'unnamed net {sorted(pp)} matches no design net')
    elif pp or name in want:
        got.setdefault(name, set()).update(pp)
for net in sorted(set(got) | set(want)):
    if got.get(net, set()) != want.get(net, set()):
        errors.append(f'net {net}: schematic {sorted(got.get(net, []))} vs design {sorted(want.get(net, []))}')

for name, members in types.items():
    t = [m[2] for m in members]
    if 'power_in' in t and 'power_out' not in t:
        errors.append(f'net {name}: power inputs but no power output or PWR_FLAG')
    outs = [m for m in members if m[2] in ('output', 'power_out') and not m[0].startswith('#')]
    if len(outs) > 1 and name not in ('+5V', 'GND'):
        errors.append(f'net {name}: more than one output {outs}')

n_pins = sum(len(v) for v in got.values())
print(f'{n_pins} pin connections in {len(got)} nets, {len(wires)} wires, {len(ncs)} no-connects')
if errors:
    print('ERRORS:\n  ' + '\n  '.join(errors))
    sys.exit(1)
print('schematic matches tools/design.py; no electrical problems found')
