# Enhanced PID

PIDE uses one velocity-form regulator in Structured Text and FBD. Each
instruction instance uses a writable PID_ENHANCED tag. This software profile
targets v35 ControlLogix 5580. [Rockwell PIDE reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/process-control-instructions/pide.html)

- Independent and dependent gain forms calculate a change from the previous
  control output. Proportional and unsmoothed derivative terms can use
  changes in error or measured PV. Integral gain uses minutes. The solver
  uses the same Periodic and Oversample timing code as PI and INTG.
- The model selects Program or Operator control, with Auto, Manual,
  Cascade/Ratio, Override, and Hand requests. It scales PV, SP and CV,
  supports CV initialization and prior-output and feedforward substitutions,
  and applies output clamps, directional windup inputs, and CV rate limits.
- PV level, deviation and rate-of-change alarms share the existing
  analog threshold and sample calculations. Status1 reports configuration
  and health conditions. Status2 reports timing conditions. A false wired
  FBD EnableIn holds the outputs and clears EnableOut.
- The first reached scan initializes CV. On entry to automatic regulation,
  proportional and derivative history is seeded from the current scan.
  A failed advance rolls back the tag outputs and history.

## Enhanced PID lab

Open **Examples → Enhanced PID lab**, then advance twice at 1000 ms.
Both routines initialize to CV 30. Set ProcessValue from 40 to 35 and
advance again to see CV rise to 40. Set ProcessValue to 0 to exercise
the CV high limit of 80. Set ManualRequest true to select ManualOutput.

Real-time sampling, derivative smoothing and autotune requests are
outside this profile. Native precision, exact mode-transfer and alarm
ordering, overflow status and packed record layouts remain unverified.
