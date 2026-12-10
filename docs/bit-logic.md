# Ladder contacts, coils and one-shots

The v35 ControlLogix 5580 software profile validates XIC, XIO, OTE, OTL, OTU,
ONS, OSR and OSF using declared types, scalar shape and write permissions.
It does not require saved BOOL values or live indices during preflight.
Scalar BOOL members, logical BOOL array elements, aliases and existing integer
bit references are supported. Other controller profiles keep their legacy path.

| Instruction | Value selection |
| --- | --- |
| XIC / XIO | A false incoming rung skips the contact and its live index. A true rung requires a known contact value. |
| OTE | Always writes the rung condition, including false. A complete BOOL write can establish an unknown value. The destination index is still required. |
| OTL / OTU | False retains the stored value and skips the live destination. True establishes a complete BOOL value. |
| ONS / OSR | False clears storage without reading its previous value. A true rung requires known storage to determine the rising edge. |
| OSF | True establishes storage and clears the pulse without reading history. A false rung requires known storage to determine the falling edge. |

Ordinary prescan clears OTE outputs, initializes ONS/OSR storage true and OSF
storage false, and clears OSR/OSF pulse outputs. OTL/OTU values are retained.
Import preview preserves saved values. Run applies the actual initialization.
[Prescan skips the instruction](controller-handlers.md#skip-coil-and-one-shot-array-faults-during-prescan)
when an omitted or out-of-bounds index prevents selection. If either
condition affects the pulse output after the storage write, the emulator
restores the original storage before continuing.
One-shot storage still has to be known whenever its prior state determines a
pulse. Unknown history is not inferred from a desired output.

An [authored ladder AOI Prescan routine](controller-handlers.md#recover-a-nested-ladder-aoi-array-fault)
evaluates these instructions with normal rung conditions. An omitted array
index or packed-bit selector such as `Word.[BitIndex]` skips the rest of
the AOI invocation when reached. OSR and OSF restore their storage if its
write exposes an omitted selector for the pulse output. A missing backing
word needed at a resolved address and a bit index outside the word width still
follow the existing fault rules.

Individual integer-bit writes require a known backing integer to preserve
neighboring bits. They do not establish an entire unknown packed integer.
Native packed BOOL layout remains unqualified. In a whole-project scan,
[XIC, XIO, OTE, OTL, OTU and ONS](controller-handlers.md#recover-contact-coil-ons-and-comparison-array-faults)
and [OSR and OSF](controller-handlers.md#recover-osr-and-osf-array-faults)
can recover out-of-bounds array subscripts when a fault handler clears Type 4
Code 20. OSR and OSF restore storage before a fault handler runs if the
pulse output subscript is out of bounds. In ladder AOI Logic or EnableInFalse,
a reached null InOut bit can also recover through a
[Type 4 Code 95 handler](controller-handlers.md#recover-a-null-aoi-inout-access).
OSR and OSF restore the original storage before that handler runs if the
pulse destination is null. Reached unknowns, unrecovered faults and later
errors roll back the complete advance, including established BOOLs,
edge storage, task/time state and existing AOI bindings.

Choose **Bit lab**, step once with `LogicInput` false, then toggle it. Inspect
`LogicOutput`, `LogicInverse`, `LogicLatched`, `OneShotPulse`, `RisePulse` and
`FallPulse`. `LogicReset` clears the latch. The existing packing, transition and
file-comparison examples remain available. The API report exposes `bit_logic`.

Reference basis: installed Studio 5000 v35 bit-instruction help 14573–14578,
14580 and 14583. Rockwell's published [OTE reference](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/38-02/contents-ditamap/instruction-set/bit-instructions1/output-energize--ote-11.html)
also describes normal and prescan writes. Software-model/HTTP validation does
not establish native controller equivalence. Native fault/postscan/lifecycle
parity and broader profile qualification remain unfinished; no ST/FBD form is added.
