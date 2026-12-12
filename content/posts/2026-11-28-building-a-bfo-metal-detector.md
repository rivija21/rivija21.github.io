---

title: "Building a beat frequency oscillator metal detector"
date: 2026-11-28
tags: [hardware, analog, pcb]
cover: /covers/bfo-metal-detector.svg
summary: A third-semester analog design project. Two Colpitts oscillators, a discrete Gilbert-cell mixer, a custom PCB and a 7 cm detection range. What worked, what did not, and what component availability decided.
---

For our third-semester analog design project at the University of Moratuwa, our team (Team Synergy) built a metal detector from discrete components: two LC oscillators, a transistor-level Gilbert-cell mixer, a filter, an audio amplifier, a 4-layer PCB and a 3D-printed handheld enclosure. The source files, report and manual are in the [project repository](https://github.com/rivija21/BFO-metal-detector).


The short version of what we learned is a line from our report: the topology was never the constraint. Component availability was.

## How a BFO detects metal

A beat frequency oscillator (BFO) turns a detection problem into a frequency measurement. The search coil is the inductor of an LC oscillator, so its frequency is

$$f_0 = \frac{1}{2\pi\sqrt{L\,C_{eq}}}$$

A metal object near the coil changes the effective inductance. In a non-ferrous target, eddy currents set up an opposing field, the inductance falls and the frequency rises. In a ferrous target, the permeability of the flux path can raise the inductance instead. Differentiating the expression above gives the sensitivity:

$$\frac{\Delta f}{f} = -\frac{1}{2}\,\frac{\Delta L}{L}$$

A shift of a few hundred hertz on a 160 kHz carrier is hard to read directly. A second, identical oscillator with a fixed inductor is left undisturbed, and a mixer multiplies the two outputs. After low-pass filtering only the difference term remains:

$$f_{beat} = \left| f_{search} - f_{ref} \right|$$

The same few hundred hertz is now a clearly audible change of pitch in a tone of a few kilohertz.

This topology reports the direction and size of the shift, not the material. We did not attempt metal-type discrimination; that needs phase-sensitive detection, as in induction-balance designs.

## The signal path

```text title="signal path"
search coil -> search oscillator -> JFET buffer --\\
                                                   >-- Gilbert mixer -> Sallen-Key LPF -> volume -> LM386N-3 -> 8 ohm speaker
tuning pot  -> reference oscillator -> JFET buffer -/
3S LiPo -> L7809CV -> +9 V rail (+4.5 V virtual ground for the audio stage)
```

|Block|Implementation|
|-|-|
|Oscillators|Common-base Colpitts, 2N2222, divider of 2 x 22 nF NP0|
|Buffers|JFET source followers|
|Mixer|Discrete double-balanced Gilbert cell, 2N2222 quad and RF pair, BC547C active tail|
|Filter|Second-order unity-gain Sallen-Key on a TL071, corner 15.6 kHz|
|Audio|LM386N-3 into an 8 ohm speaker|
|Power|11.1 V 3S LiPo, L7809CV regulator, +9 V rail|

The Colpitts topology suited a hand-wound coil: the capacitive divider sets the feedback ratio, so the coil needs no tap. NP0 capacitors keep temperature drift low, which matters because any differential drift between the two tanks is indistinguishable from a real target.

## The search coil

The coil is 13 turns of 0.5 mm enamelled copper on a 190 mm former, air core. Air core was deliberate: a ferrite core would respond to the target field and to mechanical stress, adding drift and microphony to the exact quantity being measured. On an LCR meter it measured 95 uH at 200 kHz.

With the 11 nF series combination of the divider capacitors, the tank equation predicts 155.7 kHz. The oscillator measured 164.7 kHz, about 5 % higher. We did not isolate the cause. Capacitor tolerance, the in-circuit environment of the coil and the loading of the buffer are the candidates.

## The mixer: availability decided the topology

The plan was a monolithic multiplier. We tried to source the SA612, MC1496, AD633, AD534, MPY634 and CD4066. None could be obtained locally before the submission date, and overseas delivery would not have arrived in time. So the mixer became a discrete Gilbert cell.

The design went through three stages:

1. **Single-ended BJT mixer.** It multiplies, but both input carriers reach the output at full amplitude and intermodulate in the stages after the filter.
2. **Single-balanced pair.** It cancels the local-oscillator term at the differential output but leaves the RF feedthrough.
3. **Double-balanced Gilbert cell.** Cancellation of both carriers comes from the symmetry of the cell rather than from filtering.

Two details made the final version work:

* **Active tail.** The common-mode rejection of the cell is set by the output impedance of the tail. A BC547C current source raises it above what a plain resistor gives.
* **Four trim potentiometers.** In SPICE all four quad transistors are identical, so the simulated cell balances perfectly. Real 2N2222 transistors from the same bag differ in V<sub>BE</sub> and beta enough to leave tens of millivolts of carrier at the output. The trimmers null that residual by hand. This is the one part of the design that simulation did not motivate.

Building the mixer from discrete parts also helped debugging. Every internal node is probeable, which is how the next two bugs were found.

## Two bugs found by reading the netlist

**Missing DC block.** An injection resistor network was tied straight into a transistor base. That collapsed the bias and drove the tail current source into saturation. The stage did not fail visibly; it simply produced no output.

**JFET buffer bias.** The source followers were self-biased through a single 1 Mohm gate resistor, which put the quiescent source at only 1.2 V. On the positive half of the tank swing the gate junction forward-biased, rectified the waveform through the coupling capacitor and loaded the tank with an amplitude-dependent conductance. In effect, bias drift became frequency drift. Replacing the gate return with a 1 Mohm / 1 Mohm divider holds the gate at 4.5 V and the source at 5.4 V, restoring reverse-bias margin over the full cycle. The operating point is then set by resistors and not by the wide IDSS and pinch-off spread of the 2N5484 family.

## PCB and enclosure

The board is 4 layers, 100 mm x 100 mm. Layer 2 is a ground plane and layer 3 is the +9 V plane. The mixer balance depends on both halves of the cell seeing identical return paths, so an unbroken ground plane under the cell is a functional requirement. There is a 100 nF ceramic capacitor at every active device, placed at the pin. The coil connects through a BNC coaxial connector.

One footprint hazard caused a revision. The J310 in TO-92 is drain-gate-source, while the 2N5484/85/86 family we could actually buy is drain-source-gate. The footprints are not compatible, and a swapped pinout on a JFET can forward-bias the gate junction and destroy the part. We checked every three-terminal footprint against the datasheet of the exact part ordered before releasing the board for fabrication.

The enclosure is 3D-printed PLA at 20 % infill. Its mechanical design is adapted from the 3D CAD model [Metal detector prototype for children](https://grabcad.com/library/metal-detector-prototype-for-children-1) on the GrabCAD Library by Citizen Ruz, whose design files we received and modified to fit our PCB, battery and coil. Thank you for sharing them. The electronics, the coil, the calculations, the simulation and the PCB are our own work.

## Results

We simulated the full circuit in LTspice (operating point, transient and FFT) and compared the results with the built unit.

|Parameter|Simulated|Measured|
|-|-|-|
|Search oscillator|158.7 kHz|164.7 kHz|
|Reference oscillator|166 kHz|160 kHz|
|Supply current|180 mA|230 mA|
|Resting beat|9 to 10 kHz|2 to 10 kHz, operator-adjustable|
|Detection range|not simulated|7 cm|

The detector finds metal objects of moderate size at 7 cm, for ferrous and non-ferrous targets alike.

## What did not go well

* **Range.** The requirement was 10 cm. We reached 7 cm.
* **Drift.** Differential thermal drift between the two tanks, and sag of the supply voltage, move the resting tone, so the operator has to re-tune often.
* **Power.** The margin between an 11.1 V pack and the dropout of the L7809CV is thin, and it sets the end of a charge. There is no low-voltage cutoff, so the battery must be disconnected when the tone weakens.
* **Hand adjustment.** The mixer null is a bench adjustment that drifts with temperature.
* **No discrimination.** The pitch shift tells you how big the target is and how close, not what it is made of.

## What we would change

* Thermally couple the two tank capacitor sets, or add a slow automatic re-null loop that tracks out drift below a safe limit while passing real target transients.
* Move to a phase-sensitive front end (induction balance) to recover target-class information.
* Count the beat frequency on a microcontroller for a numeric readout and logging.
* Use a low-dropout regulator and add a low-voltage cutoff.

## Credits

Team Synergy: D. H. Wijendra (schematic and PCB design), R. A. T. J. Rupasinghe (breadboard implementation and debugging), W. M. V. A. Wijesinghe (PCB soldering and schematic design), T. W. M. R. P. Wijesundara (enclosure adaptation and documentation).

We thank Dr. Premarathne Upeka and Dr. Sampath K. Perera for their guidance, and the staff of the Digital Laboratory, the Analog Laboratory and the Electronics Workshop for their help.

