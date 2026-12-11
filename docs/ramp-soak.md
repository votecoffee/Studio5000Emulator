# Ramp and soak

RMPS runs a profile consisting of ramps toward successive targets and timed
holds at those targets. Structured Text and FBD use one solver for a writable
RAMP_SOAK record and three read-only instruction operands. This model targets
v35 ControlLogix 5580. [Rockwell RMPS reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/process-control-instructions/rmps.html)

In ST, call RMPS with the record followed by the RampValue, SoakValue and
SoakTime arrays. In FBD, use the corresponding named Array bindings. The
arrays are one-dimensional REAL tags with at most 4096 elements each and
must cover NumberOfSegs. The instruction reads the current segment's row.

- With TimeRate true, RampValue is the time to the target in minutes. A zero
  duration moves directly to the target. With TimeRate false, RampValue is
  engineering units per minute. A zero rate holds the output during ramping.
- SoakTime is measured in minutes. Guaranteed ramping pauses progress
  outside RampDeadband. Guaranteed soaking restores the programmed soak
  duration outside SoakDeadband, then resumes timing inside it.
- A cyclic profile wraps to segment zero. A single profile holds its final
  value in Program Hold or Operator Manual. In Program control, issue a new
  Auto request after completion to rerun it.
- Program/Operator requests select the control owner. Manual inputs can set
  the segment, output and remaining soak time. Program Hold freezes the
  current profile. Mode changes and invalid parameters are visible in the
  outputs and Status bits.

This software model advances one phase of the profile per reached call and
does not carry spare scan time across phase boundaries. Reentering Auto
from Manual or Hold starts timing at the current output. A false wired FBD
EnableIn holds the outputs and clears EnableOut. A failed advance rolls
back the profile history and the tag outputs.

## Ramp and soak lab

Open **Examples → Ramp and soak lab**. Advance once to start, then use
3750 ms steps. The first segment ramps from 0 to 60 in two steps, soaks for
two steps, and advances to the second segment. The second segment ramps to
20, soaks for one step, and enters Hold. Watch STOut and GraphOut with
STCurrentSeg, GraphCurrentSeg, and the two SoakTimeLeft outputs. Set
RepeatProfile true before running to exercise cyclic mode.

Native mode-transition ordering, precise sampling and initialization,
overflow status, and packed record layout remain unverified.
