# 16MB-PCB-CD32X: hardware reference

A technical reference for the rev 0.5 board: every chip, every pin, every connection, and why it's
wired that way. Every pin table below is generated from `tools/design.py`, the same data the schematic
and board are generated from, so the tables match `16mb_cd32x.kicad_sch` and `16mb_cd32x.kicad_pcb`.
Design history and review notes are in [`docs/DESIGN.md`](../docs/DESIGN.md).

> **Status:** rev 0.5 (U2 under the coin cell, apart from U1; CR2450; no MD/CD switch; 5 V console data bus (2 × SN74LVC4245A); rev 0.4: every write needs /CAS2, as on MD-32X-RAM-Cart-32Bit). Fully routed (2662 track segments, 365 vias; routing, DRC, placement and schematic checks clean). Not built, not tested.
> The diagrams are drawn by `tools/gen_hw_diagrams.py`, the pin tables by `tools/gen_hw_readme.py`.
> Both take their data from `tools/design.py`. The pinouts follow the manufacturers' top views. Numbers marked *estimate* are
> reasoned, not measured.

**Conventions**

- `n` before a net name means active low (`nCE` = /CE).
- `CA1`-`CA21` and `CD0`-`CD15` are the 68000 address and data lines at the cart edge (5 V side).
  `SA0`-`SA21` and `SD0`-`SD15` are the SRAM side (3.3 V). `S_` marks other SRAM-side control nets.
- **Bus voltages (rev 0.5):** nothing about them is experimental any more. The console data bus
  only ever sees 5 V levels: reads are driven at 5 V CMOS, writes are taken at TTL levels (the A
  ports of U5/U12, on +5V). The SRAMs only ever see 3.3 V. There are no 3.3 V reads or writes on
  the console bus.
- Address numbering: the 68000 has no A0 on its bus, so cart `CA1` (68000 A1) is SRAM `SA0`, the
  word address bit 0. One SRAM word is one 68000 word.

## Contents

1. [Block diagram](#1-block-diagram)
2. [Memory organisation and the mapper](#2-memory-organisation-and-the-mapper)
3. [Cart edge connector (J1)](#3-cart-edge-connector-j1)
4. [The chips, pin by pin](#4-the-chips-pin-by-pin)
5. [Control signals and bus cycles](#5-control-signals-and-bus-cycles)
6. [Power, ground and decoupling](#6-power-ground-and-decoupling)
7. [Battery-backup circuit](#7-battery-backup-circuit)
8. [Timing](#8-timing)
9. [PCB implementation](#9-pcb-implementation)
10. [Using one 8 MB chip instead of two](#10-using-one-8-mb-chip-instead-of-two)
11. [Passive parts](#11-passive-parts)
12. [Open points to verify on the first board](#12-open-points-to-verify-on-the-first-board)
13. [Repository: files, changing the circuit, datasheets](#13-repository-files-changing-the-circuit-datasheets)

## 1. Block diagram

![Block diagram](img/block.svg)

*Every chip and the signals between them. Colours: blue address, green data, orange control, purple page/chip select, red power.*

U1 is on the front next to U5/U12. U2 is on the back, centred under the coin cell, 23 mm from U1 (rev
0.5), so the two ball arrays don't overlap: each can be X-rayed and reworked on its own. U3/U4 sit
on the left next to the address fingers, U5 and U12 (the two data transceivers, one above the
other) on the right next to the data fingers.

## 2. Memory organisation and the mapper

### The SRAM array

Each CY62187EV30 is 4 M × 16 (64 Mbit, 8 MB), with 22 address inputs A0-A21. Two chips make 16 MB.

The console only sees a 4 MB cart window (68000 A1-A21 plus /CE), so the board shows the 16 MB as
**eight 2 MB pages** through **two 2 MB windows**:

- **Window 0** is the first 2 MB of the cart area (CA21 = 0), **window 1** the second 2 MB (CA21 = 1).
- Each window has a 3-bit page register in the GreenPAK.
- For each access, CA21 picks the register, and its value drives the page lines:

{{pages}}

![Windows and pages](img/pages.svg)

*The two windows, the eight pages, and what the 8 MB build does with pages 4-7.*

So inside a window, CA1-CA20 → SA0-SA19 (the offset inside the 2 MB page), and the page register
supplies SA20, SA21 and the chip select:

```
16 MB linear byte address = page × 0x200000 + (68000 address & 0x1FFFFF)
page                      = CA21 ? window1_register : window0_register
```

### Where the cart appears

The cart answers whenever the console asserts **/CE** (cart edge B17). Where that is in the 68000 map
is decided by the console, not by this board:

- **Sega CD:** R1 holds /CART high, so the CD boots and the cart sits at 0x400000-0x7FFFFF.
  (Rev 0.5 has no MD/CD switch: v01's SW1, which grounded /CART for 0x000000, is gone.)
- **With the 32X active,** the 68000 and the SH2s reach the cart through the 32X's own windows. The
  SH2s can read the cart but can't write it, and they can't reach the page registers (that's the
  68000's /TIME space). After a page switch, the SH2s must purge their cache for the cart area.

### Page registers

| Register | Address (68000) | Written by | Data bits | After reset |
|---|---|---|---|---|
| Window 0 page | 0xA130F0 (even byte) | `move.b #p,$A130F0` or a word write with p in bits 8-10 | D8-D10 = page 0-7 | 0 |
| Window 1 page | 0xA130F2 (even byte) | `move.b #p,$A130F2` or word, bits 8-10 | D8-D10 | 1 |

- **Write-only.** Reading 0xA130F0 returns nothing from this board.
- **Even byte only.** The registers are clocked by **/UWR** and take data from D8-D10. So they only
  respond to the even (upper) byte. A byte write to the odd address 0xA130F1 is ignored: that's
  Sega's usual save-RAM enable, which many games write.
- **Aliases.** Only CA1 and CA2 are decoded inside the /TIME range. Window 0 also answers at every
  0xA130xx address with (address & 6) = 0, and window 1 where it's 2 (0xA13000, 0xA13002, 0xA13008,
  ...). Nothing else is known to write the upper byte there.
- **Reset state = v01 compatibility.** After power-on or /RESET the windows hold pages 0 and 1, both
  in U1. Software that knows nothing about paging sees the first 4 MB, exactly like the 4 MB v01 cart.

### Why each line goes to the GreenPAK (U7)

The GreenPAK holds the two page registers and the page multiplexer. Each input is there for one job:

| Line | Why the mapper needs it |
|---|---|
| **/TIME** (IO0) | Marks a 68000 access to 0xA13000-0xA130FF, the I/O space Sega reserved for cart hardware. Without it the registers would be written by ordinary cart writes. |
| **/UWR** (IO1) | The write strobe for the even byte. Its **falling edge** clocks the selected register. By the falling edge the 68000 has had its data valid on the bus for about half a clock (~65 ns at 7.67 MHz). A latch closing on the rising edge would have needed hold time the 68000 doesn't guarantee. |
| **CA1** (IO2) | Register select: 0 = 0xA130F0 (window 0), 1 = 0xA130F2 (window 1). |
| **CA2** (IO3) | Must be 0, so only offsets 0 and 2 of each 8 bytes write a register. That keeps the aliasing down. |
| **CA21** (IO4) | On every cart access, picks which register drives the page outputs: the first or the second 2 MB of the cart window. Combinational, so it is in the read-access path (see [Timing](#8-timing)). |
| **/RESET** (IO5) | Puts both windows back to pages 0 and 1, so a reset always comes up in v01 mode. |
| **D8, D9, D10** (IO8-IO10) | The page number, on the upper data byte (that's the byte /UWR strobes). |
| **PG20, PG21** (IO11, IO12) | Page bits 0 and 1 → SRAM A20 and A21 (both chips), through U4. |
| **PCS0, PCS1** (IO13, IO14) | Page bit 2 as a chip select: PCS0 = NOT bit 2 → U1 CE2, PCS1 = bit 2 → U2 CE2, through U4. Exactly one is high, so exactly one chip is selected. |
| **SDA, SCL** (pins 12, 13) | I2C for programming the GreenPAK's NVM through J2. Not used in operation. |

**Why the GreenPAK runs at 5 V:**

- Its inputs are 5 V console signals, and a GreenPAK input can't go above its own VDD.
- Its 5 V outputs pass through U4: its inputs are 5 V tolerant, and its outputs are the 3.3 V levels
  the SRAMs need.
- U4 has power-off high-impedance outputs (Ioff), so with the console off the pull-downs can hold
  CE2, A20 and A21 low for battery standby.
- The GreenPAK itself is unpowered with the console and draws nothing from the battery.

**The logic** (to be built in GreenPAK Designer; the project file isn't in the repo yet):

```
clk  = falling edge of /UWR
en0  = !/TIME & !CA2 & !CA1        (0xA130F0)
en1  = !/TIME & !CA2 &  CA1        (0xA130F2)
on clk: if en0: W0[2:0] = D10..D8     if en1: W1[2:0] = D10..D8
reset (POR or /RESET low): W0 = 0, W1 = 1
sel  = CA21 ? W1 : W0
PG20 = sel[0]   PG21 = sel[1]   PCS1 = sel[2]   PCS0 = !sel[2]
```

That's 6 D flip-flops and a handful of LUTs. The full specification for both builds follows.

![GreenPAK mapper logic](img/mapper.svg)

*The mapper inside U7, with the GreenPAK pin numbers. The orange box is the only difference in the 8 MB build.*

### Mapper specification for the GreenPAK: 16 MB and 8 MB builds

The GreenPAK is a **page mapper, not a full memory controller.** Asynchronous SRAM needs no refresh,
no wait states and no timing generation. The strobes /WE, /BLE and /BHE come from U6, the chip
enable /CE1 from U8, and the transceiver control from U6 and U10. The GreenPAK has exactly three
jobs:

1. **Hold two 3-bit page registers** (W0 for window 0, W1 for window 1), written by the 68000.
2. **Put them in a known state at power-on and on /RESET:** W0 = 0, W1 = 1.
3. **On every cart access, output the page of the window being accessed:** CA21 = 0 → W0,
   CA21 = 1 → W1. Page bits 1:0 go out as SRAM A21:A20, and page bit 2 as the chip select.

#### Pin setup (both builds)

| Pin | GreenPAK I/O | Signal | Mode | Notes |
|---|---|---|---|---|
| 19 | IO0 | /TIME | Digital input, **Low voltage digital in** | No internal pull resistor; the console drives it |
| 18 | IO1 | /UWR | Digital input, **Low voltage digital in** | The register clock edge |
| 17 | IO2 | CA1 | Digital input, **Low voltage digital in** | No pull |
| 16 | IO3 | CA2 | Digital input, **Low voltage digital in** | No pull |
| 15 | IO4 | CA21 | Digital input, **Low voltage digital in** | No pull. In the access path: keep its route to the outputs short (LUTs only, no delay cells) |
| 14 | IO5 | /RESET | Digital input, **Low voltage digital in** | No pull |
| 8, 6, 5 | IO8, IO9, IO10 | D8, D9, D10 | Digital input, **Low voltage digital in** | No pull. Data bus: the console drives them during the write |
| 4 | IO11 | PG20 → SRAM A20 | Digital output, 1x push pull | Drives a 74LVC16244 input only (U4) |
| 3 | IO12 | PG21 → SRAM A21 | Digital output, 1x push pull | |
| 2 | IO13 | PCS0 → U1 CE2 | Digital output, 1x push pull | |
| 1 | IO14 | PCS1 → U2 CE2 | Digital output, 1x push pull | |
| 9, 11 | IO6, IO7 | — | Digital output, 1x push pull, driven low | Output-only pins (GPO): drive them low from a logic 0 |
| 12, 13 | SDA, SCL | I2C | Programming | Every I2C address bit from the register (the default), never from pins; don't set the NVM lock bits |

Every input is Floating with the 100 µA pull-up disabled.

**Why "Low voltage digital in" on every input.** At VDD = 5 V, the SLG46826's standard digital input needs
VIH ≥ 0.7 × VDD = 3.5 V and its Schmitt input VIH ≥ 0.8 × VDD = 4.0 V (datasheet, input levels table).
The console's bus is only guaranteed at TTL levels: an original HMOS 68000 specifies VOH ≥ 2.4 V. A
high between 2.4 and 3.5 V would be undefined, and a /TIME misread as low would let ordinary cart writes
reach the page registers. The low-voltage input reads a 1 above 1.25 V and a 0 below 0.5 V at any VDD
(no hysteresis), which matches TTL levels like the rest of the board (the LVC parts: VIH 2.0 V). Without
hysteresis a double edge on /UWR just reloads the same data, which is stable from S3 to the end of the
write. (Found in the second review of the pin setup, Oct 17.)

A push-pull 5 V output into U4 is fine: LVC inputs are 5 V tolerant.

#### Register write (both builds)

```
wr0 = !/TIME & !CA2 & !CA1        68000 writes the even byte at 0xA130F0 (and its aliases)
wr1 = !/TIME & !CA2 &  CA1        68000 writes the even byte at 0xA130F2
on the falling edge of /UWR:   if wr0: W0 <= {D10, D9, D8}      if wr1: W1 <= {D10, D9, D8}
```

Two ways to build it with the SLG46826's macrocells:

- **Gated clock (fewest cells, the recommended one):**
  - en = !/TIME & !CA2 (one 2-input LUT); clk0 = en & !CA1 & !/UWR and clk1 = en & CA1 & !/UWR
    (one 3-input LUT each). The chip has only one 4-input LUT, so the decode is split this way.
  - Each clock feeds three rising-edge DFFs whose D inputs are D8, D9 and D10 straight from the pins.
  - Why it's safe: in a 68000 write cycle, the address and /TIME are stable before /UWR falls, and
    /UWR rises before or together with /TIME at the end of the cycle. The only edge that clocks is
    the /UWR falling edge.
- **Clock enable:** DFFs clocked by NOT /UWR, each with a 2:1 mux in front (D = wr ? Dn : Q, one
  3-input LUT per bit). Glitch-proof against address changes, but it costs 6 more LUTs.

Timing the registers rely on: on a 68000 write, D8-D10 are valid from S3. /UWR falls in S4, about
65 ns later at 7.67 MHz, and the data stays valid until after /UWR rises. GreenPAK DFF setup and hold
times are a few ns to tens of ns, well inside that.

#### Reset (both builds)

- **Reset to the v01 state:** W0 = 000, W1 = 001. Use DFFs with an active-low reset for W0[2:0]
  and W1[2:1], and one with an active-low set for W1[0].
- **Driven by /RESET (IO5) and the chip's own power-on reset.** /RESET is active low, so it can go
  straight to the nRST/nSET inputs. The SLG46826 has DFF/latch macrocells with nRST or nSET
  options; check in GreenPAK Designer which cells have which.
- **Asynchronous:** don't clock it.

#### Output multiplexer: what changes between the builds

The page selected for the current access:

```
sel[2:0] = CA21 ? W1[2:0] : W0[2:0]
```

| Output | 16 MB build (U1 and U2 fitted) | 8 MB build (U1 only) |
|---|---|---|
| PG20 (A20) | sel[0] | sel[0] |
| PG21 (A21) | sel[1] | sel[1] |
| PCS0 (U1 CE2) | NOT sel[2]: U1 for pages 0-3 | **1, always**: U1 for every page |
| PCS1 (U2 CE2) | sel[2]: U2 for pages 4-7 | **0, always**: the empty U2 site is never selected |
| Page registers | 3 bits each (D8-D10) | Bit 2 can still be stored but is ignored. Pages 4-7 mirror 0-3 |
| Reset state | W0 = 0, W1 = 1 (both in U1) | Same |

Cells needed:
- **16 MB build:** three 3-input LUTs for the sel bits (one 2:1 mux each) driving PG20, PG21 and
  PCS1, and PCS0 from sel[2] through an inverter (or a fourth LUT with the inverted function).
- **8 MB build:** two mux LUTs for PG20 and PG21. PCS0 and PCS1 are constant, set in the pin setup
  as output high and output low, or as LUTs with a constant.

Keep in both builds:
- **PCS0 and PCS1 are never both high.** Two chips enabled on the same data bus would fight on a read.
- **Short CA21 path.** CA21 → sel → PG20/PG21/PCS is in the read-access path. It adds to the SRAM's
  55 ns (see [Timing](#8-timing)), so use only LUTs between them: no delay cells, no counters, no
  synchronising DFFs. Aim for ≤ 30 ns from pin to pin and check the Designer's timing for the cells
  used. That's a target, not a measured figure.
- **Outputs at power-up.** Until the GreenPAK has loaded its NVM (about 2 ms), its outputs are
  high-impedance. U4 is already powered from +3V3, so its inputs float and its outputs (SA20, SA21,
  both CE2 lines) are undefined; R6-R9 sit on U4's outputs and can't override them. What protects
  the SRAMs is U8: it keeps /CE1 high for 60-140 ms after power-up, and at power-down it trips at
  4.3 V, well before the GreenPAK's own reset. So a half-started mapper can't select or write
  anything. (A later board revision could move R6-R9, or add 100k, to U4's inputs.)
- **Flip-flop initial states:** set W1[0]'s initial polarity to High (all the others Low), so the
  power-on state and the /RESET state agree: W0 = page 0, W1 = page 1.

#### What the 8 MB build gives software

| Page written | 16 MB build | 8 MB build |
|---|---|---|
| 0-3 | U1, quarter 0-3 | U1, quarter 0-3 |
| 4-7 | U2, quarter 0-3 | U1, quarter 0-3 again (alias) |

**Detecting the build.** Software can tell the two builds apart:
1. Write a marker to page 0.
2. Write a different marker to page 4.
3. Read page 0 back. If the page 4 write overwrote it, it's the 8 MB build.

**Same image on both boards?** The 16 MB image also works on an 8 MB board, as long as software never
selects pages 4-7. Those pages would select the empty site, so reads return undefined data and
writes are lost. The 8 MB image is the safer choice for a U1-only board.

#### Checking a programmed GreenPAK

1. **Program it out of the console**, through J2. Read the NVM back and compare.
2. **Check the reset state** in the console, with no software touching the registers: PG20 = 0,
   PG21 = 0, PCS0 = 1, PCS1 = 0 for CA21 = 0. For CA21 = 1, PG20 = 1 and the rest the same (page 1).
   Probe at U4's inputs.
3. **Write each page and check the outputs:**
   - Write page *p* to 0xA130F0 and 0xA130F2 for every *p* from 0 to 7.
   - Check PG20/PG21/PCS0/PCS1 against the table above for each build.
   - Write a byte to the odd address 0xA130F1 and confirm nothing changes.
4. **Memory test:**
   - Fill each page with its own pattern, for example page number and address.
   - Read every page back. In the 16 MB build there must be no aliasing; in the 8 MB build pages
     4-7 must alias 0-3.

## 3. Cart edge connector (J1)

The footprint and pad numbering are MiGeRA's v01 `MegaDriveCart` library. The B row (B01-B32) is on
the front, the A row (A01-A32) on the back. Only the pads below are connected. Everything else is
left open, as on v01: A22/A23, video, sound, /AS, /DTACK and the rest. /CE already marks the cart
area, so the board doesn't need the upper address lines.

![Cart edge fingers](img/edge.svg)

*Every finger of J1 and the net on it; grey fingers are not connected.*

{{edge}}

## 4. The chips, pin by pin

### U1, U2: Infineon CY62187EV30LL-55BAXI, 64 Mbit (4 M × 16) MoBL SRAM, FBGA-48

| Spec | Value (datasheet 001-48998 Rev *N) |
|---|---|
| Supply | 2.2-3.6 V |
| Access time | 55 ns (tAA, tACE, tDBE); tDOE 25 ns |
| Input levels at VCC 2.7-3.6 V | VIH ≥ 2.2 V, VIL ≤ 0.8 V DC (0.7 V dynamic) |
| Output levels at VCC 2.7-3.6 V | VOH ≥ 2.4 V at -1 mA |
| Operating current | 15 mA typ / 38 mA max at 1 MHz; 45 / 55 mA at fmax |
| Standby (ISB2) | 8 µA typ / 48 µA max, deselected at CMOS levels |
| Data retention | VDR ≥ 1.5 V; ICCDR ≤ 48 µA at 1.5 V; tCDR 0 ns; recovery tR 55 ns |
| Standby condition (notes 7, 10) | CE1, CE2, A20, A21, BHE and BLE must sit at CMOS levels. Other inputs may float. |

**Control pins:**
- **/CE1** (B5): chip enable 1, active low. Both chips share it. It's the cart /CE, gated by U8, so
  the battery supervisor can deselect both chips during power changes.
- **CE2** (A6): chip enable 2, active high, one per chip. It picks U1 (pages 0-3) or U2 (pages 4-7).
  The internal chip select is /CE1 low AND CE2 high.
- **/OE** (A2): output enable. The chip drives IO0-IO15 when selected, /OE low, /WE high, and at
  least one of /BLE or /BHE low.
- **/WE** (G5): write enable. A write is the overlap of /WE low, chip selected, and /BLE and/or /BHE
  low (datasheet note 17).
- **/BLE** (A1), **/BHE** (B2): byte enables. /BLE gates IO0-IO7, /BHE gates IO8-IO15. This is how
  byte writes work.

**U2's ball map** is the same as U1's (rev 0.5). Up to rev 0.4 U2 sat directly under U1, with its
address and data pins swapped so that stacked balls could share a via. With U2 under the coin cell
that gave nothing, so the swap is gone.

![U1 ball map](img/u1_cy62187.svg)

*U1 ball map in the datasheet's top view (Figure 1), with the nets on this board.*

![U2 ball map](img/u2_cy62187.svg)

*U2 in its own top view: the same nets as U1, except CE2 (S_CE2_1).*

{{sram}}

Power: VCC on D6 and E1 (VSRAM), VSS on D1 and E6 (GND), on both chips. Decoupling: C1-C4 100 nF
and C25 10 µF on VSRAM, next to the BGA escape on the back.

### U3, U4: TI SN74LVC16244ADGGR, 16-bit buffer/line driver, TSSOP-48

**Job:** one-way level shift from the 5 V console to the 3.3 V SRAMs.

- **Supply:** VCC = +3.3 V.
- **5 V-tolerant inputs:** they take the console's 5 V signals.
- **3.3 V outputs:** within the SRAM's VIH, ≤ VCC + 0.3 V. 5 V would break that limit.
- **Ioff:** with VCC = 0 the outputs go high-impedance. In battery mode the pull-ups and pull-downs,
  not unpowered buffers, then set the SRAM inputs.
- **Always on:** all four output enables are tied low.
- **Supply pins:** VCC on pins 7, 18, 31, 42. GND on 4, 10, 15, 21, 28, 34, 39, 45.
- **Decoupling:** 100 nF per VCC pin (C5-C8 for U3, C9-C12 for U4), on the back.

**U3** carries CA1-CA16 → SA0-SA15.

![U3 and U4 pinout](img/u3_u4_lvc16244.svg)

*SN74LVC16244A, TSSOP-48 top view as in the TI datasheet, with U3's and U4's nets.*

{{u3}}

**U4** carries:
- CA17-CA20 → SA16-SA19;
- the GreenPAK's four outputs → SA20, SA21 and the two CE2 lines;
- the cart /CE → U8 CEIN;
- the cart /OE → SRAM /OE.

Its six unused inputs are grounded so they don't float and draw current.

{{u4}}

### U5, U12: TI SN74LVC4245APWR, 8-bit dual-supply bus transceiver, TSSOP-24 (rev 0.5)

The bidirectional data path between the console (A port) and the SRAMs (B port). Two 8-bit parts:

- **U5:** cart data CD0-CD7 ↔ SRAM data SD0-SD7.
- **U12:** cart data CD8-CD15 ↔ SRAM data SD8-SD15.

Rev 0.5 replaced the single SN74LVC16245A (U5, TSSOP-48, 3.3 V only), which drove the console data
bus at 3.3 V. The rule now is: no 3.3 V reads or writes on the console bus, ever.

| Spec | Value (TI datasheet SCAS375, rev I figures; rev K of May 2026 updated some current values) |
|---|---|
| A port (console side) | VCCA = +5V (4.5-5.5 V). TTL inputs: VIH ≥ 2.0 V, VIL ≤ 0.8 V. 5 V CMOS outputs: VOH ≥ 4.3 V at -100 µA, ≥ 3.7 V at -24 mA (VCCA 4.5 V) |
| B port (SRAM side) | VCCB = +3V3 (2.7-3.6 V). VIH ≥ 2.0 V. Outputs 3.3 V |
| DIR, /OE | Referenced to VCCA, TTL thresholds (VIH ≥ 2.0 V) |
| Function | /OE low: DIR low = B → A (SRAM to console, reads), DIR high = A → B (writes). /OE high: both ports off (isolation) |
| tpd, VCCA 5 V, VCCB 2.7-3.6 V, 50 pF, -40 to 85 °C | A → B 6.7 ns max; B → A 6.1 ns max (1 ns min) |
| ten / tdis (/OE) | to A: 9.0 / 7.0 ns max; to B: 9.8 / 7.8 ns max (1 ns min) |
| Pins | 1 VCCA, 2 DIR, 3-10 A1-A8, 11-13 GND, 14-21 B8-B1, 22 /OE, 23-24 VCCB |

Both parts get the same two control signals:

- **DIR = cart /OE.** Low (read) means B → A, so the SRAM drives the console. High (write) means
  A → B. Cart /OE is a 5 V console signal; DIR is a TTL input on VCCA.
- **/OE = nXCVR** (from U10). The transceivers drive only while the cart is selected *and* a read or
  write strobe is low. U10 runs at 3.3 V; its high (3.3 V) is a valid TTL high for the /OE input.

What the console bus sees:

- **Reads:** the A port drives CD0-CD15 at 5 V CMOS levels.
- **Writes:** the A port takes the console's data at TTL levels (VIH 2.0 V), so an original HMOS
  68000 with VOH ≥ 2.4 V is read correctly.
- **The SRAMs** only ever see the B port, at 3.3 V.

The address and control buffers (U3/U4, U6, U10, U11) only drive the SRAMs or the transceivers,
never the console bus, so they stay as they were. The GreenPAK (U7) runs at 5 V, and its pins on the
console bus are inputs.

**R14 (10k, nXCVR to +5V).** It holds /OE high (outputs off) while +3V3 and U10 come up: +5V comes
first and +3V3 follows from U9, and an unpowered U10 doesn't drive nXCVR. (Datasheet revision I asked
for exactly this, /OE pulled up to VCCA; revision K, May 2026, adds glitch-free power sequencing and
VCC isolation, so R14 is now a belt-and-braces default for /OE.) While U10 drives nXCVR high, about
(5 - 3.3) V / 10k ≈ 0.17 mA flows from +5V through R14 into U10's output; the pin stays at 3.3 V.
DIR follows cart /OE, which the console holds high when idle.

**Battery mode:** both supplies are off. The SRAMs are deselected by U8, so nothing drives SD, and
the console is off, so nothing drives CD. (Datasheet revision K gives Ioff ±2 µA on both
ports and puts all I/O at high impedance when either supply is off.)

The enable (nXCVR) is rev 0.3, from the first review. Before it, the transceiver stayed on for all
of /CE. At the end of a read, /OE rose and flipped DIR towards the SRAM while the SRAM's outputs were
still on (tHZOE up to 20 ns), and both sides drove SD.

Decoupling: C13 (+5V, U5 VCCA pin 1), C14 (+3V3, U5 VCCB pins 23, 24), C15 (+5V, U12 VCCA),
C16 (+3V3, U12 VCCB), 100 nF each, on the back under the two parts. R14 is there too, and C29
(4.7 µF on +5V, review), because the only other +5V bulk (C23) is at the regulator, far away.

![U5 and U12 pinout](img/u5_u12_lvc4245.svg)

*SN74LVC4245A, TSSOP-24 (PW) top view as in the TI datasheet, with U5's and U12's nets.*

**U5** (D0-D7):

{{u5}}

**U12** (D8-D15):

{{u12}}

### U6: TI SN74LVC08APWR, quad 2-input AND, TSSOP-14

It turns the console's strobes into the SRAM's /WE, /BLE and /BHE, and makes nACC for the transceiver
enable. All are active-low signals, so an AND gate acts as an active-low OR. The inputs come straight
from the 5 V cart edge (5 V tolerant). The outputs are 3.3 V, with Ioff, and the gate is decoupled by C17.

![U6 pinout](img/u6_lvc08.svg)

*SN74LVC08A, TSSOP-14 top view as in the TI datasheet.*

![Strobe logic](img/strobes.svg)

*The four U6 gates and U10 as wired on this board.*

{{u6}}

### U10: TI SN74LVC1G32DBVR, single 2-input OR, SOT-23-5

nXCVR = /CE OR nACC is low only when both are low: the cart is selected *and* a strobe is active. It
drives the /OE inputs of U5 and U12 (pin 22), which R14 pulls up to +5V. C26 decouples it.

![U10 pinout](img/u10_lvc1g32.svg)

*SN74LVC1G32, SOT-23-5 (DBV) top view as in the TI datasheet.*

{{u10}}

### U11: TI SN74LVC1G32DBVR, single 2-input OR, SOT-23-5 (rev 0.4)

S_nWE = S_nWR OR /CAS2. The SRAMs see /WE low only while a write strobe (/LWR or /UWR) **and**
/CAS2 (cart edge B21) are low. This is the qualification MD-32X-RAM-Cart-32Bit, the design this
board is based on, makes with its 74HC138 (enabled by B21).

Why it's needed: through the 32X, the cart's /CE can be low while the SH2 reads the cart, and the
68000 may meanwhile write somewhere else, such as the VDP or work RAM. That write's /LWR or /UWR
reaches the cart edge too. Without /CAS2, it would land in the selected SRAM as a garbage write.
/CAS2 is low for 68000 reads and writes in 0x000000-0x7FFFFF (logic-analyser measurements posted by
Charles MacDonald), which covers the cart at 0x000000 and at 0x400000 in Sega CD mode, and not for
0xA130xx. The qualified /WE also feeds U6 gate 4, so a stray strobe can't switch U5/U12 on either. C28
decouples U11. R13 (100k to +5V) holds /CAS2 high, meaning no writes, on a console that doesn't drive
B21 (the Genesis 3 reportedly lacks it); a console that drives it isn't affected.

![U11 pinout](img/u11_lvc1g32.svg)

*SN74LVC1G32, SOT-23-5 (DBV) top view as in the TI datasheet.*

{{u11}}

### U7: Renesas SLG46826G, GreenPAK configurable mixed-signal IC, TSSOP-20

The mapper, described in [section 2](#why-each-line-goes-to-the-greenpak-u7). It runs at +5 V on
VDD and VDD2, decoupled by C18 and C24. It is programmed over I2C on J2.

![U7 pinout](img/u7_slg46826.svg)

*SLG46826, TSSOP-20 top view as in the Renesas datasheet.*

{{u7}}

### U8: TI TPS3613-01DGSR, battery-backup supervisor with chip-enable gating, MSOP-10

The heart of the battery circuit; [section 7](#7-battery-backup-circuit) explains how it behaves. The
-01 is the adjustable version: its reset threshold is set by the SENSE divider, 1.13 / 1.15 / 1.17 V
min / typ / max with 12 mV hysteresis.

![U8 pinout](img/u8_tps3613.svg)

*TPS3613-01, MSOP-10 (DGS) top view as in the TI datasheet.*

{{u8}}

### U9: TI TLV75533PDBVR, 3.3 V 500 mA LDO, SOT-23-5

It makes +3V3 from the console's +5 V for U3, U4, the B side of U5/U12 (VCCB), U6, U10, U11 and U8
VDD, and through U8 for the SRAMs. The datasheet asks for at least 1 µF effective on IN and OUT. 2.2 µF X5R/X7R parts (C21, C22)
leave margin for DC-bias derating.

![U9 pinout](img/u9_tlv75533.svg)

*TLV75533P, SOT-23-5 (DBV) top view as in the TI datasheet.*

{{u9}}

### Other parts

- **BT1, CR2450 with solder tabs** (rev 0.5), mounted as on the original Sega CD Backup RAM cart:
  the insulated cell lies on the board and its own tabs, soldered to the two pads, are the mount.
  Pad 1 (left, marked +) = VBAT (U8 pin 10), pad 2 (right, marked -) = GND. The pads are where the
  CR2032 holder's were, 3 × 5 mm so different tab lengths still land. There is no top-side track
  within 12.75 mm of the cell centre. Fitted by hand after assembly (not in the placement file).
- **/CART (B32):** R1 (4.7k to +5V) holds it high, so a Sega CD boots from CD with the cart at
  0x400000. There's no switch (rev 0.5; v01 had one to ground /CART). R1 and C27 (10 nF, damps
  crosstalk onto this high-impedance line) sit right above finger B32.
- **J2, 1×4 header:** 1 = +5 V, 2 = SDA, 3 = SCL, 4 = GND, for programming U7. Program it **out of
  the console**: J2 pin 1 feeds +5 V into the whole board, and in a slot that is the console's rail.

## 5. Control signals and bus cycles

### Console-side control lines

| Line | Pad | Meaning | Used for |
|---|---|---|---|
| /CE | B17 | Console asserts it for the cart area (4 MB) | U8 CEIN (via U4) → SRAM /CE1; U10 → U5/U12 enable |
| /OE | B16 | Read strobe | SRAM /OE (via U4); U5/U12 direction; /BLE and /BHE for reads (U6) |
| /LWR | B28 | Write strobe for the odd byte (D0-D7) | /WE and /BLE (U6) |
| /UWR | B29 | Write strobe for the even byte (D8-D15) | /WE and /BHE (U6); GreenPAK register clock |
| /CAS2 | B21 | Low on a 68000 access to the cart area | U11: every SRAM write needs it (rev 0.4) |
| /TIME | B31 | Access to 0xA13000-0xA130FF | GreenPAK register decode |
| /RESET | B27 | System reset | GreenPAK register reset |
| /CART | B32 | Held high: Sega CD boots from CD, cart at 0x400000 | R1 |

### What each bus cycle does on the board

![Bus cycle timing](img/bus_timing.svg)

*A word read, a byte or word write, and a page-register write, as seen at the board.*

| Cycle | /CE | /OE | /LWR | /UWR | SRAM /CE1 | /WE | /BLE | /BHE | SRAM /OE | U5, U12 | Result |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Idle / other address | 1 | x | x | x | 1 | x | x | x | x | off | SRAM deselected, bus untouched |
| Word read | 0 | 0 | 1 | 1 | 0 | 1 | 0 | 0 | 0 | on, B→A | 16 bits to the console, at 5 V CMOS levels |
| Byte read | 0 | 0 | 1 | 1 | 0 | 1 | 0 | 0 | 0 | on, B→A | The 68000 reads both bytes and keeps one |
| Word write | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | on, A→B | Both bytes written (console data taken at TTL levels) |
| Even-byte write (D8-D15) | 0 | 1 | 1 | 0 | 0 | 0 | 1 | 0 | 1 | on, A→B | High byte only |
| Odd-byte write (D0-D7) | 0 | 1 | 0 | 1 | 0 | 0 | 0 | 1 | 1 | on, A→B | Low byte only |
| Register write 0xA130F0/F2 | 1 | 1 | x | 0 | 1 | 0 | x | 0 | 1 | off | GreenPAK latches D8-D10; SRAM not selected |
| /CE low between strobes | 0 | 1 | 1 | 1 | 0 | 1 | 1 | 1 | 1 | off | Nothing driven |

U6 isn't gated by /CE or /CAS2: its outputs pulse on *every* 68000 write, including ones to work RAM
and the VDP. U11 turns S_nWR into the SRAMs' /WE only while /CAS2 is low, and the SRAMs only act on
it while /CE1 is low. So a write needs the cart addressed (/CE), the access aimed at the cart
(/CAS2), and a strobe. Which chip answers is decided by CE2 (the page), and which word inside it by
SA0-SA21. /CAS2 isn't shown in the table above: it's low in every cart row and high in the others.

U5 and U12 always switch together (same DIR, same /OE). On a byte write both point A → B, but only the
strobed byte's /BLE or /BHE is low, so the SRAM only takes that byte.

## 6. Power, ground and decoupling

### Rails

| Rail | Source | Feeds | Notes |
|---|---|---|---|
| +5V | Fingers A02, A31 | U9 IN/EN, U7 VDD/VDD2, U5/U12 VCCA (pin 1), R1 (/CART), R2 (SENSE), R4/R5 (I2C), R13 (/CAS2), R14 (nXCVR), J2.1 | Each finger: 1 mm strap to a via and a 0.3 mm In2.Cu track; C23 10 µF bulk |
| +3V3 | U9 OUT | U3, U4 (4 VCC pins each), U5/U12 VCCB (pins 23, 24), U6, U10, U11, U8 VDD | 0.3 mm tracks plus a fill on In2.Cu |
| VSRAM | U8 VOUT | U1, U2 VCC (D6, E1); pull-ups R10-R12 | 3.3 V on console power, the cell's voltage off it |
| VBAT | BT1 + | U8 VBAT | CR2450, nominally 3.0 V |
| GND | Fingers A01, A18, A32 | Every GND pin; In1.Cu plane | Each finger: 1 mm strap and two vias |

### Every power and ground pin

| Part | Supply pins → rail | Ground pins | Decoupling |
|---|---|---|---|
| U1, U2 CY62187 | D6, E1 → VSRAM | D1, E6 | C1-C4 100 nF, C25 10 µF |
| U3, U4 LVC16244 | 7, 18, 31, 42 → +3V3 | 4, 10, 15, 21, 28, 34, 39, 45 | 100 nF per VCC pin: C5-C8, C9-C12 |
| U5, U12 LVC4245A | 1 VCCA → +5V; 23, 24 VCCB → +3V3 | 11, 12, 13 | U5: C13 (VCCA), C14 (VCCB); U12: C15 (VCCA), C16 (VCCB); C29 4.7 µF +5V bulk beside them |
| U6 LVC08 | 14 → +3V3 | 7 | C17 |
| U10 LVC1G32 | 5 → +3V3 | 3 | C26 |
| U11 LVC1G32 | 5 → +3V3 | 3 | C28 |
| U7 SLG46826 | 20 VDD, 7 VDD2 → +5V | 10 | C18, C24 |
| U8 TPS3613-01 | 2 VDD → +3V3; 10 VBAT; 1 VOUT → VSRAM | 3 | C19 (VDD), C20 1 µF (VOUT) |
| U9 TLV75533 | 1 IN, 3 EN → +5V; 5 OUT → +3V3 | 2 | C21, C22 2.2 µF |

### Load estimate (*estimate*)

- **SRAMs:** only one is selected at a time, about 15 mA at 68000 access rates (datasheet: 1 MHz
  figure).
- **Buffers:** static current is negligible. Dynamic current comes from driving the SRAM inputs
  (+3V3) and, on reads, the console data bus (U5/U12 A ports, from +5V). R14 adds about 0.17 mA from
  +5V while nXCVR is high.
- **+3V3 total:** well under 100 mA, against the LDO's 500 mA. LDO dissipation is
  (5 - 3.3) V × 0.1 A ≈ 0.17 W at most.

## 7. Battery-backup circuit

![Battery-backup circuit](img/battery.svg)

*U8 with the LDO, the cell, the SENSE divider and the standby pulls.*

### Parts

- **BT1:** CR2450, about 540-620 mAh depending on the make (Renata 540, Panasonic 620).
- **U8:** TPS3613-01 battery-backup supervisor.
- **R2/R3:** the power-fail divider from +5 V.
- **C20:** 1 µF on VOUT.
- **Standby pulls:** R6-R9 (100 kΩ pull-downs) and R10-R12 (47 kΩ pull-ups).

### How U8 works (TI datasheet, TPS3613-01)

- **VOUT** is the SRAM supply.
  - Normally it is switched to **VDD** (+3V3), 0.6 Ω typ / 1 Ω max.
  - It switches to **VBAT** only when the reset condition is active *and* VBAT > VDD: 8 Ω typ /
    15 Ω max, irrelevant at µA currents.
  - Below VDD ≈ 1.6 V it is on VBAT regardless.
- **The reset condition:** SENSE below VIT = 1.15 V. Here SENSE = +5 V × 120 k / (330 k + 120 k), so
  reset is active below **+5 V ≈ 4.31 V** (4.24-4.39 V across the VIT tolerance), with about 45 mV of
  hysteresis on +5 V. The divider draws 11 µA from +5 V, and only while the console is on.
- **Chip-enable gating:**
  - While reset is inactive, CEOUT follows CEIN through a transmission gate: 1.6 ns typ / 5 ns max
    at VDD = 3.3 V.
  - While reset is active, CEIN is high-impedance, the gate is off, and CEOUT is actively pulled to
    VOUT. Both SRAMs are held deselected (/CE1 = VSRAM).
  - If CEIN is low when reset asserts, the gate may stay on for up to 15 µs, so a write in progress
    can finish.
- **Reset delay:** after SENSE rises above VIT, reset stays active for 60 / 100 / 140 ms
  (min / typ / max).
- **Battery current of U8 itself:** 0.5 µA max in battery mode.

### What happens, step by step

![Power sequence](img/power_timing.svg)

*What U8 does to /CE1 and the SRAM supply at power-on and power-off.*

1. **Console off.**
   - VOUT = VBAT ≈ 3.0 V feeds both SRAMs. Their data-retention minimum is 1.5 V.
   - /CE1 is held at VOUT by U8.
   - CE2, A20 and A21 are held low by R6-R9. /BLE, /BHE and /WE are held at VSRAM by R10-R12.
   - The buffers and the GreenPAK are unpowered, with their outputs high-impedance (Ioff on U3, U4,
     U6, U10, U11). U5/U12: Ioff ±2 µA, all I/O high-impedance with either supply off
     (datasheet revision K), and with the SRAMs deselected and the console off nothing drives them.
   - This meets the datasheet's standby condition: CE1, CE2, A20, A21, BHE and BLE at CMOS levels.
2. **Power on.**
   - +5 V rises and U9 brings +3V3 up.
   - U8 keeps reset active until +5 V is above 4.31 V, then for another 60-140 ms. During that time
     the SRAMs stay deselected and their contents are safe from bus noise while the console starts.
   - VOUT moves back to VDD when VDD crosses the threshold condition. The SRAM supply goes from about
     3.0 V to 3.3 V without a gap.
3. **Normal operation.**
   - VSRAM = +3V3 through U8's 0.6 Ω switch.
   - /CE1 follows the cart /CE with a few ns of delay.
4. **Power off.**
   - When +5 V falls below 4.31 V, U8 asserts reset: CEOUT is forced high (after at most 15 µs if a
     write is under way), and the SRAMs are write-protected from then on.
   - +3V3 keeps going until +5 V drops near the LDO's dropout. Once VDD falls below VBAT, VOUT
     switches to the cell.
   - CE is gated off *before* the supply changes over, which is the order the datasheet's
     data-retention waveform needs (tCDR = 0 ns).

### Why each standby resistor is there

| Ref | Pulls | To | Why |
|---|---|---|---|
| R6, R7 100k | S_CE2_0, S_CE2_1 | GND | CE2 low = deselected, at a CMOS level, while U4 is unpowered |
| R8, R9 100k | SA20, SA21 | GND | The datasheet requires A20/A21 at CMOS levels for ISB2/ICCDR (notes 7, 10) |
| R10, R11 47k | S_nBLE, S_nBHE | VSRAM | The datasheet requires BLE/BHE at CMOS levels |
| R12 47k | S_nWE | VSRAM | Not required by the datasheet, but no stray write can start while U6 is unpowered |

The pull-ups are 47k rather than 100k because the LVC parts' power-off leakage (Ioff) is specified
up to ±10 µA per pin. Typical leakage is far lower. With 47k, even the worst case keeps the lines
near VSRAM.

### Battery life (*estimate*)

| Case | SRAMs | U8 | Total | CR2450 540 mAh lasts |
|---|---|---|---|---|
| Typical | 2 × 8 µA | 0.5 µA | ≈ 17 µA | ≈ 3.6 years |
| Datasheet worst case | 2 × 48 µA | 0.5 µA | ≈ 97 µA | ≈ 7 months |

Counted with the console off; while it's on, the SRAMs run from +3V3. (A CR2032, 220 mAh, as up to
rev 0.4, gave about 1.5 years typical.)

Leakage through the pull-ups into unpowered LVC outputs comes on top. It's normally nA, but up to
tens of µA in the worst case. **Measure the battery current on the first board.** The cell is only
used while the console is off.

## 8. Timing

Propagation delays for the 3.3 V LVC parts are a few ns each (≤ ~5 ns, TI datasheets). U5/U12
(LVC4245A, VCCA 5 V, VCCB 2.7-3.6 V, 50 pF): B → A ≤ 6.1 ns, A → B ≤ 6.7 ns, /OE enable ≤ 9.0 ns
(to A) / 9.8 ns (to B), disable ≤ 7.0 / 7.8 ns (datasheet SCAS375 rev I). The 68000 at 7.67 MHz gives a zero-wait-state cart read roughly 200-300 ns from address and strobes to
data latched (*estimate*).

| Path | Chain | Sum (*estimate*) |
|---|---|---|
| Address | CA1-CA20 → U3/U4 → SRAM tAA 55 ns → U5/U12 B→A | ≈ 66 ns |
| Chip enable | /CE → U4 → U8 (≤ 5 ns) → SRAM tACE 55 ns → U5/U12 B→A | ≈ 71 ns |
| Read strobe | /OE → U6 → /BLE, /BHE → tDBE 55 ns → U5/U12 B→A | ≈ 66 ns (BLE/BHE, not tDOE 25 ns, sets this) |
| Transceiver on | /OE → U6 gate 4 → U10 → U5/U12 enable (≤ 9 ns) | ≈ 20 ns |
| Page select | CA21 → GreenPAK LUTs → U4 → SRAM A20/A21/CE2 → tAA/tACE 55 ns → U5/U12 | ≈ 100 ns; check the GreenPAK macrocell delays |

**Writes:**
- The SRAMs' /WE pulse is the overlap of /CAS2 and the write strobe. On a plain Mega Drive /CAS2 is
  about 150 ns wide inside the 200 ns strobes (measured by others; not measured through the 32X).
  The SRAM needs tPWE ≥ 40 ns and tSCE ≥ 45 ns.
- U5/U12 turn on when /WE falls (U6 gate 4, U10, then ten ≤ 9.8 ns to B). The data reaches the
  SRAM about 20 ns later.
- The SRAM needs tSD = 25 ns data setup before /WE rises: about 130 ns are left inside a 150 ns /WE.
- At the end of the write, /WE rises after two gates (U6, U11) but U5/U12 turn off after four (U6,
  U11, U6 gate 4, U10), and then their own disable delay (1 ns min). So data holds past write end,
  which tHD = 0 ns asks for.

**Register writes:** D8-D10 have been valid for about half a clock when /UWR falls.

## 9. PCB implementation

Short version; the full details are in [`docs/DESIGN.md`](../docs/DESIGN.md) under *Board layout*.

- **Size and copper:**
  - 4 layers: F.Cu signals / In1.Cu GND plane / In2.Cu signals plus a +3V3 fill / B.Cu signals.
  - JLCPCB 7628 stack-up: 0.21 / 1.065 / 0.21 mm dielectric, 1.6 mm total, ENIG for the fingers.
  - The outline and mounting holes are copied from v01.
- **Rules:**

  | Item | Rule |
  |---|---|
  | Signal tracks | 0.15 mm, 0.105 mm clearance |
  | Power tracks (+5V, +3V3, VSRAM, VBAT) | 0.3 mm, 0.15 mm clearance |
  | Vias | 0.5 / 0.2 mm (power 0.6 / 0.3) |
  | Copper to drill | ≥ 0.254 mm (JLCPCB's minimum) |
  | Copper to edge | ≥ 0.5 mm |

  The fingers have no vias below y = 177.6 mm and no tracks between them. There are no top-side
  tracks under the coin cell. Tented vias are allowed there (U2's): the cell comes in an insulating
  sleeve.
- **BGA escape:**
  - Generated by `tools/autoroute.py`, not the autorouter.
  - U1: the outer two ball rings fan out at 45 degrees on F.Cu and end in vias (U5/U12's pads wall
    U1 in on the right).
  - U2: the outer two rings get a short straight escape on B.Cu; the router takes it from there.
  - On both: the 8 inner balls and the VSRAM balls go to vias at diagonal gaps and leave on
    In2.Cu; the two GND balls (D1, E6) get a via just outside the array, between rows D and E.
  - The vias in the ball field are 0.5 mm, 0.13 mm from the balls; the two VSRAM vias are 0.45 mm.
- **Routing:**
  - Freerouting 1.9.0 did the rest. The run is kept in `hardware/routing/` so the board can be
    rebuilt exactly.
  - Checked with `tools/check_routing.py` (connectivity, loose ends, finger strip) and
    `tools/check_drc.py` (clearances, copper to drill, drills, edge).
  - KiCad's own DRC (after filling the zones) is still to be run.

### Gerbers and ordering

1. Open `hardware/16mb_cd32x.kicad_pcb` in KiCad and **fill the zones (press B)**. The saved file
   has the In1.Cu GND plane and the In2.Cu +3V3 zone outlined but not filled. Every ground
   connection goes through that plane, so Gerbers plotted without filling have no ground.
2. Run KiCad's DRC and save.
3. Plot the Gerbers and drill files with "Use auxiliary axis as origin" (already set in the board
   file). The aux origin is the board's lower-left corner, the same origin as
   `hardware/jlc/16mb_cd32x-cpl.csv`.
4. Assembly files: upload `hardware/jlc/16mb_cd32x-bom.csv` and `hardware/jlc/16mb_cd32x-cpl.csv`
   (JLC's own templates; JLC rejected KiCad's .pos export). LCSC numbers are filled in where
   confirmed. Blank: U1/U2 (CY62187, not at LCSC: global sourcing or supply them), U8 (TPS3613) and
   R3 (120k): pick them in JLC's parts-selection page. `BOM.csv` gives voltage and dielectric per cap.
   J2 isn't in the placement file: it's a through-hole header, fitted by hand if wanted.
5. In the fab's placement preview, check the rotation of U2 (bottom BGA: ball A1 must sit on the
   A1 mark of the footprint), U8 (MSOP-10), U9/U10/U11 (SOT-23-5), U3-U7 and U12 (TSSOP). KiCad
   and JLCPCB use different zero rotations for some packages.
6. U1/U2 (CY62187EV30LL-55BAXI) may not be stocked by the assembler: supply them or fit them
   yourself. BT1 (tabbed CR2450) is soldered by hand after assembly. U7 must be programmed, either before assembly or through J2.
7. Both sides carry a BGA, so one goes through the second reflow upside down. The two don't
   overlap (U2 is under the battery, 23 mm from U1), so X-ray can check each one on its own; ask
   for it on both.
8. The fingers stop 0.5 mm short of the board edge (as v01), so "hard gold fingers" with a
   chamfer isn't an option without changing the layout. ENIG is fine.

## 10. Using one 8 MB chip instead of two

Yes, one CY62187EV30 works on its own and gives 8 MB. **No copper changes are needed:** leave
parts off.

> **The 8 MB build in short**
>
> **1. Leave off U2**, the memory chip on the back. It's the only part that *must* be left off.
>
> Everything else on the back stays, because the front chip and the buffers need it:
>
> | Parts | Why they stay |
> |---|---|
> | C5-C16, R14 | Decoupling for the buffers and transceivers on the front (U3, U4, U5, U12); R14 is U5/U12's /OE pull-up |
> | R6, R8-R12 | The battery standby pulls U1 needs (its CE2, A20, A21, /BLE, /BHE, /WE) |
> | C1, C2, C25 | Decoupling for U1's supply (VSRAM) |
> | C26, C28 | Decoupling for U10 and U11 |
>
> You can also leave off two caps and a resistor if you want:
>
> | Parts | Why they're optional |
> |---|---|
> | C3, C4 | On the same SRAM supply as C1 and C2, so one chip doesn't need all four. Fitting them does no harm |
> | R7 | It only holds U2's chip select (CE2) low; with U2 gone it pulls on nothing |
>
> **2. Program the GreenPAK with the 8 MB image:** PCS0 always 1 and PCS1 always 0. Then pages 4-7
> mirror pages 0-3 instead of selecting the empty U2 site. The alternative is software that only
> ever writes page numbers 0-3 to 0xA130F0/F2.
>
> That's the only difference between the two builds: the same board, one chip fewer, and a
> different GreenPAK image (or the software rule).
>
> 16 MB is the main build. The 8 MB option means the same board works if you only have one chip,
> or want to bring it up with one first.

**Fit U1 only (front)**, not U2:

- Pages 0-3 are in U1, and the reset state (windows on pages 0 and 1) lands entirely in U1. The cart
  behaves like v01 at power-on and gives 8 MB through the mapper.
- With only U2, the power-on pages would point at an empty site.

**Leave off U2.** Everything else stays, for these reasons:

- **C3, C4:** can stay or go. All four 100 nF caps (C1-C4) are on VSRAM next to the BGA, so two are
  enough for one chip; fitting all four does no harm.
- **R7** (U2's CE2 pull-down): can stay. It only pulls an unconnected net.
- **Everything else stays:** both buffers, U5 and U12, the GreenPAK, U8 and the battery parts. The address,
  data and control nets are shared. U2's balls only add stubs and vias to them, which are harmless
  when U2 isn't there.

**What pages 4-7 do then:** PCS1 still raises CE2 on the empty U2 site and PCS0 deselects U1. So:
- A read returns whatever U5/U12 see on the floating SD lines (undefined data).
- A write goes nowhere.

Two ways to deal with it:

1. **Software:** only write page numbers 0-3 to 0xA130F0/F2. No hardware change.
2. **GreenPAK program:** the 8 MB image. PCS0 is constantly high and PCS1 constantly low, so page
   bit 2 is ignored and pages 4-7 mirror pages 0-3. Same board, different NVM image. See
   [Mapper specification](#mapper-specification-for-the-greenpak-16-mb-and-8-mb-builds) for the
   details and a test procedure.

**Battery life roughly doubles:** about 8.5 µA typical, about 7 years on a 540 mAh CR2450 (*estimate*).

**Assembly is still double-sided.** The decoupling caps (C1-C16, C25, C26), the standby resistors
(R6-R12) and R14 are on the back even without U2. A board that can be assembled on one side only would mean
moving those parts to the front and re-routing. That's possible, but it's a new layout revision.

**Other chips:** the footprint is made for the CY62187EV30's FBGA-48 ball map. A
smaller part from the same family (the 16 Mbit CY62167E, TSOP-48 on v01) won't fit this footprint.
The 4 MB v01 board is the one for that chip.

## 11. Passive parts

{{pass}}

## 12. Open points to verify on the first board

The bus voltages aren't on this list: they're settled by design (rev 0.5, [U5, U12](#u5-u12-ti-sn74lvc4245apwr-8-bit-dual-supply-bus-transceiver-tssop-24-rev-05)).
The console side is 5 V, the SRAMs see only 3.3 V.

The data buffers' direction comes from the cart /OE, not from the write strobes. Sega asked for the
same change on its own SRAM development boards before they could be used with the 32X: their 245
buffers' DIR pins were moved from /LWR and /UWR to B16 (/OE), because the boards misread data on
the SH2 side when the 68000 and the SH2 both ran (32X hardware information, May 27 1994).

SH2 read timing is settled too. A read through this board takes about 70 ns from the strobe (/BLE
and /BHE come from /OE through U6, so tDBE = 55 ns sets it, not tDOE = 25 ns). The 32X hardware
manual (section 4.1, "32X Mode and Cartridge ROM") gives SH2 cart accesses 6 to 15 wait states on a
2-clock minimum bus cycle: at least 8 SH2 clocks, about 350 ns at 23 MHz. The 68000 gets 0 to 5
waits on a 4-clock minimum (about 520 ns at 7.67 MHz). The SH2 reading the base 4 MB RAM cart at
0x22000000 also works on real hardware in the Sonic CD / Kobo 32X port (MicroNut99/Sonic2011CD32X).

- **Power-on lockout.** The SRAMs are inaccessible for 60-140 ms after +5 V is good (U8 reset delay).
  Harmless when the Sega CD BIOS boots first. Booting a plain Mega Drive straight from this cart may
  not work.
- **Battery current,** and the standby voltages on CE2, A20, A21, /BLE, /BHE and /WE with the console
  off.
- **CE2 crosstalk.** Look at CE2 with a scope during writes. A glitch high on the deselected chip's
  CE2 while /WE is low would write both chips. The second review estimated the risk as low.
- **The GreenPAK project** is done (16 MB build, Oct 19): the logic of
  [section 2](#why-each-line-goes-to-the-greenpak-u7), Rule Checker clean. The project file is
  kept private, not in this repository. Program U7 and read it back before fitting it.
- **The fab's hole-to-copper minimum** must be 0.25 mm or less.
- **32-bit word and long reads and writes:** run the two diagnostic ROMs from MD-32X-RAM-Cart-32Bit
  (`32bit_Longs_only_Diag.zip`): they should pass on this board as they do on the base cart.
- **Page registers with the 32X adapter enabled:** Charles MacDonald reports that with the adapter
  enabled (ADEN = 1), /LWR isn't pulsed for writes to the /TIME area. These registers use /UWR. On
  the other side, the 32X manual's ADEN = 1 memory map lists 0xA130F0 as "Bank Set Register" (a cart
  register), and the Sonic CD / Kobo 32X port writes the cart on real hardware with ADEN = 1 by
  setting RV = 1 (bit 0 of 0xA15107) around the copy (`safe_cart_xfer` in `cd32x/kobo/hw_md.s`). So
  the expected way is the same: write the page registers with RV = 1, or before enabling the
  adapter. Sega's own 32X development carts (the 2M SRAM + 256K BUP and EPROM cart manuals) put
  their bank registers at 0xA130F1-FF, odd bytes on /LWR, and Sega's 32X technical information
  sets them with a `BankSet` routine with interrupts off; so /TIME-area writes did reach those
  carts in 32X development. Ours are on the even bytes (/UWR). Test both on the first board. (With RV = 1 the SH2s can't reach the cart, so they must
  stay off the cart while pages change, and purge their cache after.)
- **/CAS2 through the 32X:** check on a scope that /CAS2 at B21 covers the /LWR and /UWR pulses of
  a cart write in Sega CD + 32X mode.

---

Sources: Infineon CY62187EV30 datasheet 001-48998 Rev *N; TI datasheets for SN74LVC16244A,
SN74LVC4245A (SCAS375K), SN74LVC08A, SN74LVC1G32, [TPS3613-01](https://ti.com/lit/gpn/TPS3613-01) and
TLV755P; Renesas SLG46826 datasheet; MiGeRA's Mega RAM-Cart 4MB v01 (CERN OHL v1.2) for the cart
edge and outline.
