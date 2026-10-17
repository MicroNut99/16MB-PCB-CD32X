#!/usr/bin/env python3
"""Autoroutes hardware/16mb_cd32x.kicad_pcb with Freerouting (Specctra DSN in, SES out) and writes the
tracks and vias back into the board file.

  python3 tools/autoroute.py <freerouting.jar> [passes]       (needs Java 17+, and Xvfb when headless)

Signals route on F.Cu and B.Cu. GND (In1.Cu) and +3V3 (In2.Cu) are planes: every SMD pad on them first
gets its own short stub and via to the plane (fanout(), here), then those two nets are left out of the
autorouting and the stubs are fixed obstacles. Rules: signals 0.15 mm track / 0.1 mm clearance, power 0.3 / 0.12, vias 0.45 / 0.2 mm.
No top copper under the coin cell, nothing inside the mounting-hole keep-outs.
The board's own tracks and vias are replaced on every run."""
import os, re, sys, math, subprocess, uuid, shutil, tempfile
sys.path.insert(0, os.path.dirname(__file__))

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PCB = os.path.join(ROOT, 'hardware', '16mb_cd32x.kicad_pcb')
POWER = {'+5V', '+3V3', 'VSRAM', 'VBAT', 'GND'}
PLANES = {'GND': 'In1.Cu', '+3V3': 'In2.Cu'}
LAYERS = ['F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu']
OUTLINE = (63.68, 136.01, 147.48, 185.01)
HOLES = [(70.580827, 149.513838), (140.580827, 149.513838)]
BT = (105.5, 163.25)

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

VIA_D, VIA_CLR, STUB_W = 0.45, 0.12, 0.2
FINGER_TOP = 177.6   # the cart-edge fingers start below this line: no vias, no stray copper

def fanout(comps):
    """one stub + via per SMD pad of a plane net; returns [(net, layer, (x1, y1), (x2, y2))] and [(net, x, y)]"""
    pads = [(c, p) for c in comps for p in c['pads'] if p['layers']]
    stubs, vias = [], []
    def clear_pt(x, y, r, net, layers, bounds=True):
        if bounds and not (OUTLINE[0] + 0.5 + r < x < OUTLINE[2] - 0.5 - r and OUTLINE[1] + 0.5 + r < y < FINGER_TOP - 0.6 - r):
            return False
        for hx, hy in HOLES:
            if math.hypot(x - hx, y - hy) < 4.25 + r:
                return False
        if 'F.Cu' in layers and math.hypot(x - BT[0], y - BT[1]) < 10.5 + r:
            return False
        for c, p in pads:
            if p['net'] == net or not set(layers) & set(p['layers']):
                continue
            dx = max(abs(x - p['x']) - p['w'] / 2, 0)
            dy = max(abs(y - p['y']) - p['h'] / 2, 0)
            if math.hypot(dx, dy) < r + VIA_CLR:
                return False
        for n2, vx, vy in vias:
            if n2 != net and math.hypot(x - vx, y - vy) < VIA_D + VIA_CLR:
                return False
        for n2, l2, (ax, ay), (bx, by) in stubs:
            if n2 == net or l2 not in layers:
                continue
            for t in (0, 0.25, 0.5, 0.75, 1):
                if math.hypot(x - (ax + t * (bx - ax)), y - (ay + t * (by - ay))) < r + STUB_W / 2 + VIA_CLR:
                    return False
        return True
    for c, p in pads:
        if p['net'] not in PLANES or p['typ'] != 'smd':
            continue
        layer = p['layers'][0]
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
        for vx, vy in cands:
            if not clear_pt(vx, vy, VIA_D / 2, p['net'], ['F.Cu', 'B.Cu']):
                continue
            ok = True
            for t in (0.3, 0.5, 0.7, 0.9):
                if not clear_pt(p['x'] + t * (vx - p['x']), p['y'] + t * (vy - p['y']), STUB_W / 2, p['net'], [layer], bounds=False):
                    ok = False
                    break
            if ok:
                vias.append((p['net'], vx, vy))
                stubs.append((p['net'], layer, (p['x'], p['y']), (vx, vy)))
                break
        else:
            print(f'  fanout: no room next to {c["ref"]}.{p["num"]} ({p["net"]})')
    return stubs, vias

def write_dsn(comps, path, stubs, fvias):
    padstacks, images, nets = {}, [], {}
    o = ['(pcb 16mb_cd32x', '(parser (string_quote ") (space_in_quoted_tokens on) (host_cad "KiCad\'s Pcbnew") (host_version "9.0"))',
         '(resolution um 10) (unit um)', '(structure']
    for i, l in enumerate(('F.Cu', 'B.Cu')):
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
    for hx, hy in HOLES:
        o.append(f'(keepout "" (circle signal 8500 {um(hx)} {-um(hy)}))')
        o.append(f'(via_keepout "" (circle signal 8500 {um(hx)} {-um(hy)}))')
    ring = ' '.join(f'{um(BT[0] + 10.5 * math.cos(math.radians(a)))} {-um(BT[1] + 10.5 * math.sin(math.radians(a)))}' for a in range(0, 361, 15))
    o.append(f'(keepout "coin" (polygon F.Cu 0 {ring}))')
    o.append(f'(via_keepout "coin" (polygon F.Cu 0 {ring}))')
    o.append('(via "Via[0-3]_450:200_um" "Via[0-3]_600:300_um")')
    o.append('(rule (width 150) (clearance 100) (clearance 100 (type smd_smd)))')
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
                    if l not in ('F.Cu', 'B.Cu'):   # the DSN has only the two signal layers; a shape on
                        continue                      # In1/In2 makes Freerouting stop at a warning dialog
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
    for d, dr in ((450, 200), (600, 300)):
        lib.append(f'(padstack "Via[0-3]_{d}:{dr}_um" ' + ' '.join(f'(shape (circle {l} {d}))' for l in ('F.Cu', 'B.Cu')) + ' (attach off))')
    lib.append(')')
    o += lib
    o.append('(network')
    for net, pins in sorted(nets.items()):
        o.append(f'(net "{net}" (pins {" ".join(pins)}))')
    sig = [n for n in nets if n not in POWER]
    pw = [n for n in nets if n in POWER]
    o.append('(class kicad_default ' + ' '.join(f'"{n}"' for n in sorted(sig)) +
             ' (circuit (use_via "Via[0-3]_450:200_um")) (rule (width 150) (clearance 100)))')
    o.append('(class Power ' + ' '.join(f'"{n}"' for n in sorted(pw)) +
             ' (circuit (use_via "Via[0-3]_600:300_um")) (rule (width 300) (clearance 120)))')
    o.append(')')
    w = ['(wiring']
    for net, layer, (ax, ay), (bx, by) in stubs:
        w.append(f'(wire (path {layer} {um(STUB_W)} {um(ax)} {-um(ay)} {um(bx)} {-um(by)}) (type fix))')
    for net, x, y in fvias:
        w.append(f'(via "Via[0-3]_450:200_um" {um(x)} {-um(y)} (type fix))')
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

def import_ses(s, ses, stubs=(), fvias=()):
    segs, vias = read_ses(ses)
    segs = [(n, l, STUB_W, a, b) for n, l, a, b in stubs] + segs
    vias = [(n, 'Via450', x, y) for n, x, y in fvias] + vias
    netnum = {m.group(2): m.group(1) for m in re.finditer(r'^\t\(net (\d+) "([^"]*)"\)', s, re.M)}
    out = []
    for name, layer, w, (ax, ay), (bx, by) in segs:
        out.append(f'(segment (start {ax:.4f} {ay:.4f}) (end {bx:.4f} {by:.4f}) (width {w:.3f}) (layer "{layer}") '
                   f'(net {netnum[name]}) (uuid "{uuid.uuid4()}"))')
    for name, vname, x, y in vias:
        d, dr = (0.6, 0.3) if '600' in vname else (0.45, 0.2)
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
    if sys.argv[1] == '--import':   # python3 tools/autoroute.py --import board.ses  (a finished Freerouting run)
        s = strip_routes(open(PCB).read())
        stubs, fvias = fanout(read_board(s))
        import_ses(s, sys.argv[2], stubs, fvias)
        return
    jar = sys.argv[1]
    passes = sys.argv[2] if len(sys.argv) > 2 else '8'
    s = strip_routes(open(PCB).read())
    comps = read_board(s)
    stubs, fvias = fanout(comps)
    print(f'fanout: {len(fvias)} plane vias')
    work = tempfile.mkdtemp()
    dsn, ses = os.path.join(work, 'board.dsn'), os.path.join(work, 'board.ses')
    write_dsn(comps, dsn, stubs, fvias)
    if len(sys.argv) > 3 and sys.argv[3] == '--dsn-only':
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
