#!/usr/bin/env python3
"""Connectivity of the routed board: for every net, are all its pads joined by tracks, vias and (for
GND) the inner plane? Also flags loose track ends, vias that join nothing, and copper in the\nfinger strip. Prints the nets that are still split, like KiCad's 'unrouted' count.

  python3 tools/check_routing.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbtext, re, sys, math
sys.path.insert(0, os.path.dirname(__file__))
from autoroute import read_board, PLANES  # noqa: E402  (autoroute only runs main() as a script)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
s = pcbtext.read(os.path.join(ROOT, 'hardware', '16mb_cd32x.kicad_pcb'))
comps = read_board(s)
names = {m.group(1): m.group(2) for m in re.finditer(r'^\t\(net (\d+) "([^"]*)"\)', s, re.M)}
segs = [(names[m.group(7)], m.group(6), float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4)), float(m.group(5)))
        for m in re.finditer(r'\(segment \(start ([\d.-]+) ([\d.-]+)\) \(end ([\d.-]+) ([\d.-]+)\) \(width ([\d.]+)\) \(layer "([^"]+)"\) \(net (\d+)\)', s)]
vias = [(names[m.group(3)], float(m.group(1)), float(m.group(2)))
        for m in re.finditer(r'\(via \(at ([\d.-]+) ([\d.-]+)\) \(size [\d.]+\) \(drill [\d.]+\) \(layers [^)]*\) \(net (\d+)\)', s)]
parent = {}
def find(a):
    parent.setdefault(a, a)
    while parent[a] != a:
        parent[a] = parent[parent[a]]
        a = parent[a]
    return a
def union(a, b):
    parent[find(a)] = find(b)
E = 0.02
def near(x1, y1, x2, y2, tol=E):
    return abs(x1 - x2) <= tol and abs(y1 - y2) <= tol
def on_seg(px, py, x1, y1, x2, y2, tol=E):
    dx, dy = x2 - x1, y2 - y1
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / L))
    return math.hypot(x1 + t * dx - px, y1 + t * dy - py) <= tol
pads = {}
for c in comps:
    for i, p in enumerate(c['pads']):
        if p['net']:
            pads.setdefault(p['net'], []).append((f'{c["ref"]}.{p["num"]}', p))
problems = []
for net in sorted(pads):
    items = []
    for name, p in pads[net]:
        items.append(('pad', name, p))
        find(name)
    nsegs = [g for g in segs if g[0] == net]
    nvias = [v for v in vias if v[0] == net]
    for k, g in enumerate(nsegs):
        find(('s', k))
    for k, v in enumerate(nvias):
        find(('v', k))
    if net in PLANES:
        find('PLANE')
    def on_pad(p, x, y, layer, w=0):
        return layer in p['layers'] and abs(x - p['x']) <= p['w'] / 2 + w / 2 + E and abs(y - p['y']) <= p['h'] / 2 + w / 2 + E
    for k, (_, layer, x1, y1, x2, y2, w) in enumerate(nsegs):
        for name, p in pads[net]:
            if on_pad(p, x1, y1, layer) or on_pad(p, x2, y2, layer):
                union(('s', k), name)
        for j in range(len(nsegs)):
            if j == k:
                continue
            _, l2, a1, b1, a2, b2, _ = nsegs[j]
            if l2 == layer and (on_seg(x1, y1, a1, b1, a2, b2) or on_seg(x2, y2, a1, b1, a2, b2)):
                union(('s', k), ('s', j))
        for j, (_, vx, vy) in enumerate(nvias):
            if on_seg(vx, vy, x1, y1, x2, y2):
                union(('s', k), ('v', j))
    for j, (_, vx, vy) in enumerate(nvias):
        if net in PLANES:
            union(('v', j), 'PLANE')
        for name, p in pads[net]:
            if abs(vx - p['x']) <= p['w'] / 2 + E and abs(vy - p['y']) <= p['h'] / 2 + E:
                union(('v', j), name)
    if net in PLANES:
        for name, p in pads[net]:
            if p['typ'] == 'thru_hole':
                union(name, 'PLANE')
    groups = {}
    for name, p in pads[net]:
        groups.setdefault(find(name), []).append(name)
    if len(groups) > 1:
        problems.append((net, sorted(groups.values(), key=len)))
# loose ends: a track end that touches nothing of its own net, or a via that joins fewer than two
# things (a GND via is fine with one: it lands on the plane)
loose = []
for net in sorted(pads):
    nsegs = [g for g in segs if g[0] == net]
    nvias = [v for v in vias if v[0] == net]
    for k, (_, layer, x1, y1, x2, y2, w) in enumerate(nsegs):
        for (x, y) in ((x1, y1), (x2, y2)):
            hit = any(layer in p['layers'] and abs(x - p['x']) <= p['w'] / 2 + E and abs(y - p['y']) <= p['h'] / 2 + E
                      for _, p in pads[net])
            hit = hit or any(near(x, y, vx, vy, 0.05) for _, vx, vy in nvias)
            hit = hit or any(j != k and l2 == layer and on_seg(x, y, a1, b1, a2, b2)
                             for j, (_, l2, a1, b1, a2, b2, _) in enumerate(nsegs))
            if not hit:
                loose.append(f'{net}: track end on {layer} at ({x:.3f}, {y:.3f})')
    for _, vx, vy in nvias:
        n = sum(1 for (_, l, x1, y1, x2, y2, _) in nsegs if on_seg(vx, vy, x1, y1, x2, y2, 0.05))
        n += sum(1 for _, p in pads[net] if abs(vx - p['x']) <= p['w'] / 2 + E and abs(vy - p['y']) <= p['h'] / 2 + E)
        if n < (1 if net in PLANES else 2):
            loose.append(f'{net}: via at ({vx:.3f}, {vy:.3f}) joins {n} item(s)')
# the cart edge: no via in the finger strip, no track below the top of the fingers except on a finger
ftop = min(p['y'] - p['h'] / 2 for c in comps if c['ref'] == 'J1' for p in c['pads'])
fingers = [p for c in comps if c['ref'] == 'J1' for p in c['pads']]
for net, vx, vy in vias:
    if vy > 177.6 - 0.225:
        loose.append(f'{net}: via at ({vx:.3f}, {vy:.3f}) in the finger strip')
for net, layer, x1, y1, x2, y2, w in segs:
    for (x, y) in ((x1, y1), (x2, y2)):
        if y > ftop + 0.3 and not any(layer in p['layers'] and abs(x - p['x']) <= p['w'] / 2 for p in fingers):
            loose.append(f'{net}: track on {layer} between the fingers at ({x:.3f}, {y:.3f})')
total = sum(len(g) - 1 for _, g in problems)
print(f'{len(pads)} nets, {len(segs)} segments, {len(vias)} vias; {total} unrouted connections in {len(problems)} nets')
for net, g in problems:
    print(f'  {net}: ' + ' | '.join(' '.join(x) for x in g))
print(f'{len(loose)} loose ends or edge-strip problems')
for x in loose[:60]:
    print('  ' + x)
sys.exit(1 if problems or loose else 0)
