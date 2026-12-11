---
name: Asynchronous clock-mux select
description: Why Genesis selects the Ethernet TX clock with BUFGMUX_CTRL and how its timing exception is bounded
---
Use BUFGMUX_CTRL (S-pin switching) whenever a clock-select signal is asynchronous to either mux input. Plain BUFGMUX maps to BUFGCTRL CE pins; UG472 says a CE setup/hold miss can glitch the output clock, so a CE hold failure from the select is a real hazard, not something to false-path.

**Why:** Applying correct Ethernet clock constraints exposed a -3.7 ns hold failure on the TX selector's CE pin (select from the 25 MHz MMIO domain, input clock from the PHY). The owner forbids relaxing constraints to pass timing.

**How to apply:** Only the BUFGMUX_CTRL S arc may be excluded (UG472: S can switch anytime without glitching; a miss only passes one extra old-clock pulse). Keep CE arcs timed; the Genesis clock guard rejects a legacy BUFGMUX. Changing the primitive needs a new export, which differs from the simulated one only in the cell type and src attributes.
