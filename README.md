# 16MB-PCB-CD32X

16 MB battery-backed SRAM cart for the Sega CD + 32X (and the plain Mega Drive):
two Infineon CY62187EV30 (64 Mbit each), 3.3 V buffers to the 5 V cart bus, a GreenPAK bank mapper
and TPS3613 battery backup. Based on **Mega RAM-Cart 4MB by MiGeRA**, remixed by MicroNut99,
CERN OHL v1.2 (see `LICENSE-CERN-OHL-1.2.txt`).

> **Status: rev 0.2, schematic draft (one A3 sheet in 7 blocks).** Board layout in progress. Not built, not tested.

## What's here

| Path | What |
|---|---|
| `hardware/16mb_cd32x.kicad_pro` | KiCad 9 project (open this) |
| `hardware/16mb_cd32x.kicad_sch` | schematic, one A3 sheet in 7 blocks (cart edge, buffers, SRAM, data, logic, mapper, power) |
| `hardware/16MB_CD32X.kicad_sym` | project symbols |
| `hardware/16MB_CD32X.pretty/` | CY62187 48-ball FBGA footprint (0.75 mm pitch) |
| `hardware/MegaDriveCart.pretty/` | MiGeRA's cart-edge footprints from v01 |
| `docs/DESIGN.md` | how it works: memory map, mapper registers, GreenPAK logic, battery backup, open items |
| `docs/NETLIST.md` | every net and its pins, for checking against the datasheets |
| `BOM.csv` | parts list |
| `tools/design.py` | **the circuit as data**; the schematic is generated from it |
| `tools/gen_schematic.py`, `tools/gen_bga_footprint.py` | generators |
| `tools/check_schematic.py` | reads the schematic back and checks it against `design.py` |

## Changing the circuit

Edit `tools/design.py`, then:

```
python3 tools/gen_schematic.py && python3 tools/check_schematic.py
```

Once the board layout exists, schematic edits made directly in KiCad stop matching `design.py`.
From then on, KiCad is the source and `design.py` is only the record of rev 0.1.

## Datasheets used (not included here; links)

- [CY62187EV30](https://www.infineon.com/dgdl/Infineon-CY62187EV30_MoBL_64-Mbit_(4M_x_16)_Static_RAM-DataSheet-v15_00-EN.pdf) Rev *N: ball map Figure 1, package Figure 10
- [SN74LVC16244A](https://ti.com/lit/gpn/SN74LVC16244A), [SN74LVC16245A](https://ti.com/lit/gpn/SN74LVC16245A), [SN74LVC08A](https://www.ti.com/document-viewer/lit/html/SCES480E/GUID-D9D71D99-1948-495A-ACCD-4E277DA76F02)
- [SLG46826](https://www.renesas.com/en/document/dst/slg46826-datasheet), [TPS3613-01](https://ti.com/lit/gpn/TPS3613-01), [TLV755P](https://www.ti.com.cn/cn/lit/gpn/tlv755p)
