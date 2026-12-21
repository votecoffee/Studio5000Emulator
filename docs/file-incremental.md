# Incremental file operations

App `26.1029.222513` adds ladder FAL/FSC INC mode to the explicit v35
ControlLogix 5580 software profile. Existing operand and expression limits
remain in [FAL](file-arithmetic.md) and [FSC](file-search.md).

```text
XIC(StepTransform)FAL(TransformControl,?,?,INC,Output[TransformControl.POS],Input[TransformControl.POS]*Gain);
XIC(StepSearch)FSC(SearchControl,?,?,INC,Input[SearchControl.POS]>=Limit);
```

Use separate CONTROL records for the two operations. LEN/POS still use saved
members and neutral-text `?,?` pseudo-operands.

## Mode comparison

| Mode | First enabled call | Further held-true calls | False incomplete call |
| --- | --- | --- | --- |
| ALL | Remaining elements | Holds once done or inhibited | Clears EN |
| Numeric 1 | One element | Another element per call | Active work continues |
| INC | One element | Holds the current element | Clears EN and rearms an edge |

The table assumes no ER/IN inhibit.

Numeric mode takes a positive DINT immediate. FAL and FSC accept decimal
counts and grouped binary, octal and hexadecimal counts. For example,
`2#0000 0010`, `8#000 002` and `16#0000 0002` each select two elements per
scan. [Rockwell immediate-value formatting](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/immediate-values.html)

INC begins at POS zero. Each later observed enable edge advances to the next
element. POS retains the last processed index. The last element sets DN; a
false completed call clears EN/DN/POS and internal progress. A skipped routine
call does not observe a false input and cannot rearm an edge. Rung output
continues to follow input power.

FSC sets FD/IN on a match. IN inhibits both true and false calls until cleared,
so clearing IN while EN is still true does not create a new enable edge. Clear
IN and scan a false input before the next true input. At a final match, clear
IN to allow false completed cleanup; FD retains its result. ER inhibits both
operations. Zero LEN completes without reading expression data.

## Initial state and lifecycle

App `26.1112.193956` accepts either an idle source CONTROL (POS zero and all
flags false) or a known completed source: DN true, ER false, known Boolean flags
and known nonnegative LEN/POS with POS no greater than LEN. A held completed call
consumes no expression data. A completed false call clears EN/DN/POS, so the next
enable edge starts at zero. FSC IN still inhibits cleanup until cleared.

Clearing imported DN alone does not authorize a nonzero resume. Use completed
false cleanup or CONTROL RES first. ALL/numeric modes retain their existing
saved-state profiles.

### Resume an enabled saved control

An imported `FAL` or `FSC` can resume when the saved CONTROL has EN set,
every other status flag clear, and `0 < POS < LEN - 1`. The first reached call
treats the saved position as the last processed element. A held true rung
keeps that position without reading the expression. Observe a false rung and
then a true rung to process `POS + 1`. RES restarts at element zero.

If the saved CONTROL already has EN clear with the same nonzero position
and the other flags clear, the false edge has already rearmed the instruction.
Its first true scan processes `POS + 1`. This also works if an initial false
scan comes before the first true scan.

POS zero without a confirmed search match, saved errors, and other ambiguous
partial states still block when they do not match the idle or completed rules. The emulator uses
the public CONTROL and its own transaction history. Native restoration from
saved controller state remains unverified.

### Resume a saved FSC match

An imported incomplete FSC match can resume when EN, FD and IN are set, the
other status flags are clear, and `0 <= POS < LEN - 1`. The match remains at
its saved position, even on a false rung while IN is set. Clear IN, then scan
the rung false and true to search the next element. FD retains the saved
result until that search runs. A fault on the next element rolls back the
advance so a retry uses that same element. RES restarts at zero.
If the match was saved after rearming with FD set, EN and IN clear, and POS
nonzero, the first true scan searches the next element. A rearmed control
with FD set at POS zero still blocks because completed false cleanup leaves
the same flags and position.
[Rockwell FSC reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-search-and-compare-fsc.html)

### Indirect CONTROL selection

FAL and FSC can load with an unknown or out-of-bounds saved CONTROL index.
A reached call still needs a valid address, including on a false rung, and
uses the selected record's saved state to check INC eligibility. If the
selected record has an ambiguous saved state, the call faults before changing state.
Preflight checks the saved state of statically resolved CONTROL records.
A caller can also bind a CONTROL through an indirect InOut argument, including
through an alias or a nested AOI. Preflight checks the operand's structure.
Execution checks the saved state of the live selected CONTROL after binding and
Input copying, including when the instruction is reached on a false rung.

The simulator keeps INC progress separately from public CONTROL flags, keyed
by the resolved CONTROL identity. Aliases share progress; selected array/member
controls have their own identities. RES clears progress and public flags/POS,
retaining LEN and array values. Run entry/prescan retain INC progress, as the
instructions have no prescan initialization. Routine replacement copies it
into the detached candidate without changing the active engine.

New iterations, completion/cleanup and RES share the whole advance's transaction.
A [cleared array subscript fault](controller-handlers.md#recover-file-arithmetic-and-search-array-faults)
leaves the pending INC element available to retry. Completed false-rung cleanup
clears progress for the CONTROL selected before the cleanup writes POS.
An expression, budget or later task failure restores progress alongside values,
timers, first scans and scheduler state. A retry cannot silently skip an element.
A [REAL FAL calculation or result-store overflow](file-arithmetic.md#real-overflow-and-retry) latches ER and
retains a pending retry at the attempted POS. After repair, ER clear and a new
enable edge, that element is retried before further progress. RES clears pending
retry; Run entry, routine replacement and transaction rollback preserve it.
Each processed element consumes the global instruction budget, and LEN remains
bounded to 4096. Required values must be known when consumed.

## Stats Lab

Choose **Stats lab**, set StepTransform and StepSearch true, and step twice.
Only StepValues[0] becomes 5; both CONTROL positions remain zero on the held-true
step. Set both flags false and step, then true and step: StepValues[1] becomes 9
and both positions become 1. Repeat for position 2; the search finds Values[2]=6
against SearchLimit=5 and sets FD/IN. Clear StepSearchControl.IN and scan the
false inputs before the next pulse. The fourth pulse fills StepValues[3]=17
and completes both operations. The fifth element remains the guard value 999.

Set the step flags false before using Reset. Reset clears the two controls and
their progress, preserving LEN and the arrays. See
[StatsLab.L5X](../source/samples/StatsLab.L5X) and
[shared INC implementation](../source/logixlab/file_incremental.py).

## Qualification limits

Native hidden-bit encoding, restoration of other saved partial snapshots, copying
hidden progress through aggregate transfers, mixed consumers of one CONTROL,
final-cursor parity, native status/fault records and partial-write behavior
remain unqualified. [RLL AOI execution](aoi-file-operations.md) now shares
the same saved-state rules and canonical progress. ST/FBD instruction calls,
additional types/expressions and broader AOI lifecycle/schema remain unfinished. These are software-model checks; native
controller and Studio acceptance are separate.

The baseline is installed v35 help 14504/14515/14521/14523 and the INC/true/false
flowcharts. Rockwell's published
[FAL reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/array-file-misc-instructions/file-arithmetic_logic-fal.html)
and [FSC reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/37-01/contents-ditamap/instruction-set/array-file-misc-instructions/file-search-and-compare-fsc.html)
provide context for modes and enable edges.

[BCD file expressions](file-bcd.md) now qualify FRD/TOD in narrow FAL/FSC
operands for existing ALL/numeric/INC modes. Conversion and progress/rollback
rules are explicit; wider types, ST and native parity remain separate.
