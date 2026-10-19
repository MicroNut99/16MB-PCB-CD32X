#!/usr/bin/env python3
"""Builds hardware/README.md: hand-written explanations, with every pin table generated from
tools/design.py so the tables match the schematic and the board exactly."""
import sys, os
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(REPO, 'tools'))
import design as D

def pins_of(ref):
    sym, val, conn = D.PARTS[ref]
    return sym, conn, {num: name for num, name, _, _ in D.SYMBOLS[sym][0]}

def numkey(n):
    return (len(n), n) if n.isdigit() else (0, n)

def table(ref, func, order=None):
    """func(pin_number, pin_name, net) -> description"""
    sym, conn, names = pins_of(ref)
    rows = ['| Pin | Name | Net | Function on this board |', '|---|---|---|---|']
    nums = order or sorted(names, key=lambda n: int(n) if n.isdigit() else n)
    for n in nums:
        net = conn.get(n, '—')
        rows.append(f'| {n} | {names[n]} | {net if net != "—" else "not connected"} | {func(n, names[n], conn.get(n))} |')
    return '\n'.join(rows)

# ---------- descriptions
def sram_func(num, name, net):
    if name.startswith('A'):
        if name in ('A20', 'A21'):
            return f'page bit {name[1:]} of the 2 MB page inside this chip (GreenPAK PG{name[1:]} via U4); 100k pull-down for standby'
        return 'word address (cart CA lines via U3/U4)'
    if name.startswith('IO'):
        k = int(name[2:])
        return ('low byte' if k < 8 else 'high byte') + (' data (via U5)' if k < 8 else ' data (via U12)')
    return {
        'nCE1': 'chip enable 1, active low: the cart /CE after the TPS3613 gate (both chips)',
        'CE2': 'chip enable 2, active high: picks this chip (GreenPAK PCS via U4); 100k pull-down',
        'nOE': 'output enable, active low: the cart /OE via U4',
        'nWE': 'write enable, active low: (/LWR AND /UWR) OR /CAS2 (U6 + U11): only while /CAS2 is low',
        'nBLE': 'low-byte enable IO0-IO7, active low (U6); 47k pull-up to VSRAM',
        'nBHE': 'high-byte enable IO8-IO15, active low (U6); 47k pull-up to VSRAM',
        'VCC': 'VSRAM (battery-backed supply from U8 VOUT)',
        'VSS': 'ground',
    }[name]

def sram_table():
    _, c1, names = pins_of('U1')
    _, c2, _ = pins_of('U2')
    rows = ['| Ball | Name | U1 net (front) | U2 net (back) | Function |', '|---|---|---|---|---|']
    for row in 'ABCDEFGH':
        for col in range(1, 7):
            n = f'{row}{col}'
            nm = names[n]
            mark = '' if c1[n] == c2[n] or nm == 'CE2' else ' ⇄'
            rows.append(f'| {n} | {nm} | {c1[n]} | {c2[n]}{mark} | {sram_func(n, nm, c1[n])} |')
    return '\n'.join(rows)

def u3_func(num, name, net):
    if 'OE' in name:
        return 'output enable, tied low: always driving'
    if name == 'VCC':
        return '+3.3 V'
    if name == 'GND':
        return 'ground'
    if name[1] == 'A':
        return f'input from the cart edge ({net} = 68000 A{net[2:]})'
    return f'output to SRAM {net.replace("SA", "A")} (both chips)'

def u4_func(num, name, net):
    if 'OE' in name:
        return 'output enable, tied low'
    if name == 'VCC':
        return '+3.3 V'
    if name == 'GND':
        return 'ground'
    if net is None:
        return 'unused output (its input is grounded)'
    if name[1] == 'A':
        if net == 'GND':
            return 'unused input, grounded so it does not float'
        return {
            'PG20': 'GreenPAK PG20 (5 V) in', 'PG21': 'GreenPAK PG21 (5 V) in',
            'PCS0': 'GreenPAK PCS0 (5 V) in', 'PCS1': 'GreenPAK PCS1 (5 V) in',
            'nCE': 'cart /CE (5 V) in', 'nOE': 'cart /OE (5 V) in'}.get(net, f'cart {net} (68000 A{net[2:]}) in')
    return {
        'SA20': 'SRAM A20 (both chips)', 'SA21': 'SRAM A21 (both chips)',
        'S_CE2_0': 'U1 CE2', 'S_CE2_1': 'U2 CE2', 'S_CEIN': 'U8 CEIN (the gated chip enable)',
        'S_nOE': 'SRAM /OE (both chips)'}.get(net, f'SRAM {net.replace("SA", "A")} (both chips)')

def u5_func(num, name, net):
    if name == 'DIR':
        return 'direction = cart /OE (5 V; TTL input on VCCA): low (read) B→A, SRAM to console; high (write) A→B'
    if name == 'nOE':
        return 'output enable, active low: nXCVR from U10 (on only while /CE and a strobe are low); R14 10k to +5V. TTL input on VCCA'
    if name == 'VCCA':
        return '+5 V: A port (console side) and the DIR, /OE inputs (C13 on U5, C15 on U12)'
    if name == 'VCCB':
        return '+3.3 V: B port (SRAM side) (C14 on U5, C16 on U12)'
    if name == 'GND':
        return 'ground'
    if name[0] == 'A':
        return f'console side, cart data D{net[2:]}: TTL input on writes, 5 V CMOS output on reads'
    return f'SRAM side, SRAM data bus {net} (3.3 V)'

def u6_func(num, name, net):
    return {
        '1A': '/LWR from the cart edge (5 V; LVC inputs are 5 V tolerant)', '1B': '/UWR from the cart edge',
        '1Y': 'S_nWR = /LWR AND /UWR: low while either write strobe is low (to U11, which adds /CAS2)',
        '2A': '/LWR', '2B': 'cart /OE', '2Y': 'SRAM /BLE = /LWR AND /OE: low on a low-byte write or any read',
        '3A': '/UWR', '3B': 'cart /OE', '3Y': 'SRAM /BHE = /UWR AND /OE: low on a high-byte write or any read',
        '4A': 'cart /OE', '4B': 'S_nWE (U11 output, the qualified /WE)', '4Y': 'nACC = /OE AND /WE: low during any read or a cart write',
        'GND': 'ground', 'VCC': '+3.3 V'}[name]

def u7_func(num, name, net):
    return {
        'IO0': 'input, /TIME: low for 68000 accesses to 0xA13000-0xA130FF, the register space',
        'IO1': 'input, /UWR: the upper-byte write strobe; its falling edge clocks the page registers',
        'IO2': 'input, CA1: register select (0 = 0xA130F0, window 0; 1 = 0xA130F2, window 1)',
        'IO3': 'input, CA2: must be 0 for a register write (decodes offsets 0 and 2 of each 8 bytes)',
        'IO4': 'input, CA21: which 2 MB window the current access is in, so which register drives the outputs',
        'IO5': 'input, /RESET: resets the registers to window 0 = page 0, window 1 = page 1',
        'IO6': 'unused', 'IO7': 'unused',
        'IO8': 'input, D8: page bit 0 (data written to the even byte)',
        'IO9': 'input, D9: page bit 1', 'IO10': 'input, D10: page bit 2',
        'IO11': 'output PG20: page bit 0 → SRAM A20 (via U4)',
        'IO12': 'output PG21: page bit 1 → SRAM A21 (via U4)',
        'IO13': 'output PCS0 = NOT page bit 2 → U1 CE2 (via U4)',
        'IO14': 'output PCS1 = page bit 2 → U2 CE2 (via U4)',
        'SDA': 'I2C data for programming (J2 pin 2, 4.7k pull-up R4)',
        'SCL': 'I2C clock for programming (J2 pin 3, 4.7k pull-up R5)',
        'VDD': '+5 V (C18)', 'VDD2': '+5 V, second I/O supply (C24)', 'GND': 'ground'}[name]

def u8_func(num, name, net):
    return {
        'VOUT': 'switched supply out = VSRAM: VDD (3.3 V) while the console is on, VBAT when it is off; 1 µF C20',
        'VDD': '+3.3 V from U9 (C19)',
        'GND': 'ground',
        'nMR': 'manual reset, tied high (not used)',
        'CEIN': 'chip-enable input: cart /CE, level-shifted by U4',
        'CEOUT': 'chip-enable output: /CE1 of both SRAMs. Follows CEIN (3-5 ns) when power is good; held at VOUT (deselected) during reset',
        'RESET': 'not used', 'nRESET': 'not used',
        'SENSE': 'power-fail input: +5 V through R2 330k / R3 120k; reset below 1.15 V, so below 4.31 V on +5 V',
        'VBAT': 'CR2450 positive (BT1)'}[name]

def u9_func(num, name, net):
    return {'IN': '+5 V from the cart edge (C21 2.2 µF)', 'GND': 'ground', 'EN': 'enable, tied to +5 V',
            'NC': 'not connected', 'OUT': '+3.3 V for U3, U4, the B side of U5/U12, U6, U10, U11 and U8 (C22 2.2 µF)'}[name]

def u11_func(num, name, net):
    return {'A': 'S_nWR from U6 gate 1 (/LWR AND /UWR)', 'B': '/CAS2 from cart edge B21 (5 V; 5 V tolerant input)',
            'GND': 'ground', 'VCC': '+3.3 V (C28)',
            'Y': 'S_nWE = S_nWR OR /CAS2: the SRAMs\' /WE, low only while a write strobe AND /CAS2 are low → U1/U2 G5, R12, U6 pin 13'}[name]

def u10_func(num, name, net):
    return {'A': 'cart /CE', 'B': 'nACC from U6 gate 4', 'GND': 'ground', 'VCC': '+3.3 V (C26)',
            'Y': 'nXCVR = /CE OR nACC: low only while the cart is selected AND a read or write strobe is low → U5, U12 /OE (pin 22); R14 10k to +5V'}[name]

def edge_table():
    names = {}
    for blk in [D.SYMBOLS.get('MD_CART_EDGE')]:
        pass
    func = {
        'nCE': ('in', 'cart chip enable (/CE0): low while the 68000 addresses the cart area', 'U10 A, U4 3A1 → U8 CEIN → SRAM /CE1'),
        'nOE': ('in', 'output enable: low on reads', 'U4 3A2 → SRAM /OE; U5, U12 DIR; U6 gates 2-4'),
        'nLWR': ('in', 'lower (odd) byte write strobe, D0-D7', 'U6 gates 1, 2'),
        'nCAS2': ('in', '/CAS2: low on a 68000 access to 0x000000-0x7FFFFF; qualifies every SRAM write', 'U11 B → SRAM /WE; R13 100k pull-up'),
        'nUWR': ('in', 'upper (even) byte write strobe, D8-D15', 'U6 gates 1, 3; GreenPAK IO1 (register clock)'),
        'nTIME': ('in', 'low for accesses to 0xA13000-0xA130FF', 'GreenPAK IO0'),
        'nRESET': ('in', 'system reset', 'GreenPAK IO5'),
        'nCART': ('out', 'held high: a Sega CD boots from CD, cart at 0x400000', 'R1 4.7k pull-up (always high: Sega CD mode), C27 10 nF'),
        '+5V': ('power', 'console 5 V', 'U9, U7, U5/U12 VCCA, R1, R2, R4, R5, R13, R14, J2; C23 10 µF bulk'),
        'GND': ('power', 'ground', 'In1.Cu plane (each finger: 1 mm strap, two vias)'),
    }
    rows = ['| Pad | Net | Dir | Signal | Goes to |', '|---|---|---|---|---|']
    def k(p):
        return (p[0], int(p[1:]))
    for pad in sorted(D.EDGE, key=k):
        net = D.EDGE[pad]
        if net.startswith('CA'):
            n = int(net[2:])
            to = 'GreenPAK IO4 (window select)' if n == 21 else f'U3 → SA{n - 1}' if n <= 16 else f'U4 → SA{n - 1}'
            if n in (1, 2):
                to += f', GreenPAK IO{n + 1}'
            rows.append(f'| {pad} | {net} | in | 68000 A{n} | {to} |')
        elif net.startswith('CD'):
            n = int(net[2:])
            to = f'{"U5" if n < 8 else "U12"} A{n % 8 + 1} ↔ SD{n}'
            if n in (8, 9, 10):
                to += f', GreenPAK IO{n} (page bit {n - 8})'
            rows.append(f'| {pad} | {net} | in/out | 68000 D{n} | {to} |')
        else:
            d, sig, to = func[net]
            rows.append(f'| {pad} | {net} | {d} | {sig} | {to} |')
    return '\n'.join(rows)

def passives():
    rows = ['| Ref | Value | Between | Purpose |', '|---|---|---|---|']
    for ref, val, a, b, why in D.RES:
        rows.append(f'| {ref} | {val} | {a} – {b} | {why} |')
    for ref, val, net, why in D.CAPS:
        rows.append(f'| {ref} | {val} | {net} – GND | {why} |')
    return '\n'.join(rows)

# ---------- the page table
def page_table():
    rows = ['| Page | Chip | CE2 U1 / U2 (PCS0 / PCS1) | A21 A20 (PG21 PG20) | 16 MB linear range |', '|---|---|---|---|---|']
    for p in range(8):
        chip = 'U1' if p < 4 else 'U2'
        rows.append(f'| {p} | {chip} | {"1 / 0" if p < 4 else "0 / 1"} | {(p >> 1) & 1} {p & 1} | '
                    f'0x{p * 0x200000:06X}-0x{p * 0x200000 + 0x1FFFFF:06X} |')
    return '\n'.join(rows)

T = {}
T['edge'] = edge_table()
T['sram'] = sram_table()
T['u3'] = table('U3', u3_func)
T['u4'] = table('U4', u4_func)
T['u5'] = table('U5', u5_func)
T['u12'] = table('U12', u5_func)
T['u6'] = table('U6', u6_func)
T['u7'] = table('U7', u7_func)
T['u8'] = table('U8', u8_func)
T['u9'] = table('U9', u9_func)
T['u10'] = table('U10', u10_func)
T['u11'] = table('U11', u11_func)
T['pass'] = passives()
T['pages'] = page_table()

src = open(os.path.join(os.path.dirname(__file__), 'docs', 'hardware_readme_body.md')).read()
for k, v in T.items():
    src = src.replace('{{' + k + '}}', v)
assert '{{' not in src, src[src.index('{{'):src.index('{{') + 20]
# the repository's front page: short intro, the whole reference, then the repository section
D_ = os.path.join(os.path.dirname(__file__), 'docs')
body = src.split('\n', 1)[1].lstrip('\n')          # drop the body's own title line
body = body.replace('](img/', '](hardware/img/').replace('](../docs/', '](docs/')
page = (open(os.path.join(D_, 'readme_head.md')).read() + '\n' + body.rstrip() + '\n\n'
        '## 13. Repository: files, changing the circuit, datasheets\n\n' + open(os.path.join(D_, 'readme_repo_section.md')).read())
open(os.path.join(REPO, 'README.md'), 'w').write(page)
open(os.path.join(REPO, 'hardware', 'README.md'), 'w').write(
    '# hardware/\n\nKiCad project, footprints, routing run and diagrams for the 16MB-PCB-CD32X board.\n\n'
    'The full hardware reference (every chip and pin, control lines, power, battery circuit, timing, '
    'the GreenPAK mapper, the 8 MB build) is the repository\'s main [README](../README.md).\n')
src = page
print('written', len(src), 'chars')
