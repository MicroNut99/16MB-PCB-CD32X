"""16MB-PCB-CD32X - the whole circuit as data: every part, every pin, every net.

tools/gen_schematic.py turns this into the KiCad schematic (hardware/16mb_cd32x.kicad_sch) and the
netlist / BOM reports. Change the circuit here, not in the .kicad_sch, then run the generator again.

Sources for every pin number (checked Oct 17 2026):
  CY62187EV30      Infineon datasheet 001-48998 Rev *N, Figure 1 (ball map) and Figure 10 (package)
  SN74LVC16244A    TI datasheet, DGG (TSSOP-48) pin table
  SN74LVC4245A     TI datasheet SCAS375, DB/DW/PW (24-pin) pin functions table (rev 0.5: replaces the 16245)
  SN74LVC08A       TI datasheet (SN74LVC08A-Q1 SCES480E), PW (TSSOP-14) pin table
  SN74LVC1G32      DBV (SOT-23-5): 1, 2 inputs, 3 GND, 4 Y, 5 VCC (OR gate: the two inputs are interchangeable)
  SLG46826         Renesas datasheet, TSSOP-20 pin table
  TPS3613-01       TI datasheet, DGS (MSOP-10) pin table
  TLV75533P        TI datasheet TLV755P, DBV (SOT-23-5) pin table
  edge connector   MiGeRA's Mega RAM-Cart v01 (MegaDriveCart library, CERN OHL v1.2) - pads as built

Net names: CA1..CA21 = 68000 address A1..A21 at the cart edge, CD0..CD15 = data at the cart edge,
SA0..SA21 / SD0..SD15 = the SRAM side (3.3 V), n... = active low.
"""

# ---- the cart edge (pad -> net). Pads as wired on v01 (its symbol names the address lines 0-based:
# its "A0" at pad A17 is the 68000's A1).
EDGE = {
    'A17': 'CA1', 'A15': 'CA2', 'A13': 'CA3', 'A11': 'CA4', 'A09': 'CA5', 'A07': 'CA6', 'A05': 'CA7',
    'A03': 'CA8', 'B04': 'CA9', 'B05': 'CA10', 'A04': 'CA11', 'A06': 'CA12', 'A08': 'CA13', 'A10': 'CA14',
    'A12': 'CA15', 'A14': 'CA16', 'A16': 'CA17', 'B06': 'CA18', 'B07': 'CA19', 'B08': 'CA20', 'B09': 'CA21',
    'A20': 'CD0', 'A23': 'CD1', 'A26': 'CD2', 'A29': 'CD3', 'A28': 'CD4', 'A25': 'CD5', 'A22': 'CD6',
    'A19': 'CD7', 'A21': 'CD8', 'A24': 'CD9', 'A27': 'CD10', 'A30': 'CD11', 'B25': 'CD12', 'B24': 'CD13',
    'B23': 'CD14', 'B22': 'CD15',
    'B17': 'nCE', 'B16': 'nOE', 'B28': 'nLWR', 'B29': 'nUWR', 'B31': 'nTIME', 'B27': 'nRESET',
    'B32': 'nCART', 'B21': 'nCAS2',
    'A02': '+5V', 'A31': '+5V', 'A01': 'GND', 'A18': 'GND', 'A32': 'GND',
}
# every other edge pad (A22/A23 of the 68000, video, sound, /AS, /DTACK, ...) is left open, as on v01

# ---- part definitions: pins = [(number, name, type, side)]  side L/R = drawn on the left/right
def P(num, name, typ, side):
    return (str(num), name, typ, side)

def sram_pins():
    # Figure 1, rows A..H, columns 1..6 (datasheet Rev *N)
    grid = {
        'A': ['nBLE', 'nOE', 'A0', 'A1', 'A2', 'CE2'],
        'B': ['IO8', 'nBHE', 'A3', 'A4', 'nCE1', 'IO0'],
        'C': ['IO9', 'IO10', 'A5', 'A6', 'IO1', 'IO2'],
        'D': ['VSS', 'IO11', 'A17', 'A7', 'IO3', 'VCC'],
        'E': ['VCC', 'IO12', 'A21', 'A16', 'IO4', 'VSS'],
        'F': ['IO14', 'IO13', 'A14', 'A15', 'IO5', 'IO6'],
        'G': ['IO15', 'A19', 'A12', 'A13', 'nWE', 'IO7'],
        'H': ['A18', 'A8', 'A9', 'A10', 'A11', 'A20'],
    }
    pins = []
    for row, names in grid.items():
        for col, n in enumerate(names, 1):
            if n.startswith('A'):
                t, s = 'input', 'L'
            elif n.startswith('IO'):
                t, s = 'bidirectional', 'R'
            elif n in ('VCC', 'VSS'):
                t, s = 'power_in', 'R'
            else:
                t, s = 'input', 'L'
            pins.append(P(f'{row}{col}', n, t, s))
    return pins

def lvc16244_pins():
    t = {1: '1OE', 2: '1Y1', 3: '1Y2', 4: 'GND', 5: '1Y3', 6: '1Y4', 7: 'VCC', 8: '2Y1', 9: '2Y2', 10: 'GND',
         11: '2Y3', 12: '2Y4', 13: '3Y1', 14: '3Y2', 15: 'GND', 16: '3Y3', 17: '3Y4', 18: 'VCC', 19: '4Y1',
         20: '4Y2', 21: 'GND', 22: '4Y3', 23: '4Y4', 24: '4OE', 25: '3OE', 26: '4A4', 27: '4A3', 28: 'GND',
         29: '4A2', 30: '4A1', 31: 'VCC', 32: '3A4', 33: '3A3', 34: 'GND', 35: '3A2', 36: '3A1', 37: '2A4',
         38: '2A3', 39: 'GND', 40: '2A2', 41: '2A1', 42: 'VCC', 43: '1A4', 44: '1A3', 45: 'GND', 46: '1A2',
         47: '1A1', 48: '2OE'}
    out = []
    for n, nm in t.items():
        if nm in ('GND', 'VCC'):
            out.append(P(n, nm, 'power_in', 'R'))
        elif nm[1] == 'Y':
            out.append(P(n, nm, 'tri_state', 'R'))
        else:
            out.append(P(n, nm, 'input', 'L'))
    return out

def lvc4245_pins():
    """SN74LVC4245A: 8-bit dual-supply transceiver. A port on VCCA = 5 V (TTL inputs, 5 V CMOS outputs),
    B port on VCCB = 3.3 V. DIR and /OE are referenced to VCCA with TTL thresholds (VIH 2 V).
    /OE low: DIR low = B to A, DIR high = A to B."""
    t = {1: 'VCCA', 2: 'DIR', 3: 'A1', 4: 'A2', 5: 'A3', 6: 'A4', 7: 'A5', 8: 'A6', 9: 'A7', 10: 'A8',
         11: 'GND', 12: 'GND', 13: 'GND', 14: 'B8', 15: 'B7', 16: 'B6', 17: 'B5', 18: 'B4', 19: 'B3',
         20: 'B2', 21: 'B1', 22: 'nOE', 23: 'VCCB', 24: 'VCCB'}
    out = []
    for n, nm in t.items():
        if nm in ('GND', 'VCCA', 'VCCB'):
            out.append(P(n, nm, 'power_in', 'R'))
        elif nm[0] in 'AB' and nm[1:].isdigit():
            out.append(P(n, nm, 'bidirectional', 'L' if nm[0] == 'A' else 'R'))
        else:
            out.append(P(n, nm, 'input', 'L'))
    return out

def lvc16245_pins():
    t = {1: '1DIR', 2: '1B1', 3: '1B2', 4: 'GND', 5: '1B3', 6: '1B4', 7: 'VCC', 8: '1B5', 9: '1B6', 10: 'GND',
         11: '1B7', 12: '1B8', 13: '2B1', 14: '2B2', 15: 'GND', 16: '2B3', 17: '2B4', 18: 'VCC', 19: '2B5',
         20: '2B6', 21: 'GND', 22: '2B7', 23: '2B8', 24: '2DIR', 25: '2OE', 26: '2A8', 27: '2A7', 28: 'GND',
         29: '2A6', 30: '2A5', 31: 'VCC', 32: '2A4', 33: '2A3', 34: 'GND', 35: '2A2', 36: '2A1', 37: '1A8',
         38: '1A7', 39: 'GND', 40: '1A6', 41: '1A5', 42: 'VCC', 43: '1A4', 44: '1A3', 45: 'GND', 46: '1A2',
         47: '1A1', 48: '1OE'}
    out = []
    for n, nm in t.items():
        if nm in ('GND', 'VCC'):
            out.append(P(n, nm, 'power_in', 'R'))
        elif nm[1] in 'AB' and nm[1:] not in ('DIR',):
            out.append(P(n, nm, 'bidirectional', 'L' if nm[1] == 'A' else 'R'))
        else:
            out.append(P(n, nm, 'input', 'L'))
    return out

LVC08 = [P(1, '1A', 'input', 'L'), P(2, '1B', 'input', 'L'), P(3, '1Y', 'output', 'R'), P(4, '2A', 'input', 'L'),
         P(5, '2B', 'input', 'L'), P(6, '2Y', 'output', 'R'), P(7, 'GND', 'power_in', 'R'), P(8, '3Y', 'output', 'R'),
         P(9, '3A', 'input', 'L'), P(10, '3B', 'input', 'L'), P(11, '4Y', 'output', 'R'), P(12, '4A', 'input', 'L'),
         P(13, '4B', 'input', 'L'), P(14, 'VCC', 'power_in', 'R')]

SLG46826 = [P(1, 'IO14', 'bidirectional', 'R'), P(2, 'IO13', 'bidirectional', 'R'), P(3, 'IO12', 'bidirectional', 'R'),
            P(4, 'IO11', 'bidirectional', 'R'), P(5, 'IO10', 'bidirectional', 'L'), P(6, 'IO9', 'bidirectional', 'L'),
            P(7, 'VDD2', 'power_in', 'R'), P(8, 'IO8', 'bidirectional', 'L'), P(9, 'IO7', 'output', 'R'),
            P(10, 'GND', 'power_in', 'R'), P(11, 'IO6', 'output', 'R'), P(12, 'SDA', 'bidirectional', 'R'),
            P(13, 'SCL', 'input', 'R'), P(14, 'IO5', 'bidirectional', 'L'), P(15, 'IO4', 'bidirectional', 'L'),
            P(16, 'IO3', 'bidirectional', 'L'), P(17, 'IO2', 'bidirectional', 'L'), P(18, 'IO1', 'bidirectional', 'L'),
            P(19, 'IO0', 'bidirectional', 'L'), P(20, 'VDD', 'power_in', 'R')]

TPS3613 = [P(1, 'VOUT', 'power_out', 'R'), P(2, 'VDD', 'power_in', 'L'), P(3, 'GND', 'power_in', 'L'),
           P(4, 'nMR', 'input', 'L'), P(5, 'CEIN', 'input', 'L'), P(6, 'CEOUT', 'output', 'R'),
           P(7, 'RESET', 'output', 'R'), P(8, 'SENSE', 'input', 'L'), P(9, 'nRESET', 'output', 'R'),
           P(10, 'VBAT', 'power_in', 'L')]

TLV755 = [P(1, 'IN', 'power_in', 'L'), P(2, 'GND', 'power_in', 'L'), P(3, 'EN', 'input', 'L'),
          P(4, 'NC', 'no_connect', 'R'), P(5, 'OUT', 'power_out', 'R')]

LVC1G32 = [P(1, 'A', 'input', 'L'), P(2, 'B', 'input', 'L'), P(3, 'GND', 'power_in', 'R'), P(4, 'Y', 'output', 'R'),
           P(5, 'VCC', 'power_in', 'R')]
TWO = [P(1, '1', 'passive', 'L'), P(2, '2', 'passive', 'R')]
BAT = [P(1, '+', 'passive', 'R'), P(2, '-', 'passive', 'R')]
HDR4 = [P(1, '1', 'passive', 'R'), P(2, '2', 'passive', 'R'), P(3, '3', 'passive', 'R'), P(4, '4', 'passive', 'R')]

# symbol name -> (pins, footprint, default value, reference prefix, description)
SYMBOLS = {
    'CY62187EV30': (sram_pins(), '16MB_CD32X:FBGA-48_8x9.5mm_6x8_P0.75mm', 'CY62187EV30LL-55BAXI', 'U',
                    '64 Mbit (4M x 16) SRAM, 2.2-3.6 V, 48-ball FBGA'),
    'SN74LVC16244A': (lvc16244_pins(), 'Package_SO:TSSOP-48_6.1x12.5mm_P0.5mm', 'SN74LVC16244ADGGR', 'U',
                      '16-bit buffer, 3.3 V, 5 V tolerant inputs, Ioff'),
    'SN74LVC4245A': (lvc4245_pins(), '16MB_CD32X:TSSOP-24_4.4x7.8mm_P0.65mm', 'SN74LVC4245APWR', 'U',
                     '8-bit transceiver, 5 V A port (console) / 3.3 V B port (SRAM)'),
    'SN74LVC16245A': (lvc16245_pins(), 'Package_SO:TSSOP-48_6.1x12.5mm_P0.5mm', 'SN74LVC16245ADGGR', 'U',
                      '16-bit transceiver, 3.3 V, 5 V tolerant I/O, Ioff'),
    'SN74LVC08A': (LVC08, 'Package_SO:TSSOP-14_4.4x5mm_P0.65mm', 'SN74LVC08APWR', 'U', 'quad AND, 3.3 V'),
    'SLG46826': (SLG46826, 'Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm', 'SLG46826G', 'U', 'GreenPAK, mapper'),
    'TPS3613-01': (TPS3613, 'Package_SO:MSOP-10_3x3mm_P0.5mm', 'TPS3613-01DGSR', 'U',
                   'battery-backup supervisor with chip-enable gating'),
    'SN74LVC1G32': (LVC1G32, 'Package_TO_SOT_SMD:SOT-23-5', 'SN74LVC1G32DBVR', 'U', 'single OR, 3.3 V, 5 V tolerant inputs'),
    'TLV75533P': (TLV755, 'Package_TO_SOT_SMD:SOT-23-5', 'TLV75533PDBVR', 'U', 'LDO 3.3 V 500 mA'),
    'R': (TWO, 'Resistor_SMD:R_0603_1608Metric', '100k', 'R', 'resistor'),
    'C': (TWO, 'Capacitor_SMD:C_0603_1608Metric', '100n', 'C', 'capacitor'),
    'BATTERY': (BAT, '16MB_CD32X:BT_CR2450_Tabbed', 'CR2450', 'BT', 'CR2450 with solder tabs, insulated, soldered by hand (as the Sega CD Backup RAM cart)'),
    'HEADER4': (HDR4, 'Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical', 'GreenPAK I2C', 'J',
                'programming header: 5V SDA SCL GND'),
}

# ---- the parts: ref -> (symbol, value or None, {pin number: net})  (unlisted pins = no connect)
PARTS = {}

def sram(ref, ce2):
    m = {}
    for num, name, _, _ in SYMBOLS['CY62187EV30'][0]:
        if name.startswith('A'):
            m[num] = 'SA' + name[1:]
        elif name.startswith('IO'):
            m[num] = 'SD' + name[2:]
        else:
            m[num] = {'VCC': 'VSRAM', 'VSS': 'GND', 'nCE1': 'S_nCE1', 'CE2': ce2, 'nOE': 'S_nOE',
                      'nWE': 'S_nWE', 'nBHE': 'S_nBHE', 'nBLE': 'S_nBLE'}[name]
    return m

PARTS['U1'] = ('CY62187EV30', None, sram('U1', 'S_CE2_0'))   # pages 0-3 (front)

PARTS['U2'] = ('CY62187EV30', None, sram('U2', 'S_CE2_1'))   # pages 4-7 (back, under the coin cell; rev 0.5: same ball map as U1, no pin swap)

def buf(ins):  # 16244: ins = {'1A1': net in, ...} -> outputs named by the caller
    m = {}
    for num, name, _, _ in SYMBOLS['SN74LVC16244A'][0]:
        if name == 'GND':
            m[num] = 'GND'
        elif name == 'VCC':
            m[num] = '+3V3'
        elif name.endswith('OE'):
            m[num] = 'GND'                       # always on (the outputs only drive the SRAM side)
    return m

U3 = buf(None)   # address A1..A16 -> SA0..SA15
U4 = buf(None)   # address A17..A20, pages, chip selects, /CE, /OE
p16244 = {name: num for num, name, _, _ in SYMBOLS['SN74LVC16244A'][0]}
for i in range(16):
    g, b = i // 4 + 1, i % 4 + 1
    U3[p16244[f'{g}A{b}']] = f'CA{i + 1}'
    U3[p16244[f'{g}Y{b}']] = f'SA{i}'
u4map = [('CA17', 'SA16'), ('CA18', 'SA17'), ('CA19', 'SA18'), ('CA20', 'SA19'),
         ('PG20', 'SA20'), ('PG21', 'SA21'), ('PCS0', 'S_CE2_0'), ('PCS1', 'S_CE2_1'),
         ('nCE', 'S_CEIN'), ('nOE', 'S_nOE')]
for i in range(16):
    g, b = i // 4 + 1, i % 4 + 1
    if i < len(u4map):
        U4[p16244[f'{g}A{b}']] = u4map[i][0]
        U4[p16244[f'{g}Y{b}']] = u4map[i][1]
    else:
        U4[p16244[f'{g}A{b}']] = 'GND'          # unused inputs tied low, outputs open
PARTS['U3'] = ('SN74LVC16244A', None, U3)
PARTS['U4'] = ('SN74LVC16244A', None, U4)

# rev 0.5: the data bus goes through two SN74LVC4245A (U5 = D0-D7, U12 = D8-D15), A port on +5V so
# the console only ever sees 5 V levels (reads drive 5 V CMOS, writes are taken at TTL levels), B port
# on +3V3 for the SRAMs. DIR = cart /OE: low (read) B -> A, SRAM to console; high A -> B.
def lvc4245(base):
    m = {}
    for num, name, _, _ in SYMBOLS['SN74LVC4245A'][0]:
        if name == 'GND':
            m[num] = 'GND'
        elif name == 'VCCA':
            m[num] = '+5V'
        elif name == 'VCCB':
            m[num] = '+3V3'
        elif name == 'DIR':
            m[num] = 'nOE'
        elif name == 'nOE':
            m[num] = 'nXCVR'   # on only while the cart is selected AND a read or write strobe is low (U10); R14 pulls it to +5V
        else:
            m[num] = ('CD' if name[0] == 'A' else 'SD') + str(base + int(name[1]) - 1)
    return m
PARTS['U5'] = ('SN74LVC4245A', None, lvc4245(0))
PARTS['U12'] = ('SN74LVC4245A', None, lvc4245(8))

PARTS['U6'] = ('SN74LVC08A', None, {
    '1': 'nLWR', '2': 'nUWR', '3': 'S_nWR',      # a byte strobe is low (not yet qualified by /CAS2: U11)
    '4': 'nLWR', '5': 'nOE', '6': 'S_nBLE',       # low byte on a low-byte write or any read
    '9': 'nUWR', '10': 'nOE', '8': 'S_nBHE',      # high byte on a high-byte write or any read
    '12': 'nOE', '13': 'S_nWE', '11': 'nACC',     # rev 0.3: low while a read or a write strobe is active
    '7': 'GND', '14': '+3V3'})

PARTS['U7'] = ('SLG46826', None, {   # rev 0.3 (review): even-byte registers 0xA130F0 / 0xA130F2 via /UWR, D8..D10
    '19': 'nTIME', '18': 'nUWR', '17': 'CA1', '16': 'CA2', '15': 'CA21', '14': 'nRESET',
    '8': 'CD8', '6': 'CD9', '5': 'CD10',
    '4': 'PG20', '3': 'PG21', '2': 'PCS0', '1': 'PCS1',
    '12': 'GP_SDA', '13': 'GP_SCL', '20': '+5V', '7': '+5V', '10': 'GND'})

PARTS['U8'] = ('TPS3613-01', None, {
    '1': 'VSRAM', '2': '+3V3', '3': 'GND', '4': '+3V3', '5': 'S_CEIN', '6': 'S_nCE1',
    '8': 'SENSE', '10': 'VBAT'})                 # 7 RESET and 9 /RESET not used

PARTS['U9'] = ('TLV75533P', None, {'1': '+5V', '2': 'GND', '3': '+5V', '5': '+3V3'})
PARTS['U10'] = ('SN74LVC1G32', None, {'1': 'nCE', '2': 'nACC', '3': 'GND', '4': 'nXCVR', '5': '+3V3'})   # U5 enable
# rev 0.4: writes need /CAS2 (edge B21) low, as on MD-32X-RAM-Cart-32Bit (its 74HC138 is enabled by B21).
# Through the 32X, /CE can be low (an SH2 cart read) while the 68000 writes elsewhere; without /CAS2
# that write's /LWR or /UWR would land in the SRAM.
PARTS['U11'] = ('SN74LVC1G32', None, {'1': 'S_nWR', '2': 'nCAS2', '3': 'GND', '4': 'S_nWE', '5': '+3V3'})

PARTS['BT1'] = ('BATTERY', None, {'1': 'VBAT', '2': 'GND'})
PARTS['J2'] = ('HEADER4', None, {'1': '+5V', '2': 'GP_SDA', '3': 'GP_SCL', '4': 'GND'})

RES = [  # ref, value, net1, net2, why
    ('R1', '4.7k', '+5V', 'nCART', '/CART pull-up (as v01 R1): /CART always high, the Sega CD boots from CD with the cart at 0x400000 (rev 0.5: no MD/CD switch)'),
    ('R2', '330k', '+5V', 'SENSE', 'power-fail divider: trips at 1.15 V x 450/120 = 4.3 V'),
    ('R3', '120k', 'SENSE', 'GND', 'power-fail divider'),
    ('R4', '4.7k', '+5V', 'GP_SDA', 'I2C pull-up for programming the GreenPAK'),
    ('R5', '4.7k', '+5V', 'GP_SCL', 'I2C pull-up'),
    ('R6', '100k', 'S_CE2_0', 'GND', 'keeps U1 deselected while the console is off (datasheet: CE2 at CMOS level)'),
    ('R7', '100k', 'S_CE2_1', 'GND', 'keeps U2 deselected while the console is off'),
    ('R8', '100k', 'SA20', 'GND', 'A20 at CMOS level in standby (datasheet)'),
    ('R9', '100k', 'SA21', 'GND', 'A21 at CMOS level in standby (datasheet)'),
    ('R10', '47k', 'VSRAM', 'S_nBLE', 'BLE at CMOS level in standby (datasheet); 47k against LVC Ioff (review)'),
    ('R11', '47k', 'VSRAM', 'S_nBHE', 'BHE at CMOS level in standby (datasheet)'),
    ('R12', '47k', 'VSRAM', 'S_nWE', 'no stray write while U6 is unpowered'),
    ('R13', '100k', '+5V', 'nCAS2', '/CAS2 high (no writes) if a console does not drive B21 (review, rev 0.4)'),
    ('R14', '10k', '+5V', 'nXCVR', 'U5/U12 /OE high (off) while +3V3 and U10 come up: the LVC4245A wants /OE to ramp with VCCA (rev 0.5)'),
]
for ref, val, a, b, why in RES:
    PARTS[ref] = ('R', val, {'1': a, '2': b})

CAPS = [  # ref, value, net, why
    ('C1', '100n', 'VSRAM', 'U1 ball D6'), ('C2', '100n', 'VSRAM', 'U1 ball E1'),
    ('C3', '100n', 'VSRAM', 'U2 ball D6'), ('C4', '100n', 'VSRAM', 'U2 ball E1'),
    ('C5', '100n', '+3V3', 'U3 pin 7'), ('C6', '100n', '+3V3', 'U3 pin 18'), ('C7', '100n', '+3V3', 'U3 pin 31'),
    ('C8', '100n', '+3V3', 'U3 pin 42'),
    ('C9', '100n', '+3V3', 'U4 pin 7'), ('C10', '100n', '+3V3', 'U4 pin 18'), ('C11', '100n', '+3V3', 'U4 pin 31'),
    ('C12', '100n', '+3V3', 'U4 pin 42'),
    ('C13', '100n', '+5V', 'U5 VCCA (pin 1)'), ('C14', '100n', '+3V3', 'U5 VCCB (pins 23, 24)'), ('C15', '100n', '+5V', 'U12 VCCA (pin 1)'),
    ('C16', '100n', '+3V3', 'U12 VCCB (pins 23, 24)'),
    ('C17', '100n', '+3V3', 'U6 pin 14'), ('C18', '100n', '+5V', 'U7 VDD / VDD2'),
    ('C19', '100n', '+3V3', 'U8 VDD'), ('C20', '1u', 'VSRAM', 'U8 VOUT'),
    ('C21', '2.2u', '+5V', 'U9 IN (datasheet: >= 1 uF; 2.2u for DC-bias derating)'),
    ('C22', '2.2u', '+3V3', 'U9 OUT (datasheet: >= 1 uF effective, X5R/X7R)'),
    ('C23', '10u', '+5V', 'bulk at the edge connector'),
    ('C24', '100n', '+5V', 'U7 VDD2 (pin 7)'), ('C25', '10u', 'VSRAM', 'SRAM bulk'), ('C26', '100n', '+3V3', 'U10'), ('C28', '100n', '+3V3', 'U11'), ('C29', '4.7u', '+5V', 'U5/U12 VCCA bulk, next to the 5 V drivers (review, rev 0.5)'),
    ('C27', '10n', 'nCART', '/CART: damps crosstalk from the bus onto this high-impedance line (review)'),
]
for ref, val, net, why in CAPS:
    PARTS[ref] = ('C', val, {'1': net, '2': 'GND'})

# parts whose footprint differs from their symbol's default. C1 and C2 sit on the back right under U1,
# between its GND via stubs and its fan-out vias, where an 0603 pad leaves no clearance (rev 0.5 DRC)
FP_OVERRIDE = {'C1': 'Capacitor_SMD:C_0402_1005Metric', 'C2': 'Capacitor_SMD:C_0402_1005Metric'}

# nets with no output-type driver in the schematic, marked with a PWR_FLAG for the ERC
PWR_FLAGS = ['VBAT']

# ---- how each symbol is drawn: pin numbers top-to-bottom on the left / right side (None = gap),
# left-to-right on the top / bottom edge (power pins). Used by tools/gen_schematic.py.
def _sram_layout():
    by = {name: num for num, name, _, _ in SYMBOLS['CY62187EV30'][0]}
    return dict(left=[by[f'A{i}'] for i in range(22)],
                right=[by[f'IO{i}'] for i in range(16)] + [None] +
                      [by[n] for n in ('nCE1', 'CE2', 'nOE', 'nWE', 'nBLE', 'nBHE')],
                top=[by_n for by_n in [n for n, nm, _, _ in SYMBOLS['CY62187EV30'][0] if nm == 'VCC']],
                bottom=[n for n, nm, _, _ in SYMBOLS['CY62187EV30'][0] if nm == 'VSS'])

S = lambda *a: [None if x is None else str(x) for x in a]
LAYOUT = {
    'CY62187EV30': _sram_layout(),
    'SN74LVC16244A': dict(left=S(47, 46, 44, 43, None, 41, 40, 38, 37, None, 36, 35, 33, 32, None, 30, 29, 27, 26, None,
                                 1, 48, 25, 24),
                          right=S(2, 3, 5, 6, None, 8, 9, 11, 12, None, 13, 14, 16, 17, None, 19, 20, 22, 23),
                          top=S(7, 18, 31, 42), bottom=S(4, 10, 15, 21, 28, 34, 39, 45)),
    'SN74LVC4245A': dict(left=S(3, 4, 5, 6, 7, 8, 9, 10, None, 2, 22), right=S(21, 20, 19, 18, 17, 16, 15, 14),
                         top=S(1, 23, 24), bottom=S(11, 12, 13)),
    'SN74LVC16245A': dict(left=S(47, 46, 44, 43, 41, 40, 38, 37, None, 36, 35, 33, 32, 30, 29, 27, 26, None, 1, 48, 24, 25),
                          right=S(2, 3, 5, 6, 8, 9, 11, 12, None, 13, 14, 16, 17, 19, 20, 22, 23),
                          top=S(7, 18, 31, 42), bottom=S(4, 10, 15, 21, 28, 34, 39, 45)),
    'SN74LVC08A': dict(left=S(1, 2, None, 4, 5, None, 9, 10, None, 12, 13),
                       right=S(None, 3, None, None, 6, None, None, 8, None, None, 11), top=S(14), bottom=S(7)),
    'SLG46826': dict(left=S(19, 18, 17, 16, 15, 14, None, 8, 6, 5),
                     right=S(4, 3, 2, 1, None, 11, 9, None, 12, 13), top=S(20, 7), bottom=S(10)),
    'TPS3613-01': dict(left=S(10, 8, 4, 5), right=S(1, 6, 7, 9), top=S(2), bottom=S(3)),
    'TLV75533P': dict(left=S(1, 3), right=S(5, 4), top=[], bottom=S(2)),
    'SN74LVC1G32': dict(left=S(1, 2), right=S(4), top=S(5), bottom=S(3)),
    'HEADER4': dict(left=[], right=S(1, 2, 3, 4), top=[], bottom=[]),
}
POWER_NETS = ['+5V', '+3V3', 'VSRAM', 'VBAT', 'GND']

# where each part goes on the A3 sheet (mm, sheet coordinates: x right, y down) and the block frames
BLOCKS = [  # title, x1, y1, x2, y2, note
    ('1  CART EDGE', 12, 12, 95, 150, 'MiGeRA v01 connector. CA1..CA21 = 68000 A1..A21.'),
    ('2  ADDRESS + CONTROL BUFFERS 5 V -> 3.3 V', 97, 12, 215, 125, 'LVC: 5 V tolerant inputs, Ioff when unpowered.'),
    ('3  SRAM 2 x CY62187EV30', 217, 12, 315, 125, 'U1 = pages 0-3 (front), U2 = pages 4-7 (back).'),
    ('4  DATA TRANSCEIVER', 317, 12, 408, 125, 'On only while /CE and a read or write strobe are low (U10). /OE low = read.'),
    ('5  WRITE / BYTE LOGIC + STANDBY PULLS', 12, 153, 130, 285, 'U11: /WE only while /CAS2 (B21) is low. Pulls hold SRAM inputs at CMOS levels on battery.'),
    ('6  MAPPER (GreenPAK)', 132, 128, 245, 285, 'Registers 0xA130F0 / 0xA130F2 (even byte), see README.'),
    ('7  POWER + BATTERY BACKUP', 247, 128, 408, 250, 'U8: VSRAM from the battery, /CE1 blocked below 4.3 V.'),
]
PLACE = {  # ref: (x, y)   centre of the symbol
    'J1': (52.07, 50.8),
    'U3': (125.73, 63.5), 'U4': (186.69, 63.5),
    'U1': (241.3, 63.5), 'U2': (292.1, 63.5),
    'U5': (360.68, 50.8), 'U12': (360.68, 83.82), 'U10': (393.7, 101.6),
    'U6': (40.64, 210.82), 'U11': (93.98, 208.28),
    'U7': (171.45, 190.5), 'J2': (227.33, 195.58),
    'U9': (274.32, 151.13), 'U8': (350.52, 171.45), 'BT1': (320.04, 203.2),
}
# small parts: ref -> (x, y)   (resistors and capacitors are drawn upright, pin 1 at the top)
PLACE_SMALL = {
    'R1': (67.31, 133.35), 'C27': (57.15, 133.35),
    'R6': (78.74, 180.34), 'R7': (88.9, 180.34), 'R8': (99.06, 180.34), 'R9': (109.22, 180.34),
    'R10': (78.74, 233.68), 'R11': (88.9, 233.68), 'R12': (99.06, 233.68), 'R13': (111.76, 233.68), 'R14': (121.92, 233.68),
    'C17': (25.4, 254.0),
    'C5': (114.3, 111.76), 'C6': (121.92, 111.76), 'C7': (129.54, 111.76), 'C8': (137.16, 111.76),
    'C9': (175.26, 111.76), 'C10': (182.88, 111.76), 'C11': (190.5, 111.76), 'C12': (198.12, 111.76),
    'C1': (232.41, 111.76), 'C2': (240.03, 111.76), 'C3': (283.21, 111.76), 'C4': (290.83, 111.76),
    'C13': (349.25, 111.76), 'C14': (356.87, 111.76), 'C15': (364.49, 111.76), 'C16': (372.11, 111.76),
    'C18': (152.4, 233.68), 'R4': (209.55, 167.64), 'R5': (217.17, 167.64),
    'C23': (254.0, 167.64), 'C21': (261.62, 167.64), 'C22': (294.64, 167.64),
    'R2': (317.5, 151.13), 'R3': (317.5, 166.37), 'C19': (373.38, 151.13), 'C20': (382.27, 189.23),
    'C24': (160.02, 233.68), 'C25': (298.45, 111.76), 'C26': (402.59, 111.76), 'C28': (116.84, 208.28), 'C29': (124.46, 208.28),
}
# pins joined by a drawn wire instead of two labels (the net keeps one label, on the first pin)
WIRES = [('R2.2', 'R3.1')]
