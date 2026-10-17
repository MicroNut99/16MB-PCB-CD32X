# 16MB-PCB-CD32X - design notes (rev 0.2, schematic draft)

16 MB of battery-backed SRAM on a Mega Drive cart for the Sega CD + 32X (and plain Mega Drive),
built on MiGeRA's Mega RAM-Cart 4MB (CERN OHL v1.2) as remixed by MicroNut99 (v01).

**State:** schematic only. No board layout yet. Nothing here has been built or tested.

## Block diagram

```
 cart edge (5 V)                        3.3 V side                              SRAM (VSRAM = 3.3 V or battery)
 CA1..CA20 ─────────────► U3/U4 74LVC16244 ──► SA0..SA19 ──────────────► U1, U2 A0..A19
 CA21, /TIME, /LWR, A1, A2,                                               (U1 front, U2 back)
 D0..D2, /68K_RESET ──► U7 SLG46826 ──► PG20 PG21 PCS0 PCS1 ─► U4 ─► SA20 SA21  CE2(U1) CE2(U2)
 /CE ─────────────────────────────────────────► U4 ─► S_CEIN ─► U8 TPS3613 CEIN → CEOUT ─► /CE1 (U1, U2)
 /OE ─────────────────────────────────────────► U4 ─► S_nOE ───────────────────► /OE
 /LWR /UWR /OE ───────────────────────► U6 74LVC08 ─► /WE /BLE /BHE ─────────────► /WE /BLE /BHE
 CD0..CD15 ◄──────────────────────────► U5 74LVC16245 ◄──► SD0..SD15 ◄──────────► IO0..IO15
                       (on while /CE low; direction = /OE: low = read, SRAM → cart)
 +5V ─► U9 TLV75533 ─► +3V3 ─► U8 VDD ─► VOUT = VSRAM ◄── VBAT (CR2032)
 +5V ─► R2/R3 ─► U8 SENSE (power fail below 4.3 V)
```

## Memory map and the mapper

The cart edge only has A1..A21, so a console sees 4 MB of cart at most (0x000000-0x3FFFFF, or
0x400000-0x7FFFFF in Sega CD mode). The 16 MB are reached through two 2 MB windows:

| Window | Cart addresses | Register (byte write, odd address) | Value after reset |
|---|---|---|---|
| 0 | first 2 MB (CA21 = 0) | 0xA130F1 | page 0 |
| 1 | second 2 MB (CA21 = 1) | 0xA130F3 | page 1 |

- A page is 2 MB: pages 0-3 are U1, pages 4-7 are U2. Bits D2..D0 of the written byte pick the page.
- After power-on or /68K_RESET the windows hold pages 0 and 1. The cart then looks exactly like the 4 MB v01 cart, so old software keeps working.
- Only the 68000 can write the registers (the /TIME range 0xA130xx). The 32X's SH2 reads the cart but cannot write it, and has to purge its cache after a page switch.
- On the CD32X stack the page switch needs a new 68000 command in the boot stack. By the command-ledger rule it must be numbered 67 or higher.
- Note: on Sega's SSF2 mapper, 0xA130F1 is the save-RAM enable register. Software written for this cart owns that address.

### GreenPAK (U7, SLG46826) logic

Inputs: IO0 /TIME, IO1 /LWR, IO2 CA1, IO3 CA2, IO4 CA21, IO5 /68K_RESET, IO8 D0, IO9 D1, IO10 D2.
Outputs: IO11 PG20, IO12 PG21, IO13 PCS0, IO14 PCS1. VDD = VDD2 = +5 V. SDA/SCL go to J2 for in-circuit programming.

```
wr0 = !/TIME & !/LWR & !CA2 & !CA1          (0xA130F1)
wr1 = !/TIME & !/LWR & !CA2 &  CA1          (0xA130F3)
W0[2:0] = latch(D2..D0) while wr0            reset (POR or /68K_RESET low): W0 = 0
W1[2:0] = latch(D2..D0) while wr1            reset: W1 = 1
sel  = CA21 ? W1 : W0
PG20 = sel[0]   PG21 = sel[1]   PCS1 = sel[2]   PCS0 = !sel[2]
```

That's 6 latches (transparent while their wr is true) and 5 three-input LUTs, well inside the part.
The GreenPAK project file isn't here yet: it's made in GreenPAK Designer (Renesas Go Configure),
and I can't produce that file.

## Power and battery backup

- U9 (TLV75533, 5 V → 3.3 V, needs ≥ 1 µF on IN and OUT) powers the buffers, U6 and U8.
- U8 (TPS3613-01) feeds the SRAMs from VOUT: from VDD (3.3 V) while the console is on, from the CR2032 when it's off.
- When +5 V drops below 4.3 V (SENSE divider R2/R3, threshold 1.15 V), U8 blocks the chip enable and pulls CEOUT, and so /CE1 of both chips, up to VOUT. A write already in progress is allowed to finish (up to 15 µs, datasheet).
- In battery mode the buffers and U6 are unpowered. Their outputs go high-Z (Ioff), and the resistors hold every SRAM input the datasheet requires at a CMOS level: CE2 low (R6, R7), A20 and A21 low (R8, R9), /BLE, /BHE and /WE high (R10-R12).
- Battery current, estimated: 2 × 8 µA typ (SRAM ISB2) + 0.5 µA (U8) ≈ 17 µA, so a CR2032 (~220 mAh) lasts about 1.5 years. The datasheet maximum is 48 µA per chip, which would be under 3 months. Measure it on the first board.

## Bus behaviour

- **Reads:** /CE low and /OE low. U5 turns on, pointing B → A (SRAM → cart). U6 pulls /BLE and /BHE low, so both bytes are read.
- **Writes:** /OE high, so U5 points A → B. /WE goes low when either /LWR or /UWR does, and only the strobed byte is enabled. Byte writes work.
- **Not selected:** /CE high, so U5 is isolated and nothing drives the console bus.
- The v01 board used /CAS2 to gate writes. Here every write needs /CE1, which comes from the cart's /CE, so a /LWR or /UWR elsewhere in the memory map can't write the SRAM.

## Timing budget (estimate, check on the first board)

Address → SRAM: through U4 (LVC buffer, a few ns) to the SRAM's 55 ns access time. CA21 → GreenPAK →
U4 adds the GreenPAK's own delay, typically tens of ns (check the datasheet for the macrocells used).
The 68000 at 7.67 MHz allows about 200 ns for a cart read, so there's margin. That's a reasoned
estimate, not a measurement.

## v01 finding (the 4 MB board)

On v01 the 74HC08 has gate 1 output (pin 3) on the same net as its own input 1A (pin 1), the '138
Y1 output and U1 /WE (`~{HI}`). Likewise gate 2 (pins 4, 6) is on `~{LO}` with the '138 Y2 and
U2 /WE. So on a 16-bit write the AND output and the '138 output fight. It should be: 1A = Y1, 1B = Y0, and 1Y on its own net to
the chip's /WE (and the same for gate 2).

## Open items

1. Board layout, 4 layers (signal / GND / power / signal). U1 on the front, U2 on the back, buffers next to the BGAs.
2. GreenPAK project (GreenPAK Designer) from the logic above.
3. Check footprints in KiCad: the TSSOP and MSOP parts use KiCad's standard library; the BGA is generated from Figure 10 (tools/gen_bga_footprint.py).
4. Check the timing on the first board, especially in Sega CD mode and with the 32X.
5. Boot-stack command (≥ 67) for page switching.
