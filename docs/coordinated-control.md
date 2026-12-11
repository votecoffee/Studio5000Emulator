# Coordinated control

CC regulates one process variable with up to three active control
variables. ST and FBD execute the same bounded software model on a
writable CC backing tag. The profile targets nonintegrating processes
on v35 ControlLogix 5580. [Rockwell CC reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/process-control-instructions/cc.html)

Each CV has an independent first-order process model with signed gain,
lag and sampled deadtime. The controller sums the predictions and
corrects its demand using the measured PV. The first eligible Auto
output in the action order regulates demand. Other Auto outputs move
toward their targets. When the active output reaches a bound, spare
capacity is drawn from lower-priority targets first. This is the
emulator's allocation rule. [Rockwell action and target order example](https://www.rockwellautomation.com/en-nz/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/process-control-instructions/use-cc-fb-to-control-temp.html)

The profile includes Program/Operator ownership, per-channel Manual,
Auto, Hand and Override requests, initialization, tracking, output
bounds and directional rate limits. The action and target lists each
contain CV numbers 1 through 3 in priority order. The field names and
diagnostic names follow the v35 help. Status bits for the channel words
use the emulator mapping reported by the runtime.

## Coordinated control lab

Open **Examples → Coordinated control lab** and advance twice at 1000 ms.
CV1 stays at its manual value of 10, CV2 reaches its target of 10, and CV3
rises from 20 to 25. Set ThirdHighLimit to 24 and ProcessValue to 45,
then advance again. CV3 stays at 24 and CV2 moves to 16 to take the
remaining demand. Both languages should show the same three outputs.

Native allocation and packed status layout, integrating models, autotune,
and hardware real-time sampling remain outside the verified profile.
