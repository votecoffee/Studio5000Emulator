# Split-range time proportioning

SRTP maps one analog demand to independent heating and cooling pulses. The
same solver runs from Structured Text with a writable SPLIT_RANGE tag and
from a Function Block Diagram SRTP block using typed pins on that record.
The software profile targets v35 ControlLogix 5580. [Rockwell SRTP reference](https://www.rockwellautomation.com/en-pr/docs/studio-5000-logix-designer/38-02/contents-ditamap/instruction-set/process-control-instructions/srtp.html)

Each channel scales demand between its starting and full-demand inputs over
the configured cycle. The minimum duration discards shorter pulses and the
maximum duration caps longer pulses. Heat and cool can overlap when their
configured ranges overlap. A zero-width input span disables that channel.
An invalid cycle uses zero. An invalid maximum duration uses the effective
cycle and an invalid minimum uses zero. Status bits identify which
substitutions or invalid spans occurred.

The emulator advances the cycle in simulated milliseconds. The first
reached call publishes zero duty and both outputs off. Subsequent calls use
the elapsed time since the last reached call, wrapping phase modulo the
current cycle. Positive pulses remain on through the duration threshold at
the sampled scan. A zero cycle clears the phase and both outputs. A wired
false EnableIn leaves FBD duty and pulse outputs at their previous values
and clears EnableOut. Re-enabling includes the time since the last reached
call. A failed advance restores both the outputs and cycle history.

## Split-range pulse lab

Open **Examples → Split-range pulse lab** and advance in 250 ms steps.
With Demand at 75 and a one-second cycle, both models show HeatPercent at
50 after the first scan. Heat is on at phases 250 ms and 500 ms, off at
750 ms, then on again when the phase wraps. Set Demand to 25 to observe
the corresponding cooling pulse. The FBD GraphEnable input lets you
compare enabled operation with held outputs.

The native phase at cycle-size changes, first-scan diagnostics, exact
cycle-edge rounding and packed record layout remain unverified.
