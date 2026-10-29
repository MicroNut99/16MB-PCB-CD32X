#!/usr/bin/env python3
"""Checks hardware/16mb_cd32x.kicad_pcb before routing: every pad's net against tools/design.py, every
footprint inside the outline, clear of the mounting holes and the edge-connector strip, and no two
courtyards overlapping on the same side. With --png FILE also draws the top and bottom placement.

  python3 tools/check_pcb.py [--png placement.png]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbtext, re, sys, math
sys.path.insert(0, os.path.dirname(__file__))
import design as D

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
s = pcbtext.read(os.path.join(ROOT, 'hardware', '16mb_cd32x.kicad_pcb'))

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

def xf(X, Y, rot, x, y):
    t = math.radians(rot)
    return X + x * math.cos(t) + y * math.sin(t), Y - x * math.sin(t) + y * math.cos(t)

fps = []
for b in blocks(s, '(footprint "'):
    side = 'B' if re.search(r'\(layer "B.Cu"\)', b[:300]) else 'F'
    at = re.search(r'\(at ([\d.-]+) ([\d.-]+)(?: ([\d.-]+))?\)', b)
    X, Y, rot = float(at.group(1)), float(at.group(2)), float(at.group(3) or 0)
    ref = re.search(r'\(property "Reference" "([^"]+)"', b).group(1)
    crt, circ = [], None
    for m in re.finditer(r'\(fp_(?:line|rect) \(start ([\d.-]+) ([\d.-]+)\) \(end ([\d.-]+) ([\d.-]+)\)[^\n]*?\(layer "([FB]).CrtYd"\)', b):
        crt += [xf(X, Y, rot, float(m.group(1)), float(m.group(2))), xf(X, Y, rot, float(m.group(3)), float(m.group(4)))]
    for m in re.finditer(r'\(fp_arc \(start ([\d.-]+) ([\d.-]+)\) \(mid ([\d.-]+) ([\d.-]+)\) \(end ([\d.-]+) ([\d.-]+)\)[^\n]*?\(layer "([FB]).CrtYd"\)', b):
        for k in (1, 3, 5):
            crt.append(xf(X, Y, rot, float(m.group(k)), float(m.group(k + 1))))
    for m in re.finditer(r'\(fp_circle \(center ([\d.-]+) ([\d.-]+)\) \(end ([\d.-]+) ([\d.-]+)\)[^\n]*?\(layer "([FB]).CrtYd"\)', b):
        cx, cy, ex, ey = map(float, m.groups()[:4])
        r = math.hypot(ex - cx, ey - cy)
        crt += [xf(X, Y, rot, cx - r, cy - r), xf(X, Y, rot, cx + r, cy + r)]
        circ = (*xf(X, Y, rot, cx, cy), r)   # a round courtyard (BT1): overlaps are tested against the circle
    pads = []
    for p in blocks(b, '(pad "'):
        num = re.match(r'\(pad "([^"]*)" (\w+)', p)
        a = re.search(r'\(at ([\d.-]+) ([\d.-]+)', p)
        sz = re.search(r'\(size ([\d.]+) ([\d.]+)\)', p)
        n = re.search(r'\(net \d+ "([^"]*)"\)', p)
        px, py = xf(X, Y, rot, float(a.group(1)), float(a.group(2)))
        lay = re.search(r'\(layers ([^)]*)\)', p).group(1)
        pside = ('F' if '"F.Cu"' in lay or '*.Cu' in lay else '') + ('B' if '"B.Cu"' in lay or '*.Cu' in lay else '') + \
            ('I' if '*.Cu' in lay else '')
        pads.append((num.group(1), num.group(2), px, py, float(sz.group(1)), float(sz.group(2)), n.group(1) if n else None, pside))
    fps.append(dict(ref=ref, side=side, X=X, Y=Y, rot=rot, crt=crt, pads=pads, circ=circ))

errors = []
parts = dict(D.PARTS)
parts['J1'] = ('MD_CART_EDGE', None, D.EDGE)
for fp in fps:
    if fp['ref'].startswith('DRL'):
        continue
    conn = parts[fp['ref']][2]
    for num, typ, *_r, net, _side in fp['pads']:
        if conn.get(num) != net:
            errors.append(f'{fp["ref"]} pad {num}: board net {net}, design {conn.get(num)}')

OUT = (63.68, 136.01, 147.48, 185.01)
HOLES = [(70.580827, 149.513838), (140.580827, 149.513838)]
EDGE_TOP = 177.6   # the cart-edge pads start below this line
boxes, circles = {}, {}
for fp in fps:
    if fp['ref'].startswith('DRL') or fp['ref'] == 'J1':
        continue
    if not fp['crt']:
        errors.append(f'{fp["ref"]}: no courtyard')
        continue
    xs, ys = [p[0] for p in fp['crt']], [p[1] for p in fp['crt']]
    bx = (min(xs), min(ys), max(xs), max(ys))
    boxes[fp['ref']] = (fp['side'], bx)
    if fp['circ']:
        circles[fp['ref']] = fp['circ']
    if bx[0] < OUT[0] + 0.3 or bx[2] > OUT[2] - 0.3 or bx[1] < OUT[1] + 0.3 or bx[3] > EDGE_TOP:
        errors.append(f'{fp["ref"]}: courtyard {tuple(round(v, 2) for v in bx)} outside the usable area')
    for hx, hy in HOLES:
        nx, ny = min(max(hx, bx[0]), bx[2]), min(max(hy, bx[1]), bx[3])
        if math.hypot(nx - hx, ny - hy) < 4.0:
            errors.append(f'{fp["ref"]}: too close to the mounting hole at ({hx:.1f}, {hy:.1f})')
refs = sorted(boxes)
for i, a in enumerate(refs):
    for b in refs[i + 1:]:
        (sa, A), (sb, B) = boxes[a], boxes[b]
        if sa == sb and A[0] < B[2] and B[0] < A[2] and A[1] < B[3] and B[1] < A[3]:
            for c, box in ((a, B), (b, A)):
                if c in circles:   # round courtyard: the circle (with its pad boxes inside the box) against the other box
                    cx, cy, r = circles[c]
                    nx, ny = min(max(cx, box[0]), box[2]), min(max(cy, box[1]), box[3])
                    pads_c = [p for p in next(fp for fp in fps if fp['ref'] == c)['pads']]
                    hit = math.hypot(nx - cx, ny - cy) < r or any(
                        abs(px - (box[0] + box[2]) / 2) < (box[2] - box[0]) / 2 + w / 2 + 0.25 and
                        abs(py - (box[1] + box[3]) / 2) < (box[3] - box[1]) / 2 + h / 2 + 0.25 for _n, _t, px, py, w, h, *_ in pads_c)
                    break
            else:
                hit = True
            if hit:
                errors.append(f'courtyards overlap on {sa}: {a} and {b}')

if '--png' in sys.argv:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    out = sys.argv[sys.argv.index('--png') + 1]
    fig, axs = plt.subplots(3, 1, figsize=(13, 20))
    for ax, side in zip(axs, 'FIB'):
        ax.add_patch(plt.Rectangle((OUT[0], OUT[1]), OUT[2] - OUT[0], OUT[3] - OUT[1], fc='#1f4d2b', ec='y'))
        for hx, hy in HOLES:
            ax.add_patch(plt.Circle((hx, hy), 3.375, fc='k'))
        for fp in fps:
            for num, typ, px, py, w, h, net, pside in fp['pads']:
                if side not in pside:
                    continue
                rw, rh = (w, h) if fp['rot'] % 180 == 0 else (h, w)
                col = '#d9b44a' if net else '#888'
                ax.add_patch(plt.Rectangle((px - rw / 2, py - rh / 2), rw, rh, fc=col, ec='none', alpha=0.9))
            if fp['ref'] in boxes and boxes[fp['ref']][0] == side:
                bx = boxes[fp['ref']][1]
                ax.add_patch(plt.Rectangle((bx[0], bx[1]), bx[2] - bx[0], bx[3] - bx[1], fc='none', ec='#ff6', lw=0.6))
                ax.text((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2, fp['ref'], color='w', fontsize=7, ha='center', va='center', weight='bold')
        for m in re.finditer(r'\(segment \(start ([\d.-]+) ([\d.-]+)\) \(end ([\d.-]+) ([\d.-]+)\) \(width ([\d.]+)\) \(layer "([^"]+)"\)', s):
            x1_, y1_, x2_, y2_, w_ = map(float, m.groups()[:5])
            if m.group(6) == {'F': 'F.Cu', 'I': 'In2.Cu', 'B': 'B.Cu'}[side]:
                ax.plot([x1_, x2_], [y1_, y2_], color={'F': '#e05050', 'I': '#40c060', 'B': '#5080ff'}[side], lw=w_ * 4, solid_capstyle='round')
        for m in re.finditer(r'\(via \(at ([\d.-]+) ([\d.-]+)\) \(size ([\d.]+)\)', s):
            ax.add_patch(plt.Circle((float(m.group(1)), float(m.group(2))), float(m.group(3)) / 2, fc='#ddd', ec='k', lw=0.2))
        ax.set_xlim(OUT[0] - 1, OUT[2] + 1)
        ax.set_ylim(OUT[3] + 1, OUT[1] - 1)
        ax.set_aspect('equal')
        ax.set_title({'F': 'top (F.Cu)', 'I': 'inner signal layer (In2.Cu), seen from the top', 'B': 'bottom (B.Cu), seen from the top'}[side])
    plt.tight_layout()
    plt.savefig(out, dpi=130)

print(f'{len(fps)} footprints, {sum(len(f["pads"]) for f in fps)} pads')
if errors:
    print('ERRORS:\n  ' + '\n  '.join(errors))
    sys.exit(1)
print('pads match tools/design.py; placement clear of the outline, holes and edge strip; no courtyard overlaps')
