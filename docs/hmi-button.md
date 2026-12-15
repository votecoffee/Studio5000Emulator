# HMI Button Control

The v35 ControlLogix 5580 software model accepts one writable scalar
`HMIBC` instance per call. Declare it as a Standard base tag at controller or
program scope with Read/Write external access. The loader reads the saved
`EnableIn` and `ProgFB` values from the native HMIBC L5X data format.
`ButtonState`, `EnableOut` and `Out` start clear for native-format imports.
The export's terminal count and bit index are metadata.
[Rockwell Import/Export Reference Manual, chapter 6](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=170)

Write `BenchButton.ButtonState` through the simulator's tag interface to
simulate a press or release. Once an enabled call executes, `BenchButton.Out`
follows that state on each scan. `ProgFB` is available to store feedback
from the simulated program.

- **Ladder** uses the rung input to enable `HMIBC(BenchButton)`. Downstream
  power follows `Out`, so `HMIBC(BenchButton)OTE(ButtonSeen);` writes the
  simulated button result to `ButtonSeen`.
- **Structured Text** calls `HMIBC(BenchButton);` and reads
  `BenchButton.Out`. A call reached in ST executes with its enable set.
  A skipped call retains its previous output.
- **Function Block Diagram** uses an `HMIBC` block bound to `BenchButton`.
  Wire `Out` to a BOOL output reference. `ProgFB` can be wired as an input.
  An unwired `EnableIn` defaults to true during execution.

The software model clears `Out` on a disabled ladder or FBD call and clears
`EnableIn`, `EnableOut` and `Out` during prescan. PanelView registration,
heartbeat behavior, and native scan timing remain outside this offline model.
[Rockwell HMI Button Control instruction help](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/drives-instructions/hmi-button-control--hmibc-.html)
