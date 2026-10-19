#!/usr/bin/env python3
"""Autoroutes hardware/16mb_cd32x.kicad_pcb with Freerouting (Specctra DSN in, SES out) and writes the
tracks and vias back into the board file.

  python3 tools/autoroute.py <freerouting.jar> [passes]       (needs Java 17+, and Xvfb when headless)

Signals route on F.Cu, In2.Cu and B.Cu. GND (In1.Cu) is a plane: every SMD GND pad first gets its own
short stub and via to it (fanout(), here), then GND is left out of the autorouting and the stubs are
fixed obstacles. +3V3 is routed like the other power nets, and In2.Cu also carries a +3V3 zone that
fills the space the signals leave (fill it in KiCad). In2 is a signal layer because the two BGAs sit
back to back: their inner balls can only get out through vias and a layer with no balls on it. Rules: signals 0.15 mm track / 0.1 mm clearance, power 0.3 / 0.15, vias 0.5 / 0.2 mm (0.6 / 0.3 power): a 0.15 mm ring
plus 0.1 mm clearance keeps every other net 0.25 mm from the drill (min_hole_clearance). The two VSRAM
vias inside the BGA are 0.45 mm, to stay 0.15 mm from the balls; their nearest copper is 0.28 mm from the drill.
No top copper under the coin cell, nothing inside the mounting-hole keep-outs.
The board's own tracks and vias are replaced on every run."""
import os, re, sys, math, subprocess, uuid, shutil, tempfile
sys.path.insert(0, os.path.dirname(__file__))

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PCB = os.path.join(ROOT, 'hardware', '16mb_cd32x.kicad_pcb')
POWER = {'+5V', '+3V3', 'VSRAM', 'VBAT'}   # the Power net class in the .kicad_pro (GND is a plane)
PLANES = {'GND': 'In1.Cu'}
SIGNAL = ['F.Cu', 'In2.Cu', 'B.Cu']
LAYERS = ['F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu']
OUTLINE = (63.68, 136.01, 147.48, 185.01)
HOLES = [(70.580827, 149.513838), (140.580827, 149.513838)]
BT = (105.5, 163.25)
BT_R = 12.75   # rev 0.5: CR2450 (24.5 mm) lying on the board, + 0.5 mm: no top-side copper inside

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
        out.append((j, s[j:k + 1]))
        i = k + 1

um = lambda v: int(round(v * 1000))

def read_board(s):
    comps = []
    for _, b in blocks(s, '(footprint "'):
        ref = re.search(r'\(property "Reference" "([^"]+)"', b).group(1)
        at = re.search(r'\(at ([\d.-]+) ([\d.-]+)(?: ([\d.-]+))?\)', b)
        X, Y, rot = float(at.group(1)), float(at.group(2)), float(at.group(3) or 0)
        pads = []
        for _, p in blocks(b, '(pad "'):
            m = re.match(r'\(pad "([^"]*)" (\w+) (\w+)', p)
            a = re.search(r'\(at ([\d.-]+) ([\d.-]+)(?: ([\d.-]+))?\)', p)
            sz = re.search(r'\(size ([\d.]+) ([\d.]+)\)', p)
            lay = re.search(r'\(layers ([^)]*)\)', p).group(1).replace('"', '').split()
            net = re.search(r'\(net \d+ "([^"]*)"\)', p)
            dr = re.search(r'\(drill ([\d.]+)', p)
            t = math.radians(rot)
            lx, ly = float(a.group(1)), float(a.group(2))
            px, py = X + lx * math.cos(t) + ly * math.sin(t), Y - lx * math.sin(t) + ly * math.cos(t)
            ang = float(a.group(3) or 0)
            w, h = float(sz.group(1)), float(sz.group(2))
            if round(ang) % 180 == 90:
                w, h = h, w
            cu = [l for l in LAYERS if l in lay] or (LAYERS if '*.Cu' in lay else [])
            pads.append(dict(num=m.group(1), typ=m.group(2), shape=m.group(3), x=px, y=py, w=w, h=h, layers=cu,
                             net=net.group(1) if net else None, drill=float(dr.group(1)) if dr else None))
        comps.append(dict(ref=ref, X=X, Y=Y, pads=pads))
    return comps

VIA_D, VIA_CLR, STUB_W = 0.5, 0.15, 0.2
SMALL_VIAS = set()   # (x, y) of the 0.45 mm VSRAM vias in the BGA, filled by bga_fanout()
FINGER_TOP = 177.6   # the cart-edge fingers start below this line: no vias, no stray copper

P = 0.75   # BGA pitch

def seg_dist(x, y, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / L))
    return math.hypot(x - (ax + t * dx), y - (ay + t * dy))

def bga_escape_paths():
    """The escape pattern for one 6 x 8 ball array, in pitches-free local mm (x right, y down, from the
    array centre). Returns {(row, col): polyline} for the outer two rings and the fixed spots used below.
    The same polylines serve U1 on F.Cu and U2 on B.Cu (U2's ball at a spot is the one under U1's).
    Left group (columns 1-2, rows B-G): column-1 balls go straight out, column-2 balls step diagonally
    into the gap between two column-1 balls; the 12 lanes (0.375 mm apart) then fan out at 45 degrees
    to 0.75 mm apart and end at x = -5.0 / -5.8 alternately, so a via fits at each end. Top group (row A
    and B3, B4) does the same upwards and ends at y = -5.6 / -6.4. Right and bottom are mirror images."""
    xs = lambda c: (c - 3.5) * P
    ys = lambda r: ('ABCDEFGH'.index(r) - 3.5) * P
    paths = {}
    # left group
    lanes = []
    for r in 'BCDEFG':
        lanes.append((ys(r), (r, 1), [(xs(1), ys(r))]))
        d = -0.5 * P if r in 'BCD' else 0.5 * P
        lanes.append((ys(r) + d, (r, 2), [(xs(2), ys(r)), (xs(2) - 0.5 * P, ys(r) + d)]))
    lanes.sort()
    xs0 = -2.3
    for k, (lane, key, pts) in enumerate(lanes):
        end_x = -5.0 if k % 2 == 0 else -5.8
        pts = pts + [(xs0, lane), (xs0 - abs(lane), 2 * lane), (end_x, 2 * lane)]
        paths[key] = pts
    # top group
    lanes = []
    for c in range(1, 7):
        lanes.append((xs(c), ('A', c), [(xs(c), ys('A'))]))
    for c, d in ((3, -0.5 * P), (4, 0.5 * P)):
        lanes.append((xs(c) + d, ('B', c), [(xs(c), ys('B')), (xs(c) + d, ys('B') - 0.5 * P)]))
    lanes.sort()
    ys0 = -3.0
    for k, (lane, key, pts) in enumerate(lanes):
        end_y = -5.6 if k % 2 == 0 else -6.4
        paths[key] = pts + [(lane, ys0), (2 * lane, ys0 - abs(lane)), (2 * lane, end_y)]
    # right = mirror of left (column c -> 7 - c), bottom = mirror of top (row -> 9 - row)
    for (r, c), pts in list(paths.items()):
        if c in (1, 2) and r in 'BCDEFG':
            paths[(r, 7 - c)] = [(-x, y) for x, y in pts]
        if r in 'AB' and not (r == 'B' and c in (1, 2, 5, 6)):
            paths[('HGFEDCBA'['ABCDEFGH'.index(r)], c)] = [(x, -y) for x, y in pts]
    return paths

def bga_fanout(comps):
    """U1 (front) and U2 (back) sit back to back, and tools/design.py gives the two balls of a stacked
    pair the same net wherever it can. Every ball gets a fixed escape here (bga_escape_paths): where
    both layers carry the same net the escape ends in a via that joins U1 and U2; GND escapes end in a
    via to the plane. The 8 inner balls (rows C-F, columns 3-4) get a via at a diagonal gap instead,
    for the router to take out on In2.Cu, and so do the two VSRAM pairs (D1/E1 and D6/E6, where one
    chip has VCC and the other VSS). Returns stubs [(net, layer, a, b, width)], vias [(net, x, y)] and
    the set of (ref, pad) it has handled."""
    C = {c['ref']: c for c in comps}
    if 'U1' not in C or 'U2' not in C:
        return [], [], set()
    if abs(C['U1']['X'] - C['U2']['X']) > 0.01 or abs(C['U1']['Y'] - C['U2']['Y']) > 0.01:
        stubs, vias, done = [], [], set()
        for ref, layer, full in (('U1', 'F.Cu', True), ('U2', 'B.Cu', False)):
            s2, v2, d2 = bga_fanout_single(C[ref], layer, full)
            stubs += s2; vias += v2; done |= d2
        return stubs, vias, done
    X, Y = C['U1']['X'], C['U1']['Y']
    top = {(round(p['x'] - X, 3), round(p['y'] - Y, 3)): p for p in C['U1']['pads']}
    bot = {(round(p['x'] - X, 3), round(p['y'] - Y, 3)): p for p in C['U2']['pads']}
    xs = lambda c: (c - 3.5) * P
    ys = lambda r: ('ABCDEFGH'.index(r) - 3.5) * P
    ball = lambda r, c, side: (top if side == 'F' else bot)[(round(xs(c), 3), round(ys(r), 3))]
    W = 0.15
    stubs, vias, done = [], [], set()
    def poly(net, layer, pts):
        for a, b in zip(pts, pts[1:]):
            stubs.append((net, layer, (X + a[0], Y + a[1]), (X + b[0], Y + b[1]), W))
    def via(net, x, y):
        vias.append((net, X + x, Y + y))
    # inner balls: one via per net at a diagonal gap next to all of that net's inner balls
    site = {('C', 3): (-0.5, -0.5), ('F', 3): (-0.5, 0.5), ('C', 4): (0.5, -0.5), ('F', 4): (0.5, 0.5),
            ('D', 4): (0.5, -0.5), ('E', 4): (0.5, 0.5), ('D', 3): (-0.5, 0.5), ('E', 3): (0.5, -0.5)}
    balls, at = {}, {}
    for (r, c) in site:
        for sd in 'FB':
            p = ball(r, c, sd)
            balls.setdefault(p['net'], []).append((xs(c), ys(r)))
    for (r, c), (sx, sy) in site.items():
        for sd in 'FB':
            p = ball(r, c, sd)
            net = p['net']
            if net not in at:
                for ox, oy in [(sx, sy)] + [(a, b) for a in (-0.5, 0.5) for b in (-0.5, 0.5) if (a, b) != (sx, sy)]:
                    v = (xs(c) + ox * P, ys(r) + oy * P)
                    if all(math.hypot(v[0] - u[0], v[1] - u[1]) > 0.7 for u in at.values()) and \
                            all(math.hypot(v[0] - q[0], v[1] - q[1]) < 0.6 for q in balls[net]):
                        break
                else:
                    raise SystemExit(f'bga_fanout: no free gap next to {r}{c}')
                at[net] = v
                via(net, *v)
            vx, vy = at[net]
            if math.hypot(vx - xs(c), vy - ys(r)) > 0.6:
                raise SystemExit(f'bga_fanout: the {net} via is not next to {r}{c}')
            poly(net, sd + '.Cu', [(xs(c), ys(r)), (vx, vy)])
            done.add(('U1' if sd == 'F' else 'U2', p['num']))
    # the VSRAM pairs: a via in the gap between rows D and E, beside columns 1 and 6
    for c, gx in ((1, -1.5), (6, 1.5)):
        for r in 'DE':
            for sd in 'FB':
                p = ball(r, c, sd)
                if p['net'] == 'VSRAM':
                    poly('VSRAM', sd + '.Cu', [(xs(c), ys(r)), (gx, 0.0)])
                    done.add(('U1' if sd == 'F' else 'U2', p['num']))
        via('VSRAM', gx, 0.0)
        SMALL_VIAS.add((round(X + gx, 4), round(Y, 4)))
    # the outer two rings
    for (r, c), pts in bga_escape_paths().items():
        nf, nb = ball(r, c, 'F')['net'], ball(r, c, 'B')['net']
        for sd, net in (('F', nf), ('B', nb)):
            p = ball(r, c, sd)
            if ('U1' if sd == 'F' else 'U2', p['num']) in done:
                continue
            poly(net, sd + '.Cu', pts)
            done.add(('U1' if sd == 'F' else 'U2', p['num']))
        ex, ey = pts[-1]
        if nf == nb or 'GND' in (nf, nb):
            net = nf if nf == nb else 'GND'
            other = nb if nf == 'GND' else nf
            if nf != nb and other != 'VSRAM':
                raise SystemExit(f'bga_fanout: GND at {r}{c} faces {other}')
            via(net, ex, ey)
    return stubs, vias, done

def bga_fanout_single(cp, layer, full):
    """One BGA on its own (rev 0.5: U2 sits under the coin cell, apart from U1). The 8 inner balls get
    a via at a diagonal gap, the VSRAM balls a 0.45 mm via between rows D and E beside columns 1 and 6,
    the two GND balls (D1/E6 or their mirror images) a via just outside column 1 or 6 between rows D
    and E, 2.4 mm from the centre (0.25 mm from the VSRAM ball next to it, power clearance 0.15). The outer two rings get the escape of bga_escape_paths(): with full=True the whole fan with
    a via at every end (U1: U5's pads wall it in on the right, so its nets change layer at the fan
    ends); with full=False only the first straight piece out of the array, and the router takes it
    from there (U2: nothing but the battery above it)."""
    X, Y = cp['X'], cp['Y']
    pads = {(round(p['x'] - X, 3), round(p['y'] - Y, 3)): p for p in cp['pads']}
    xs = lambda c: (c - 3.5) * P
    ys = lambda r: ('ABCDEFGH'.index(r) - 3.5) * P
    ball = lambda r, c: pads[(round(xs(c), 3), round(ys(r), 3))]
    W = 0.15
    stubs, vias, done = [], [], set()
    def poly(net, pts):
        for a, b in zip(pts, pts[1:]):
            stubs.append((net, layer, (X + a[0], Y + a[1]), (X + b[0], Y + b[1]), W))
    site = {('C', 3): (-0.5, -0.5), ('F', 3): (-0.5, 0.5), ('C', 4): (0.5, -0.5), ('F', 4): (0.5, 0.5),
            ('D', 4): (0.5, -0.5), ('E', 4): (0.5, 0.5), ('D', 3): (-0.5, 0.5), ('E', 3): (0.5, -0.5)}
    balls, at = {}, {}
    for (r, c) in site:
        balls.setdefault(ball(r, c)['net'], []).append((xs(c), ys(r)))
    for (r, c), (sx, sy) in site.items():
        p = ball(r, c)
        net = p['net']
        if net not in at:
            for ox, oy in [(sx, sy)] + [(a, b) for a in (-0.5, 0.5) for b in (-0.5, 0.5) if (a, b) != (sx, sy)]:
                v = (xs(c) + ox * P, ys(r) + oy * P)
                if all(math.hypot(v[0] - u[0], v[1] - u[1]) > 0.7 for u in at.values()) and \
                        all(math.hypot(v[0] - q[0], v[1] - q[1]) < 0.6 for q in balls[net]):
                    break
            else:
                raise SystemExit(f'bga_fanout_single: no free gap next to {cp["ref"]} {r}{c}')
            at[net] = v
            vias.append((net, X + v[0], Y + v[1]))
        vx, vy = at[net]
        poly(net, [(xs(c), ys(r)), (vx, vy)])
        done.add((cp['ref'], p['num']))
    for c, sgn in ((1, -1), (6, 1)):
        for r in 'DE':
            p = ball(r, c)
            if p['net'] == 'VSRAM':
                poly('VSRAM', [(xs(c), ys(r)), (1.5 * sgn, 0.0)])
            elif p['net'] == 'GND':
                poly('GND', [(xs(c), ys(r)), (2.4 * sgn, 0.0)])
            else:
                continue
            done.add((cp['ref'], p['num']))
        vias.append(('VSRAM', X + 1.5 * sgn, Y))
        SMALL_VIAS.add((round(X + 1.5 * sgn, 4), round(Y, 4)))
        vias.append(('GND', X + 2.4 * sgn, Y))
    for (r, c), pts in bga_escape_paths().items():
        p = ball(r, c)
        if (cp['ref'], p['num']) in done:
            continue
        if p['net'] in PLANES:
            raise SystemExit(f'bga_fanout_single: {cp["ref"]} {r}{c} is {p["net"]} in the outer rings')
        poly(p['net'], pts if full else pts[:-2])
        if full:
            vias.append((p['net'], X + pts[-1][0], Y + pts[-1][1]))
        done.add((cp['ref'], p['num']))
    return stubs, vias, done

def fanout(comps):
    """BGA inner-ball vias (bga_fanout), then one stub + via per SMD pad of a plane net;
    returns [(net, layer, (x1, y1), (x2, y2))] and [(net, x, y)]"""
    pads = [(c, p) for c in comps for p in c['pads'] if p['layers']]
    stubs, vias, done = bga_fanout(comps)
    C_ = {c['ref']: c for c in comps}
    if 'U1' in C_ and 'U2' in C_ and abs(C_['U1']['X'] - C_['U2']['X']) > 0.01:
        done |= {('C1', '2'), ('C2', '2')}   # their GND pads join U1's GND vias (u2_decoupling)
    def clear_pt(x, y, r, net, layers, bounds=True):
        if bounds and not (OUTLINE[0] + 0.5 + r < x < OUTLINE[2] - 0.5 - r and OUTLINE[1] + 0.5 + r < y < FINGER_TOP - 0.6 - r):
            return False
        for hx, hy in HOLES:
            if math.hypot(x - hx, y - hy) < 4.25 + r:
                return False
        if layers == ['F.Cu'] and math.hypot(x - BT[0], y - BT[1]) < BT_R + r:   # top tracks only: tented vias may sit under the cell (rev 0.5)
            return False
        for c, p in pads:
            if not set(layers) & set(p['layers']):
                continue
            dx = max(abs(x - p['x']) - p['w'] / 2, 0)
            dy = max(abs(y - p['y']) - p['h'] / 2, 0)
            # other nets: clearance. Same net (rev 0.5 review): no via in or touching an SMD pad
            # either, so no paste drains through a via in a neighbouring pad of the same net
            if p['net'] != net:
                if math.hypot(dx, dy) < r + VIA_CLR:
                    return False
            elif r >= VIA_D / 2 - 1e-9 and math.hypot(dx, dy) < r + 0.05:   # a via, not a stub point
                return False
        for n2, vx, vy in vias:
            if n2 != net and math.hypot(x - vx, y - vy) < VIA_D + VIA_CLR:
                return False
            if n2 == net and r >= VIA_D / 2 - 1e-9 and math.hypot(x - vx, y - vy) < VIA_D + 0.1:
                return False   # no two vias of a net on top of each other (drill-to-drill)
        for n2, l2, (ax, ay), (bx, by), sw in stubs:
            if n2 == net or l2 not in layers:
                continue
            if seg_dist(x, y, ax, ay, bx, by) < r + sw / 2 + VIA_CLR:
                return False
        return True
    for c, p in pads:
        if p['typ'] != 'smd' or (c['ref'], p['num']) in done:
            continue
        # GND: every SMD pad. +3V3 (routed, not a plane): the IC pins get a fixed stub and via too,
        # so the dense signal routing around the buffers can't shut a supply pin in
        # (rev 0.5 review: the +3V3 decoupling caps' pads too, so each cap reaches its pin through
        # its own via, not along a chain of other caps)
        if not (p['net'] in PLANES or (p['net'] == '+3V3' and c['ref'][0] in 'UC') or
                (c['ref'] == 'J1' and p['net'] == '+5V')):
            continue
        layer = p['layers'][0]
        if c['ref'] == 'J1':
            # a GND or +5V finger carries the cart's whole supply or return current: a 1 mm strap from
            # the finger up to two vias side by side just above the finger strip. The vias stay off the
            # finger's centre line, so the finger on the other side of the board (a signal) can still
            # leave straight up: 0.9 mm either side, or both to one side when a neighbouring supply
            # finger's strap (A01/A02, A31/A32) is in the way
            top = FINGER_TOP - 0.6 - VIA_D / 2 - 0.05
            for offs in ((-0.9, 0.9), (0.9, 1.65), (-1.65, -0.9)):
                pts = [(p['x'] + o, top) for o in offs]
                if all(clear_pt(vx, vy, VIA_D / 2, p['net'], ['F.Cu', 'B.Cu']) for vx, vy in pts):
                    break
            else:
                pts = None
                print(f'  fanout: no room for the strap vias of {c["ref"]}.{p["num"]} ({p["net"]})')
            if pts:
                # beside the board edge (A32) the outer via comes in, so the 1 mm strap's round end
                # stays 0.5 mm from the edge
                pts = [(min(max(vx, OUTLINE[0] + 1.01), OUTLINE[2] - 1.01), vy) for vx, vy in pts]
                xs = [p['x']] + [vx for vx, _ in pts]
                lo, hi = min(xs), max(xs)
                stubs.append((p['net'], layer, (p['x'], p['y']), (p['x'], top), 1.0))
                stubs.append((p['net'], layer, (lo, top), (hi, top), 1.0))
                for vx, vy in pts:
                    vias.append((p['net'], vx, vy))
                continue
        # a stub that starts inside its own pad only has to stay clear of other copper on its layer
        cx = sum(q['x'] for q in c['pads']) / len(c['pads'])
        cy = sum(q['y'] for q in c['pads']) / len(c['pads'])
        cands = []
        if max(p['w'], p['h']) <= 0.35:   # BGA ball: the diagonal gaps
            for sx in (1, -1):
                for sy in (1, -1):
                    cands.append((p['x'] + 0.375 * sx, p['y'] + 0.375 * sy))
        ox, oy = p['x'] - cx, p['y'] - cy
        if abs(ox) >= abs(oy):
            dirs = [(math.copysign(1, ox or 1), 0), (0, 1), (0, -1), (-math.copysign(1, ox or 1), 0)]
        else:
            dirs = [(0, math.copysign(1, oy or 1)), (1, 0), (-1, 0), (0, -math.copysign(1, oy or 1))]
        for dx, dy in dirs:
            half = p['w'] / 2 if dx else p['h'] / 2
            for k in range(0, 12):
                d = half + VIA_D / 2 + VIA_CLR + 0.05 + 0.15 * k
                cands.append((p['x'] + dx * d, p['y'] + dy * d))
        # an existing via of the same net within reach serves this pad too (rev 0.5 review: the GND
        # runs of the TSSOPs, 0.5 mm apart, used to stack a via per pin on top of each other)
        near = sorted((math.hypot(vx - p['x'], vy - p['y']), vx, vy) for n2, vx, vy in vias if n2 == p['net'])
        cands = [(vx, vy) for d, vx, vy in near if d < 1.6] + cands
        existing = {(vx, vy) for d, vx, vy in near if d < 1.6}
        for vx, vy in cands:
            if (vx, vy) not in existing and not clear_pt(vx, vy, VIA_D / 2, p['net'], ['F.Cu', 'B.Cu']):
                continue
            ok = True
            for t in (0.3, 0.5, 0.7, 0.9):
                if not clear_pt(p['x'] + t * (vx - p['x']), p['y'] + t * (vy - p['y']), STUB_W / 2, p['net'], [layer], bounds=False):
                    ok = False
                    break
            if ok:
                if (vx, vy) not in existing:
                    vias.append((p['net'], vx, vy))
                stubs.append((p['net'], layer, (p['x'], p['y']), (vx, vy), STUB_W))
                break
        else:
            print(f'  fanout: no room next to {c["ref"]}.{p["num"]} ({p["net"]})')
    preroutes(comps, stubs, vias)
    return stubs, vias

def grid_route(comps, stubs, vias, net, start, goal, layer, width, clr, step=0.1):
    """A* on a grid over one layer of the still-empty board, for the odd connection the autorouter
    can't finish. Obstacles: other nets' pads and fixed stubs on the layer, every fixed via, the
    mounting-hole rings, the board edge. Returns the path as a list of points (45-degree moves)."""
    import heapq
    x0, y0, x1, y1 = OUTLINE[0], OUTLINE[1], OUTLINE[2], FINGER_TOP
    nx, ny = int((x1 - x0) / step) + 1, int((y1 - y0) / step) + 1
    blocked = bytearray(nx * ny)
    def block_circle(cx, cy, r):
        for i in range(max(0, int((cx - r - x0) / step)), min(nx, int((cx + r - x0) / step) + 2)):
            for j in range(max(0, int((cy - r - y0) / step)), min(ny, int((cy + r - y0) / step) + 2)):
                if math.hypot(x0 + i * step - cx, y0 + j * step - cy) < r:
                    blocked[j * nx + i] = 1
    def block_box(bx1, by1, bx2, by2, m):
        for i in range(max(0, int((bx1 - m - x0) / step)), min(nx, int((bx2 + m - x0) / step) + 2)):
            for j in range(max(0, int((by1 - m - y0) / step)), min(ny, int((by2 + m - y0) / step) + 2)):
                px, py = x0 + i * step, y0 + j * step
                if math.hypot(max(bx1 - px, 0, px - bx2), max(by1 - py, 0, py - by2)) < m:
                    blocked[j * nx + i] = 1
    m = width / 2 + clr
    for c in comps:
        for p in c['pads']:
            if p['net'] == net or layer not in p['layers'] and p['typ'] != 'np_thru_hole':
                continue
            if p['typ'] == 'np_thru_hole':
                block_circle(p['x'], p['y'], max(p['w'], p['h']) / 2 + m)
            else:
                block_box(p['x'] - p['w'] / 2, p['y'] - p['h'] / 2, p['x'] + p['w'] / 2, p['y'] + p['h'] / 2, m)
    for n2, vx, vy in vias:
        if n2 != net:
            block_circle(vx, vy, VIA_D / 2 + m)
    for n2, l2, (ax, ay), (bx, by), sw in stubs:
        if n2 != net and l2 == layer:
            L = max(1, int(math.hypot(bx - ax, by - ay) / step))
            for k in range(L + 1):
                block_circle(ax + (bx - ax) * k / L, ay + (by - ay) * k / L, sw / 2 + m)
    for i in range(nx):
        for j in range(ny):
            px, py = x0 + i * step, y0 + j * step
            if px < x0 + 0.5 + m or px > OUTLINE[2] - 0.5 - m or py < y0 + 0.5 + m + 4 and (px < x0 + 4.5 or px > OUTLINE[2] - 5.5):
                blocked[j * nx + i] = 1
    cell = lambda x, y: (int(round((x - x0) / step)), int(round((y - y0) / step)))
    s0, g0 = cell(*start), cell(*goal)
    for (i, j) in (s0, g0):
        blocked[j * nx + i] = 0
    moves = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
    h = lambda i, j: math.hypot(i - g0[0], j - g0[1])
    openq = [(h(*s0), 0.0, s0, None)]
    came, cost = {}, {(s0, None): 0.0}
    while openq:
        f_, g_, cur, d = heapq.heappop(openq)
        if (cur, d) in came and cost.get((cur, d), 1e18) < g_:
            continue
        if cur == g0:
            path, key = [cur], (cur, d)
            while key in came:
                key = came[key]
                path.append(key[0])
            path.reverse()
            pts = [(x0 + i * step, y0 + j * step) for i, j in path]
            pts[0], pts[-1] = start, goal
            out = [pts[0]]
            for k in range(1, len(pts) - 1):   # keep only the corners
                ax, ay = out[-1]; bx, by = pts[k]; cx, cy = pts[k + 1]
                if abs((bx - ax) * (cy - by) - (by - ay) * (cx - bx)) > 1e-9:
                    out.append(pts[k])
            out.append(pts[-1])
            return out
        for mv in moves:
            ni, nj = cur[0] + mv[0], cur[1] + mv[1]
            if not (0 <= ni < nx and 0 <= nj < ny) or blocked[nj * nx + ni]:
                continue
            ng = g_ + math.hypot(*mv) + (0.5 if d is not None and mv != d else 0)   # fewer bends
            key = ((ni, nj), mv)
            if ng < cost.get(key, 1e18):
                cost[key] = ng
                came[key] = (cur, d)
                heapq.heappush(openq, (ng + h(ni, nj), ng, (ni, nj), mv))
    raise SystemExit(f'grid_route: no path for {net} from {start} to {goal} on {layer}')

def preroutes(comps, stubs, vias):
    """Connections laid in before the autorouter runs, because it leaves them unrouted otherwise:
    the left +5V finger (A02) to J2 pin 1 (+5V, through-hole) on In2.Cu, 0.3 mm."""
    C = {c['ref']: c for c in comps}
    if 'J1' not in C or 'J2' not in C:
        return
    a02 = [p for p in C['J1']['pads'] if p['num'] == 'A02'][0]
    j21 = [p for p in C['J2']['pads'] if p['num'] == '1'][0]
    sv = [v for v in vias if v[0] == '+5V' and abs(v[1] - a02['x']) < 1.8 and v[2] > FINGER_TOP - 1.5]
    if not sv:
        raise SystemExit('preroutes: no strap via at J1.A02')
    start = (sv[-1][1], sv[-1][2])
    pts = grid_route(comps, stubs, vias, '+5V', start, (j21['x'], j21['y']), 'In2.Cu', 0.3, 0.15)
    for a, b in zip(pts, pts[1:]):
        stubs.append(('+5V', 'In2.Cu', a, b, 0.3))
    if not os.environ.get('NO_U2_DECOUPLING'):
        u2_decoupling(C, stubs, vias)

def u2_decoupling(C, stubs, vias):
    """Rev 0.5 review: U2's VSRAM caps (C4 west, C3 east, on the back) get their own short 0.3 mm
    links on In2.Cu to U2's two VSRAM vias (C4 to the west one, C3 to the east one), so the router
    can't leave them hanging off a long star from U1's side. Each cap's VSRAM pad gets a via next to
    it. (A direct link between the two VSRAM vias would cross the ball field on In2 and wall in the
    inner balls' escapes, so it isn't made.)"""
    if 'U2' not in C or 'U1' not in C or abs(C['U1']['X'] - C['U2']['X']) < 0.01:
        return
    # U1 (rev 0.5 review): C1 and C2 sit on the back right under U1, VSRAM pad facing U1's west and
    # east VSRAM vias (U1 centre -/+ 1.5 mm): a straight 0.3 mm B.Cu link each
    X1, Y1 = C['U1']['X'], C['U1']['Y']
    # and the GND pad (on the far side) runs out in an L to U1's GND via beside it (U1 centre -/+ 2.4 mm):
    # there's no room for a via of its own under the BGA
    for ref, tx, gx in (('C1', X1 - 1.5, X1 - 2.4), ('C2', X1 + 1.5, X1 + 2.4)):
        if ref in C:
            p = [q for q in C[ref]['pads'] if q['net'] == 'VSRAM'][0]
            g = [q for q in C[ref]['pads'] if q['net'] == 'GND'][0]
            stubs.append(('VSRAM', 'B.Cu', (p['x'], p['y']), (tx, Y1), 0.3))
            mid = (gx, g['y'])   # straight out sideways, then along to the via: a 45 degree leg would clip the 0402 VSRAM pad
            stubs.append(('GND', 'B.Cu', (g['x'], g['y']), mid, 0.3))
            stubs.append(('GND', 'B.Cu', mid, (gx, Y1), 0.3))
    X, Y = C['U2']['X'], C['U2']['Y']
    vl, vr = (X - 1.5, Y), (X + 1.5, Y)
    def free(x, y):
        for n2, vx, vy in vias:
            if n2 != 'VSRAM' and math.hypot(x - vx, y - vy) < VIA_D + VIA_CLR:
                return False
        for cp in C.values():
            for p in cp['pads']:
                if p['net'] == 'VSRAM' or not p['layers']:
                    continue
                dx = max(abs(x - p['x']) - p['w'] / 2, 0)
                dy = max(abs(y - p['y']) - p['h'] / 2, 0)
                if math.hypot(dx, dy) < VIA_D / 2 + VIA_CLR:
                    return False
        for n2, l2, (ax, ay), (bx, by), sw in stubs:
            if n2 != 'VSRAM' and seg_dist(x, y, ax, ay, bx, by) < VIA_D / 2 + sw / 2 + VIA_CLR:
                return False
        return True
    for ref, target in (('C4', vl), ('C3', vr)):
        if ref not in C:
            continue
        p = [q for q in C[ref]['pads'] if q['net'] == 'VSRAM'][0]
        for d in (0.95, 1.2, 1.5):
            spots = [(p['x'] + sx * d, p['y'] + sy * d) for sx, sy in ((0, -1), (0, 1), (-1, 0), (1, 0))]
            spots.sort(key=lambda v: math.hypot(v[0] - target[0], v[1] - target[1]))
            v = next((s for s in spots if free(*s)), None)
            if v:
                break
        else:
            raise SystemExit(f'u2_decoupling: no room for a via next to {ref}')
        vias.append(('VSRAM', *v))
        stubs.append(('VSRAM', p['layers'][0], (p['x'], p['y']), v, 0.3))
        pts = grid_route(list(C.values()), stubs, vias, 'VSRAM', v, target, 'In2.Cu', 0.3, 0.15)
        for a, b in zip(pts, pts[1:]):
            stubs.append(('VSRAM', 'In2.Cu', a, b, 0.3))

def write_dsn(comps, path, stubs, fvias, routed=None):
    padstacks, images, nets = {}, [], {}
    o = ['(pcb 16mb_cd32x', '(parser (string_quote ") (space_in_quoted_tokens on) (host_cad "KiCad\'s Pcbnew") (host_version "9.0"))',
         '(resolution um 10) (unit um)', '(structure']
    for i, l in enumerate(SIGNAL):
        o.append(f'(layer {l} (type signal) (property (index {i})))')
    x1, y1, x2, y2 = OUTLINE
    c = 4.0
    pts = [(x1, y1 + c), (x1 + c, y1), (x2 - c, y1), (x2, y1 + c), (x2, y2), (x1, y2), (x1, y1 + c)]
    o.append('(boundary (path pcb 0 ' + ' '.join(f'{um(x)} {-um(y)}' for x, y in pts) + '))')
    # the fingers: no vias below FINGER_TOP, and no track between two fingers or beside the outer
    # ones (a keep-out over each gap), so tracks can only enter a finger from its top end
    o.append(f'(via_keepout "fingers" (rect signal {um(x1)} {-um(y2)} {um(x2)} {-um(FINGER_TOP)}))')
    fp = sorted({(round(p['x'], 3), p['w']) for cp in comps if cp['ref'] == 'J1' for p in cp['pads']})
    ftop = min(p['y'] - p['h'] / 2 for cp in comps if cp['ref'] == 'J1' for p in cp['pads'])
    edges = [x1] + [e for x, w in fp for e in (x - w / 2, x + w / 2)] + [x2]
    for a, b in zip(edges[0::2], edges[1::2]):
        if b - a > 0.05:
            o.append(f'(keepout "fingers" (rect signal {um(a)} {-um(y2)} {um(b)} {-um(ftop + 0.3)}))')
    # 0.5 mm copper-to-edge clearance (min_copper_edge_clearance in the .kicad_pro, as on v01)
    E = 0.5 + 0.05
    for a, b2, c2, d2 in ((x1, y1, x1 + E, y2), (x2 - E, y1, x2, y2), (x1, y1, x2, y1 + E), (x1, y1, x1 + c + E, y1 + c + E), (x2 - c - E, y1, x2, y1 + c + E)):
        o.append(f'(keepout "edge" (rect signal {um(a)} {-um(d2)} {um(c2)} {-um(b2)}))')
        o.append(f'(via_keepout "edge" (rect signal {um(a)} {-um(d2)} {um(c2)} {-um(b2)}))')
    for hx, hy in HOLES:
        o.append(f'(keepout "" (circle signal 8500 {um(hx)} {-um(hy)}))')
        o.append(f'(via_keepout "" (circle signal 8500 {um(hx)} {-um(hy)}))')
    ring = ' '.join(f'{um(BT[0] + BT_R * math.cos(math.radians(a)))} {-um(BT[1] + BT_R * math.sin(math.radians(a)))}' for a in range(0, 361, 15))
    o.append(f'(keepout "coin" (polygon F.Cu 0 {ring}))')
    # (rev 0.5: vias are allowed under the cell, tented, for U2 on the back; top-side tracks are not)
    o.append('(via "Via[0-3]_500:200_um" "Via[0-3]_600:300_um")')
    o.append('(rule (width 150) (clearance 105) (clearance 105 (type smd_smd)))')
    o.append(')')
    o.append('(placement')
    for cpt in comps:
        o.append(f'(component "IMG_{cpt["ref"]}" (place "{cpt["ref"]}" {um(cpt["X"])} {-um(cpt["Y"])} front 0))')
    o.append(')')
    lib = ['(library']
    for cpt in comps:
        img = [f'(image "IMG_{cpt["ref"]}"']
        for i, p in enumerate(cpt['pads']):
            if not p['layers']:
                continue
            key = (p['shape'], round(p['w'], 3), round(p['h'], 3), tuple(p['layers']))
            if key not in padstacks:
                name = f'PS{len(padstacks)}'
                shapes = []
                for l in p['layers']:
                    if l not in SIGNAL:   # a shape on a layer the DSN doesn't declare (In1, the GND
                        continue          # plane) makes Freerouting stop at a warning dialog
                    if p['shape'] == 'circle' or (p['shape'] == 'oval' and abs(p['w'] - p['h']) < 1e-6):
                        shapes.append(f'(shape (circle {l} {um(p["w"])}))')
                    elif p['shape'] == 'oval':
                        d = min(p['w'], p['h'])
                        if p['w'] > p['h']:
                            a = (p['w'] - d) / 2
                            shapes.append(f'(shape (path {l} {um(d)} {-um(a)} 0 {um(a)} 0))')
                        else:
                            a = (p['h'] - d) / 2
                            shapes.append(f'(shape (path {l} {um(d)} 0 {-um(a)} 0 {um(a)}))')
                    else:
                        shapes.append(f'(shape (rect {l} {-um(p["w"] / 2)} {-um(p["h"] / 2)} {um(p["w"] / 2)} {um(p["h"] / 2)}))')
                padstacks[key] = (name, shapes)
            name = padstacks[key][0]
            pin = f'{p["num"] or "MH"}_{i}' if (not p['num'] or p['typ'] == 'np_thru_hole') else p['num']
            img.append(f'(pin {name} "{pin}" {um(p["x"] - cpt["X"])} {-um(p["y"] - cpt["Y"])})')
            if p['net'] and p['net'] not in PLANES:
                nets.setdefault(p['net'], []).append(f'{cpt["ref"]}-{pin}')
        img.append(')')
        lib.append(' '.join(img))
    for key, (name, shapes) in padstacks.items():
        lib.append(f'(padstack {name} {" ".join(shapes)} (attach off))')
    for d, dr in ((500, 200), (450, 200), (600, 300)):
        lib.append(f'(padstack "Via[0-3]_{d}:{dr}_um" ' + ' '.join(f'(shape (circle {l} {d}))' for l in SIGNAL) + ' (attach off))')
    lib.append(')')
    o += lib
    o.append('(network')
    for net, pins in sorted(nets.items()):
        o.append(f'(net "{net}" (pins {" ".join(pins)}))')
    sig = [n for n in nets if n not in POWER]
    pw = [n for n in nets if n in POWER]
    o.append('(class kicad_default ' + ' '.join(f'"{n}"' for n in sorted(sig)) +
             ' (circuit (use_via "Via[0-3]_500:200_um")) (rule (width 150) (clearance 105)))')
    o.append('(class Power ' + ' '.join(f'"{n}"' for n in sorted(pw)) +
             ' (circuit (use_via "Via[0-3]_600:300_um")) (rule (width 300) (clearance 150)))')
    o.append(')')
    w = ['(wiring']
    tag = lambda net: f' (net "{net}")' if net in nets else ''   # plane stubs: netless obstacles
    for net, layer, (ax, ay), (bx, by), width in stubs:
        w.append(f'(wire (path {layer} {um(width)} {um(ax)} {-um(ay)} {um(bx)} {-um(by)}){tag(net)} (type fix))')
    for net, x, y in fvias:
        ps = '450' if (round(x, 4), round(y, 4)) in SMALL_VIAS else '500'
        w.append(f'(via "Via[0-3]_{ps}:200_um" {um(x)} {-um(y)}{tag(net)} (type fix))')
    if routed:   # a previous run's tracks, as ordinary routes the router may move or rip up
        segs, vias = routed
        for net, layer, width, (ax, ay), (bx, by) in segs:
            if net in nets and math.hypot(bx - ax, by - ay) > 0.001:
                w.append(f'(wire (path {layer} {um(width)} {um(ax)} {-um(ay)} {um(bx)} {-um(by)}) (net "{net}") (type route))')
        for net, vname, x, y in vias:
            if net in nets:
                w.append(f'(via "{vname}" {um(x)} {-um(y)} (net "{net}") (type route))')
    w.append(')')
    o.append(' '.join(w))
    o.append(')')
    open(path, 'w').write('\n'.join(o) + '\n')
    return nets

def read_ses(path):
    t = open(path).read()
    res = re.search(r'\(resolution um (\d+)\)', t)
    scale = 1000.0 * int(res.group(1)) if res else 10000.0
    segs, vias = [], []
    for _, nb in blocks(t, '(net '):
        net = re.match(r'\(net\s+("([^"]*)"|\S+)', nb)
        name = net.group(2) if net.group(2) is not None else net.group(1)
        for m in re.finditer(r'\(path (\S+) (\d+)((?:\s+-?\d+\s+-?\d+)+)\s*\)', nb):
            layer, w, nums = m.group(1), int(m.group(2)) / scale, list(map(int, m.group(3).split()))
            pts = [(nums[i] / scale, -nums[i + 1] / scale) for i in range(0, len(nums), 2)]
            for a, b in zip(pts, pts[1:]):
                segs.append((name, layer, w, a, b))
        for m in re.finditer(r'\(via\s+"?([^"\s]+)"?\s+(-?\d+)\s+(-?\d+)', nb):
            vias.append((name, m.group(1), int(m.group(2)) / scale, -int(m.group(3)) / scale))
    return segs, vias

def prune(segs, vias, comps):
    """Trims what the router left unused: a fixed escape or stub whose far end leads nowhere because the
    router joined the net further in. A loose track end is cut back to the last point where something
    else of its net touches the track, or the piece is dropped; a signal via that joins fewer than two
    things, or only one layer, is dropped. Repeats until nothing changes."""
    E = 0.02
    pads = {}
    for c in comps:
        for p in c['pads']:
            if p['net']:
                pads.setdefault(p['net'], []).append(p)
    def on_pad(net, layer, x, y):
        return any((layer is None or layer in p['layers']) and abs(x - p['x']) <= p['w'] / 2 + E and
                   abs(y - p['y']) <= p['h'] / 2 + E for p in pads.get(net, []))
    segs, vias = [g for g in segs if math.hypot(g[4][0] - g[3][0], g[4][1] - g[3][1]) >= 0.001], list(vias)
    changed = True
    while changed:
        changed = False
        by_net = {}
        for i, g in enumerate(segs):
            by_net.setdefault(g[0], []).append(i)
        def touches(i, x, y, layer, net):
            if on_pad(net, layer, x, y) or any(v[0] == net and math.hypot(v[2] - x, v[3] - y) <= 0.05 for v in vias):
                return True
            return any(j != i and segs[j][1] == layer and seg_dist(x, y, *segs[j][3], *segs[j][4]) <= E for j in by_net[net])
        for i, (net, layer, w, a, b) in enumerate(segs):
            for end, other in ((a, b), (b, a)):
                if touches(i, end[0], end[1], layer, net):
                    continue
                # points along this piece where something else of the net meets it
                cut = []
                for j in by_net[net]:
                    if j != i and segs[j][1] == layer:
                        for q in (segs[j][3], segs[j][4]):
                            if seg_dist(q[0], q[1], *a, *b) <= E:
                                cut.append(q)
                for v in vias:
                    if v[0] == net and seg_dist(v[2], v[3], *a, *b) <= 0.05:
                        cut.append((v[2], v[3]))
                for p in pads.get(net, []):
                    if layer in p['layers'] and seg_dist(p['x'], p['y'], *a, *b) <= E:
                        cut.append((p['x'], p['y']))
                cut = [q for q in cut if math.hypot(q[0] - end[0], q[1] - end[1]) > 0.001]
                if cut:
                    q = min(cut, key=lambda q: math.hypot(q[0] - end[0], q[1] - end[1]))
                    segs[i] = (net, layer, w, q, other) if end is a else (net, layer, w, a, q)
                else:
                    segs[i] = None
                changed = True
                break
            if changed:
                break
        segs = [g for g in segs if g and math.hypot(g[4][0] - g[3][0], g[4][1] - g[3][1]) >= 0.001]
        if changed:
            continue
        for k, (net, vname, x, y) in enumerate(vias):
            if net in PLANES:
                continue
            n = sum(1 for g in segs if g[0] == net and seg_dist(x, y, *g[3], *g[4]) <= 0.05)
            n += 1 if on_pad(net, None, x, y) else 0
            # the layers it joins: a via whose copper is all on one layer (a track running straight
            # through it, say) joins nothing (rev 0.5 review)
            lay = {g[1] for g in segs if g[0] == net and seg_dist(x, y, *g[3], *g[4]) <= 0.05}
            lay |= {l for p in pads.get(net, []) for l in p['layers']
                    if abs(x - p['x']) <= p['w'] / 2 + E and abs(y - p['y']) <= p['h'] / 2 + E}
            if n < 2 or len(lay) < 2:
                del vias[k]
                changed = True
                break
    return segs, vias

def import_ses(s, ses, stubs=(), fvias=()):
    segs, vias = read_ses(ses)
    segs = [(n, l, sw, a, b) for n, l, a, b, sw in stubs] + segs
    vias = [(n, 'Via450' if (round(x, 4), round(y, 4)) in SMALL_VIAS else 'Via500', x, y) for n, x, y in fvias] + vias
    n0 = (len(segs), len(vias))
    segs, vias = prune(segs, vias, read_board(s))
    print(f'pruned {n0[0] - len(segs)} unused track pieces and {n0[1] - len(vias)} vias')
    netnum = {m.group(2): m.group(1) for m in re.finditer(r'^\t\(net (\d+) "([^"]*)"\)', s, re.M)}
    out = []
    for name, layer, w, (ax, ay), (bx, by) in segs:
        if math.hypot(bx - ax, by - ay) < 0.001:   # Freerouting leaves a few zero-length pieces
            continue
        out.append(f'(segment (start {ax:.4f} {ay:.4f}) (end {bx:.4f} {by:.4f}) (width {w:.3f}) (layer "{layer}") '
                   f'(net {netnum[name]}) (uuid "{uuid.uuid4()}"))')
    for name, vname, x, y in vias:
        d, dr = (0.6, 0.3) if '600' in vname else (0.45, 0.2) if '450' in vname else (0.5, 0.2)
        out.append(f'(via (at {x:.4f} {y:.4f}) (size {d}) (drill {dr}) (layers "F.Cu" "B.Cu") (net {netnum[name]}) (uuid "{uuid.uuid4()}"))')
    s = s.rstrip()
    assert s.endswith(')')
    s = s[:-1] + '\n'.join(out) + '\n)\n'
    open(PCB, 'w').write(s)
    print(f'{len(segs)} track segments, {len(vias)} vias written')

def strip_routes(s):
    s = re.sub(r'\n?\(segment [^\n]*\)', '', s)
    return re.sub(r'\n?\(via \(at [^\n]*\)', '', s)

def main():
    """python3 tools/autoroute.py <jar> [passes] [--dsn-only] [--continue previous.ses]
       python3 tools/autoroute.py --import board.ses
    --continue loads a previous run's tracks as unfixed routes, so Freerouting carries on from there."""
    if sys.argv[1] == '--import':   # a finished Freerouting run
        s = strip_routes(open(PCB).read())
        stubs, fvias = fanout(read_board(s))
        import_ses(s, sys.argv[2], stubs, fvias)
        return
    jar = sys.argv[1]
    passes = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith('--') else '8'
    prev = sys.argv[sys.argv.index('--continue') + 1] if '--continue' in sys.argv else None
    s = strip_routes(open(PCB).read())
    comps = read_board(s)
    stubs, fvias = fanout(comps)
    print(f'fanout: {len(fvias)} fixed vias')
    work = tempfile.mkdtemp()
    dsn, ses = os.path.join(work, 'board.dsn'), os.path.join(work, 'board.ses')
    write_dsn(comps, dsn, stubs, fvias, read_ses(prev) if prev else None)
    if '--dsn-only' in sys.argv:
        print(dsn)
        return
    shutil.copy(dsn, os.path.join(ROOT, 'hardware', '16mb_cd32x.dsn'))
    cmd = ['xvfb-run', '-a', 'java', '-jar', jar, '-de', dsn, '-do', ses, '-mp', passes]
    print('running', ' '.join(cmd), '(several minutes)')
    subprocess.run(cmd, cwd=work, capture_output=True, text=True)
    if not os.path.exists(ses):
        raise SystemExit(f'no SES written; see {work}/logs/freerouting.log')
    import_ses(s, ses, stubs, fvias)

if __name__ == "__main__":
    main()
