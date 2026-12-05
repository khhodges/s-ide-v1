---
name: Wukong dual-link connectivity
description: The physical connection split between FPGA programming and Church Machine runtime communication.
---

The Wukong setup has two distinct host connections: JTAG is for loading the FPGA bitstream, while USB-UART is for the bridge, trace packets, commands, and boot-image upload.

**Why:** Treating the programming interface as the trace serial port leads to selecting the wrong device and makes a correctly programmed board appear disconnected.

**How to apply:** Label the programming path as JTAG and the runtime path as USB-UART. Describe COM3 as a common Windows assignment, never a guaranteed port; on ChromeOS, the third FT4232H picker entry is the USB-UART path when all four interfaces are shown.

Configuration DONE and end-of-startup do not prove the expected Genesis
controller is responding, or that flash boot and JTAG loading are equivalent.

**Why:** During physical bring-up, configuration status reported successful
startup while direct framed queries, including an explicit receive-clear test,
timed out. After the operator loaded the retained bitstream through JTAG, a
direct query returned a matching idle-state reply. A later controlled cold
boot, with all power feeds removed and JTAG disconnected, also returned a
matching idle-state reply without reprogramming. Flash-only startup therefore
worked in that test; the cause of the earlier unresponsive state was not
established. Do not carry forward an assumed persistent flash defect.

**How to apply:** Separate configuration completion, exact design identity,
UART response, and runtime-image readiness. A controlled same-bitstream JTAG
comparison requires explicit approval because it resets execution and RAM.
Do not infer a need for a new FPGA build, declare flash boot qualified, or
power-cycle a working volatile configuration without considering that boundary.

For a controlled cold-boot comparison, stop the bridge, close Vivado, remove
all potential power feeds, and leave JTAG disconnected during the first UART
query. The board may have barrel, USB and attached-device power paths.

**Why:** A claimed power cycle and a successful flash Program/Verify do not
establish that the flash-programming helper was replaced by a fresh autonomous
boot. The controlled all-power-off test succeeded without rebuilding or
rewriting flash.

**How to apply:** Obtain approval before ending a live RAM-image run. Distinguish
a successful controller QUERY after cold boot from reinstalling, starting and
completing the software-image test; the latter remain separate steps.