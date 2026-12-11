# Internal model control

IMC uses one solver in Structured Text and FBD. Each call or block
uses a writable IMC backing tag. This model targets v35 ControlLogix
5580 nonintegrating processes. [Rockwell IMC configuration](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/process-control-instructions/imc-function-block-configuration.html)

The solver predicts PV from a first-order lag driven by the applied CV
and delayed by ModelDT. It subtracts the estimated disturbance from the
setpoint before applying the response filter and inverse model. The
emulator uses the bilinear first-order filter, timestamped sample-and-hold
deadtime, and the configured controller interval. A zero ModelTC models
an instantaneous plant response. A zero ModelDT bypasses transport delay
while feedback still uses the last computed model sample. Configure a
nonzero ModelGain and positive RespTC for automatic operation. The
diagnostic SampleTimeTooSmall flags configured delay over 200 intervals.

The model shares Program/Operator mode arbitration with PIDE and uses the
same Periodic and Oversample timing as the existing process blocks. It
supports CV initialization and model reseeding, manual and automatic
transfer, Cascade/Ratio, Track, Hand and Override, plus independent rising
and falling CV limits. CV tracking feeds the external CV into the prediction
while the instruction computes its own CV. The falling-rate alarm uses the
documented REAL field with values 0.0 and 1.0. [Rockwell IMC operand reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm006_-en-p.pdf#page=223)

## Internal model control lab

Open **Examples → Internal model control lab**. Advance twice at 1000 ms
with ProcessValue at 30. Both implementations initialize CV at 30 and
then request 40. Set ProcessValue to 40 and advance once to reach CV 50.
Set ProcessValue to 50 to see CV hold at the setpoint, then reduce it to
45 to see disturbance correction. Set ProcessDeadtime to 2 before
starting to compare a delayed model.

Integrating processes, autotune, and hardware real-time sampling remain
outside this profile. Native recurrence, exact transfer ordering and packed
layout remain unverified.
