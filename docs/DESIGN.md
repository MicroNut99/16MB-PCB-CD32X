# 16MB-PCB-CD32X - design notes (rev 0.3, draft)

16 MB of battery-backed SRAM on a Mega Drive cart for the Sega CD + 32X (and plain Mega Drive),
built on MiGeRA's Mega RAM-Cart 4MB (CERN OHL v1.2) as remixed by MicroNut99 (v01).

**State:** schematic done; 4-layer board placed and fully routed. Nothing here has been built or tested.
Rev 0.3 takes in an independent review (section *Review, Oct 17*).

## Block diagram

```
 cart edge (5 V)                        3.3 V side                              SRAM (VSRAM = 3.3 V or battery)
 CA1..CA20 ─────────────► U3/U4 74LVC16244 ──► SA0..SA19 ──────────────► U1, U2 A0..A19
 CA21, /TIME, /UWR, A1, A2,                                               (U1 front, U2 back)
 D8..D10, /68K_RESET ─► U7 SLG46826 ──► PG20 PG21 PCS0 PCS1 ─► U4 ─► SA20 SA21  CE2(U1) CE2(U2)
 /CE ─────────────────────────────────────────► U4 ─► S_CEIN ─► U8 TPS3613 CEIN → CEOUT ─► /CE1 (U1, U2)
 /OE ─────────────────────────────────────────► U4 ─► S_nOE ───────────────────► /OE
 /LWR /UWR /OE ───────────────────────► U6 74LVC08 ─► /WE /BLE /BHE ─────────────► /WE /BLE /BHE
 CD0..CD7  ◄──── A 5 V ───────────────► U5  74LVC4245A ◄──► SD0..SD7  ◄──────────► IO0..IO7
 CD8..CD15 ◄──── A 5 V ───────────────► U12 74LVC4245A ◄──► SD8..SD15 ◄──────────► IO8..IO15
                       (A port on +5V, B port on +3V3; on while /CE and a strobe are low, U6 + U10,
                        R14 10k pull-up to +5V; direction = /OE: low = read)
 +5V ─► U9 TLV75533 ─► +3V3 ─► U8 VDD ─► VOUT = VSRAM ◄── VBAT (CR2450)
 +5V ─► R2/R3 ─► U8 SENSE (power fail below 4.3 V)
```

## Memory map and the mapper

The cart edge only has A1..A21, so a console sees 4 MB of cart at most (0x000000-0x3FFFFF, or
0x400000-0x7FFFFF in Sega CD mode). The 16 MB are reached through two 2 MB windows:

| Window | Cart addresses | Register (byte write, even address) | Value after reset |
|---|---|---|---|
| 0 | first 2 MB (CA21 = 0) | 0xA130F0 | page 0 |
| 1 | second 2 MB (CA21 = 1) | 0xA130F2 | page 1 |

- A page is 2 MB: pages 0-3 are U1, pages 4-7 are U2. Bits 2..0 of the written byte (data lines D10..D8) pick the page. A word write to 0xA130F0 / 0xA130F2 works too (the page is in the high byte).
- Rev 0.3: even addresses and the upper byte, so a game writing Sega's usual save-RAM enable (byte 0xA130F1) can't move a window. Only CA1 and CA2 are decoded, so the registers repeat through 0xA130xx (every 8 bytes); nothing else is known to write the upper byte there.
- After power-on or /68K_RESET the windows hold pages 0 and 1. The cart then looks exactly like the 4 MB v01 cart, so old software keeps working.
- Only the 68000 can write the registers (the /TIME range 0xA130xx). The 32X's SH2 reads the cart but cannot write it, and has to purge its cache after a page switch.
- On the CD32X stack the page switch needs a new 68000 command in the boot stack. By the command-ledger rule it must be numbered 67 or higher.

### GreenPAK (U7, SLG46826) logic

Inputs: IO0 /TIME, IO1 /UWR, IO2 CA1, IO3 CA2, IO4 CA21, IO5 /68K_RESET, IO8 D8, IO9 D9, IO10 D10.
Outputs: IO11 PG20, IO12 PG21, IO13 PCS0, IO14 PCS1. VDD = VDD2 = +5 V. SDA/SCL go to J2 for programming.

```
clk  = falling edge of /UWR                   (the 68000's data has been valid since S3, ~65 ns before)
en0  = !/TIME & !CA2 & !CA1                   (0xA130F0)
en1  = !/TIME & !CA2 &  CA1                   (0xA130F2)
on clk: if en0: W0[2:0] = D10..D8   if en1: W1[2:0] = D10..D8
reset (POR or /68K_RESET low): W0 = 0, W1 = 1
sel  = CA21 ? W1 : W0
PG20 = sel[0]   PG21 = sel[1]   PCS1 = sel[2]   PCS0 = !sel[2]
```

That's 6 edge-triggered flip-flops (with a hold/enable) and 5 three-input LUTs, well inside the part.
Rev 0.3: edge-triggered on the falling edge instead of a latch that closes on the rising edge. The
latch would have needed the data to stay valid ~17 ns after /LWR rises, which the 68000 doesn't
guarantee.
- Keep the GreenPAK's I2C address fixed in NVM. Never set "address from pins": IO2..IO5 are CA1, CA2, CA21 and /68K_RESET.
- Program it out of the console. J2 feeds +5 V into the whole board, and in a slot that is the console's 5 V rail.
The GreenPAK project file isn't here yet: it's made in GreenPAK Designer (Renesas Go Configure),
and I can't produce that file.

## Power and battery backup

- U9 (TLV75533, 5 V → 3.3 V, needs ≥ 1 µF on IN and OUT; 2.2 µF fitted because of DC-bias derating) powers U3, U4, the B side (VCCB) of U5/U12, U6, U10, U11 and U8. The A side (VCCA) of U5/U12 is on +5V.
- U8 (TPS3613-01) feeds the SRAMs from VOUT: from VDD (3.3 V) while the console is on, from the CR2450 when it's off.
- When +5 V drops below 4.3 V (SENSE divider R2/R3, threshold 1.15 V), U8 blocks the chip enable and pulls CEOUT, and so /CE1 of both chips, up to VOUT. A write already in progress is allowed to finish (up to 15 µs, datasheet).
- In battery mode the buffers and U6 are unpowered. Their outputs go high-Z (Ioff; U5/U12 ±2 µA per datasheet rev K, and with the SRAMs deselected nothing drives SD), and the resistors hold every SRAM input the datasheet requires at a CMOS level: CE2 low (R6, R7), A20 and A21 low (R8, R9), /BLE, /BHE and /WE high (R10-R12, 47k: LVC Ioff is up to ±10 µA per pin, so measure the voltages and the battery current on the first board).
- Battery current, estimated: 2 × 8 µA typ (SRAM ISB2) + 0.5 µA (U8) ≈ 17 µA, so a CR2450 (~540 mAh, rev 0.5; a CR2032 gave ~1.5 years) lasts about 3.6 years. The datasheet maximum is 48 µA per chip, which would be about 7 months. Measure it on the first board.

## Bus behaviour

- **Reads:** /CE low and /OE low. U5 and U12 turn on (U6 gate 4 + U10: /CE low and a strobe low), pointing B → A (SRAM → cart). The A ports drive the console bus at 5 V CMOS levels. U6 pulls /BLE and /BHE low, so both bytes are read.
- **Writes:** /OE high, so U5 and U12 point A → B. The A ports take the console's data at TTL levels (VIH 2.0 V); the SRAMs get it at 3.3 V. /WE goes low when either /LWR or /UWR does, and only the strobed byte is enabled. Byte writes work.
- **Not selected, or between strobes:** U5 and U12 are off and nothing drives the console bus. Rev 0.3: the transceiver used to stay on for the whole of /CE. At the end of a read it then turned towards the SRAM while the SRAM's outputs were still on (up to 20 ns, tHZOE), and both sides drove the data lines.
- Every write needs /CE1 (from the cart's /CE) **and** /CAS2 (U11, rev 0.4), as on MD-32X-RAM-Cart-32Bit, the base design: /CE alone isn't enough through the 32X (see *Rev 0.4* below).

## Board layout

- **Stack-up:** F.Cu signals / In1.Cu GND plane / In2.Cu signals plus a +3V3 zone / B.Cu signals.
  In2 is a signal layer because the BGAs' inner balls can only get out through vias, onto a layer
  with no balls on it. +3V3 is routed as tracks (0.3 mm), and the In2
  zone fills whatever the signals leave (press B in KiCad).
- **Placement:** the address fingers are on the left half of the edge and the data fingers on the
  right, so the address buffers U3/U4 sit on the left, and U5/U12 with the BGAs on the right. Only the
  SA bus crosses the board (mostly on the back, under the coin cell).
- **U2 placement (rev 0.5):** U2 is on the back, centred under the coin cell, 23 mm from U1. Up to
  rev 0.4 it sat directly under U1 with a pin swap so stacked balls shared vias; JLCPCB can't X-ray
  two overlapping BGAs, and reworking one would have disturbed the other, so it moved. Same ball
  map as U1 now (no swap). Tented vias are allowed under the cell (a tabbed CR2450 in an insulating sleeve, lying on the
  board as on the original Sega CD Backup RAM cart, its tabs soldered to two pads); top-side tracks
  stay out.
- **BGA escape:** fixed, generated by `tools/autoroute.py` (`bga_escape_paths`,
  `bga_fanout_single`), not left to the autorouter. U1's outer two rings fan out at 45 degrees on
  F.Cu and end in vias; U2's get a short straight escape on B.Cu. GND balls get a via to the plane.
  The 8 inner balls and the VSRAM balls get vias at diagonal gaps and leave on In2; U2's two VSRAM
  vias are tied to C4 and C3 by fixed 0.3 mm In2 links of about 4 mm (`u2_decoupling`). 0.15 mm
  tracks, at least 0.1 mm from anything else. Vias in the ball field are 0.5 / 0.2 mm, 0.13 mm
  from the balls (JLCPCB's BGA guide asks for 0.1).
- **Rules:** signals 0.15 mm track / 0.105 mm clearance, power (+5V, +3V3, VSRAM, VBAT) 0.3 / 0.15,
  vias 0.5 / 0.2 (power 0.6 / 0.3), so other copper stays 0.25 mm from every drill. The two VSRAM
  vias in the ball field are 0.45 / 0.2, to stay 0.15 mm from the balls (0.28 mm from their drill to
  the nearest copper). Copper 0.5 mm from the edge, 0.254 mm copper-to-hole (JLCPCB; was 0.25) and 0.25 mm hole-to-hole.
  The three GND fingers each get a 1 mm strap to two vias; the two +5V fingers a strap, a via and
  a 0.3 mm In2 track. GND is the plane and uses the default clearance. No vias in the finger strip, no
  tracks between fingers, no top copper under the coin cell.
- **Result:** 1913 track segments, 284 vias; 0 unrouted, no loose ends, no copper between the fingers,
  no clearance, copper-to-drill, drill or edge errors on `tools/check_drc.py`. Freerouting 1.9.0,
  4.5 min routing + 1 h optimization (about 51% shorter).
- **Checks:** `tools/check_routing.py` (every net connected, loose ends, the finger strip), `tools/check_drc.py` (clearances,
  drills, edge and hole distances; written because KiCad isn't available here). Run KiCad's DRC as
  well after filling the zones.

## Timing budget (estimate, check on the first board)

Address → SRAM: through U4 (LVC buffer, a few ns) to the SRAM's 55 ns access time. CA21 → GreenPAK →
U4 adds the GreenPAK's own delay, typically tens of ns (check the datasheet for the macrocells used).
The 68000 at 7.67 MHz allows about 200 ns for a cart read, so there's margin. That's a reasoned
estimate, not a measurement.

## Review, Oct 17 (independent second opinion)

Checked and found right: every IC pin against its datasheet (CY62187 ball map ball for ball), the
cart edge against v01 and an independent Mega Drive pinout, the address/page mapping, the byte-write
logic, the TPS3613 switch-over and the standby pulls. Changed in rev 0.3: the mapper registers
(even byte, edge-triggered), the transceiver enable (U10), 47k standby pull-ups, more decoupling (C24 on U7
VDD2, C25 10 µF on VSRAM, 2.2 µF on the LDO). The review's data-levels point (3.3 V on the console
bus) is closed by rev 0.5: the console side is 5 V (reads at 5 V CMOS, writes taken at TTL levels),
the SRAMs see only 3.3 V. Still open, to check on the first board:
- **Power-on:** U8 holds /CE1 high for 60-140 ms after +5 V comes up. In CD mode the BIOS boots first, so that's harmless. Booting a plain Mega Drive straight from this cart may not work.
- **Read timing:** /BLE and /BHE come from /OE through U6, so a read takes 55 ns (tDBE) from /OE rather than 25 ns (tDOE). Fine for the 68000, and for the SH2: the 32X manual (4.1) gives SH2 cart accesses 6-15 wait states on a 2-clock minimum, at least ~350 ns, and the SH2 reads the base 4 MB RAM cart on real hardware in the Sonic CD / Kobo 32X port.
- **BGA footprint orientation:** Figure 10 shows the PIN 1 DOT top-left in the top view, with the columns 1-6 left to right and A1 = top-left. The footprint uses exactly that (tools/gen_bga_footprint.py). Check it once more against the part when ordering.

## Rev 0.4, Oct 17: every write needs /CAS2 (edge B21)

The design this board is based on is **MD-32X-RAM-Cart-32Bit**
(https://github.com/MicroNut99/MD-32X-RAM-Cart-32Bit, MicroNut99's version of MiGeRA's design, which
passes 32-bit word and long write tests). On it, the SRAMs' /CE is the cart /CE (B17), but their /WE
comes from a 74HC138 that decodes /LWR and /UWR **only while B21 (/CAS2) is low**, plus a 74HCT08
that combines the 138's outputs into each byte's /WE (word and long writes reach both bytes).

Rev 0.3 had the byte-lane part (U6, with x16 chips and /BLE, /BHE) but not the /CAS2 part: a write
needed only /CE low and a strobe. Through the 32X, /CE can be low during an SH2 cart read while the
68000 writes elsewhere (VDP, work RAM), and that write's /LWR or /UWR also reaches the cart edge, so
it would have written garbage into the SRAM. Rev 0.4 adds U11 (74LVC1G32): SRAM /WE =
(/LWR AND /UWR) OR /CAS2, so a write needs /CAS2 low, as on MD-32X-RAM-Cart-32Bit. The qualified /WE also
feeds U6 gate 4 (nACC), so a stray strobe can't turn the transceiver (U5) on. The GreenPAK (U7) is unchanged: its
registers only listen at 0xA130xx (/TIME). Earlier notes here said the /CE gating made /CAS2
unnecessary; that was wrong.

Review of rev 0.4 (Fable, Oct 17): equivalent to the base design in every 68000 cycle, and safer on a
68000 write elsewhere during an SH2 read (U5 stays off too). Added R13 (100k, /CAS2 to +5V) so
writes are blocked on a console that doesn't drive B21. Noted: the base design's KiCad files differ
from the cart as built (some 74HCT08 and 138 pins unrouted, the 08's output shorted to its input), so
its logic is taken from the user's description. Open, for the first board: whether the page
registers can be written with the 32X adapter enabled (/TIME area writes reportedly don't pulse /LWR
then), /CAS2 timing through the 32X, and the 32-bit diagnostic ROMs.

## Rev 0.5, Oct 18: 5 V data bus

Requirement: no 3.3 V reads or writes on the console bus, ever. The single SN74LVC16245A (U5,
TSSOP-48, 3.3 V only, which drove the console data bus at 3.3 V) is replaced by two TI
SN74LVC4245APWR 8-bit dual-supply transceivers, TSSOP-24: U5 = D0-D7 (CD0-7 ↔ SD0-7), U12 = D8-D15.
- A port (console) on VCCA = +5V: TTL inputs (VIH 2.0 V, VIL 0.8 V), 5 V CMOS outputs (VOH ≥ 4.3 V
  at -100 µA, ≥ 3.7 V at -24 mA, VCCA 4.5 V). B port (SRAM) on VCCB = +3V3. DIR and /OE are
  referenced to VCCA with TTL thresholds, so the 3.3 V nXCVR from U10 is a valid high.
- DIR = cart /OE and /OE = nXCVR (U10), as before. New R14 (10k, nXCVR to +5V): keeps /OE high
  while +3V3 and U10 come up (datasheet rev I asked for it; rev K adds glitch-free power sequencing).
- Decoupling: C13 (+5V, U5 VCCA), C14 (+3V3, U5 VCCB), C15 (+5V, U12 VCCA), C16 (+3V3, U12 VCCB).
- Placement: U5 (139.6, 162.15) and U12 (139.6, 170.6) on top, in the old U5 spot; the caps and R14
  on the back under them.
- Result: the console bus only ever sees 5 V levels; the SRAMs only see 3.3 V. U3/U4, U6, U10 and
  U11 only drive the SRAMs or the transceivers, never the console, so they're unchanged. U7 runs at
  5 V and its pins on the console bus are inputs. In battery mode both supplies are off, the SRAMs
  are deselected and nothing drives SD.
- Delays (datasheet SCAS375 rev I, VCCA 5 V, VCCB 2.7-3.6 V, 50 pF): tpd A → B ≤ 6.7 ns, B → A ≤ 6.1 ns;
  /OE enable ≤ 9.0 ns (A) / 9.8 ns (B), disable ≤ 7.0 / 7.8 ns.

## Second review, Oct 17 (after routing)

Independently re-checked and found right: U2's pin swap (a permutation of SA0-SA21 with A20/A21
unchanged, data within bytes, control and power untouched; the datasheet's standby notes only need
CE1, CE2, A20, A21, BHE and BLE at CMOS levels, which is what R6-R12 do), every pad's net, copper
clearances with exact pad shapes, connectivity, the GND plane around the BGA via field (one region,
at least 30 mm of copper in every cross-section), the fingers and the BGA geometry against JLCPCB's
BGA guide. Fixed after it:
- **Copper to drill:** 0.45 mm vias left other copper 0.227-0.25 mm from the drill, under the 0.25 mm
  rule. Vias are now 0.5 mm; `tools/check_drc.py` checks this rule too.
- **GND fingers:** were tied to the plane by a 0.2 mm stub and one via each; now a 1 mm strap and two vias.
- **/CART:** a static, high-impedance line that ran beside bus lines on In2. C27 (10 nF) at R1 damps
  what couples onto it.
- **Silkscreen:** references no longer sit on pads or other parts (`gen_pcb.py` place_refs); title
  block says rev 0.3; the stack-up matches JLCPCB's 7628 4-layer (0.21 / 1.065 / 0.21 mm).
Notes, not changed:
- The CE2 lines are the most sensitive to crosstalk (a glitch on a deselected chip's CE2 during a
  write would write both chips). Their neighbours don't switch while /WE is low, and the estimate is
  under 0.2 V, but look at CE2 with a scope during writes on the first board.
- The Keystone 1058 has both contacts on the holder (plastic body, solder tabs): no pad is needed
  under the cell.
- U2 is exactly under U1, so the two ball arrays overlap in an X-ray, and reworking one disturbs the other. (Fixed in rev 0.5: U2 moved under the coin cell.)
- KiCad shouldn't flag the fingers at the edge: their nearest copper is 0.514 mm from it.

## v01 finding (the 4 MB board)

On v01 the 74HC08 has gate 1 output (pin 3) on the same net as its own input 1A (pin 1), the '138
Y1 output and U1 /WE (`~{HI}`). Likewise gate 2 (pins 4, 6) is on `~{LO}` with the '138 Y2 and
U2 /WE. So on a 16-bit write the AND output and the '138 output fight. It should be: 1A = Y1, 1B = Y0, and 1Y on its own net to
the chip's /WE (and the same for gate 2).

## Open items

1. Open the board in KiCad, fill the zones (B) and run KiCad's DRC. The In2 +3V3 zone breaks into
   islands between the signals; KiCad removes the small ones (+3V3 is connected by its tracks).
   Confirm the fab's hole-to-copper minimum is 0.25 mm or less.
2. GreenPAK project (GreenPAK Designer) from the logic above.
3. Check footprints in KiCad: the TSSOP and MSOP parts use KiCad's standard library; the BGA is generated from Figure 10 (tools/gen_bga_footprint.py).
4. Check the timing on the first board, especially in Sega CD mode and with the 32X.
5. Boot-stack command (≥ 67) for page switching.

## Rev 0.5 final review (Fable, Oct 19)

Fixed before the last routing run:
- **Vias in SMD pads.** The fanout put GND/+3V3 vias inside neighbouring pads of the same net (U4
  pins 25-28, U5/U12 pins 11-12 and 23-24): solder would drain into them. `fanout()` now keeps every
  via clear of all SMD pads, never stacks two vias of one net, and lets neighbouring pins share one via.
- **Decoupling paths.** Every +3V3 cap pad gets its own fixed via (C10 was 21.5 mm from U4 pin 42 by
  copper). C1/C2 moved under U1 on the back with straight links to U1's VSRAM vias, and their GND
  pads to U1's GND vias (U1's caps were 11-18 mm away by copper). U2's C3/C4 links stay.
- **C1/C2 are 0402** (after routing): under U1 they sit between U1's GND via stubs and its fan-out
  vias, and an 0603 pad was 0.025 mm from the SA14 / SA6 vias. As 0402 parts at the same spots, with
  the GND pad running out in an L to U1's GND via, everything clears. 100 nF 0402 X7R is a JLC basic part.

Final review of the routed board (Fable, commit 4b91a10): **ready for fab, no must-fix.** The old
must-fix is confirmed gone (no via touches any pad, any net, any layer). Acted on:
- Three vias the router left joining only one layer (SD10, SA12, one of the right +5V strap pair)
  are pruned on import: 365 vias.
- Silkscreen references at JLC's minimum, 1.0 mm / 0.16 mm line (were 0.8 / 0.12). C17 and C18
  have no room at 1.0 mm and stay at 0.8 mm; none is hidden.

Left as they are (notes for the fab order and the first board):
- **Hole to hole:** 19 different-net via pairs are 0.40-0.50 mm apart (closest SD3/SD4 at
  (140.09, 162.84)). JLC lists 0.5 mm for different nets; if their DFM check flags it, these are
  the pairs. Fixing it means re-routing.
- **C15** (U12 VCCA) is 8.7 mm of 0.3 mm track from U12 pin 1, though 1.3 mm away in a straight
  line: nOE on the top and SD6/SD7 on In2 box in its pad. C29 (4.7 uF) sits beside U12 too.
- **Long detours** round the coin cell (CD0 98 mm, nCAS2 76 mm, SD8/SD14 about 110 mm). That's
  harmless for 55 ns SRAM on a 7.6 MHz bus.
- **Parallel runs** to watch on the first board: S_nBHE beside SA3 (63 mm, In2), S_CE2_1 beside
  S_nOE (21 mm), nCAS2 beside CD0 (22 mm).
- **BT1's tabs** have tracks 0.11-0.16 mm away under the mask, so solder the tabs neatly.

**Pre-order look-over (Fable, Oct 29):** circuit re-read end to end against the netlist (edge map,
U3/U4 buffers, U5/U12 transceivers and their enable, U6/U11 write logic, U7 pins, U8 CE gating and
switchover order, U9, pulls and decoupling): consistent, nothing to change. One defect found in the
board file: J1's 64 finger pads still carried F.Paste / B.Paste from v01 (hand-built, no stencil).
JLC cuts the stencil from the paste layers, so the fingers would have been printed with solder.
`gen_pcb.py` now strips the paste layers from J1; nothing else moved, so the routing, CPL and BOM are
unchanged. Fingers end 0.51 mm from the edge: enough for a 45 degree bevel, borderline for 30 degree
(JLC trims the fingers themselves if their margin is short). The finger window is mask-open (1 mm
margin). First-board measurement to add: battery current with the console off. The datasheet's
CMOS-standby figure assumes every SRAM input at a CMOS level; SA0-SA19 and SD0-SD15 float there
(U3/U5/U12 unpowered, Ioff), relying on CE1-high powering the input buffers down.

**The board file is now KiCad's (Oct 29).** `hardware/16mb_cd32x.kicad_pcb` is the copy saved from
KiCad 9: zones filled, and the tracks that ran along the top of the finger strip (y 178.3) nudged
up by hand, out of the fingers' 1 mm solder-mask window (KiCad DRC), 2698 segments. The paste
layers are stripped from J1 there too. Re-running `gen_pcb.py` + `autoroute.py --import` would
rebuild the generated board (2662 segments, no fills) and drop those hand edits, so don't, unless
the layout changes for real; then redo them. The checkers read either format (tools/pcbtext.py).

**Mounting holes (DRL1/DRL2):** 6.75 mm, 70.0 mm apart, centred on the fingers, 35.5 mm above the
finger edge. That's the Genesis / Mega Drive pattern, the same as smdCart's 1 MB board. Checked
against a regular Genesis cart: fits almost perfectly, so they stay. A 32X game shell seems to use a
wider hole pattern (not measured), so this board is meant for a Genesis / Mega Drive shell.
- **C29,** 4.7 µF on +5V beside U5/U12: the only other +5V bulk is at the regulator.
- **Copper to drill** 0.254 mm (JLCPCB's figure): signal clearance 0.105 mm.
- Datasheet: SN74LVC4245A is at revision K (May 2026): Ioff ±2 µA, VCC isolation, glitch-free power
  sequencing. R14 stays as the defined state of /OE while U10 is unpowered.
