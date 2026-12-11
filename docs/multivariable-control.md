# Modular multivariable control

MMC regulates two interacting process variables using up to three
control variables. Structured Text and FBD use the same implementation
and a writable MMC backing tag. This profile covers nonintegrating
processes on v35 ControlLogix 5580. [Rockwell MMC reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/process-control-instructions/mmc.html)

The simulator tracks six independent first-order model paths, one from
each CV to each PV. Each path has a signed gain, lag and sampled delay.
The allocator uses the measured error and pending model response to
propose CV changes within the current output and rate limits. It
minimizes the PV1 residual first, then the PV2 residual, then the
chosen TargetCV's distance from its target. The action lists select
the response constant and prefer outputs when goals leave free capacity.
This allocation rule is specific to the software model.
[Rockwell MMC splitter example](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/process-control-instructions/use-mmc-fb-for-splitter-control.html)

Per-channel Manual, Auto, Hand, Override, and initialization inputs share
the CC output-mode implementation. A manual output stays fixed during
allocation but its movement contributes to both process models. A bad PV
removes its objective. The other healthy process can continue regulating.
Numbered mode, tuning and status fields are separate for each channel or
model path. The backing record exposes both status words and the three
per-channel diagnostic words.

## Multivariable control lab

Open **Examples → Multivariable control lab** and advance twice at 1000 ms.
The two loops initially agree on CV1 = 26, CV2 = 24, and CV3 = 8. Set
FirstHighLimit to 14 with both measured process values held at 20 and
advance once. CV1 stays at 14 while CV2 rises to 38 and CV3 to 68. This
demonstrates how process demand can take priority over CV3's target.

Integrating models, autotune and hardware real-time sampling remain
outside this profile. Native allocation, numerical and scan behavior,
and packed record layouts remain unverified.
