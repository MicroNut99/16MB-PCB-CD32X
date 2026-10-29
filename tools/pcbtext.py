"""Reads a .kicad_pcb for the checkers. KiCad re-saves tracks, vias, pads and graphics over several
lines; tools/gen_pcb.py writes each on one line and the checkers' patterns expect that, so every such
item is put back on one line here (whitespace inside it collapsed to single spaces)."""
import re

ITEMS = ('(segment', '(via', '(pad', '(fp_line', '(fp_rect', '(fp_circle', '(fp_arc', '(fp_poly',
         '(gr_line', '(gr_rect', '(gr_circle', '(gr_arc', '(gr_poly')

def flat(s):
    out, i, n = [], 0, len(s)
    while i < n:
        j = min((k for k in (s.find(t, i) for t in ITEMS) if k >= 0), default=-1)
        if j < 0:
            out.append(s[i:]); break
        out.append(s[i:j])
        d, k = 0, j
        while True:
            c = s[k]; d += c == '('; d -= c == ')'
            if d == 0: break
            k += 1
        out.append(re.sub(r'\s+', ' ', s[j:k + 1]))
        i = k + 1
    return ''.join(out)

def read(path):
    return flat(open(path).read())
