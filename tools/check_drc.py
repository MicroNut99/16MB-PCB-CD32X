#!/usr/bin/env python3
"""A design-rule check of hardware/16mb_cd32x.kicad_pcb, written because KiCad isn't available here.
Checks copper clearance between different nets on F.Cu, In2.Cu and B.Cu (pads, tracks, vias, the
mounting holes' copper rings), using the net-class clearances from the .kicad_pro (the larger of the
two nets' classes); other-net copper to every drill (min_hole_clearance); drill-to-drill spacing;
and copper to the board edge including the rounded corners (the cart fingers excepted).
The In1.Cu GND plane and the In2.Cu +3V3 zone are left out: KiCad cuts them around everything when
they're filled. Run KiCad's own DRC as well once the zones are filled.

  python3 tools/check_drc.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbtext, re, sys, math, json
from collections import defaultdict
sys.path.insert(0, os.path.dirname(__file__))
from autoroute import read_board, blocks, seg_dist, OUTLINE   # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
s = pcbtext.read(os.path.join(ROOT, 'hardware', '16mb_cd32x.kicad_pcb'))
pro = json.load(open(os.path.join(ROOT, 'hardware', '16mb_cd32x.kicad_pro')))
cls = {c['name']: c for c in pro['net_settings']['classes']}
pat = {p['pattern']: p['netclass'] for p in pro['net_settings']['netclass_patterns']}
clear = lambda net: cls[pat.get(net, 'Default')]['clearance']
LAYERS = ['F.Cu', 'In2.Cu', 'B.Cu']
HOLE_CLR, EDGE_CLR, DRILL_GAP = 0.254, 0.5, 0.25   # 0.254: JLCPCB's copper-to-hole minimum (rev 0.5 review)   # as in the .kicad_pro (and v01)

# items: (kind, net, layer, geometry). Capsule = ('c', ax, ay, bx, by, r); box = ('b', x1, y1, x2, y2)
items = []
holes = []   # (x, y, r, what, net)
for c in read_board(s):
    for p in c['pads']:
        what = f'{c["ref"]}.{p["num"]}'
        if p['drill']:
            holes.append((p['x'], p['y'], p['drill'] / 2, what, p['net']))
        if not p['layers']:
            continue   # (a mounting hole's NPTH pad has an 8 mm copper ring on every layer: it's kept, no net)
        if p['shape'] == 'circle' or (p['shape'] == 'oval' and abs(p['w'] - p['h']) < 1e-6):
            g = ('c', p['x'], p['y'], p['x'], p['y'], p['w'] / 2)
        elif p['shape'] == 'oval':
            d = min(p['w'], p['h']) / 2
            ex, ey = (p['w'] / 2 - d, 0) if p['w'] > p['h'] else (0, p['h'] / 2 - d)
            g = ('c', p['x'] - ex, p['y'] - ey, p['x'] + ex, p['y'] + ey, d)
        else:
            g = ('b', p['x'] - p['w'] / 2, p['y'] - p['h'] / 2, p['x'] + p['w'] / 2, p['y'] + p['h'] / 2)
        for l in p['layers']:
            if l in LAYERS:
                items.append((what, p['net'], l, g))
netname = {m.group(1): m.group(2) for m in re.finditer(r'^\t\(net (\d+) "([^"]*)"\)', s, re.M)}
for m in re.finditer(r'\(segment \(start ([\d.-]+) ([\d.-]+)\) \(end ([\d.-]+) ([\d.-]+)\) \(width ([\d.]+)\) \(layer "([^"]+)"\) \(net (\d+)\)', s):
    ax, ay, bx, by, w = map(float, m.groups()[:5])
    items.append(('track', netname[m.group(7)], m.group(6), ('c', ax, ay, bx, by, w / 2)))
for m in re.finditer(r'\(via \(at ([\d.-]+) ([\d.-]+)\) \(size ([\d.]+)\) \(drill ([\d.]+)\) \(layers [^)]*\) \(net (\d+)\)', s):
    x, y, d, dr = map(float, m.groups()[:4])
    net = netname[m.group(5)]
    holes.append((x, y, dr / 2, f'via {net} ({x:.2f}, {y:.2f})', net))
    for l in LAYERS:
        items.append(('via', net, l, ('c', x, y, x, y, d / 2)))

def edge_gap(x1, y1, x2, y2):
    """distance from a bounding box to the outline: straight sides, plus the two rounded top corners
    (top-left r 4 about (67.68, 140.01), top-right r 5 about (142.48, 141.01), from Edge.Cuts)"""
    gap = min(x1 - OUTLINE[0], OUTLINE[2] - x2, y1 - OUTLINE[1], OUTLINE[3] - y2)
    for cx, cy, r, sx, sy in ((67.680827, 140.013838, 4.0, -1, -1), (142.480827, 141.013838, 5.0, 1, -1)):
        px, py = (x1 if sx < 0 else x2), y1          # the box corner facing that board corner
        if (px - cx) * sx > 0 and (py - cy) * sy > 0:
            gap = min(gap, r - math.hypot(px - cx, py - cy))
    return gap

def box_seg(b, ax, ay, bx, by):
    x1, y1, x2, y2 = b[1:]
    inside = lambda x, y: x1 <= x <= x2 and y1 <= y <= y2
    if inside(ax, ay) or inside(bx, by):
        return 0.0
    edges = [(x1, y1, x2, y1), (x2, y1, x2, y2), (x2, y2, x1, y2), (x1, y2, x1, y1)]
    return min(seg_seg(ax, ay, bx, by, *e) for e in edges)

def seg_seg(ax, ay, bx, by, cx, cy, dx, dy):
    def ccw(px, py, qx, qy, rx, ry):
        return (qx - px) * (ry - py) - (qy - py) * (rx - px)
    d1, d2 = ccw(ax, ay, bx, by, cx, cy), ccw(ax, ay, bx, by, dx, dy)
    d3, d4 = ccw(cx, cy, dx, dy, ax, ay), ccw(cx, cy, dx, dy, bx, by)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and d1 * d2 != 0:
        return 0.0
    return min(seg_dist(ax, ay, cx, cy, dx, dy), seg_dist(bx, by, cx, cy, dx, dy),
               seg_dist(cx, cy, ax, ay, bx, by), seg_dist(dx, dy, ax, ay, bx, by))

def dist(g, h):
    if g[0] == 'c' and h[0] == 'c':
        return seg_seg(*g[1:5], *h[1:5]) - g[5] - h[5]
    if g[0] == 'b' and h[0] == 'b':
        dx = max(g[1] - h[3], h[1] - g[3], 0)
        dy = max(g[2] - h[4], h[2] - g[4], 0)
        return math.hypot(dx, dy)
    if g[0] == 'b':
        g, h = h, g
    return box_seg(h, *g[1:5]) - g[5]

def bbox(g):
    if g[0] == 'c':
        return min(g[1], g[3]) - g[5], min(g[2], g[4]) - g[5], max(g[1], g[3]) + g[5], max(g[2], g[4]) + g[5]
    return g[1:]

errors = []
CELL = 1.0
for layer in LAYERS:
    grid = defaultdict(list)
    L = [it for it in items if it[2] == layer]
    for i, it in enumerate(L):
        x1, y1, x2, y2 = bbox(it[3])
        for gx in range(int((x1 - 0.2) // CELL), int((x2 + 0.2) // CELL) + 1):
            for gy in range(int((y1 - 0.2) // CELL), int((y2 + 0.2) // CELL) + 1):
                grid[(gx, gy)].append(i)
    seen = set()
    for cell in grid.values():
        for a in range(len(cell)):
            for b in range(a + 1, len(cell)):
                i, j = cell[a], cell[b]
                if (i, j) in seen:
                    continue
                seen.add((i, j))
                A, B = L[i], L[j]
                if A[1] is not None and A[1] == B[1]:
                    continue
                need = max(clear(A[1]), clear(B[1]))
                d = dist(A[3], B[3])
                if d < need - 1e-4:
                    errors.append(f'{layer}: {A[0]} ({A[1]}) to {B[0]} ({B[1]}) {d:.3f} mm < {need} '
                                  f'near ({(bbox(A[3])[0] + bbox(A[3])[2]) / 2:.2f}, {(bbox(A[3])[1] + bbox(A[3])[3]) / 2:.2f})')
    for it in L:
        x1, y1, x2, y2 = bbox(it[3])
        if not it[0].startswith('J1.') and edge_gap(x1, y1, x2, y2) < EDGE_CLR - 1e-4:
            errors.append(f'{layer}: {it[0]} ({it[1]}) closer than {EDGE_CLR} mm to the board edge near ({(x1 + x2) / 2:.2f}, {(y1 + y2) / 2:.2f})')
    # copper to drill: other-net copper at least HOLE_CLR from the edge of every drill (min_hole_clearance)
    for hx, hy, hr, what, hnet in holes:
        for gx in range(int((hx - hr - 0.5) // CELL), int((hx + hr + 0.5) // CELL) + 1):
            for gy in range(int((hy - hr - 0.5) // CELL), int((hy + hr + 0.5) // CELL) + 1):
                for i in grid.get((gx, gy), ()):
                    A = L[i]
                    if A[0] == what or (hnet is not None and A[1] == hnet):
                        continue
                    if A[0] == 'via' and abs((bbox(A[3])[0] + bbox(A[3])[2]) / 2 - hx) < 1e-4 and abs((bbox(A[3])[1] + bbox(A[3])[3]) / 2 - hy) < 1e-4:
                        continue   # the via's own copper
                    d = dist(A[3], ('c', hx, hy, hx, hy, hr))
                    if d < HOLE_CLR - 1e-4:
                        errors.append(f'{layer}: {A[0]} ({A[1]}) {d:.3f} mm from the drill of {what} < {HOLE_CLR}')
for i, a in enumerate(holes):
    for b in holes[i + 1:]:
        if (round(a[0], 4), round(a[1], 4)) == (round(b[0], 4), round(b[1], 4)):
            continue
        if math.hypot(a[0] - b[0], a[1] - b[1]) - a[2] - b[2] < DRILL_GAP:
            errors.append(f'drills {a[3]} and {b[3]} closer than {DRILL_GAP} mm')
errors = list(dict.fromkeys(errors))   # a pair can be seen from several grid cells

print(f'{len(items)} copper items, {len(holes)} drills')
if errors:
    print(f'{len(errors)} DRC errors:\n  ' + '\n  '.join(errors[:80]))
    sys.exit(1)
print('no clearance, drill or edge errors')
