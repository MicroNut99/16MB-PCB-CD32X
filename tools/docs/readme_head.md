# 16MB-PCB-CD32X

<table>
<tr>
<td><img src="hardware/img/render_front.jpg" alt="Front of the board: the address buffers, the coin cell, SRAM U1, the GreenPAK and the cart edge"></td>
<td><img src="hardware/img/render_back.jpg" alt="Back of the board: SRAM U2 and the decoupling capacitors"></td>
</tr>
<tr>
<td><img src="hardware/img/render_front_dark.jpg" alt="Front of the board, darker render"></td>
<td><img src="hardware/img/render_back_dark.jpg" alt="Back of the board, darker render"></td>
</tr>
<tr><td align="center">Front</td><td align="center">Back</td></tr>
</table>

*KiCad 3D renders of the rev 0.5 board. Not built yet.*

16 MB battery-backed SRAM cart for the Sega CD + 32X (and the plain Mega Drive):
two Infineon CY62187EV30 (64 Mbit each), 3.3 V address buffers, two 5 V / 3.3 V data transceivers (the
console bus only ever sees 5 V levels), a GreenPAK bank mapper
and TPS3613 battery backup. Based on **[MD-32X-RAM-Cart-32Bit](https://github.com/MicroNut99/MD-32X-RAM-Cart-32Bit)**, MicroNut99's version of **Mega RAM-Cart 4MB by MiGeRA**,
CERN OHL v1.2 (see `LICENSE-CERN-OHL-1.2.txt`).
