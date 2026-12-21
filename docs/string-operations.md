# String search and editing

LogixLab models `FIND(Source,Search,Start,Result)`,
`INSERT(SourceA,SourceB,Start,Dest)` and `DELETE(Source,Qty,Start,Dest)` in ladder
and Structured Text. Types and writable destinations are checked before running;
values and ranges are checked when the instruction executes.
See [string_operations.py](../source/logixlab/string_operations.py).

A reached null AOI InOut in ladder Logic or EnableInFalse can raise
[Type 4 Code 95](controller-handlers.md#recover-a-null-aoi-inout-access) before
the instruction changes its result. A false rung skips the live operands.

## Supported behavior

- FIND performs a case-sensitive search starting at a one-based position. It
  writes the first matching position or zero when absent. Start must be within
  the source DATA capacity; a valid Start beyond active text returns zero.
- INSERT adds SourceB before Start in SourceA. Supported positions range from
  one through active length plus one, subject to the source DATA capacity.
  This includes ordinary prepend, interior insertion and append operations.
- DELETE removes a positive quantity beginning at Start. The entire deletion
  must fit within active source text. Deleting all active text produces an
  empty destination.

Operands can use STRING, STRING_16, STRING_32 or explicit user types with
scalar DINT LEN and a one-dimensional SINT DATA array. In the v35
ControlLogix 5580 profile, the predefined short strings hold 16 and 32
bytes and need no user type declaration. Scalars, array elements, UDT
members, aliases and existing AOI InOut bindings share the same storage.
Result length must fit the destination.
[Rockwell predefined string types](https://www.rockwellautomation.com/en-mde/docs/factorytalk-design-studio/current/technical-content/ftds-qs001/web_ftds-qs001-ditamap/create_a_user_defined_string_data_type.html).

Positions, quantities and FIND results use SINT/INT/DINT tags; inputs also accept
bounded DINT immediates. General expression operands, wide/unsigned types, BOOL,
REAL, whole arrays and constant destinations are blocked. New calls participate
in the existing ST FOR checks that protect tags used by bounds and step values.

Source text is captured before writing, so destinations can alias either source.
Writes update LEN and active result bytes, preserving unused backing bytes,
including unknown unused bytes. Represented NUL and high bytes are ordinary
single-byte data; positions count bytes. False ladder rungs, unreached ST branches
and prescan retain destinations. Reached calls execute on every scan.
Reading a string does not require a rollback snapshot. String writes journal
LEN and the result bytes. Long results replace only the backing DATA array.

## Grouped radix positions and quantities

In the v35 ControlLogix 5580 profile, ladder and ST calls accept grouped
unsuffixed binary, octal and hexadecimal DINT immediates for Start in FIND,
INSERT, MID and DELETE, and for Quantity in MID and DELETE. For example,
`MID(Source,8#0000 0003,16#0000_0004,Dest)` copies three bytes beginning
at position four. Short patterns are zero-filled to 32 bits, then interpreted
as signed DINT values. Existing range checks apply to the decoded value.
The ladder viewer shows the authored operand and its decoded value.

## Operand selection

In an [authored ladder AOI Prescan routine](controller-handlers.md#recover-a-nested-ladder-aoi-array-fault),
CONCAT, MID, FIND, INSERT and DELETE skip the rest of the AOI invocation if
an omitted index prevents operand selection. Earlier initialization survives.
The interrupted operation preserves its destination, including LEN and DATA
for string results. Required values at resolved addresses and invalid string
positions still fault.

For v35 ControlLogix 5580 (1756-L81E through L85E), ladder CONCAT, MID, DTOS,
STOD, FIND, INSERT, DELETE, LOWER, UPPER, STOR and RTOS validate declared
operand shapes, index grammar and destination permissions without consuming
saved values or dynamic indices. The same preflight covers six direct string
relations and string-bearing CMP. See [DTOS with REAL input](string-conversions.md#dtos-with-real-input)
for its source types.
Shared call validation is also used by existing ST calls; this adds no ST syntax.

Unknown LEN, active DATA, numeric inputs and dynamic index values can remain
at import. False rungs and prescan skip those operands. Reached calls still
resolve actual addresses and require every consumed source value, including
active string bytes, numeric conversions, positions and quantities. MID reads
its source LEN and the selected DATA bytes. FIND uses the active suffix from
Start and can use a confirmed match in a partially exported source. Ladder
comparisons and [CMP string relations](#ladder-cmp-with-partial-strings) can
finish once the known data determines the result, including comparisons
in [time and date conditions](time-date-conditions.md). Identical references still
require the bytes needed to establish equality. CMP consumes both logical
operands even when one determines the result.

Full logical string writes establish unknown LEN/active DATA and preserve unused
bytes and other array elements. Numeric results can likewise establish unknown
scalars. Destination permissions, runtime ranges and result capacity still apply.
Aliases, explicit user strings/UDT members and existing AOI InOut/local bindings
use this selection. A cleared Type 4 Code 20 in a reached ladder string call
[skips its result write](controller-handlers.md#recover-string-operation-and-conversion-array-faults).
Other errors follow scan rollback, which restores earlier writes, AOI bindings
and the modeled advance. AOI call-argument binding retains its separate contract.
The software profile uses single-byte strings. Native fault and status handling remains separate.

## Structured Text comparisons with partial strings

Structured Text and SFC transition expressions share the string comparison
code used by ladder. The six relations accept string tags and single-quoted
literals. For example, `Command <> 'Idle'` can return true if the stored
length differs or if any known byte differs. Ordering uses case-sensitive,
unsigned byte order and can finish when omitted bytes cannot change the
result.

Combine a string relation with a numeric relation in one condition, such as
`Command <> 'Idle' AND BatchNumber > 9007199254740992L`. The string relation
uses the shared byte comparison while the numeric relation keeps its selected
integer, REAL or LREAL precision.

Both tag lengths must be valid. If the saved bytes and lengths leave the
outcome uncertain, the reached comparison faults and the scan rolls back.
An unexecuted branch leaves its operands unread. Boolean operators still
evaluate both operands when reached. This is emulator behavior for incomplete
exports.
[Rockwell Structured Text string relations](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm007_-en-p.pdf#page=16)

## FIND search suffixes

FIND searches active source bytes beginning at Start. Source bytes before
Start and inactive DATA may be unknown. Both LEN values must be known, valid
and nonzero.

Scheduled ladder, including AOIs, reports Type 4 Code 56 for a known empty
source after checking the lengths. The rung continues with the prior FIND
result, even when the search DATA is incomplete.

In a scheduled Standard v35 ControlLogix 5580 ladder Program, FIND can rule out
a candidate when two corresponding known bytes differ. An incomplete search
string can therefore yield zero when every candidate has a known mismatch.
A complete search string can also yield a later confirmed first match even
when earlier source bytes are unknown. If the earliest remaining candidate
depends on an unknown byte in either string, the scan rolls back. If the
remaining source length is shorter than the search length, FIND returns zero
without reading either string's DATA. Other execution contexts require all
active search bytes and the active source bytes from Start.

Results are one-based positions in the original source, not offsets into the
suffix. A valid Start beyond active LEN returns zero without reading source
DATA; Start must still fit the declared source capacity. Result permissions,
range conversion, false/prescan selection and whole-advance rollback are unchanged.
This behavior models missing export data. Native fault and execution parity
remain unverified.

Enable `FindWindow` in **String lab** and step. FindSource has four unknown
prefix bytes followed by `ABAB`; FindNeedle is `AB`. With FindStart at 5,
FindResult is 5. Set FindStart to 6 for result 7, or 9 for result zero. Setting
it to 1 reaches the unknown prefix and rolls back; restore 5 to retry.

## DELETE retained windows

App `26.1112.215103` reads only the retained prefix and suffix of a DELETE source
in ladder and existing Structured Text calls. Source LEN, Start and Qty must be
known and valid. Qty remains positive, Start is within source DATA capacity,
and the entire deletion fits within active LEN. The removed bytes may be unknown
in a partial export; inactive bytes are also unused. Retained bytes must be known.

Deleting all active text can therefore establish an empty destination even when
every active source byte is unknown. The source is captured before any write,
including aliases and AOI InOut bindings. Writes update LEN and result bytes,
preserve unused destination bytes, and require the result to fit its capacity.
Unknown retained bytes, invalid metadata/indices/ranges, capacity errors and later
faults retain whole-advance rollback. False rungs and prescan skip live operands;
unreached ST branches remain dormant. This is an unknown-data rule of the software
model, not evidence of native fault, read-access or partial-effect equivalence.

In **String lab**, enable `DeleteWindow` and Step. `DeleteSource` has LEN 8,
known `AB`/`CD` ends and four unknown middle bytes. Default DeleteStart=3 and
DeleteQty=4 produce `ABCD` in `DeleteResult`; its last backing byte remains `!`.
Set DeleteQty=3 to leave an unknown byte in the result and observe rollback.
Restore 4 to retry. Set DeleteStart=1 and DeleteQty=8 to delete the entire text.
The gate defaults false, preserving the original example's normal scan.

The range basis is installed v35 DELETE help 14566 and the published
[Rockwell DELETE reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/ascii-string-instructions/string-delete--delete-.html).
A reached call with zero quantity reports Type 4 Code 56 in scheduled v35
ladder. The destination and any earlier writes survive the fault.
See [focused cases](../source/tests/test_delete_windows.py).

## MID copy windows

`MID(Source,Qty,Start,Dest)` in ladder and Structured Text requires Start
within the source's declared DATA capacity and the entire requested window
within the active LEN. Qty zero writes an empty string and still checks the
source LEN and Start. MID reads only the selected DATA bytes, so an export
may omit other bytes. Missing selected bytes roll back the advance. Scheduled
ladder reports Code 56 for a reached invalid range, preserves the destination
and continues the rung. Aliased destinations use the selected source bytes
from before the write. See installed v35 help 14579 and the [MID reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/ascii-string-instructions/middle-string--mid-.html).

In String Lab, set `MidWindow` true and step. The default `MidStart=2` and
`MidQty=2` copy `BC` into `MidDest` from a partially populated source.
Set MidStart to 1 to observe rollback on an unknown byte. Set MidQty to 0 and
MidStart to 6 to clear the result with a valid empty window.

## Ladder capacity diagnostics

The v35 ControlLogix 5580 ladder profile recognizes these Type 4 codes:

| Condition | Code | Instructions |
| --- | --- | --- |
| Source LEN exceeds its declared DATA capacity | 51 | CONCAT, MID, FIND, INSERT, DELETE, LOWER, UPPER, STOD, STOR, and the six standalone string relations |
| Combined source text exceeds destination capacity | 51 | CONCAT |
| Result exceeds destination capacity | 52 | MID, DELETE, LOWER, UPPER, DTOS, RTOS |
| Parsed numeric value exceeds the scalar destination type | 53 | STOD, STOR |
| Start lies outside the declared source DATA | 56 | FIND, INSERT, MID, DELETE |
| Known source is empty | 56 | FIND |
| Negative quantity or selected window extends beyond source LEN | 56 | MID, DELETE |
| Zero quantity | 56 | DELETE |

In a scheduled Standard ladder Program, CONCAT validates both source lengths
before reading any characters. An oversized source LEN reports Code 51 and
keeps the destination intact. If both lengths are valid but the combined
result exceeds capacity, CONCAT writes the prefix that fits, taking bytes from
Source A first, and reports Code 51. Bytes beyond the clipped output are
unused. Both cases set `S:MINOR` and update the Program record and FaultLog.
A later scan error rolls back the write and the minor fault. Scheduled ladder
AOIs use the same behavior in Logic and EnableInFalse. The minor fault is
recorded in the calling Program. This scope is normal scheduled ladder
execution. Structured Text, isolated routines and authored Prescan retain
their existing checks.

Standalone string comparisons in scheduled Standard ladder record Code 51
and produce the rung result described [below](#ladder-string-comparison-literals).
MID, DELETE, LOWER, UPPER, FIND and INSERT also report Code 51 and continue
the rung when a source LEN exceeds its declared DATA capacity. The emulator
keeps the previous destination, including FIND's numeric result. This also
applies in scheduled AOI Logic and EnableInFalse. A later scan fault rolls
back the minor fault record. Native result behavior remains unverified.
In scheduled Standard ladder, including AOI Logic and EnableInFalse, MID and
DELETE validate the source LEN and selection before checking whether the
result fits. LOWER and UPPER make the same check using the validated source
LEN. These four instructions can detect Code 52 before reading selected bytes.
An exact fit still needs every selected byte. DTOS and RTOS check the size
after formatting the number.

For all six instructions the emulator reports Code 52 in the calling Program,
preserves destination LEN and DATA, and continues with the incoming rung
condition. A later scan error rolls back the minor fault record. The native
destination write behavior for Code 52 has yet to be verified.
Scheduled Standard ladder INSERT, including AOIs, validates both source
lengths and combined result capacity before reading active bytes. An oversized
result uses a capacity error. Results that fit still require all active bytes
from both inputs.
In scheduled ladder, including AOIs, FIND, INSERT, MID and DELETE report
Code 56 for the position and quantity cases listed above. The simulator
retains the prior result and rung condition and records the fault in the
calling Program. Invalid MID immediates can still block preflight.
Scheduled ladder [STOD and STOR](string-conversions.md#stod-decimal-input)
also continue on Code 51 for an oversized input LEN and Code 53 for numeric
overflow. The emulator clears the STOD destination and keeps the prior STOR
result.
Major Fault Handlers are reserved for the separately modeled major faults.
The code table uses installed Studio 5000 v35 help topics 14548, 14549,
14561-14564, 14566-14568, 14570 and 14579. Native parity for the modeled CONCAT path remains unverified.
See the [CONCAT reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/ascii-string-instructions/string-concatenate--concat-.html)
and the [MID reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/ascii-string-instructions/middle-string--mid-.html).

## Remaining cases and faults

Empty FIND search strings and INSERT positions beyond active length plus one
are outside the qualified software behavior and roll back the scan when reached.

Unknown required bytes or lengths, FIND result overflow and errors outside
the scheduled ladder continuation paths roll back the advance. Earlier data, AOI writes, time and scheduler state are restored. Native
minor-fault records, continuation and math/status behavior are separate work.
See [LOWER/UPPER and STOR/RTOS](string-conversions.md) for case and REAL
conversions. FBD execution and broader conversion/encoding behavior remain unfinished.

## Ladder string MOV

App `26.1105.175855` supports `MOV(Source,Destination)` with scalar STRING or
user-defined strings in the v35 ControlLogix 5580 ladder profile. Source may be
a tag or one single-quoted literal. A user string has a DINT LEN and a fixed
one-dimensional SINT DATA array. Aliases, selected array elements, UDT members
and supported AOI bindings use their declared string capacities.

The destination receives the active source prefix that fits its DATA capacity.
MOV updates LEN, preserves unused destination DATA, and consumes no source
bytes past the copied prefix. A zero-length source sets LEN to zero. MOV
reads the source before it writes, including when the operands alias one
string. Unknown copied bytes or invalid LEN and live indices fault and roll
back the full advance. False rungs and ordinary prescan skip live data and
indices. Clipping sets the modeled [rung overflow flag](scalar-math.md#overflow-status).

Quoted literals accept punctuation, including commas and parentheses. Use
`$'` for a quote, `$$` for a dollar sign, or `$hh` for a hexadecimal byte.
The represented control escapes are `$T`, `$L`/`$I`, `$R` and `$P`.
This is the single-byte profile. String CLR and native status behavior remain
outside it. The source basis is installed v35 MOV (14688) and Character string
literals (267909). [Rockwell move reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/move-logical-instructions/move--move-.html).

In **String lab**, set `MoveStringIndex` to 0 and write a value to
`IndexedSource[0]`. Enable `MoveStrings` and step. `MoveShort` holds the first
32 bytes of `MoveSource`. `MoveLiteral` contains `Line [1], (ready); 'OK' $`,
and `MoveSelected` holds the indexed source. Set `MoveStringIndex` to 99
while enabled to see the later bounds fault roll back the earlier two moves.

## Structured Text assignments between string types

The v35 ControlLogix 5580 emulator accepts assignment between scalar string
tags of different declared types. For example, `Brief := Message;` copies
from `STRING` to `STRING_16`, and `Message := Brief;` copies the active text
back. Fixed-capacity system strings and user-defined LEN/DATA strings use
the same bounded copy as Ladder MOV.

The assignment copies the prefix that fits, updates LEN and preserves unused
destination bytes. Only the copied source bytes must be present in the export.
A missing copied byte or invalid live index rolls back the scan. Assignment
between matching types still copies the full record, and literal assignments
still require the literal to fit. Native v35 cross-type assignment behavior
remains unverified.
[Rockwell assignments reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/structured-text-attributes/st-components--assignments.html)

## Ladder string comparison literals

App `26.1105.181607` adds single-quoted literals to either operand of ladder
`EQU`, `NEQ`, `LES`, `LEQ`, `GRT` and `GEQ` in the v35 ControlLogix
5580 profile. Either operand can also be a scalar STRING or user-defined
string tag. For example, `EQU(Status,'RUN')` tests a status tag,
`LES('AB',Recipe)` checks that a recipe sorts after the prefix, and
`NEQ('A','a')` checks case. Quoting and supported byte escapes match
[ladder string MOV](#ladder-string-mov).

Ordering compares active bytes as unsigned values. Equal prefixes sort by
length, with the shorter string first. An embedded `$00` is a byte within
the string. Scheduled Standard ladder checks both tag lengths before reading
DATA. EQU and NEQ decide strings of unequal length from LEN alone. With equal
lengths, any known mismatch proves inequality, even after an omitted byte.
Equality still requires every active byte to match. When a byte is omitted,
the four ordering comparisons check both extremes of its unsigned range,
0 through 255. The comparison succeeds if both extremes give the same result.
For example, a single omitted byte is always less than or equal to $FF,
but it may equal $FF, so a strict less-than test still requires that byte.

If either LEN exceeds its own DATA capacity, the comparison
records Type 4 Code 51. NEQ returns true. EQU, LES, LEQ, GRT, and GEQ return
false. The scan continues and updates the Program minor fault record, the
controller FaultLog and `S:MINOR`, including when a nested ladder AOI executes
the comparison. A later error rolls back these updates.
The installed v35 flowcharts specify these outputs. The NEQ and ordering
topics also specify unsigned lengths, so those five relations treat a negative
DINT LEN as oversized. Negative LEN in EQU remains a scan error.

False rungs and prescan skip live values and indirect indices. Malformed
literals and mixed string/numeric types block preflight. Unknown required
bytes, unknown LEN, and out-of-range indices retain their existing checks.

In **String lab**, set `CompareStringIndex` to 0, write `ABC` to
`IndexedSource[0]`, and enable `CompareStrings`. All three comparison coils
turn on. Change the indexed value to `AB` and step to clear `ComparePrefix`.
The ladder inspector shows decoded literal values. An enabled index of 99
faults and rolls back the earlier equality coil.

The installed v35 standalone comparison topics list immediate string operands.
`CMP` and `FSC` use string tags in their expression grammar. Native Studio
acceptance remains unverified. [Rockwell equality reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/compare-instructions/equal-to--eq-.html)
[Rockwell inequality reference](https://www.rockwellautomation.com/en-ie/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/compare-instructions/not-equal-to--ne-.html)
[Rockwell CMP reference](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compare-instructions/compare--cmp-.html)
[Rockwell FSC reference](https://www.rockwellautomation.com/en-no/docs/studio-5000-logix-designer/37-01/contents-ditamap/instruction-set/array-file-misc-instructions/file-search-and-compare-fsc.html)

## Ladder CMP with partial strings

In scheduled Standard v35 5580 ladder, each tag-to-tag string relation in
`CMP` validates both lengths. Equality and inequality can decide unequal
lengths immediately or use any known mismatch, including after an omitted byte.
Ordering uses the same unsigned byte bounds as the standalone instructions.
This works in expressions with qualified numeric comparisons and in ladder
AOI Logic and EnableInFalse routines.

If a missing byte can change the relation, the scan rolls back. Both sides of
Boolean operators still run and can cause rollback. Invalid string lengths
remain scan errors. Native handling of partially exported data remains
unverified. [Rockwell CMP reference](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compare-instructions/compare--cmp-.html)

## String Lab

Choose **String lab** in the webpage and **Step scan**. The authored
[StringLab.L5X](../source/samples/StringLab.L5X) combines ladder search/editing
with a called ST routine and an explicit 32-byte user string. It also includes
[case and REAL conversion examples](string-conversions.md#string-lab).

| Tag | Expected first-scan result |
| --- | --- |
| SourceText | `PART=ABC;STATE=IDLE` |
| Location / StPosition | `10` |
| MissingPos | `0` |
| RllEdited | `PART=ABC;<OK>STATE=IDLE` |
| Cleaned / StEdited | Same as SourceText |
| AllOK | true |

Changing SearchText to `PART` makes both positions one and AllOK false on the
next scan. Enable gates the ladder FIND, allowing retained output to be observed.

The lab also has six indexed ladder rungs, disabled by IndexedStrings at import.
StringIndex starts at 99 and the three-element string/result arrays are unknown.
Step once to observe that these dormant operands do not block execution. Set
StringIndex to 0, write `ABC STATE` to IndexedSource[0], enable IndexedStrings
and step again:

| Tag | Result |
| --- | --- |
| IndexedJoined[0] | `ABC STATE<OK>` |
| IndexedSlice[0] | `STATE` |
| IndexedLower[0] | `abc state<ok>` |
| IndexedPosition[0] | `5` |
| IndexedNumber[0] | `5` |
| IndexedMatch | true |

Unused DATA and sibling elements remain unknown. Disable IndexedStrings before
setting StringIndex back to 99 to retain outputs; enabling it at that index
faults and rolls back the scan. Restore index 0 to resume.

The baseline was checked against installed Logix Designer v35 help topics
14570 (FIND), 14567 (INSERT) and 14566 (DELETE). Published Rockwell references
also describe [FIND](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/ascii-string-instructions/find-string--find-.html),
[INSERT](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/ascii-string-instructions/insert-string--insert-.html)
and [DELETE](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/ascii-string-instructions/string-delete--delete-.html).
Later documentation does not expand the emulator's firmware/profile claims.
Software tests do not establish native controller or Studio acceptance.
