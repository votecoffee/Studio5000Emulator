# Second-order controller

SOC uses a SEC_ORDER_CONTROLLER record in Structured Text and Function Block
Diagram. The software model decomposes the documented transfer function into
a direct term, a first-order lag, and an integrator. It uses the shared
bilinear lag calculation and trapezoidal integration without prewarping.
[Rockwell SOC reference](https://www.rockwellautomation.com/en-no/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/drives-instructions/second-order-controller--soc-.html)

WLag and WLead set corner frequencies in radians per second, and ZetaLead
sets lead damping. At a positive interval, the model uses the v35 frequency
bounds of 0.0000001/DeltaT through 0.07π/DeltaT for WLag and
0.00001/DeltaT through 0.07π/DeltaT for WLead. Parameter clamps set status
bits without overwriting the requested settings.

Initialize clamps InitialValue, sets the integral and output to it, and
seeds the lag from In. HoldHigh and HoldLow block integral movement in
their respective directions. In this output-normalized model, the
integral uses the output limits, and saturated output discards a proposed
integral update. Native integrator normalization, reset and saturation
precedence, numerical parity, real-time sampling and packed layouts
remain unverified.

Open **Second-order controller lab** in Examples. Step once at
ControllerInput 0, then set it to 4 and step twice. At the default
equal corner frequencies and unit damping, the lag term cancels,
and ControllerOutput and GraphOutput read 4.25 and then 4.75. Change
LeadDamping to see the lag contribution. GraphEnable gates the FBD
block and holds its output and history when disabled.
