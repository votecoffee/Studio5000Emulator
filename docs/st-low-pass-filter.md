# ST and FBD software filters

App `26.1030.140207` adds a bounded v35 ControlLogix 5580 ST LPF model using a
logical FILTER_LOW_PASS record. **Its bilinear recurrence is an explicit software
approximation, not a verified reproduction of Rockwell's discrete algorithm.**
The installed help specifies continuous transfer functions and parameter limits;
it does not establish the native sampled recurrence, coefficients or precision.

Choose **Filter lab**, or launch with `--sample FilterLab`. Input, Cutoff,
FilterOrder, InitializeFilter, TimingMode, SampleTime and CallFilter control the
example. Filtered, ElapsedSeconds and the diagnostic flags show the results.
FaultDivisor provides a later arithmetic error for rollback checks.

Set `CallGraph` to run the FBD comparison on the same inputs. With the
default 0.125 s sample interval and cutoff of 16 rad/s, start at Input 0
and step once. Set Input to 10 and step twice. Filtered and GraphFiltered
each update to 5 and then 10. GraphEnable gates the block independently
of CallFilter. A disabled block clears the enable pair and retains its
filtered value, diagnostics, and section history.

The FBD block uses the same FILTER_LOW_PASS record as ST. Out, DeltaT,
Status, EnableOut, and the BOOL Status aliases are available as output
pins. Both call sites use the resolved tag for history. Connected EnableIn
gates FBD execution. The ST call and an unwired FBD enable execute when
reached. The FBD schema and enable rules agree with installed v35 help
topic 14785 and the [Rockwell LPF reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/filter-instructions/low-pass-filter--lpf-.html).

```text
LPF(FilterState);
```

The logical record has BOOL EnableIn, Initialize and EnableOut; REAL In, WLag,
Order, OversampleDT, Out and DeltaT; and DINT TimingMode, RTSTime, RTSTimeStamp
and Status. Order is REAL in the v35 reference. Defaults are EnableIn true,
Order 1, RTSTime 1 and other values zero. Missing exported members stay unknown.
Record shapes do not establish saved values or native packed layouts.

## High-pass filter

`HPF(State)` and the FBD HPF block use FILTER_HIGH_PASS. The record uses
WLead for cutoff and WLeadInv for Status.1. Other pin types, timing modes,
cutoff bounds, prescan and enable policies follow the LPF profile above.
Both solvers share the bilinear denominator and timing implementation.
HPF uses the high-pass numerators for the documented first-, second-, and
third-order transfer functions. [Rockwell HPF reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm006_-en-p.pdf#page=382)

The HPF software profile seeds its sections at the steady response to the
current input. On startup or an order change that gives zero output for a
constant input. Initialize publishes In as Out and reseeds the sections.
The next positive interval responds to changes from the seeded input.
Native startup, transitions, and numerical parity remain unverified.

Open **High-pass filter lab** in Examples. Both ST and FBD use order 1
and oversample at 0.125 seconds with WLead set to 16 rad/s. Step once at
Input 0, then set Input to 10 and step twice. Filtered and GraphFiltered
report 5 and then 0. GraphEnable controls the FBD call.

## Notch filter

`NTCH(State)` in ST and the FBD NTCH block use FILTER_NOTCH. WNotch is the
center frequency in rad/s. QFactor controls damping and is limited internally
to 0.5 through 100. Order is REAL and accepts 2 or 4. Other orders use 2.
For positive DeltaT, the model clamps WNotch to a lower bound of
0.0000001 / DeltaT for order 2 or 0.001 / DeltaT for order 4, with an upper
bound of 0.7 pi / DeltaT for either order. The input values are retained.
WNotchInv, QFactorInv and OrderInv are BOOL aliases at Status.1, .2 and .3.
InstructFault is Status.0. [Rockwell NTCH reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm006_-en-p.pdf#page=392)

The software model applies the shared bilinear transform to
`(s² + w²) / (s² + s*w/Q + w²)`, using one section for order 2 and two
identical cascaded sections for order 4. Without prewarping, the notch is
at `2 atan(w*DeltaT/2)` radians per sample. The first call, Initialize and
effective order changes seed from the current input and set Out to In.
QFactor and WNotch changes within the same order retain section history.

Open **Notch filter lab** in Examples. At 0.125 seconds per sample with a
WNotch of 16 rad/s and Quality (QFactor) of 0.5, a four-sample oscillation
lands at the modeled notch. Set Input to 0 and step once, then set and step
each successive value of 10, 0, -10, 0, 10. Filtered and GraphFiltered
match on each sample. Order 2 gives 0, 5, 0, 0, 0, 0. Reset the lab and
choose order 4 before repeating the sequence to see 0, 2.5, 0, 2.5, 0, 0.

## Lead-lag filter

`LDL2(State)` in ST and the FBD LDL2 block use LEAD_LAG_SEC_ORDER. Order 1
uses a single pole and zero. Order 2 uses a pole pair and a zero pair, with
ZetaLag setting pole damping and ZetaLead setting zero damping. The filter
has unity gain for constant input. Both forms use the same bilinear recurrence
as the other filters. [Rockwell LDL2 reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/filter-instructions/second-order-lead-lag--ldl2-.html)

An invalid Order selects 2. At positive DeltaT, the model clamps WLead and
WLag to 0.7 pi / DeltaT from above and to 0.000001 / DeltaT for order 1
or 0.00001 / DeltaT for order 2 from below. It then caps WLag at 40 times
WLead for order 1 or 10 times for order 2. Order 2 applies ZetaLead bounds
of 0 through 4 and ZetaLag bounds of 0.05 through 4. Clamping affects the
solver while preserving the input tags. BOOL aliases WLeadInv, WLagInv,
ZetaLeadInv, ZetaLagInv, OrderInv and WLagRatioInv map to Status bits 1
through 6. Each also sets InstructFault at bit 0.

Open **Lead-lag filter lab** in Examples. At 0.125 seconds per sample,
WLead 8 rad/s and WLag 16 rad/s, step once with Input 0. Set Input to 10
and step three times. Filtered and GraphFiltered both show 17.5, 2.5 and 10
at order 2 with ZetaLead 0.5 and ZetaLag 1. Reset the lab and choose order 1
before repeating the steps to get 15, 10 and 10.

## Timed lead-lag

`LDLG(State)` in ST and the FBD LDLG block use LEAD_LAG. The input to the
filter is In times Gain plus Bias. Lead and Lag are time constants in seconds.
The shared first-order bilinear solver models `(1 + Lead*s) / (1 + Lag*s)`.
The first call and Initialize seed the history and publish the scaled input.
[Rockwell LDLG reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/process-control-instructions/ldlg.html)

The solver clamps Lead to at least zero and Lag to at least DeltaT/2.
Clamping sets LeadInv or LagInv, at Status.1 and Status.2, plus InstructFault
at Status.0. The record retains the requested values. An effective Lead of
zero gives a first-order lag. Equal positive Lead and Lag make the modeled
transfer unity under constant settings and settled history.

Open **Timed lead-lag lab** in Examples. Its default sample interval is
0.125 seconds, its Lag is 0.0625 seconds and its Lead is zero. With Gain 2
and Bias 1, step at Input 0 to initialize both outputs to 1. Set Input to 3
and step twice. Filtered and GraphFiltered both move to 4 and then 7.

## LPF solver and initialization

WLag is in radians/second. The model starts from these continuous transfer
functions, with cutoff w:

- Order 1: w / (s + w).
- Order 2: w^2 / (s^2 + sqrt(2) w s + w^2).
- Order 3: w^3 / (s^3 + 2 w s^2 + 2 w^2 s + w^3).

It substitutes s = (2/DeltaT)(1-z^-1)/(1+z^-1), without prewarping. Order 1 uses
one first-order section; order 2 uses a Butterworth biquad; order 3 cascades one
first-order section and a biquad with damping coefficient one. Public inputs and
results are float32. Coefficients and hidden section histories use host doubles.
This arithmetic, section ordering and rounding are software choices.

For example, order 1 with WLag=16 and DeltaT=0.125 has a zero feedback coefficient
and averages the current and previous input. Starting at zero, a step to 10 gives
5, then 10. Higher orders can overshoot before settling. This example validates
the documented software recurrence; it does not demonstrate native parity.

The first call, Initialize true, and a change of effective order seed every
section from current In and set Out=In. Held Initialize repeats that operation.
Recalculating cutoff or DeltaT for the same order preserves section history.
These startup/transition policies remain unverified against a controller.

## Timing and diagnostics

Mode 0 uses the configured Periodic task period. Continuous, Event and harness
execution uses elapsed whole simulated milliseconds since the last reached call;
its first elapsed interval is zero. Mode 1 uses OversampleDT on every reached
call, independent of the simulation advance duration. Skipped calls retain
values/history. Repeated Periodic or oversample calls can advance at one timestamp;
a repeated elapsed-time call with zero interval holds.

OversampleDT zero disables filtering without setting DeltaTInv. A negative
interval or one above float32(4194.303) seconds sets DeltaT=0 and Status.0/.31.
Other invalid mode numbers hold with Status.0/.27; mode 2 faults explicitly as
unsupported real-time sampling. Module timestamps and RTS diagnostics are stored
logical fields/aliases, without an implemented timestamp algorithm.

Initialization still seeds from input while an interval is zero or invalid.
Otherwise disabled timing holds output and section state. Each reached call
refreshes the simulated timestamp. In, Initialize, Order, WLag and TimingMode
must be known; OversampleDT is read only in mode 1. Unused RTS fields may remain
unknown. ST calls force both enable bits true; saved EnableIn does not gate them.

For LPF and HPF, exact REAL order values 1, 2 and 3 select those solvers. Other finite values use
order 1 with Status.0/.2. With positive DeltaT, the effective cutoff is clamped
between the order-specific lower bound and the upper bound:

| Order | Lower bound, rad/s | Upper bound, rad/s |
| --- | --- | --- |
| 1 | 0.0000001 / DeltaT | 0.7 pi / DeltaT |
| 2 | 0.00001 / DeltaT | 0.7 pi / DeltaT |
| 3 | 0.001 / DeltaT | 0.7 pi / DeltaT |

Clamping sets Status.0/.1. The model retains requested WLag and Order in the
visible record and applies bounds/fallback internally. With zero interval, cutoff
bounds are not evaluated. Native parameter writeback, diagnostic ordering and
mode transitions remain unverified.

BOOL aliases share the signed Status backing word: InstructFault bit 0, WLagInv
1, OrderInv 2, TimingModeInv 27, RTSMissed 28, RTSTimeInv 29, RTSTimeStampInv 30
and DeltaTInv 31. Successful valid calls clear the modeled diagnostic bits.

## Lifecycle and limits

Section histories and last output/time belong to the resolved record. Direct
Out writes do not replace them. Scalars, members, arrays/indirect elements,
aliases, program-local records and supported AOI InOut bindings use the same
model. Run entry clears history; the next call seeds again. Prescan clears the
enable pair while preserving visible outputs. Supported detached routine
replacement preserves existing histories.

Unknown required values, nonfinite/out-of-range inputs, output overflow,
instruction-budget exhaustion or a later error roll back the entire advance:
outputs/status, sections, clocks and scheduling. Failed prescan restores prior
state too. Native invalid-value propagation, automatic recovery, EnableOut
overflow behavior and controller minor/major fault classification are unfinished.

These filters remain partial software models. Native recurrence/coefficient/precision/
transition equivalence, real-time sampling, packed layouts, other
controller profiles and full lifecycle/status/fault handling remain
open. Studio transfer and online-edit acceptance are separate.

Continuous forms, parameter bounds and timing were checked against installed
Studio v35 help (LPF and Timing Modes) and Rockwell's
[Advanced Process Control and Drives reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm006_-en-p.pdf).
The chosen substitution is described by the
[SciPy bilinear-transform documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.bilinear.html).
No SciPy runtime dependency or vendor help assets are included; the sample and
implementation are authored for this repository.
