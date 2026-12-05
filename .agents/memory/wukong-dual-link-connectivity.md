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
direct query returned a matching idle-state reply. This narrowed the problem
to a difference associated with the loading/startup path; it did not establish
the specific flash or startup defect.

**How to apply:** Separate configuration completion, exact design identity,
UART response, and runtime-image readiness. A controlled same-bitstream JTAG
comparison requires explicit approval because it resets execution and RAM.
Do not infer a need for a new FPGA build, declare flash boot qualified, or
power-cycle a working volatile configuration without considering that boundary.