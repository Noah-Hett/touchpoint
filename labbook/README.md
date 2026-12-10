# Piezo contact-microphone lab book

**Project:** SIOT, tap sensing on a table with piezo discs and a Bela board
**Period covered:** 30 Oct – 3 Nov 2026, and 6–8 Dec 2026 (at home, §13–§16)
**Hardware:** Bela Rev C (BeagleBone Black + Bela cape, image v0.3.8g), four 20 mm piezo discs (AB2065B) on a 320 × 320 mm board, MCP6004 quad op-amp (earlier: LM358AP), resistor kit, breadboard, ESP32-C3 Super Mini (wireless link), iPhone camera (ground truth)
**Author:** Noah Hett (analysis and write-up assisted by Claude)

This is a chronological record of every stage of the work, with every recording, figure and measurement. It is written to be quoted from. Each design decision is listed with the evidence for it in [§15 Decisions log](#15-decisions-log).

> **Reproducing the figures and numbers.** Every figure in `figures/` and every table in [`tables.md`](tables.md) is regenerated from the raw recordings by
> `python3 labbook/make_figures.py`. The tables quoted below are copied from `tables.md`.
> Raw recordings: `recordings/piezo-<date>-<time>.wav` (see [Appendix A](#appendix-a-recording-index)).

> **Still to fill in:** how the disc is fixed to the table (marked **TODO** below).

---

## Contents

0. [Current design at a glance](#0-current-design-at-a-glance)
1. [Equipment and software](#1-equipment-and-software)
2. [Analysis methods](#2-analysis-methods)
3. [Stage 1: piezo on the audio input](#3-stage-1-piezo-on-the-audio-input)
4. [Stage 2: analog input with a passive bias](#4-stage-2-analog-input-with-a-passive-bias)
5. [Stage 3: noise and connection faults](#5-stage-3-noise-and-connection-faults)
6. [Stage 4: soft vs loud taps without amplification](#6-stage-4-soft-vs-loud-taps-without-amplification)
7. [Stage 5: where the remaining noise comes from](#7-stage-5-where-the-remaining-noise-comes-from)
8. [Stage 6: LM358 gain stage](#8-stage-6-lm358-gain-stage)
9. [Stage 7: two discs and crosstalk](#9-stage-7-two-discs-and-crosstalk)
10. [Stage 8: calibration and arrival-time methods](#10-stage-8-calibration-and-arrival-time-methods)
11. [Stage 9: template-matching locator (first table)](#11-stage-9-template-matching-locator-first-table)
12. [Stage 10: new table, circuit upgrade and recalibration](#12-stage-10-new-table-circuit-upgrade-and-recalibration)
13. [Stage 11: back home, and a first test of active sensing](#13-stage-11-back-home-and-a-first-test-of-active-sensing)
13a. [Camera ground truth for tap positions](#13a-camera-ground-truth-for-tap-positions-live-labels-validated-on-the-board-7-dec)
14. [Interference sources found](#14-interference-sources-found)
15. [Decisions log](#15-decisions-log)
16. [Open questions and next steps](#16-open-questions-and-next-steps)
- [Appendix A: Recording index](#appendix-a-recording-index)
- [Appendix B: Software](#appendix-b-software)
- [Appendix C: Corrections to the live notes](#appendix-c-corrections-to-the-live-notes)

---

## 0. Current design at a glance

![S7 four-channel MCP6004 front end](schematics/s7_four_channel_mcp6004.svg)
*Schematic S7: one channel, built four times on one MCP6004 (pin table in the drawing; hole-by-hole layout in `schematics/breadboard_s7_holes.md`).*

| Element | Value | Justification (section) |
|---|---|---|
| Sensing surface | 320 × 320 mm board, four 20 mm piezo discs (AB2065B) bonded at the corners of a 250 mm square, **underneath since hardware 3** (board flipped, four felt feet at the corners). Seen from where the user taps (top = far edge, electronics box on the left): ch 1 (35, 285) bottom-left, then clockwise ch 2 (35, 35), ch 3 (285, 35), ch 4 (285, 285) mm from the top-left corner (C 27) | Covers the area to be located; corner taps on the discs themselves are not board taps (§16 2D grid, decisions 25, 30) |
| Input | Bela **analog** inputs 0–3, 4 channels enabled → 44.1 kHz per channel, one multiplexed ADC (channel skew ≤ 17 µs) | 4 discs needed, only 2 audio inputs (§4); front end kept as is (decision 32) |
| Op-amp | **MCP6004** quad, one section per disc, supply **3.3 V** from Bela P9 pin 3, 100 nF on VDD | Rail-to-rail at 3.3 V, so the output can't exceed the ADC range; CMOS input allows a 1 MΩ bias (§16 *Plan: four discs*) |
| Reference (Vref) | **One 1 kΩ / 1 kΩ divider per channel** from 3.3 V → 1.65 V, 100 nF to GND | A shared Vref caused −16 dB crosstalk; separate ones remove it (§9) |
| Piezo bias | **Rb 1 MΩ** from Vref to the + input | With the 14 nF disc, 100 kΩ put a 114 Hz high-pass inside the tap band; 1 MΩ moves it to 11 Hz (§16 *Plan: four discs*) |
| Input protection | **Rs 100 kΩ** in series with each + input, relying on the MCP6004's input diodes | Not enough 1N4148s for 8 clamps; datasheet ±2 mA (decision 23) |
| Gain | Non-inverting, Rf 5 kΩ / Rg 2 kΩ → **×3.0 on all four channels**; sensitivity differences between discs are left to the calibration | Discs within 5.7 dB of each other (M2); calibrate per channel in software (decision 25) |
| Output low-pass | 10 kΩ + 10 nF at each analog input (≈ 1.6 kHz) | 1–5 kHz noise −8 dB, 5–22 kHz up to −15 dB, taps unchanged (§12); higher bands don't help timing (T29, decision 32) |
| Detection | Causal 60 Hz – 1 kHz band-pass per channel; trigger when the sum of the four channels' noise-normalised levels exceeds 20; 0.3 s between taps | Removes 50 Hz hum and board interference (§6, §14); all 109 camera-labelled taps detected (§16 live 2D locator) |
| Locator | **Shortlist + template matching**: the 25 calibration taps whose features (6 × 45 pairwise cross-correlations + 4 channel levels) are nearest the tap's are compared with it waveform by waveform; the 5 best are averaged, weighted by score. 1119 camera-labelled templates (ten hardware 3 runs). 30 ms per tap on the Bela (measured). Kernel ridge (`kUseKRR`) and every-template matching (`kShortlist = 0`) kept as options | 96.3 % within 20 mm, 13.5 mm RMS on unseen runs (T45); every template 95.6 % (750 ms), kernel ridge 88.6 %, TDOA and amplitude map do not improve with data (T44); decisions 46–48 |
| Calibration | Camera-labelled free tapping (phone camera, `tools/camlabel`, ≈ 90 labelled taps per 2-minute run) plus the 12e grid | Camera within 4.9 mm of known points (CTRL-1, TC2); on hardware 3, 2.4 mm corrected / 3.6 mm raw on a held-out round (TC4, decision 45); calibrate in the setup used live (decision 33) |
| Wireless output | ESP32-C3 Super Mini on the BeagleBone's USB-A port, plugged in with the Bela running. Local: Wi-Fi UDP to `taplink.py live` (`c3-wifi`). Remote: TLS WebSocket to a Cloudflare relay, board page in any browser (`c3-cloud`, `cloud/`) | L1–L3, L5, C1–C4 (§16 wireless link, cloud relay); decisions 35–39, 51 |
| Grounding | System grounded via the Mac's earthed charger | Battery operation raised hum 7–100× (§7); floating supply with the C3 still to test (L4); on a power bank (L4, 10 Dec) the locator's confidence was unchanged, noise not measured |
| Construction | Breadboard (S7 layout), disc leads in screw terminals; solder or crimp joints | Loose breadboard contacts caused 30–50 mV hum bursts (§5); disc 2's terminal fault (M2) |

**Status (8 Dec):** the four-disc system works end to end. A tap anywhere on the board is located live on the Bela and shown in a browser, and can be sent over Wi-Fi. Offline, with the exact board code and camera ground truth, the locator places free fingertip taps at 17 mm RMS / 13 mm median (86% within 25 mm), which passes the ≤ 20 mm target, and unseen control taps at 8 mm (T34). TDOA, the usual approach for microphones in air, fails on this board (57–125 mm) because bending waves in the board are dispersive and reflect off the edges within about 1 ms (T25, T29); location template matching is the method that works. **Hardware 3 (8 Dec evening):** board flipped, checks H3-1–H3-4 done, 50 Hz notch chosen (decision 44), camera set up again and passing (TC4: 2.4 mm). The templates still belong to the unflipped board, so the live locator needs the hardware 3 calibration runs before it is used. **Calibration on hardware 3 (T40):** ten camera-labelled 2-minute runs (1119 taps); on a held-out run the live method places taps at **8.3 mm RMS** (trained on the other nine), and is close to its limit; a learned model (kernel ridge) reaches 9.0 mm and is still improving. **Not yet done:** Bela templates rebuilt from these runs and deployed; accuracy checked live against the camera; how long a calibration lasts; battery operation with the wireless link (L4). **Next:** possibly add an accelerometer, then collect a larger camera-labelled dataset with a control run at each end.

**Status (10 Dec):** the day-2 three-channel calibration partly survived the second night (median score 0.883 against 0.965 the day before, CHK-D3-1); live locating still works for the user. The three-channel locator is back live after the check (14:10, run-on-boot enabled). **Status (9 Dec, evening):** the calibration did not survive overnight (all four channels changed; cause open, 00e), so the board was recalibrated (ten day-2 runs). The same evening channel 3's input failed and was repaired, which changed channel 3 again. **Live now:** three-channel locator (ch 1, 2, 4; decision 52) on the day-2 templates, strength gate on (decision 49); confirmed working by the user. Used to film the demo video. **Report evidence:** the 8 Dec hardware 3 dataset (T40–T45, decision 53).

**History:** a two-disc proof of concept on a line (30 Oct – 3 Nov, LM358 circuit S5, §3–§12) placed 99% of taps within ±12.5 mm on the first table. On 6 Dec the circuit was rebuilt at home (S6, §13), and on 7–8 Dec it was extended to four discs on the MCP6004 (S7), calibrated on a 32-point grid and with the camera, and made live (§16).
---

## 1. Equipment and software

| Item | Detail |
|---|---|
| Bela | Rev C, Bela core `master`, reached over USB at 192.168.7.2 |
| Piezo discs | 2 × identical bare piezo discs, **30 mm** diameter, part number unknown; red lead = centre (ceramic) electrode, black = brass rim |
| Mounting | **TODO:** tape / clamp / glue; which face down |
| Table | **6 mm MDF** board. MDF has no grain, so vibration should travel at about the same speed in every direction (unlike solid wood) |
| Op-amp | LM358AP (dual, single-supply) |
| Resistor values available | 10, 100, 220, 330 Ω; 1, 2, 5, 10, 100 kΩ; 1 MΩ |
| Not available | Capacitors, 1N4148 diodes (protection diodes in S1 were therefore not fitted) |
| Added 6 Dec (Farnell order 12 Nov) | **MCP6004-E/P** quad rail-to-rail op-amp, DIP-14 (×2). **PUI Audio AB2065B-LW100-R** piezo benders (×10): 20 mm brass, 15 mm ceramic, 14 nF ±30 %, resonance 6.5 kHz, 100 mm AWG 30 leads, red = + (ceramic), black = − (brass). Multicomp MP012049 2-way wire-to-board terminal blocks (×6). Seeed Grove sensor board 105020012 (IMU; exact chip to confirm from the board) with a Grove-to-female-jumper cable. Not yet used; see the four-disc plan in §16 |
| Host | MacBook, USB to Bela; charger state recorded per run in §7 |

**Recording software** (`projects/piezo-recorder/render.cpp`): reads one input every sample into a pre-allocated buffer (up to 120 s) and writes a 32-bit float WAV to `/root/recordings/` when the program stops. No file I/O happens in the real-time audio thread. Once a second it prints the input level: dBFS in audio mode, or mean/min/max volts in analog mode. Analog mode stores the raw reading, where 0–1 = 0–4.096 V.

**Workflow:** `./bela.sh run piezo-recorder <secs>` builds, runs and saves a recording; `./bela.sh fetch` copies recordings to `./recordings/`. `bela.sh` was extended during this work to set the board clock on every push (the board has no clock battery) and to recover from a stale SSH connection after the board reboots.

---

## 2. Analysis methods

All quantitative results use these definitions (implemented in `labbook/make_figures.py`).

- **Units.** Analog readings are converted to millivolts (full scale 1.0 = 4096 mV) with the bias removed. Audio-input readings are in dBFS. The converter's smallest step (1 LSB) is 4096 / 65536 = **0.0625 mV**.
- **Band levels.** Hann-windowed periodogram of a quiet segment, scaled so all bands sum to the segment's variance. Bands: 50 Hz (45–55 Hz), mains harmonics (100–500 Hz, ±2 Hz around each multiple of 50 Hz), **tap band (60 Hz – 1 kHz)**, 1–5 kHz and 5–22 kHz.
- **Tap band.** 60 Hz – 1 kHz, chosen because tap energy is concentrated at 50–300 Hz with table resonances near 600 Hz (§3). The filter is zero-phase, sharp below 60 Hz to reject 50 Hz hum, with a raised-cosine roll-off from 1.0 to 1.5 kHz. A sharp upper edge was tried first and rejected because it rings before large taps and moves the detected onset about 60 ms early.
- **Noise (σ).** Robust RMS of the band-passed signal over the whole recording: 1.4826 × median absolute deviation. Taps barely affect it, so it can be measured on recordings that contain taps. It is conservative: it includes all background activity in the recording, not just the quietest stretch.
- **Events.** Peaks of the band-passed signal that exceed 5σ (14 dB) and are the largest within ±0.25 s. The first and last 0.25 s of each file are ignored (filter edge effects).
- **Margin.** 20 log₁₀(peak / σ) in dB.
- **Pass criterion: margin ≥ 30 dB.** Distance sensing needs an accurate arrival time, not just detection. A detection threshold must sit well clear of noise peaks, at about 8σ (18 dB). A tap 30 dB above the noise (about 32σ) crosses that threshold within roughly the first quarter of its initial rise, so the measured onset stays close to the true onset. Weaker taps are detected late or missed, which skews the time difference between discs.

**Validation of the analysis tool.** A synthetic recording (decaying 850 Hz tone in noise) was analysed with the standard four-panel plot, and the dominant frequency was recovered as 850 Hz.

![Synthetic validation](figures/fig01_synthetic_validation.png)
*Figure 1: Analysis-tool check on a synthetic 850 Hz "tap": waveform, zoom on the hit, spectrogram, spectrum.*

---

## 3. Stage 1: piezo on the audio input

**Dates:** 30 Oct, 2 Nov. **Input:** Bela audio input L, +10 dB input gain, 44.1 kHz.
**Aim:** record taps on the table and plot them in time and frequency.

### Runs

| Run | What happened | Diagnosis |
|---|---|---|
| R01 | Flat while tapping: background −79 dBFS RMS, meter peaks about −67 dBFS, same as an empty input | Piezo not connected to input L |
| R02 | Full-scale 50 Hz hum (6 % of samples clipped), taps buried | Signal wire connected, **ground not connected**: the input floats and acts as an antenna |
| R03 | Taps visible, but hum, and the hum level **tripled at 5.3 s** | Ground connection intermittent |
| R04 | 10 clean taps, no clipping, background −47.8 dBFS | Ground connection fixed |

From `tables.md`, **T1: audio input background level, 2–5 s**

| Recording | Background RMS (dBFS) | 50 Hz (dBFS) | Peak (dBFS) | Samples clipped (%) |
|---|---|---|---|---|
| R01 piezo not on input L | −78.6 | −84.7 | −42.8 | 0.0 |
| R02 signal wire only (no ground) | −5.3 | −7.0 | 0.0 | 6.2 |
| R03 ground intermittent | −24.1 | −27.0 | 0.0 | 0.0 |
| R04 ground fixed (first clean) | −47.8 | −47.8 | −2.2 | 0.0 |

![R02](figures/fig02_audio_no_ground.png)
*Figure 2: R02, no ground. A continuous 50 Hz waveform at full scale with harmonics at 100, 150 … Hz.*

![R03](figures/fig03_audio_intermittent_ground.png)
*Figure 3: R03, intermittent ground. Taps are visible, but the hum level steps up at 5.3 s.*

![R04](figures/fig04_audio_first_clean.png)
*Figure 4: R04, first clean recording. 10 taps; the zoomed tap is a sharp spike that rings for about 50–60 ms.*

### Observations about the tap signal (R04)

- A tap is an impulse: a sharp initial spike, then ringing that has died away within about 50–60 ms.
- Energy is concentrated at about **60–300 Hz**, with secondary bumps near **600 Hz and 3–4 kHz** (probably table resonances), falling off sharply above about 4 kHz.
- In the spectrogram each tap is a thin vertical streak: an impact spreads energy across a wide range of frequencies.
- The single "dominant frequency" label on the four-panel plot is **not a reliable feature** of a tap. On R04 it picked the 50 Hz hum, because the 300 ms analysis window is mostly post-tap background. Later analysis uses arrival time and margin instead.

### Incident: board restart

During one run the board was disconnected and restarted. This showed two tooling problems, both fixed in `bela.sh`: (1) the board clock resets on boot, so recording names could repeat (fix: set the board clock on every push); (2) SSH kept a dead shared connection (fix: drop and retry automatically).

---

## 4. Stage 2: analog input with a passive bias

**Date:** 2 Nov. **Why change input:** the target system has 4 discs, and the Bela has only 2 audio inputs, so the trial moves to the analog inputs that the 4-disc system will use. The analog inputs share one converter, so the sample rate depends on how many channels are enabled:

| Analog channels enabled (`-C`) | Sample rate per channel |
|---|---|
| 8 | 22.05 kHz |
| **4 (chosen)** | **44.1 kHz** |
| 2 | 88.2 kHz |

4 channels were chosen even for the 1–2-disc trials, so the timing is identical to the final system. At 44.1 kHz one sample is 22.7 µs.

**Differences from the audio input:** the analog inputs are DC-coupled and read 0–4.096 V only, with no programmable gain. A piezo produces a voltage that swings both positive and negative, so it must be centred on a mid-range bias.

![S1](schematics/s1_piezo_bias_100k.svg)
*Schematic S1: passive bias. Two 100 kΩ resistors from 3.3 V to GND set ≈1.65 V; the piezo hangs from that point to GND; 10 kΩ in series to analog in 0. The clamp diodes were not fitted (none available).*

### First analog recording (R05)

![R05](figures/fig05_analog_first_biased.png)
*Figure 5: R05, first recording on analog in 0 with S1.*

- **Bias** 1.725 V, steady (slightly above the 1.65 V nominal: 3.3 V rail or resistor tolerance).
- **Quiet background** 0.64 mV RMS total; **0.083 mV in the tap band** (17.7 dB lower with filtering).
- **Taps:** 107, 138, 177, 204 and 32 mV (55–61 dB margin; the last one looked like a knock on the disc or lead, ringing for longer).
- The taps use only about 5 % of the input range.

**Decision:** an op-amp (LM358) was considered at this point and **deferred**. Normal taps were well above the noise, and adding a stage without evidence would only add something to debug. It was kept as the planned fix if crosstalk or weak taps were found later.

---

## 5. Stage 3: noise and connection faults

**Date:** 2 Nov. **Question:** an amplifier only improves the margin if the noise enters *after* it (at the converter). If the noise is picked up by the disc and wiring, gain boosts noise and signal equally. Planned tests:
- **A1:** piezo disconnected, S1 bias kept. Measures the Bela plus the bias network.
- **A2:** piezo connected, untouched. Adds anything the piezo and leads pick up.
- **Test B:** soft-tap worst case (see §6).

### Connection faults found on the way

Several runs were spoiled by **bad connections**, not by the circuit design. They are kept as evidence that construction quality matters.

From `tables.md`, **T4: 50 Hz hum (mV RMS per 1 s window), piezo connected and untouched**

| Run | Min | Median | Max |
|---|---|---|---|
| A2 try 1: ground not connected | 26.04 | 33.57 | 39.76 |
| A2 try 2: bad contact | 3.51 | 6.77 | 16.15 |
| A2 try 3: clean | 0.46 | 0.57 | 1.53 |
| H3: untouched, loose resistor | 0.55 | 8.66 | 50.60 |
| H4: untouched, loose resistor | 6.48 | 10.97 | 18.03 |
| H5: untouched, clean | 0.47 | 0.48 | 0.59 |

![Hum vs connection](figures/fig07_hum_vs_connection_quality.png)
*Figure 7: 50 Hz hum per second for six untouched runs. Good connections: about 0.5 mV, steady. Faulty: 3–50 mV, drifting.*

![One-sided hum](figures/fig08_one_sided_hum.png)
*Figure 8: A2 try 2. Hum bursts that only go **below** the bias, a sign of a poor contact.*

- **A2 try 1:** about 30 mV of 50 Hz. The piezo's ground (black/brass rim) was not making contact after reconnecting.
- **A2 try 2:** hum came in bursts and only dipped below the bias. A poor contact can let current through in one direction only, so this points to an oxidised joint or loose wire.
- **H3/H4 (nobody touching):** hum rose by itself from about 0.5 to 50 mV within 14 s.
- **Fix:** **reseating the resistors in the breadboard** (most likely the bottom 100 kΩ's GND leg). H5 then held 0.47–0.59 mV for 14 s.
- **Test B try 1** (figure 9) had large hum swells in its second half. At the time these were put down to the hand near the disc. The untouched H3/H4 runs showed this was wrong: it was the loose resistor (see Appendix C).

![Test B try 1](figures/fig09_testB_try1_hum_swells.png)
*Figure 9: Test B try 1. The hum swells from 12.5 s were a loose resistor, not tapping or hand proximity.*

- **Test B try 2** recorded no taps at all, not even at 30 mm. Its spectrum matches the deliberately disconnected run A1 exactly: stronger 1–22 kHz noise and board interference tones at 15.3 and 17.1 kHz. The piezo had come out of the breadboard when the resistors were reseated.

![Disconnected signature](figures/fig10_disconnected_signature.png)
*Figure 10: Spectra of A1 (piezo deliberately disconnected), H5 (connected) and Test B try 2. Try 2 matches A1.*

- A **loud-tap connectivity check** after reconnecting gave 6 taps of 28–55 mV (42–48 dB).

### What A1 and A2 showed (clean runs)

From `tables.md` (T3, extract):

| Run | Total | 50 Hz | Tap band | 1–5 kHz | 5–22 kHz |
|---|---|---|---|---|---|
| A1: 100 k bias, no piezo | 1.583 | 0.467 | 0.287 | 0.586 | 1.349 |
| A2: 100 k bias + piezo | 0.800 | 0.530 | 0.105 | 0.224 | 0.492 |
| H5: 100 k bias + piezo | 0.705 | 0.466 | 0.242 | 0.180 | 0.394 |

*(mV RMS)*

1. **The piezo adds no hum.** 50 Hz is about 0.5 mV with or without it.
2. **The piezo reduces high-frequency interference** (5–22 kHz drops from 1.35 to about 0.4–0.5 mV). The disc's capacitance across the input shunts the board's interference.

**Conclusions for construction:** every ground path must be soldered or crimped. Breadboard contacts and bare stranded wire were the single largest source of unreliability in this work.

---

## 6. Stage 4: soft vs loud taps without amplification

**Date:** 2 Nov. **Circuit:** S1. **Protocol:** stay still for 3 s, then 5 taps at **250 mm** from the disc centre, then 5 taps at **30 mm**. Pass criterion as in §2.

### Soft taps (Test B try 3): fail

![Soft taps, no op-amp](figures/fig11_soft_taps_no_opamp.png)
*Figure 11: Soft taps without amplification. Raw (top) and 60 Hz – 1 kHz (bottom), with the 30 dB pass mark.*

From `tables.md`, **T5** (σ = 0.123 mV):

| Window | Time (s) | Peak (mV) | Margin (dB) | ≥ 30 dB |
|---|---|---|---|---|
| still | 0.43 | 2.39 | 25.8 | fail (movement) |
| still | 1.50 | 1.98 | 24.1 | fail (movement) |
| soft 250 mm | 4.98 | 3.66 | 29.5 | fail |
| soft 250 mm | 5.76 | 1.44 | 21.4 | fail |
| soft 250 mm | 6.49 | 0.63 | 14.2 | fail |
| soft 250 mm | 8.07 | 0.74 | 15.6 | fail |
| soft 250 mm | 10.88 | 2.23 | 25.2 | fail |
| soft 250 mm | 12.28 | 0.71 | 15.2 | fail |
| soft 30 mm | 27.41 | 0.63 | 14.2 | fail |

- At 250 mm the best soft tap reached **29.5 dB**, and the rest 14–25 dB: **0 of 5 pass**.
- The 30 mm soft taps **did not register at all** (one 14 dB event). This is unexplained and is listed in §16. Taps that close should have been larger than the 250 mm ones.
- Unfiltered, no soft tap stood out from the background at all. Filtering is what makes them visible.

### Loud taps (benchmark): pass

![Loud taps, no op-amp](figures/fig12_loud_taps_no_opamp.png)
*Figure 12: Loud taps without amplification, 5 at 250 mm then 5 at 30 mm.*

From `tables.md`, **T6** (σ = 0.150 mV):

| Window | Time (s) | Peak (mV) | Margin (dB) |
|---|---|---|---|
| loud 250 mm | 3.41 | 25.21 | 44.5 |
| loud 250 mm | 4.25 | 64.05 | 52.6 |
| loud 250 mm | 5.06 | 77.42 | 54.2 |
| loud 250 mm | 5.89 | 88.77 | 55.4 |
| loud 250 mm | 6.71 | 103.60 | 56.8 |
| loud 30 mm | 9.64 | 105.04 | 56.9 |
| loud 30 mm | 10.37 | 82.24 | 54.8 |
| loud 30 mm | 11.09 | 129.62 | 58.7 |
| loud 30 mm | 11.80 | 110.13 | 57.3 |
| loud 30 mm | 12.53 | 121.20 | 58.1 |

### Findings

1. **Distance matters little over 30–250 mm:** median peak 110 mV at 30 mm against 77 mV at 250 mm, only **3.1 dB**. The tap-to-tap spread at one spot (25–104 mV) is larger than the effect of distance. **How hard you tap matters far more than where.**
2. **Loud taps pass easily** (44–59 dB). **Soft taps are about 30 dB weaker** and fail, so the failure is about tap strength, not distance.
3. **Filtering is clearly worth having:** the background drops from 0.80 mV RMS (total) to 0.10 mV in the tap band, **≈18 dB** at no hardware cost.
4. **Soft taps are about 1–10 dB short** of the target, even after filtering.

---

## 7. Stage 5: where the remaining noise comes from

**Date:** 2 Nov. **Question:** is the remaining background (≈0.1 mV in the tap band) from the converter (amplification would help) or already on the signal (it wouldn't)?

**Method (A0):** remove the piezo and replace the 100 kΩ pair with **1 kΩ / 1 kΩ** (schematic S2). A low-impedance source cannot pick up meaningful interference, so what remains is converter, supply or ground noise.

![S2](schematics/s2_low_impedance_noise_test.svg)
*Schematic S2: low-impedance bias for the converter noise test.*

Then the same test was repeated **on battery** (A0c) and **back on the charger** (A0d) to test the ground path through the Mac.

From `tables.md`, **T3: band levels, no tapping (mV RMS)**

| Run | Window (s) | Total | 50 Hz | 100–500 Hz harmonics | Tap band | 1–5 kHz | 5–22 kHz |
|---|---|---|---|---|---|---|---|
| A1: 100 k bias, no piezo | 0.5–8.5 | 1.583 | 0.467 | 0.088 | 0.287 | 0.586 | 1.349 |
| A2: 100 k bias + piezo | 0.5–4.5 | 0.800 | 0.530 | 0.035 | 0.105 | 0.224 | 0.492 |
| H5: 100 k bias + piezo | 0.5–13.5 | 0.705 | 0.466 | 0.039 | 0.242 | 0.180 | 0.394 |
| A0: 1 k bias, no piezo, charger | 0.5–8.5 | 0.930 | 0.562 | 0.091 | 0.153 | 0.254 | 0.652 |
| **A0c: 1 k bias, no piezo, battery** | 0.5–8.5 | 4.384 | **4.185** | **0.836** | **0.983** | 0.374 | 0.709 |
| **A0d: 1 k bias, no piezo, charger again** | 0.5–8.5 | 0.701 | **0.039** | 0.018 | **0.079** | 0.175 | 0.645 |
| G0: LM358 ×5, no piezo (output) | 0.5–8.5 | 0.604 | 0.167 | 0.019 | 0.068 | 0.157 | 0.521 |

![Noise sources](figures/fig06_noise_sources.png)
*Figure 6: Background spectra (left) and band levels (right, log scale; dotted line = 1 LSB).*

### Findings

1. **The hum does not come from the piezo or the high-impedance bias.** About 0.5 mV of 50 Hz was present even with a stiff 1 kΩ source (A0).
2. **The hum depends on grounding.** On battery it rose to 4.2 mV, with harmonics at 100–450 Hz inside the tap band. Back on the charger it fell to 0.04 mV. The earthed charger was reducing hum, not adding it: on battery, the Mac and Bela float and pick up the room's mains field. Hum also varied between the two charger runs (0.56 against 0.04 mV), so cable layout matters too.
3. **With good grounding, the tap-band background is ≈0.08 mV, at the converter.** That is close to the ≈0.10 mV measured with the piezo connected, so the piezo and bias add almost nothing, and gain before the converter can improve the margin.
4. **The converter is not limited by its step size:** its quantisation noise in the tap band is about 0.004 mV, far below 0.08 mV. The floor is converter, reference or ground noise.

**Requirement:** run the system **grounded (the Mac on its earthed charger)** and record the charger/cable setup in the method.

---

## 8. Stage 6: LM358 gain stage

**Date:** 3 Nov.

### Design

The textbook non-inverting stage with an AC-coupling capacitor wasn't an option (no capacitors). This design avoids it: the 1 kΩ/1 kΩ divider is used as a **stiff reference (Vref)**, the piezo is biased to Vref through 100 kΩ, and the gain resistor Rg returns to Vref instead of GND (schematic S3, §0).

- **Gain** = 1 + Rf / (Rg + R_ref), where R_ref = 500 Ω (the divider's source resistance) = 1 + 10 k / 2.5 k = **5.0 (14 dB)**.
- **Supply noise is not amplified.** Noise on the 3.3 V rail reaches the + and − inputs equally through Vref, so it passes through at a gain of 1 while the tap signal is multiplied by 5.
- **Output DC** sits at Vref (measured 1.733–1.735 V; the 8 mV offset is the LM358's input offset × 5).
- **Headroom:** on 5 V, the LM358 output swings from about 0 to 3.5 V. From 1.73 V that leaves about −1.7 / +1.8 V, enough for the loudest earlier tap (135 mV × 5 = 0.68 V).
- **Op-amp noise:** about 40 nV/√Hz, ≈1.3 µV over the tap band, ≈6 µV after gain. Negligible against the 80 µV floor.
- **Supply pin:** 5 V from **P9 pin 7 (SYS_5V)**. P9 pins 5/6 are only live when the board is powered from its barrel jack.

**Resistor choice** (values available in the kit):

| Rf / Rg | Gain (with 500 Ω) | Verdict |
|---|---|---|
| **10 k / 2 k** | **5.0** | **chosen** |
| 5 k / 1 k | 4.3 | acceptable |
| 100 k / 10 k | 10.5 | rejected: a firm tap of about 160 mV would hit the output limit |
| 1 k / 220 | 2.4 | rejected: too little gain |

### Test G0: stage on its own (no piezo)

Output at 1.735 V, not saturated. The tap-band background **didn't rise** (0.068 mV against 0.079 mV for A0d), even though anything at the input appears 5× larger at the output. **The op-amp and its input resistor add no measurable noise.**

### Wiring error: piezo on the wrong side of the 100 kΩ

![Miswired](figures/fig13_opamp_miswired.png)
*Figure 13: Loud taps with the piezo on the Vref side of the 100 kΩ. 5–8 mV instead of ≈400 mV.*

Loud taps at 250 mm measured **4.6–8.0 mV** (T7), against about 400 mV expected (77 mV × 5). That is **−35 dB**. With the piezo on the Vref node, the 500 Ω divider shorts the piezo signal. Whatever is left reaches both op-amp inputs equally and passes through at a gain of 1. **Lesson for the build notes:** the piezo's red lead must share a row with LM358 pin 3, with the 100 kΩ between that row and Vref.

### Loud taps, wiring fixed

![Loud and music](figures/fig14_opamp_loud_and_music.png)
*Figure 14: Loud taps at 250 mm (0–3 s), then no taps with music playing in the room (3.5–14 s).*

From `tables.md`, **T8** (σ = 0.324 mV):

| Window | Time (s) | Peak (mV) | Margin (dB) |
|---|---|---|---|
| loud 250 mm | 0.77 | 452.82 | 62.9 |
| loud 250 mm | 1.19 | 386.68 | 61.5 |
| loud 250 mm | 1.69 | 735.15 | 67.1 |
| loud 250 mm | 2.18 | 653.37 | 66.1 |
| loud 250 mm | 2.67 | 879.68 | 68.7 |
| music, no taps | 5.27 | 1.85 | 15.1 |
| music, no taps | 6.16 | 1.83 | 15.0 |
| music, no taps | 12.46 | 18.62 | **35.2 (false trigger)** |

- **No clipping.** Raw extremes were 0.83 V and 2.57 V (taps 390–910 mV raw), inside the 0–3.5 V output range. About **6 dB of headroom** remains: a tap roughly twice as hard as the hardest one would start to clip on the low side.

### Soft taps with gain: pass (4 of 5 at each distance)

![Soft taps with gain](figures/fig15_opamp_soft_taps.png)
*Figure 15: Soft taps through the gain stage: 250 mm (3.5–7.5 s), 30 mm (8.5–11.5 s). 18.5–25.5 s is not tapping (see §14).*

From `tables.md`, **T9** (σ = 0.186 mV):

| Window | Time (s) | Peak (mV) | Margin (dB) | ≥ 30 dB |
|---|---|---|---|---|
| soft 250 mm | 3.51 | 1.07 | 15.1 | (not counted; see note) |
| soft 250 mm | 3.91 | 13.80 | 37.4 | pass |
| soft 250 mm | 4.55 | 3.81 | 26.2 | fail |
| soft 250 mm | 5.24 | 13.22 | 37.0 | pass |
| soft 250 mm | 5.90 | 10.91 | 35.3 | pass |
| soft 250 mm | 6.58 | 35.60 | 45.6 | pass |
| soft 30 mm | 8.74 | 5.71 | 29.7 | fail (marginal) |
| soft 30 mm | 9.28 | 7.68 | 32.3 | pass |
| soft 30 mm | 9.90 | 17.03 | 39.2 | pass |
| soft 30 mm | 10.48 | 9.40 | 34.0 | pass |
| soft 30 mm | 11.10 | 66.75 | 51.1 | pass |

*Note: six events were detected in the 250 mm window against five taps made. The 15 dB event at 3.51 s is taken to be a small precursor or movement, not one of the five taps.*

![Margin comparison](figures/fig16_tap_margin_comparison.png)
*Figure 16: Margin of every detected event, by condition. The dashed line is the 30 dB pass mark. The soft 250 mm, LM358 ×5 group includes the 3.51 s event at 15 dB.*

### Measured improvement

| | No op-amp (T5) | LM358 ×5 (T9) |
|---|---|---|
| Soft 250 mm, margin of detected events | best 29.5 dB, median ≈19 dB (6 events, 4.98–12.28 s) | best 45.6 dB, **median 37.0 dB** (5 taps) |
| Soft 250 mm, passing 30 dB | 0 of 5 | **4 of 5** |
| Tap-band σ (output) | 0.123 mV | 0.186 mV |
| Tap-band σ, input-referred | 0.123 mV | 0.037 mV |

The gain is 14 dB, but the whole-file background at the output also rose by about 1.5× (3.6 dB): with the piezo connected, its own small noise and handling activity are amplified too. **The net measured improvement is ≈10 dB**, which is enough to bring soft taps over the line. The remaining failures were taps lighter than the rest (3.8 and 5.7 mV), which is variation in how hard the tap was, not the circuit.

**Decision:** the LM358 gain stage is **justified by measurement** and adopted.

---

## 9. Stage 7: two discs and crosstalk

**Date:** 3 Nov. **Circuit:** S3 built twice on one LM358: disc 1 on op-amp A (pins 3/2/1) to analog in 0, disc 2 on op-amp B (pins 5/6/7) to analog in 1. Discs are **250 mm apart** (centre to centre).
**Software:** the recorder now records analog in 0 and 1 together in one two-channel WAV, with both channels sampled in the same frame.
**Why crosstalk matters:** position comes from the *difference in arrival time* of a tap's vibration at each disc. If a tap on one disc also appears on the other disc's channel through the wiring, at the same instant, the timing difference is corrupted.

### Quiet baseline and a second ground fault

From `tables.md`, **T10** (mV RMS, shared Vref, no tapping):

| Run | Channel | 50 Hz | Tap band | 1–5 kHz |
|---|---|---|---|---|
| D1: both discs, disc 2 ground loose | in0 | 0.797 | 0.096 | 0.187 |
| | in1 | **2.749** | **0.646** | 1.134 |
| D2: discs disconnected (stages only) | in0 | 0.076 | 0.064 | 0.193 |
| | in1 | 0.191 | 0.109 | 0.886 |
| D3: both discs, disc 2 ground reseated | in0 | 0.940 | 0.081 | 0.205 |
| | in1 | 0.937 | 0.087 | 0.355 |

![Two-channel baseline](figures/fig18_two_channel_baseline.png)
*Figure 18: Disc 2's extra hum disappears with the discs disconnected (D2), and again after its ground wire was reseated (D3).*

- **D1:** disc 2's channel had 3.5× the hum and 6.7× the tap-band background of disc 1. The same signature as the earlier ground faults (§5).
- **D2:** with the discs disconnected, both stages were quiet, so op-amp B itself was fine. (D2 was recorded twice by accident, at almost the same moment; both copies agree.)
- **D3:** after reseating disc 2's ground wire, **both channels match** (tap band 0.081 and 0.087 mV).
- Op-amp B's channel has more **1–5 kHz** (0.36–0.93 mV, the 2.76 kHz board-interference tone and its multiples), probably picked up through its breadboard wiring. It's above the tap filter, so it doesn't affect detection.
- The **2.3 s periodic spike bursts now appear on both channels at the same instant** (figure 19). After filtering they are 15–25 dB above the background: below the 30 dB pass mark, but large enough to trigger a simple level threshold on both discs at once.

![Spike bursts](figures/fig19_spike_bursts_both_channels.png)
*Figure 19: D3, both discs quiet. Bursts of sharp spikes every ≈2.3 s, identical in time on both channels, so electrical, not vibration.*

### Crosstalk test

**Protocol:** still for 3 s; 5 loud taps about 10 mm from disc 1; 5 loud taps about 10 mm from disc 2.
**Analysis:** for each tap, find the onset on the tapped disc (first sample beyond 10× its pre-tap SD, on **unfiltered** data; see Appendix C). Then look at the other disc:
- **First 0.3 ms:** no vibration can reach a disc 240 mm away in this time (it would need more than 800 m/s), so anything here is electrical.
- **Copy gain:** the least-squares scale of the tapped disc's signal found in the other disc's first 1 ms, plus the correlation between them.
**Pass criterion:** no copy of the tap on the other channel, above its noise, before the vibration can arrive.
**Prediction for a shared Vref:** both stages return their Rg current into one 500 Ω node, so a tap on one disc moves the other stage's reference. Estimated about −20 dB, inverted.

#### X1: shared Vref (fail)

![Crosstalk, shared Vref](figures/fig20_crosstalk_shared_vref.png)
*Figure 20: Shared Vref. The untapped disc carries a flipped copy of the tapped one, about 1/7 the size, from the first sample. Dividing it by the copy gain (grey) reproduces the tapped signal.*

From `tables.md` (**T11**, X1 rows):
- **Copy gain:** −0.130 to −0.172 (**−15.3 to −17.8 dB**), inverted, correlation −0.78 to −0.96, consistent across all 10 taps. The prediction (inverted, about −20 dB) is confirmed.
- **In the first 0.3 ms:** the other disc already showed 7.5–17.8 mV, about 6–15× its pre-tap noise.
- **Effect on timing:** a threshold detector on the other disc triggered 0.07–0.8 ms after the tapped disc, from crosstalk alone, long before the real vibration. **Fail.**

Subtracting the measured copy shows the real vibration underneath (figure 21). The other disc is flat until **≈1.5–2 ms**, so the wave travels at about **120–160 m/s** over 0.24 m. That matches a bending-wave estimate for 6 mm MDF (about 90–160 m/s for 300 Hz – 1 kHz).

![Arrival after crosstalk removed](figures/fig21_arrival_after_crosstalk_removed.png)
*Figure 21: Shared Vref with the copy removed (green): the real vibration reaches the other disc ≈1.5–2 ms after the tap.*

#### X2: separate Vrefs (pass)

Disc 2 was given its own 1 kΩ/1 kΩ divider (S4) and the link between the two Vrefs removed. Vref2 settled at 1.744 V against Vref1's 1.734 V; that difference is the resistor tolerance and doesn't matter.

![Crosstalk, separate Vrefs](figures/fig22_crosstalk_separate_vref.png)
*Figure 22: Separate Vrefs. No copy: the untapped disc stays near flat until the vibration reaches it.*

| Measure | X1 shared Vref | X2 separate Vrefs |
|---|---|---|
| Copy gain, first 1 ms | −0.13 to −0.17 (−15 to −18 dB) | −0.05 to +0.04 (**−26 to −47 dB, median ≈ −39 dB**) |
| Correlation with the tapped signal | −0.78 to −0.96 | −0.42 to +0.35 (not a copy) |
| Other disc, first 0.3 ms | 7.5–17.8 mV (6–15× noise) | **1.6–4.0 mV (1.2–2.9× noise: noise)** |

- In the first 0.3 ms the other disc is indistinguishable from its own noise, and there's no consistent copy of the tap. The X2 copy-gain figures are an **upper bound set by the noise**: electrical crosstalk is at least ≈25–45 dB lower than with a shared Vref, and below what this measurement can resolve. **Pass.**

### Findings that affect position sensing

1. **Arrival time measured by a simple threshold depends on how hard the tap is.** With separate Vrefs, threshold-detected delays at the far disc ranged from **3.6 ms (soft) down to 0.5 ms (hardest)** (T12, figure 23). In a thin plate, bending waves are dispersive: higher frequencies travel faster. A loud tap puts enough high-frequency energy into the fast leading edge to cross the threshold early; a quieter tap only crosses it when the slower, larger part arrives. Up to ±1.5 ms of error is about ±200 mm of position, so **a fixed level threshold is not a usable arrival-time method.** The method needs to be independent of tap strength, for example matching the waveform shape between the two discs, or a fixed frequency band, set against known positions.
2. **The hardest taps clip.** Disc 1's output bottomed out at **0.374 V** (several samples at the same value) on the two hardest taps. The LM358 output can't get closer to 0 V while sinking current through Rf and the output resistor, so the real headroom below the bias is about **1.36 V**, not the 1.7 V estimated in §8. Clipping happens at the peak, after the onset, so it affects amplitude, not the first arrival.
3. **The wave speed is in the expected range** (≈120–160 m/s for the main part of the wave). At 44.1 kHz one sample is about 3–4 mm of travel, so the timing resolution is ample once the arrival-time method is sorted out.

![Delay vs tap strength](figures/fig23_threshold_delay_vs_tap_strength.png)
*Figure 23: Threshold-detected arrival time at the far disc against how hard the tap was. Harder taps are detected earlier.*

---

## 10. Stage 8: calibration and arrival-time methods

**Date:** 3 Nov. **Goal (proof of concept):** show where a tap is on the line between the two discs. **Circuit:** S4, unchanged throughout.
**Approach:** record taps at known positions, then compare ways of turning the two signals into a position offline before building anything live.

### Calibration protocol

- **Positions:** 5 marks on the straight line between the disc centres, at **25, 75, 125, 175 and 225 mm** from disc 1 (disc 2 is at 250 mm).
- **Per mark:** one 25 s run: still for 3 s, then **5 soft taps followed by 5 loud taps**, about 1 s apart. Both strengths are included because a usable method must not depend on how hard the tap is (§9).
- **Analysis:** the first 10 events in each run are the protocol taps. Later small events (1–2 per run, 5–15 mV, all after the last tap) are marked as extras and excluded.

| Mark | Recording | Protocol taps | Extras | Figure |
|---|---|---|---|---|
| 25 mm | `piezo-20261103-015418` | 10 | 1 | `figures/fig_cal_025mm.png` |
| 75 mm | `piezo-20261103-015746` | 10 | 2 | `figures/fig_cal_075mm.png` |
| 125 mm | `piezo-20261103-015918` | 10 | 0 | `figures/fig_cal_125mm.png` |
| 175 mm | `piezo-20261103-020042` | 10 | 1 | `figures/fig_cal_175mm.png` |
| 225 mm | `piezo-20261103-020221` | 10 | 2 | `figures/fig_cal_225mm.png` |

Per-tap peaks, margins and threshold onsets for each run are in `tables.md` ("Cal … mm").

![Calibration 125 mm](figures/fig_cal_125mm.png)
*Figure: the midpoint run. Top: the whole run, taps numbered. Bottom: softest and loudest taps. At the midpoint both discs' main waves line up in time, as expected.*

![Calibration 225 mm](figures/fig_cal_225mm.png)
*Figure: 25 mm from disc 2. Disc 2 leads by about 3 ms on every tap. It is still the smaller signal, which shows its lower sensitivity.*

### Observations from the calibration runs

1. **The ordering is right at every mark:** disc 1 leads at 25 and 75 mm, both line up at 125 mm, and disc 2 leads at 175 and 225 mm.
2. **The discs are not equally sensitive.** Disc 1's signal is **1.9–3.4× larger** than disc 2's at every mark, including 25 mm from disc 2 (T13, bottom row). Distance changes the size little (§6), so this is a sensitivity difference, most likely mounting/coupling. It biases any method based on signal level.
3. **Electrical spike bursts** sometimes land on top of soft taps (visible in the 25, 75 and 175 mm close-ups).

### Methods compared

| Method | What it does |
|---|---|
| Threshold | First raw sample beyond 10× the pre-tap SD on each disc (as in §9) |
| Cross-correlation | Slides disc 2's tap-band signal against disc 1's and takes the lag where they match best |
| GCC-PHAT | Cross-correlation with the spectrum whitened, so every frequency in the band counts equally (a standard time-delay estimator) |
| Envelope cross-correlation | Cross-correlation of the two signals' amplitude envelopes, ignoring individual wave cycles |
| Template matching | Compares a tap's two-channel signature with every stored calibration tap and takes the best-matching mark |

Cross-correlation settings: 60 Hz – 1 kHz band, window from 5 ms before to 15 ms after the tap start, lags limited to **±3 ms** (the physical maximum is about ±2.5 ms). A first trial with ±6 ms let the correlation lock onto the wrong wave cycle (Appendix C).

**Position from time difference:** fit position = a + b·Δt. Tested **leave-one-position-out**: each mark is predicted from a fit to the other four, so the error reflects positions the fit hasn't seen. **Pass criterion (set before testing): every tap within ±20 mm.**

![Methods vs position](figures/fig24_arrival_methods_vs_position.png)
*Figure 24: Measured time difference against true position for every tap, by method. The dashed line is the ideal for a single wave speed of 140 m/s.*

From `tables.md`, **T13** (Δt = t(disc 2) − t(disc 1), ms, mean ± SD, soft / loud):

| Method | 25 mm | 75 mm | 125 mm | 175 mm | 225 mm |
|---|---|---|---|---|---|
| Threshold | — / +2.13 ± 1.05 | +3.75 ± 0.66 / +0.19 ± 0.02 | +4.93 ± 2.10 / −0.66 ± 0.33 | +3.80 ± 2.20 / −1.29 ± 0.18 | −3.16 ± 0.31 / −2.84 ± 0.17 |
| Cross-correlation | +2.24 ± 0.26 / +1.87 ± 0.38 | +0.31 ± 0.58 / +0.88 ± 0.35 | +0.82 ± 0.30 / +0.01 ± 0.02 | −1.99 ± 0.64 / −2.92 ± 0.15 | −2.66 ± 0.47 / −2.99 ± 0.00 |
| GCC-PHAT | +1.79 ± 0.06 / +0.09 ± 0.04 | +0.04 ± 0.07 / +0.01 ± 0.05 | −0.12 ± 0.09 / −0.00 ± 0.03 | −1.33 ± 0.25 / −0.08 ± 1.47 | −1.09 ± 0.49 / −1.90 ± 0.97 |
| Envelope cross-correlation | +2.02 ± 0.50 / +0.08 ± 0.17 | −0.00 ± 0.00 / +0.00 ± 0.00 | +0.35 ± 0.30 / −0.24 ± 0.31 | −0.88 ± 0.49 / +0.16 ± 0.14 | −1.48 ± 0.97 / +0.21 ± 0.10 |
| *Ideal at 140 m/s* | *+1.43* | *+0.71* | *0* | *−0.71* | *−1.43* |

From `tables.md`, **T14** (straight-line fit, leave-one-position-out):

| Method | RMS error (mm) | Max error (mm) | Within ±20 mm |
|---|---|---|---|
| Threshold | 79.4 | 135 | 4/40 (10 soft taps not detected) |
| Cross-correlation | **37.1** | 69 | 9/50 |
| GCC-PHAT | 63.5 | 205 | 14/50 |
| Envelope cross-correlation | 72.3 | 135 | 9/50 |

From `tables.md`, **T15** (template matching, leave one tap out):

| Templates allowed | Correct mark |
|---|---|
| All other taps | **45/50** |
| Soft taps matched against loud templates only | 10/25 |
| Loud taps matched against soft templates only | 14/25 |

![Template matching](figures/fig25_template_matching_confusion.png)
*Figure 25: Template matching, true mark against matched mark. 45 of 50 on the diagonal.*

### Findings

1. **No time-difference method passes the ±20 mm criterion.** The best, cross-correlation, has an RMS error of 37 mm. Its ordering is right everywhere, but the relation to position isn't a straight line: the time differences are too large near disc 2 (−2.7 to −3.0 ms at 175–225 mm, at the ±3 ms limit, where geometry allows about ±1.5 ms) and too small between 75 and 125 mm. Soft and loud taps at the same mark differ by up to 0.9 ms.
2. **The likely causes are physical,** and fixable or partly fixable:
   - **Dispersion:** the wave changes shape as it travels, so the two discs see different waveforms, and correlation matches dominant cycles rather than true arrival.
   - **Echoes:** within 15 ms the wave travels about 2 m, so the window includes reflections from the board's edges.
   - **Sensor mismatch:** disc 2 is 2–3× less sensitive, so the two discs' waveforms differ further.
3. **GCC-PHAT and envelope cross-correlation put most loud taps near 0 ms wherever they were.** That points to a small zero-delay component common to both channels on loud taps, which these methods weight heavily. It is below what the crosstalk test could resolve (§9). Open question.
4. **Template matching identifies the right 50 mm mark 90 % of the time** (45/50), but only when templates of both strengths are stored. Soft and loud taps at the same mark have different signatures (10/25 and 14/25 across strengths). It can only report calibrated positions, not points in between.

### Sensor match check (after stage 8)

**Question:** is disc 2's lower sensitivity a mounting problem that re-taping fixes, and does it follow the disc or the circuit channel?
**Mounting:** both discs plain (brass) face down, whole face on the board, held with electrical tape over the top (test mounting, not permanent). Identical 30 mm discs.
**Protocol:** 5 normal taps at the 125 mm mark. Pass criteria set beforehand: amplitude ratio 0.7–1.4, shape correlation > 0.9.

From `tables.md`, **T16**:

| Run | Ratio in0 / in1, median (range) | Shape correlation, median (range) |
|---|---|---|
| C125: original taping | 2.45 (2.15–3.34): fail | 0.95 (0.84–0.98): pass |
| M1: both discs re-taped | 3.86 (1.45–4.34): fail | 0.94 (0.92–0.97): pass |
| M2: disc leads swapped at the circuit | **0.41** (0.38–0.48): fail | 0.93 (0.93–0.94): pass |
| M3: disc 2 lead reseated, channels back to normal | 2.31 (2.06–2.74): fail | 0.96 (0.94–0.97): pass |

![Sensor match](figures/fig26_sensor_match.png)
*Figure 26: Amplitude ratio and shape correlation at the midpoint for the four runs.*

1. **Re-taping did not equalise the discs** (ratio 2.45 → 3.86).
2. **The difference follows the disc, not the channel.** With the leads swapped, in0 / in1 became 0.41, which is disc 1 ÷ disc 2 = 2.4 again. The two circuit channels are matched, so **disc 1 (or its spot on the board) is about 2.4× more sensitive than disc 2.**
3. **The shapes match** (correlation 0.93–0.95 in every run), so the mismatch acts like a gain factor. It doesn't change the waveform, so it is unlikely to explain the non-linear timing in §10. Cross-correlation and template matching ignore a gain difference.
4. In M1 the ratio fell as taps got harder (raw peaks 2.6 → 1.4 over five taps), which suggested an uneven contact. It didn't recur: in M2 and M3 the ratio was steady (M3 raw peaks 2.13–2.34).
6. **Reseating disc 2's lead (M3) made no difference** (2.31). Across C125, M2 and M3 the gap is a steady **≈2.3–2.4×** that follows disc 1 / disc 2. The remaining question is whether it belongs to the disc itself or to its spot on the board; swapping the discs' positions would tell.
5. After the swap the bias readings moved slightly (in0 1.729 V, in1 1.723 V, from 1.734 / 1.747 V) because wires were moved. This has no effect on the measurement.

**Status:** no decision yet on the live method. Options and the test for each are in §16.

---

## 11. Stage 9: template-matching locator (first table)

**Date:** 3 Nov. **Circuit:** S4 (two discs, separate Vrefs, ×5 each). **Goal:** a live display of where a tap is on the line between the discs.
**Choice of method:** template matching, the only method that met the accuracy target in §10 (45/50 marks).

### Algorithm (identical in Python and on the Bela)

Written once as a reference (`tools/tap_locator_ref.py`) and once in C++ (`projects/tap-locator/locator.h`). On the same recording the two give identical triggers, marks and scores, and positions within 0.005 mm.

1. **Band-pass** 60 Hz – 1 kHz per channel: 4th-order Butterworth high-pass and low-pass, causal (it runs live).
2. **Trigger** when the two channels' filtered levels, each divided by its running noise estimate, add up to more than 15. Then wait 0.35 s before the next trigger.
3. **Window:** 10 ms before to 20 ms after the trigger, both channels, every 4th sample kept.
4. **Match** against every calibration tap: normalised correlation of the two-channel window, both channels shifted together (lags ±2 ms), so the timing difference between the discs is part of the match.
5. **Confidence:** a best score below **0.8** is shown as "not sure". Genuine taps scored 0.87–1.0; stray electrical events scored 0.42–0.65.
6. **Position (interpolation):** for the best mark and its two neighbours, measure how much later disc 2's signal is than in that mark's best template (d, decimated samples). d changes steadily with position (about 5.7 samples per 25 mm), so a straight line through the three points gives the position where d = 0.

The live app detects taps in the audio loop, matches them in a background task (no tap dropped in any run), prints each result, and sends it to a p5.js page served by the Bela (`/gui/?project=tap-locator`).

### First calibration: loose contact on disc 2

A first set of 9 calibration runs was spoiled by **a loose contact on disc 2's channel**: its resting level jumped during loud taps (up to 181 mV) and stayed shifted. Disc 1 never moved more than 2 mV. After disc 2's connections were reseated, a stability test with 10 loud taps moved it by 0.4 mV (pass mark < 5 mV), and all 9 marks were re-recorded.

From `tables.md`, **T17** (extract):

| Set | Disc 2 resting-level spread per run (mV) |
|---|---|
| Before fix, 25 → 225 mm | 2.2, 7.3, 15.5, 16.8, 60.3, 64.6, 181.5, 30.4, 61.4 |
| Stability test after fix | 2.4 |
| Re-recorded set, 25 → 225 mm | 2.3–3.4 (all pass) |

![Loose contact](figures/fig27_disc2_loose_contact.png)
*Figure 27: Disc 2's resting-level spread in each calibration run, before and after the fix.*

The fix also changed the balance between the discs (disc 1 ÷ disc 2 at 125 mm: 1.42 before, 1.83 after), so none of the earlier runs could be kept as templates.

### Offline results (re-recorded set, 88 taps, 9 marks)

Pass criteria set in advance: ≥ 85% on the exact mark, 100% within one mark; for interpolation, ≥ 85% within ±12.5 mm and RMS ≤ 12.5 mm at unseen positions.

| Method (taps the app would show) | Every tap (leave one out) | Unseen positions (whole mark left out) | Taps at 125 mm |
|---|---|---|---|
| Best mark only | 84/87 exact mark; 87/87 within one mark; RMS 19 mm | RMS 32 mm, 0% within ±12.5 mm | one shown at 150 |
| Score-weighted average of marks | RMS 16–18 mm | RMS 24–29 mm | — |
| **Relative-lag line fit (adopted)** | **RMS 5.3 mm, 86/87 within ±12.5 mm** | **RMS 8.5 mm, 60/69 within ±12.5 mm, worst 20 mm** | 124–131 mm |

Generated with `python3 tools/tap_locator_ref.py test …` (Appendix B). One of the 88 taps was a bad capture (score 0.64) and was correctly rejected.

### Live use

- **First live run (before interpolation):** 52 taps in 120 s; 24 shown, 28 "not sure" (scores 0.34–0.80). The true positions weren't logged, so this is not an accuracy result. The user observed that **taps at the centre were shown as 100 or 150 mm**, which led to the interpolation.
- **After interpolation:** demonstrated live to others. Reported to work "pretty much exactly as intended". Qualitative only.
- **Browser display:** it needs the program running and the address `http://192.168.7.2/gui/?project=tap-locator`. It worked in the user's browser; in the agent's built-in browser the data link (WebSocket on port 5555) never connected, although the port was listening. Unresolved, but it doesn't affect the system.

---

## 12. Stage 10: new table, circuit upgrade and recalibration

**Date:** 3 Nov (afternoon). The board was moved to a **different table** (same MDF board and discs), and the locator became "all over the place".

### Health check on the new table

Protocol: still for 5 s, then 5 taps at 125 mm. From `tables.md`, **T18** (extract):

| Run | Bias in0 / in1 | 50 Hz hum | Tap-band background | Shape match |
|---|---|---|---|---|
| Old table (reference) | 1732 / 1720 mV | 1.06 / 1.19 mV | 0.10 / 0.14 mV | 0.94 |
| New table | 1732 / 1721 mV | **9.33 / 8.47 mV** | **2.08 / 1.86 mV** | **0.47** |
| New table, other laptop's charger moved away | 1732 / 1723 mV | 7.00 / 6.52 mV | 1.55 / 1.40 mV | 0.75 |

![New table hum](figures/fig28_new_table_hum.png)
*Figure 28: 50 Hz hum per run (rows of T18).*

- **The circuit survived the move:** the biases are unchanged and there's no loose contact (disc 2's resting level shifted 0.5 mV).
- **Hum is 5–9× higher, equal on both channels:** the grounding/environment signature (§7). Moving another laptop's charger away removed about a quarter of it. The Mac was on its charger throughout.
- **The hum is not the main reason the locator failed:** taps on the new table were still **30–47 dB above the background** (53–72 dB on the old table), too far above it to turn a 0.94 shape match into 0.47. The likely main cause is that **the board is supported differently**, which changes how it vibrates, so the old templates no longer fit.

### Software hum subtraction (tested offline, rejected)

**Idea:** hum repeats exactly every 20 ms, so keep a running average of the last 20 ms cycle (per sample, updated only between taps) and subtract it before the band-pass. This would remove the hum's harmonics, which the 60 Hz high-pass can't.

| Recording | Tap-band background | False triggers | Shape match at real taps |
|---|---|---|---|
| New table, charger nearby | 4.6 → 1.2 mV | 0 → 0 | 0.47 → 0.47 |
| New table, charger moved | 3.6 → 0.9 mV | 0 → 3 | 0.71 → 0.79 |
| Old table (clean) | 0.46 → 0.13 mV | 0 → **25** (2/10 real taps found) | 0.79 → 0.79 |

(Background levels here are measured with the app's own causal filter, so they don't compare directly with T18.)

- **Fail.** It reduces the background about 4× but creates false triggers, and doesn't make the two discs' signals more alike.
- **Cause of the false triggers:** mains here measured **50.08 Hz**, not 50.000. A frozen 20 ms copy drifts out of step during the 0.35 s pause after each tap and leaves a residue that re-triggers, which at first made it trigger exactly every 0.35 s.

### Circuit upgrade S5

The parts available were 100 nF and 10 nF capacitors and 1N4148 diodes. None of them can filter 50 Hz (that would need about 10 µF), so the upgrade targets reliability and high-frequency noise:

| Upgrade | Parts | Reason |
|---|---|---|
| Supply decoupling | 100 nF, LM358 pin 8 to GND | Standard practice |
| Reference decoupling | 100 nF, each Vref to GND | Stiffer references (crosstalk history, §9) |
| Output low-pass | 10 nF from each analog input to GND, after the 10 kΩ (≈1.6 kHz) | Board interference at 2.7–17 kHz; anti-aliasing |
| Input clamps | 1N4148 from each + input to 5 V and to GND | Input protection (open since §4) |

**Deviation from protocol:** all four were fitted at once instead of one per test, so the effect of each can't be separated.

- **First attempt failed (T18):** op-amp B's output was stuck at **3.38 V** (saturated high), and disc 1's taps didn't reach op-amp A. These were wiring errors, corrected on the breadboard.
- **After the fix:** biases normal, taps the same size as before, **1–5 kHz noise −8 dB** on both channels, **5–22 kHz on in0 0.92 → 0.17 mV**. The hum appeared to double.
- **Diode test (in / out / in again, quiet, 10 s each):** 50 Hz on in0 4.8 / 3.1 / 10.0 mV; on in1 7.4 / 11.7 / 12.2 mV. With the diodes out, hum fell on one channel and rose on the other, and the same circuit varied from 4.8 to 10.0 mV within 6 minutes. **No evidence that the diodes add hum, so they stay.** A small effect can't be ruled out against drift this large.

### Clipping and the channel 1 gain change

On the new table, firm taps 25 mm from disc 1 drove op-amp A to both rails (0.375 and 3.65 V; 31–103 samples per tap at the rails), even when tapping more gently. **Channel 1's Rf was changed from 10 kΩ to 5 kΩ (gain 5.0 → 3.0).**
- **Clipping:** rail samples per firm tap fell from 31–103 to 0–35. What remains is brief and about 13 ms after the onset, so the timing information at the start of the tap is clean.
- **Balance:** disc 1 is ≈2× more sensitive than disc 2 (§10), and gains of 3 and 5 roughly offset that.
- **Signal-to-noise:** unchanged in principle, because the hum enters before the op-amp and scales down with the taps.

### Recalibration on the new table (S5, gains 3 / 5)

Recordings `174201` (25 mm) to `174846` (225 mm), same protocol (5 soft, 5 firm). Two first attempts at 25 mm (`173847`, `174020`) clipped and are kept only as evidence.
- **The app's detector found all 10 taps at 25–125 mm, but only 7, 5, 5 and 5 at 150, 175, 200 and 225 mm:** soft taps near disc 2 were below its hum-raised threshold. Live use behaves the same way, so the templates were built from the taps the detector actually finds (72 taps). Events after the protocol taps (50 mm at 17.1 s; 175 mm at 17.7 and 18.4 s) were excluded.

**Offline results (72 taps):**

| | Within ±12.5 mm | RMS | Criterion |
|---|---|---|---|
| All taps, leave one out | 58/72 (81%) | 12.2 mm | ≥ 85%: **fail** |
| Firm taps | 41/45 (91%) | 6.8 mm | pass |
| Soft taps | 17/27 (63%) | 17.8 mm | fail |
| Unseen positions | 25/48 | 18.1 mm | ≤ 12.5 mm: **fail** |
| Firm taps, firm templates only | 42/45 (93%) | 6.7 mm | pass |

A stricter confidence cut-off doesn't help: the misplaced soft taps still score above 0.95.

### Live run, new table (30 s, firm taps; positions not logged)

| Region | Taps | Match score | Display |
|---|---|---|---|
| Disc 1 half (shown at 50–128 mm) | 7 | 0.94–1.00 | all confident |
| Disc 2 half (shown at 175–225 mm) | 10 | 0.53–0.74 | all "not sure" |
| Near disc 1 (shown at 33 mm) | 1 | 0.63 | "not sure" |

The user's observation matches: **it works as intended, but less consistently on disc 2's side.** That half has the thinnest calibration (5–7 firm templates per mark, recorded with gentle taps) and the higher hum.

### Findings

1. **Calibration only holds for the setup it was recorded on.** Moving the same board to another table invalidated the templates. Any move of the board or change to the circuit needs a health check and recalibration.
2. **Mains hum depends on the location and varies from minute to minute** (3–12 mV on the new table). It limits soft taps and positions between marks, and it can't be removed in software by subtracting a fixed 50 Hz pattern.
3. **The S5 upgrade works as intended for high-frequency noise** and doesn't affect taps, but it can't address 50 Hz.
4. **Wiring errors stood out immediately in the health check** (a bias off by 1.6 V, missing taps). A short health check after every hardware change catches them before calibration.

---

## 13. Stage 11: back home, and a first test of active sensing

**Date:** 6 Dec. The setup was moved home and the breadboard partly rebuilt from the full schematic.

![S6 full circuit](schematics/s6_full_two_disc.svg)
*Schematic S6: the complete two-channel circuit (S5 on both channels), drawn for the rebuild.*

### Health check at home

`piezo-20261206-131823`: still for 5 s, then taps at 125 mm.

| | Old table | Second table | **Home** |
|---|---|---|---|
| 50 Hz hum (in0 / in1) | 1.06 / 1.21 mV | 10.2 / 12.2 mV | **1.19 / 1.60 mV** |
| Tap-band background | 0.10 / 0.14 mV | 3.5 / 4.0 mV | **0.13 / 0.13 mV** |
| Shape match | 0.93 | 0.69 | **0.96** |
| Bias in0 / in1 | 1.732 / 1.720 V | 1.730 / 1.718 V | **1.697 / 1.675 V** (drifting ≈20 mV together) |

The noise is back to first-table levels. **Bias fails the ±10 mV mark**: both channels are 35–45 mV low and drift together, which points to the 3.3 V supply at this location (one channel shifting on its own would mean a contact). Not yet confirmed with a meter. The filters remove it, so it doesn't affect signals.

### Active sensing: idea and setup

**Idea:** instead of listening for taps, drive one disc with a known signal and measure how the board carries it to the other. A finger resting on the board should change that response, so a still touch could be sensed, not just a tap.
- **Transmitter:** disc 2, taken off its gain stage and driven from Bela's audio output through 100 Ω.
- **Receiver:** disc 1 on channel 1 (S5, gain 3), unchanged.
- **Signal:** a repeating frequency sweep, recorded alongside both inputs in one 3-channel WAV (`projects/active-sense`).
- **Analysis:** for each sweep, received ÷ sent = the board's response (`tools/active_sense.py`). The average over many sweeps gives the link's strength, single-sweep SNR and impulse response (`tools/active_characterise.py`).

### Characterising the link (one change per run)

From `tables.md`, **T19** (response dB / single-sweep SNR dB, untouched):

| Run | 1–2 kHz | 2–4 kHz | 6–15 kHz | No-delay energy | Later energy |
|---|---|---|---|---|---|
| A1: 200 Hz–1.4 kHz, out L, amplitude 0.5 | −3.6 / −2.7 | — | — | — | — |
| A2: 200 Hz–15 kHz, out L, 0.9 | −5.2 / −5.6 | 2.0 / 0.7 | 2.6 / 2.2 | **−1.1** | −8.0 |
| A3: control, transmitter disc disconnected | −18.9 / −17.1 | −17.6 / −15.4 | −11.8 / −12.8 | −19.1 | −30.9 |
| A4: 200 Hz–15 kHz, **bridged** L/−R, 0.9 | −6.1 / −6.0 | **5.1 / 8.3** | −12.0 / −14.6 | **−26.0** | **−3.9** |

![Active link](figures/fig29_active_link.png)
*Figure 29: Link response and impulse response for A2, A3 and A4.*

1. **A1 (200 Hz–1.4 kHz) failed:** a single sweep arrived only ≈3 dB above the background. A piezo disc is a very poor transmitter far below its resonance.
2. **A2 (wide sweep):** the link is stronger above ≈2 kHz, but most of what arrives is **at the 1.27 ms output-to-input delay** of the Bela itself: no travel time, so electrical.
3. **A3 (control):** with the transmitter disc disconnected, everything above 1 kHz drops 14–20 dB, so the signal needs the disc. The leakage that remains defines the system delay (1.27 ms).
4. **A4 (bridged):** the disc is driven from both outputs in opposite phase. The no-delay part falls to −22 to −34 dB, so **the electrical coupling cancels**. The vibration part rises 2–4 dB (6 dB expected). The useful band is **2–5 kHz** (disc resonance region), with single-sweep SNR 4–8 dB there. The earlier 6–15 kHz "response" disappears, so it was electrical.

### Touch test (2–5 kHz, 100 ms sweeps 4×/s, bridged)

`active-20261206-134142`: untouched / press and hold 75 mm / untouched / press 175 mm / untouched / press 75 mm. From `tables.md`, **T20**:

| Segment | Jitter between sweeps | Change vs previous segment | Level change |
|---|---|---|---|
| Untouched 0.5–8 s | 1.54 dB | — | — |
| Press 75 mm | 1.47 dB | 0.69 dB | −0.42 dB |
| Untouched | 1.51 dB | 0.53 dB | +0.01 dB |
| Press 175 mm | 0.92 dB | **8.19 dB** | **+7.81 dB** |
| Untouched | 0.83 dB | 0.88 dB | +0.70 dB |
| Press 75 mm | 0.90 dB | 0.85 dB | −0.50 dB |

![Active touch test](figures/fig30_active_touch_test.png)
*Figure 30: Mean response per sweep over time, and per segment.*

- **Pass criteria (set before):** press change ≥ 5× the untouched spread; 75 vs 175 mm ≥ 90% correct. **Both fail.** Per-sweep classification: 65/122.
- **A press at 75 mm does change the response, consistently** (−0.4 and −0.5 dB, both times in the same direction), but that's below one sweep's jitter (0.9–1.5 dB). Averaging ≈20 sweeps (5 s) would make it detectable; one sweep can't.
- **At 19.75 s the whole response jumped +7.8 dB and stayed,** including after the press at 175 mm was released. That is a lasting change in how the transmitter (or receiver) couples to the board. The most likely cause is the hand pressing near disc 2 and reseating it under its electrical tape. The jitter also dropped (1.5 → 0.9 dB) as the signal got stronger.

### Findings

1. **Active sensing works as a link**: a vibration path from disc 2 to disc 1 at 2–5 kHz is clearly measurable once the electrical coupling is cancelled with bridged drive.
2. **The touch effect is small**: about 0.5 dB for a firm finger press at 75 mm, near the limit with single sweeps.
3. **The tape mounting is the weak point**: one disc's coupling changed by ≈8 dB during a test, far more than a touch. Active sensing needs both discs firmly and permanently bonded to the board.
4. **More drive is needed**: single-sweep SNR 4–8 dB at best; the target is ≥ 20 dB.

---

## 13a. Camera ground truth for tap positions (live labels validated on the board, 7 Dec)

*7 Dec. Built and tested offline on synthetic video, then validated live on the board (TC2, one guided round). No Bela recording was made at the same time.*

**Why.** Training and testing the locator on a 2-D board needs the true position of every tap,
including taps between grid marks and swipes. Writing positions down by hand doesn't scale and
can't follow a swipe. Tool: `tools/camlabel/` (instructions and protocol in its `README.md`).

**Design (agreed with the user).**
- **Camera:** a phone on a stand that doesn't touch the board, on the far side, looking back at
  the fingertip at about 45°. From directly above, the hand hides the fingertip.
- **Fingertip:** the user taps with a finger, not a stylus. A ~1 cm band of bright green tape sits
  behind the fingertip, off the pad. The tool finds the band by colour (HSV range clicked on the
  band) and takes the lower edge of the band as the contact point.
- **Pixels → mm:** a homography from the four board corners, clicked once per video. Valid
  because the fingertip touches the board plane. Nothing is stuck on the board (the discs are on
  top, and the user preferred to leave the board as it is).
- **Sync:** the video's own audio. Each tap is a click. Click onsets (high-pass > 1 kHz, 1 ms
  envelope, > 12σ) are matched to the piezo events (60 Hz–1 kHz band-pass, ≥ 20 mV, largest within
  ±0.25 s, as in §2) by an exhaustive search over offsets. Then t_wav = offset + slope·t_video is
  fitted by least squares, and the residual is reported. Each run starts and ends with an uneven
  3-tap pattern.
- **Tap label:** frames from half a frame before contact to one frame after. The frame where the
  band is lowest in the image (finger on the board) gives the position. Piezo events with no
  click are flagged `no_video_tap` (likely shared bursts). Output: one CSV per recording.
- **Swipes:** fingertip in every frame, put on the WAV clock. Contact comes from the piezo
  envelope (friction keeps the tap band above 8 mV).

**Test on synthetic data (setup).** `tools/camlabel/synth.py` renders a 960×540, 30 fps video
of the board seen at an angle, with the far edge at ≈1 px/mm. A finger with a green band taps 3×
at each of 9 points (±100 mm) after a sync pattern, plus one swipe in a second video. It writes
the video's audio track (clicks, noise, a voice-like tone) and a 4-channel piezo WAV on a clock
offset by 2.47 s with +60 ppm drift. The WAV also holds a silent "shared burst" (2:1:1:2 across
channels) and the audio an extra click with no tap. These are the controls for the flags.

**Protocol and pass criteria (stated before running):** offset within 10 ms, drift within 20 ppm,
sync residual < 5 ms; every tap `ok`, the burst `no_video_tap`; position error raw RMS < 6 mm,
< 2 mm after removing the constant bias (2-fold); swipe path RMS < 1.5 mm after removing the mean
offset, with ≥ 90 % of swipe frames marked in contact. `python3 -m unittest tools/camlabel/test_camlabel.py`
checks all of these (12 tests, all pass). The table and figure come from `make_figures.py camera`.

**Results.** From `tables.md`, **TC1**:

| Quantity | True | Recovered |
|---|---|---|
| Clock offset | 2.470 s | 2.4753 s (+5 ms: the piezo peak lags contact) |
| Clock drift | +60 ppm | +50 ppm |
| Sync residual RMS / max | — | 0.4 / 0.6 ms |
| Flags | 30 taps, 1 silent burst, 1 extra click | 30 `ok`, burst `no_video_tap`, extra click unmatched |
| Position error raw RMS / max | 0 | 4.2 / 5.4 mm |
| Bias (dx, dy) | — | −0.2, +4.1 mm |
| Bias-corrected RMS / max (2-fold) | 0 | 1.2 / 2.2 mm |

![Camera synthetic check](figures/fig_cam1_synthetic_check.png)
*Figure C1: Synthetic camera view with the board outline from the four corner points (red) and the tap labels (magenta); right: label errors, raw and bias-corrected.*

**Findings.**
1. The pipeline works end to end on synthetic data. It recovers the clock offset and drift,
   labels every tap, and separates a silent burst from taps. Synthetic data only tests the
   software, not real conditions.
2. The main error is a **bias**: the band sits a few mm above the board, so its image lands
   beyond the contact point. It depends on the row (≈3 mm near the camera, ≈5 mm far). A constant
   correction from half the points leaves 1.2 mm RMS. On the real board, finger angle and pad
   size add to this, so the real error is unknown until the validation run.
3. Sync uses the piezo peak, which lags contact by ≈5 ms here. Swipe frames therefore sit ≈5 ms
   late on the WAV clock (< 1 mm at 100 mm/s).
4. **Click test by the user (7 Dec).** On the synthetic video, the user clicked the four outer grid marks rather than the board corners. The clicks were within ≈2 mm, but scored as corners they shrank the board (68 mm RMS, fail). Scored as grid marks they pass: 1.7 mm RMS, max 3.8 mm after bias correction. `setup` now takes a named reference (`--ref`) and numbers each click in the window title. The default became `--ref discs`, the four disc centres at ±125 mm, which are the corners of the main 6 × 6 grid (Appendix C).
5. A regular tapping rhythm makes the sync ambiguous, because a shift of one beat fits almost
   as well. The tool detects this and warns. The protocol uses an uneven 3-tap sync pattern.

**Live mode (added 7 Dec, at the user's request).** `tools/camlabel/live.py` runs the same labelling
live, with the iPhone as a webcam (Continuity Camera) and its microphone. It shows the fingertip position,
each tap's error to the nearest grid mark, the running bias and RMS, and PASS/FAIL against the criterion
below. The user can change the setup (angle, band, lighting) and see the effect at once. Without the piezo
signal, a click is only accepted as a tap if the band came down to the board just before it ("dip").
On the synthetic replay, real taps dipped 20–50 px and the extra click 0 px. The tap log has wall-clock
times, and `camlabel.py livelog` attaches it to the piezo events of a WAV recorded at the same time, as
the video sync does. Tested by replaying the synthetic video through the same streaming detector: all 30
taps heard at the true times, the extra click rejected, 1.2 mm RMS after bias correction (as offline). The
sync to the WAV recovered the offset within 10 ms, and the burst was flagged (15 tests pass). A live
session keeps no video, so its labels can't be rechecked; offline mode stays the method for evidence runs.

**First live use on the board (7 Dec, no recordings kept as evidence).** Problems found and fixed, one at a time:
(1) the iPhone's Continuity microphone delivered only silence (`--mictest`: level 0.0000), while the MacBook
microphone heard taps, so live mode now uses the system microphone by default; (2) the user had no green tape, so
a yellow preset was added; (3) yellow wires beyond the board's top edge were detected as the fingertip (labels at
y ≈ +190 to +216 mm, off the board). The detector now takes the largest blob that maps onto the board (± 10 mm
margin), and `k` masks out areas such as wires lying on the board; (4) soft finger taps were often missed:
the click threshold was stuck at a fixed floor above quiet clicks. It is now max(median + 6σ, 3 × median) of
the background, adjustable live with +/- (`--mictest` prints each click's strength against the threshold).
A unit test covers (3); the synthetic tests still pass with the lower threshold (16 tests).

**Guided, locked rounds (7 Dec, after the first validation attempt).** In round 1 the user finished the
grid and pressed a key, and the keyboard's click was heard as a tap: in free mode it moved the labels assigned
to the last points. Two changes: (1) any click within ±0.4 s of a key press is dropped; (2) live mode now
guides the round: the next point is ringed and named (A2 … F5, 32 points, disc corners skipped), each accepted
tap is assigned to that point and locked, `z` undoes the last, and after F5 further taps are logged as
`after_round` and never scored. Scoring then uses the assigned point, not the nearest mark, so a tap more than
25 mm off can no longer be scored against the wrong mark. Tests: a simulated 32-point round assigns every
point in order and measures a constant bias exactly; a click 0.05 s after a key press is dropped; a no-dip
click is not assigned; undo returns the ring to the previous point (22 tests pass).

**Validation result: TC2, guided live round (7 Dec, `live-taps-20261207-231258.csv`).**
*Setup:* iPhone camera (Continuity, camera 1) on a stand, MacBook microphone, yellow band on the fingertip,
reference = the 4 disc centres clicked afresh (the earlier setup file was set aside, not reused), bias
correction 0, wires masked. *Protocol:* one firm finger tap on each of the 32 points, A2 → F5, guided by the
ring; `z` only to withdraw a tap. *Pass criterion* as in decision 28. *Results* (table TC2 in `tables.md`,
fig. `fig_cam2_validation_live-taps-20261207-231258.png`): 32/32 points labelled (one extra click before the
round, with no finger in view, counts against the labelled fraction: 32/33 = 97 %); bias (−0.5, −2.0) mm; raw
RMS 3.6 mm, max 8.3 mm; **bias-corrected (2-fold) RMS 2.9 mm, max 6.5 mm: PASS**. Camera frames lag the sound
by 108–175 ms (median ≈ 130 ms), inside the 0.30 s search window.
*Findings:* (1) the live labels are well inside the 5 mm truth needed; the largest errors are on row F
(the bottom edge), 6–8 mm, mostly in −y, consistent with
the band sitting above the pad on a finger angled towards the camera. (2) Retakes: row F was tapped three times
(the user undid and redid it twice). The withdrawn attempts were *more* accurate (errors 0.8–6.9 mm and
1.9–7.0 mm) than the kept one (4.5–8.3 mm), so the result is not flattered by choosing the best attempt.
Undone taps were not in the log at the time; they now stay in it, flagged `undone`. (3) Earlier attempts in
the same session were restarted with `x`; when the ring moved on, a re-tap of the previous point was assigned to
the next one (errors of ~200 mm). Taps more than 25 mm (half the grid spacing) from the ringed point are now
rejected as `off_target` instead. (4) After the round, with no finger in view, the microphone kept triggering
every ~0.3–2 s (typing, talking): logged and never scored.
*Limits:* one tap per point (the plan asked for 3), and no Bela recording, so the sync to piezo events
(`livelog`) and the offline video path remain unvalidated on the board.

**First labelled free-tapping run with the Bela (TC3, 7 Dec, `piezo-20261207-233823.wav` +
`live-taps-20261207-233717.csv` → `labels-piezo-20261207-233823.csv`).** *Purpose:* training data for the locator
(the user's plan: tap anywhere, the camera labels each tap, the Bela records). The camera's accuracy is already
shown by TC2, so the only new check is the sync between the Mac's log and the Bela's WAV. *Pass criterion (set
before recording):* ≥ 90 % of the camera taps inside the recording matched to a piezo event, residual RMS ≤ 10 ms,
not ambiguous. *Protocol:* `live.py --free`, finger taps about 1 s apart anywhere on the board, `piezo-recorder`
started from this branch (identical to main's). Piezo events found as in `grid_taps()` (≥ 20 mV, 60 Hz–1 kHz,
next event ≥ 0.3 s later; 1–10 Hz / tap-band ratio > 0.25 flagged as burst).
*Results:* the recorder stops at 120 s by design (whole WAV in RAM, main's `kMaxSeconds`), so only the first 2 of
the user's ~5 min of tapping were recorded; camera taps after that can't match anything and are left out.
105 piezo events (1 burst); 96 camera taps inside the recording, **94 matched (98 %), residual RMS 5.1 ms,
max 11.3 ms, drift +43 ppm, runner-up offset 25 matches: PASS.** The 11 piezo events with no label were all
heard by the microphone within ±6 ms but rejected by the camera's dip test (`no_dip`, the band was not coming
down just before the click); the 2 other `no_dip` clicks in the recording had no piezo event (true non-taps).
94 labelled taps cover x 61–270 mm, y 34–273 mm (top-left frame), densest in the middle.
*Findings:* (1) the sync between live log and WAV works without any sync pattern: irregular free tapping is
enough. (2) The dip test costs ~10 % of real taps but adds no wrong labels; kept strict for training data.
(3) Record in 2-minute runs (one WAV and one label CSV each), as agreed with the main session.

**Known-points control with the Bela (CTRL-1, 8 Dec 00:03, `piezo-20261208-000317.wav` +
`live-taps-20261208-000306.csv` → `labels-piezo-20261208-000317.csv`).** Asked for by the main session to explain
why locators calibrated on the 12e grid do badly on FREE-1. *Protocol:* camera rig and cables as for FREE-1;
guided `live.py --points B2,B5,C3,D4,E2,E5 --repeat 3`, 3 deliberate fingertip taps per point ~1 s apart, 3 s
between points. *Pass criteria (stated before recording):* camera labels within 10 mm of the nominal point;
sync as TC3; the main session scores its grid-calibrated locator (median ≤ 25 mm = setup unchanged).
*Results:* 18 camera taps; 16 piezo events (1 burst flag), all 16 matched, residual RMS 5.0 ms, max 6.8 ms,
runner-up 4: the sync is clean. By the letter of TC3's rule it fails (16/18 = 89 % < 90 %), but neither missing
tap is a sync error: one E5 tap peaked at 19.7 mV, just under the 20 mV event threshold (a real soft tap), and
one E2 "tap" had no piezo signal at all (0.6 mV): the microphone heard a click while the finger dipped only
8 px, i.e. the finger touched or approached without striking. **Camera labels vs nominal points: median 4.9 mm,
RMS 5.0 mm, max 6.9 mm (16 matched taps): PASS** (all 18 camera taps ≤ 7.1 mm). The locator check is the main
session's (Appendix A, CTRL-1 there).
*Findings:* free-mode-style labels are as accurate as TC2 at these points; a camera "tap" can occur without board
contact (weak dip), but the training CSV has one row per piezo event, so it can't enter the training data.

**Frame rate (8 Dec).** The user saw live mode fall from ~30 to ~14 fps whenever the band left the board.
Measured on a 1080p frame: 7.3 ms per frame with the band on the board, but 37 ms with 7 same-coloured blobs off
it and 213 ms with 40, because each rejected blob was located by scanning the whole frame (4.5 ms each).
Scanning only each blob's bounding box gives the same pixels: 3.0–5.0 ms in all cases, with identical labels
on 889 synthetic frames and 200 varied real frames. Capture now runs on its own thread with each frame
time-stamped on arrival, so a slow frame is dropped (counted on screen) instead of delaying the next one.

**Validation plan (to run on the board before any camera label is used as evidence).** One run
of about 2–3 min: sync pattern, 3 firm taps on each of the 32 points of the main 6 × 6 grid (50 mm, §16), sync
pattern. Score each label against its nearest mark, with the bias measured on one checkerboard
half and removed from the other. **Pass: bias-corrected RMS ≤ 5 mm, max ≤ 12.5 mm, ≥ 95 % of the
heard taps labelled with confidence ≥ 0.5, sync residual ≤ 10 ms, no ambiguity warning.** 5 mm
is the loosest useful truth: the locator's best RMS is 5–8.5 mm (§11), and errors add in
quadrature. Every later grid run filmed on camera gets the same check.

---

## 14. Interference sources found

| Source | Evidence | Size | Mitigation |
|---|---|---|---|
| Missing or intermittent ground (audio and analog) | R02, R03, A2 tries 1–2 (T1, T4) | 30 mV to full scale | Solder/crimp ground joints |
| Loose breadboard resistor | H3, H4, Test B try 1 (T4, fig. 7, 9) | up to 50 mV of 50 Hz | Reseat; solder in the final build |
| Floating system (Mac on battery) | A0c (T3) | 50 Hz 4.2 mV + harmonics in the tap band | Run grounded (earthed charger) |
| Music in the room | T8, fig. 14 | up to 18.6 mV (35 dB) at the ×5 output: **false trigger** | Open: needs detection beyond a simple level threshold (§16) |
| Handling / arm on the table | T9 18.5–25.5 s | up to 8.7 mV (33 dB): **false trigger** | Open (§16) |
| Periodic electrical spikes, ≈2.3 s apart | fig. 17 | ±12 mV raw, broadband | **Removed by the 60 Hz – 1 kHz filter** |
| Board digital interference tones (2.7, 5.5, 14.7, 15.3, 17.1 kHz) | A1, A0 spectra; in1 1–5 kHz (T10) | 0.4–1.4 mV in 5–22 kHz | Piezo capacitance plus the filter |
| Disc 2 ground loose | D1 (T10) | 2.7 mV of 50 Hz, 0.65 mV in the tap band | Reseated; solder in the final build |
| Shared Vref between channels | X1 (T11, fig. 20) | −16 dB inverted copy (8–87 mV) | **Separate Vref per channel** (X2) |
| Location / board support (moving to another table) | §12, T18 | hum 5–9× higher; templates invalid | Health check + recalibrate after any move |
| Another laptop charging nearby | §12, T18 | ≈25% of the hum on the new table | Keep chargers away from the board |
| Loose contact on disc 2's channel during calibration | §11, T17 | resting level jumps up to 181 mV | Reseated; stability test before calibrating |
| 2.3 s spike bursts on both channels at once | D3 (fig. 19) | ±15–18 mV raw; 15–25 dB above background after filtering | Below the pass mark; source still unknown (§16) |

![Periodic spikes](figures/fig17_periodic_spikes_filtered.png)
*Figure 17: The ≈2.3 s periodic spikes in the raw signal (top) are absent after 60 Hz – 1 kHz filtering (bottom).*

---

## 15. Decisions log

| # | Date | Decision | Evidence | Alternatives rejected |
|---|---|---|---|---|
| 1 | 2 Nov | Use analog inputs, 4 channels (44.1 kHz) | 4 discs needed; Bela has 2 audio inputs | Audio inputs (only 2); 8 channels (22.05 kHz) |
| 2 | 2 Nov | Bias the piezo to mid-range (S1) | Analog input reads 0–4.096 V only | — |
| 3 | 2 Nov | Defer the op-amp | R05: normal taps at 55–61 dB | Adding gain without evidence |
| 4 | 2 Nov | 30 dB pass criterion | Timing-accuracy argument (§2) | Simple detection (≈18 dB) |
| 5 | 2 Nov | Solder/crimp all connections | T4: 30–50 mV hum from loose contacts; one invalid run | Breadboard only |
| 6 | 2 Nov | Software band-pass 60 Hz – 1 kHz | ≈18 dB lower background; tap energy 60–300 Hz; removes the 2.3 s spikes | Unfiltered threshold |
| 7 | 2 Nov | Run grounded via the earthed charger | A0c vs A0/A0d: 7–100× hum on battery | Battery operation |
| 8 | 2 Nov | Rule out shielding or a buffer at the disc as the fix for weak taps | A0: the noise floor is present with no piezo and a stiff source | Shielded leads / buffer at the disc |
| 9 | 3 Nov | LM358 non-inverting ×5, Rg returned to Vref (S3) | Soft taps 1–10 dB short (§6); converter-limited floor (§7); no capacitors | AC-coupled stage (no capacitor); ×10.5 (clipping risk) |
| 10 | 3 Nov | Adopt the gain stage | Soft taps: 0/5 → 4/5 pass; net +10 dB; no clipping in that run | — |
| 11 | 3 Nov | Second disc on LM358 B, analog in 1 | Same stage as disc 1; matched noise once the ground was reseated (T10) | — |
| 12 | 3 Nov | **Separate 1 kΩ/1 kΩ Vref per channel** | X1 shared Vref: −16 dB inverted crosstalk; X2 separate: none above noise (T11, fig. 20, 22) | Shared Vref (crosstalk); stiffer shared divider (still couples, draws more current) |
| 13 | 3 Nov | Template matching for the proof of concept | Only method meeting the target in §10 (45/50); 9-mark set: 84/87 exact, 87/87 within one mark (§11) | Time-difference methods (37 mm RMS at best) |
| 14 | 3 Nov | Interpolate position with the relative-lag line fit | Unseen positions RMS 8.5 mm vs 32 mm for best-mark-only (§11) | Score-weighted averaging (24–29 mm) |
| 15 | 3 Nov | Confidence cut-off 0.8 | Genuine taps 0.87–1.0, stray events 0.42–0.65 (§11) | No cut-off (strays shown as taps) |
| 16 | 3 Nov | Reject software hum subtraction | False triggers (up to 25 on a clean recording), no gain in shape match (§12) | — |
| 17 | 3 Nov | S5 upgrade: decoupling, output RC low-pass, input clamps | HF noise −8 to −15 dB, taps unchanged; diodes show no measurable effect (§12) | Leaving inputs unprotected |
| 18 | 3 Nov | Channel 1 gain 5 → 3 (Rf 5 kΩ) | Firm taps near disc 1 clipped at both rails; disc 1 ≈2× more sensitive (§12) | Asking for gentler taps (not repeatable) |
| 19 | 3 Nov | Recalibrate after any move or circuit change | Templates failed on the new table (shape match 0.94 → 0.47) (§12) | — |
| 20 | 6 Dec | Active sensing: disc 2 as transmitter, disc 1 as receiver | Disc 1 is the more sensitive disc with the quieter channel (§10, §13) | — |
| 21 | 6 Dec | Bridged drive (disc across audio out L and R, opposite phase) | Electrical coupling −1 → −26 dB, vibration +2–4 dB (T19) | Single output to GND |
| 22 | 6 Dec | Sweep 2–5 kHz | Strongest band with bridged drive (T19); 200 Hz–1.4 kHz arrived only ≈3 dB above noise | Low band (to stay under the output filter) |
| 23 | 6 Dec | S7 input protection: Rs 100 kΩ in series with each + input, using the MCP6004's internal diodes, instead of 1N4148 clamps | Only 4 diodes for 8 positions; datasheet allows ±2 mA input current (§16); diodes had no measurable effect (§12) | Diodes on 2 channels only (channels would differ); one diode per channel (protects one polarity only); 10 kΩ (2 mA reached at ≈ 24 V) |
| 24 | 7 Dec | M2 (every disc on one channel) uses channel 2; channels 1 and 4 to be rewired to match channels 2 and 3 | M1 (T22): channel 2 has the lowest hum, 1.9 mV, ratio 0.58 to empty channels; channels 1 and 4 ≈ 1.6–1.7 | Channel 3 (similar, but its run was disturbed); keep channel 1 as the test channel (2.5× more hum) |
| 25 | 7 Dec | Accept discs 1–4; calibrate gain per channel in software rather than reject on sensitivity | M2 (T23): all four hum ratios 0.63–0.84 after disc 2's terminal was redone (was 3.65); drop medians 127–244 mV (5.7 dB), disc 1 at −3.9 dB, within the drop method's ≈ 3 dB run-to-run uncertainty | Replace disc 1 with a backup now (it passes on hum and bursts are absent; kept as first to replace); accept disc 2 with its old terminal and filter the hum |
| 26 | 7 Dec | Skip 12c (bonding stability) and the full 12d crosstalk test; quiet check of all four channels before each grid session | Time is short; discs are bonded, not taped (12c's concern was tape); Q10 passes on all channels | Full 12c/12d (≈ 1 h); record the grid with ch 4 at 26 mV (its fault was found and fixed instead) |
| 27 | 7 Dec | Camera ground truth: phone at an angle, green band on the fingertip, homography from clicked board corners, sync from the video's audio clicks | Synthetic test TC1: offset within 5 ms, drift within 10 ppm, all taps labelled, burst flagged, 1.2 mm RMS after bias correction (§13a). Real accuracy pending the validation run | Overhead camera (hand hides the fingertip); ArUco markers on the board (user chose to leave the board untouched; discs on top); pen/stylus (user taps with a finger); hand-landmark model such as MediaPipe (fingertip landmark is on the nail, not the pad; can't be tested on synthetic video); LED/flash sync (needs extra hardware on the Bela side); positions written by hand (no swipes, slow) |
| 28 | 7 Dec | Camera labels count as evidence only after a validation run passes (RMS ≤ 5 mm, max ≤ 12.5 mm, ≥ 95 % labelled) | Locator best RMS 5–8.5 mm (§11); errors add in quadrature | Using labels unvalidated |
| 29 | 7 Dec | Grid 6 × 6 at 50 mm, 35–285 mm from the edges, so it spans the full 250 mm disc square | The user wants the locator to cover the whole square between the discs; 50 mm keeps the 1D calibration spacing | 5 × 5 at 50 mm (60–260 mm), which leaves the band next to the discs untested; 5 × 5 at 62.5 mm, which is awkward to mark |
| 30 | 7 Dec | Leave out the four corner points (A1, A6, F1, F6) for now | Row A: taps on the disc centres give 1.2–2 V slow swings and double events, unlike board taps; time is short | Keep them on the discs (not board taps); move them 15 mm in along the row (proposed first, the user chose to drop them; can be added later) |
| 31 | 7 Dec | Template matching goes live (12g), snapping to the nearest of the 32 grid points | T25: best method on every test; 88% within 25 mm at calibrated points, 54 mm RMS at unseen points (vs 75 mm for the best TDOA) | TDOA by cross-correlation or first arrival (125 / 75 mm RMS); amplitude-pattern nearest neighbours (≈ 75 mm RMS in a quick check, not in T25); delaying the live locator to record a 25 mm grid first |
| 32 | 7 Dec | Keep the front end (output RC 10 kΩ/10 nF, 44.1 kHz, 4 analog channels); no hardware change for TDOA | T29: arrivals in 1–8 kHz are far less repeatable (5–9 ms spread vs ≈ 1 ms) because the far discs get almost no high-frequency signal; ADC channel skew ≤ 17 µs, ≈ 50× below the spread | Widen the output filter (gains ≤ 3–14 dB where the signal is missing, not enough); higher analog sample rate with fewer channels (needs 4 channels) |
| 33 | 7 Dec | Calibrate the live locator from camera-labelled free-tap runs recorded in the live setup, not from the 12e grid alone | T33: the grid calibration places taps on its own points 35–40 mm off after the camera was set up (camera 4.9 mm), so the setup changed; T31: every method calibrated on the grid is 44–57 mm RMS on free taps; T32: calibrated on 93 free taps from the same session, template matching 27 mm, amplitude + lags 33 mm, against a 12 mm sparsity floor | Keep the grid as the only calibration (fails on free taps); re-record the grid point by point (slower, gives no off-grid test taps; still useful as a control, §16) |
| 34 | 8 Dec | Live 2D locator: template matching (4 channels, ±2 ms lags), position = weighted mean of the 5 best templates, calibrated on all 262 grid and camera-labelled taps | T34: 17 mm RMS / 13 mm median on free taps (each left out), 8 mm on unseen control taps; better than grid-only (23 mm), FREE-1-only (18 mm) and single best template (22 mm) | Map method (failed on free taps, T31); TDOA (57–68 mm, T31); offline 12f template code (51 mm, T31) |
| 35 | 8 Dec | Wireless link (provisional, untested): ESP32-C3 on the BeagleBone's USB host port, Bela does all sensing, C3 only forwards tap lines; Wi-Fi and BLE built and tested separately | Design only: one cable for data and power, standard `cdc_acm` driver; tap events are ≈30 bytes at ≤5/s. To be confirmed by L1–L5 | ESP32 doing the sensing (ADC can't sample 4 synchronous channels at 44.1 kHz); jumper wires to a UART (more wiring, same data); USB Wi-Fi dongle on the Bela (no BLE peripheral role); both radios in one build (they share one antenna) |
| 36 | 8 Dec | Wireless link radio: **Wi-Fi (UDP)**, not BLE | L1 (T35): both delivered 1500/1500; Wi-Fi one-way median 3.5 ms against BLE 25 ms (the Mac holds BLE at a 30 ms interval and ignored a 15 ms request). Both miss the 30 ms p95 criterion: Wi-Fi 40 ms (19 % slow pings in bursts ≈0.5 s apart, cause not tested), BLE 35 ms | BLE: 7× higher typical latency, no way found to shorten the interval as a data device. The AWDL-off test of the Wi-Fi tail was not run (user's choice: Wi-Fi is better on typical latency either way). Still to check for Wi-Fi: noise (L3) and floating supply (L4), since Wi-Fi draws more current than BLE |
| 37 | 8 Dec | The C3 is a general two-way line bridge (Bela lines out, `B,<text>` in), and the client must refresh every < 10 s; a patch (not applied) makes `tap-locator-2d` send every tap to it, held back until L3 and L2 pass | B1–B3 pass on the bench. A bridge that passes lines unchanged keeps the C3 firmware independent of what the Bela app sends | C3 parsing tap events itself (firmware tied to one app); UDP broadcast instead of a registered client (broadcast frames get no 802.11 retries, so more loss); no timeout (the C3 would keep sending to a laptop that left) |
| 38 | 8 Dec | The C3 may stay plugged into the Bela while it senses; hot-plug it with the Bela running rather than booting with it attached (until the boot question is answered) | L3 (T36): sending adds nothing (N2 within ±1 dB, peaks ≤ controls, no 23 Hz lines); idle repeat N1b has no bursts; disc 1 is 1–1.5 dB quieter with it. One boot with the C3 attached lost the codec's I2C; hot-plugging twice did not | Powering the C3 separately (another supply and ground, not needed on this evidence); the BLE build (decision 36) |
| 39 | 8 Dec | `tap-locator-2d` sends every located tap to the C3 over USB (opens the port with a `#` line first); the C3 sends `#hello` to each new client | L2-b: 1056/1056 with the opening line (L2-a lost the first line without it); R1b: 100/100 with `#hello` (R1: lost 2 at start without it); L5: 45/45 real taps identical on the Mac, match time unchanged | Changing the app before L3 and L2 passed (user's call); acknowledging and resending each tap (not needed on this evidence, and it would add delay) |
| 40 | 7 Dec | Add a live camera mode for tuning the setup; keep offline video for evidence runs | User wants to see accuracy while changing the setup; live replay of the synthetic video gives the same accuracy as offline (§13a) | Live only (no video to recheck labels); offline only (each change needs a record–transfer–process cycle) |
| 41 | 7 Dec | Live validation rounds are guided: one named point at a time, each tap locked to it; key clicks within ±0.4 s dropped | Round 1: a keyboard click after the last point registered as a tap and changed the labels (§13a) | Free tapping scored against the nearest mark (key clicks and strays enter the score; a tap > 25 mm off is scored against the wrong mark); asking the user not to touch the keyboard |
| 42 | 7 Dec | Training labels come from free tapping with live camera labels + Bela, in 2-minute runs; no separate joint calibration; keep the strict dip test | TC2 (camera 2.9 mm) and TC3 (sync 98 % matched, 5.1 ms); the recorder holds ≤ 120 s in RAM | A joint guided calibration round (adds nothing TC3's sync report doesn't show); relaxing the dip test (+10 % taps, but labels of a resting finger could be wrong); longer runs (needs main's recorder change) |
| 43 | 8 Dec | Hardware 3: board flipped (discs underneath), four felt feet ≈ 5 mm at the extreme corners outside the discs | Feet damp and reflect bending waves and are contacts that can change between taps; corners are already reflecting edges; nothing under the board touches the table. H3-1: no clipping on the more resonant board | Many feet across the underside (deadens the board, contacts that shift with each tap); board flat on the table (discs underneath would be pressed); feet under the discs (would load them) |
| 44 | 8 Dec | Live detector: add a 50 Hz notch (Q 5) after the band-pass and raise the trigger threshold from 20 to 40; switch it on with the hardware 3 recalibration | T39: super-soft centre taps 0/5 → 5/5; H3-2 exactly 8 triggers, none in its quiet start; FREE-1 94/94 detected, 16.3 mm RMS against 17.4 | Lower threshold without a notch (12: 3/5 soft taps, more false triggers); notch at threshold 20–30 (false triggers in quiet starts); steeper high-pass (not tested; a notch is one biquad) |
| 45 | 8 Dec | Camera references on hardware 3: the four disc centres drawn on the tapping side, clicked in channel order (`--ref channels`); camera at ≈ 45° from the far side | TC4: 2.4 mm corrected, 3.6 mm raw on a held-out round with a fixed correction; the user drew the marks over the discs and trusts them more than the corners being square | Board corners (assume a square board; first round failed, though mostly for other reasons, C 26); overhead camera (no dip in the band's image when the finger strikes, so taps are not confirmed) |
| 46 | 8 Dec | Keep template matching (score-weighted top 5) as the live method on hardware 3, calibrated on the ten camera-labelled runs; collect more data before switching to a learned model | T40: 8.3 mm on a held-out run against 9.0 for kernel ridge, 11.4 best match only, 26 amplitude map, 64 TDOA. Template matching has nearly flattened; kernel ridge is still improving | Kernel ridge now (worse at this data size, and would need a new implementation on the Bela); best match only (≈ 3 mm worse); TDOA and the amplitude map (do not reach the target) |
| 47 | 8 Dec | Live method switched to the learned model (kernel ridge, trained on all ten hardware 3 runs; `kUseKRR`); template matching kept as the fallback. Supersedes the live-method part of decision 46 | T42: 10 ms per tap on the Bela against 750 ms for template matching with the same 1119 taps (taps < 0.75 s apart were dropped); 9.0 mm held-out against 8.3 (T40); C++ = Python to 0.008 mm | Template matching with all templates (too slow); template matching with fewer templates (5 runs: ≈ 0.35 s, 9.6 mm, still slower and no more accurate); amplitude-shortlisted template matching (not tried) |
| 48 | 9 Dec | Live method: shortlist of the 25 templates with the nearest features, then template matching (weighted top 5) on those (`kShortlist = 25`, `kUseKRR = false`). Supersedes decision 47 | T45: 96.3 % of taps within 20 mm on unseen runs (13.5 mm RMS) against 95.6 % (14.4 mm) for every template and 88.6 % (20.3 mm) for kernel ridge (T43); 30 ms per tap measured on the Bela; C++ = Python to 0.5 mm | Kernel ridge (fast but 7 points fewer taps within 20 mm, T43, C28); every template (750 ms); nearest neighbours alone (93.5 %, T43); shortlist by kernel ridge's position (93.5 %, T45) |
| 49 | 9 Dec | Detector strength gate: a trigger whose loudest channel stays below 15 mV (60 Hz–1 kHz) after it is ignored | T46: hands-off triggers 9 → 0 and 1 → 0; real taps are ≥ 21 mV (3046 labelled taps, both days), none of today's lost and one of last night's 1137 | Higher relative threshold (also loses weak real taps, and the noise-relative threshold still gets more sensitive as the board gets quieter); doing nothing (phantom taps shown as "not sure" or at random positions) |
| 50 | 9 Dec | Recalibrate in the session where the board is used: live templates = ten day-2 free runs (1488 taps) | Next-day check: the board's low-frequency response changed overnight (scores 0.82 against 0.98); today's held-out run 9.6 mm RMS with today's templates against 15.4 mm with last night's (T46) | Keep last night's templates (rougher); a guided grid run only (positions snap to the grid points) |
| 51 | 9 Dec | Remote view: Cloudflare Worker + Durable Object relay (`cloud/`); the C3 dials out over a TLS WebSocket (`c3-cloud`), browsers open the board page with a viewer token. Local UDP (`c3-wifi`) kept for low latency | W1–W5 19/19 on the deployed relay; C1 1000/1000 taps, RTT median 56.8 ms (vs 6.9 ms local); C3 offline shown and recovered by itself; C4 works on mobile data (§16 cloud relay, T47) | MQTT broker (e.g. HiveMQ Cloud): browsers need MQTT-over-WebSocket and a broker account; still needs a separate web host for the page; Supabase Realtime: a database service for a pure relay, and the C3 would need its client protocol; port forwarding to the C3: exposes the home network, no TLS, fails behind carrier NAT; Cloudflare Tunnel to the Mac: needs the Mac on |
| 52 | 9 Dec | Stopgap after the ch 3 repair: locate with channels 1, 2, 4 only (`kSkipCh`), day-2 templates rebuilt without ch 3 | Channel test: without ch 3 today's taps match the templates at 0.950 (control 0.965); three-channel LORO 96.4 % within 20 mm against 97.0 % with four | Recalibrate at once (needs the camera and 20 min; still the proper fix); keep four channels (0.74, nothing located) |
| 53 | 9 Dec | Report evidence = the 8 Dec hardware 3 dataset (ten camera-labelled runs, T40–T45); the demo video is filmed with the 9 Dec three-channel stopgap | 8 Dec is the complete dataset with every analysis run on it (methods, learning curves, shortlist, timing on the Bela). The 9 Dec runs reproduce its accuracy (T44-D2: shortlist 97 % within 20 mm against 96.3 %) and are kept as a replication. The overnight change and the ch 3 fault are recorded (§16) as limitations | Rebuild every analysis on 9 Dec data (same conclusion, after a fault-affected channel 3); recalibrate again with the repaired ch 3 before filming (needs the camera, ~30 min) |

---

#### Cloud relay: the board page from anywhere (9 Dec)

**Idea:** open the board view from any browser, including a phone on mobile data, with no port forwarding. The C3 dials **out** to a Cloudflare Worker over a TLS WebSocket; browsers connect to the same Worker, and one Durable Object ("Room") passes lines between them. The Bela side is unchanged: the same `T,...` lines on USB as in L5.

**Setup:**
- **Relay** (`cloud/`, Wrangler 4.20): `/device?token=` for the C3 (one at a time; a new connection replaces the old with close code 4000), `/view?token=` for viewers, the board page as static files. Viewer commands reach the C3 only if they match an allow-list (ping, generator, status, `B,` plus a short word). The Room tells viewers `O,1` / `O,0` when the board comes and goes, and drops a C3 that has sent nothing for 10 s. Hibernating WebSockets, so it costs nothing while idle. Tokens are Wrangler secrets and sit in git-ignored files only (`cloud/.dev.vars`, `esp/include/secrets.h`).
- **Board page** (`cloud/public/index.html`): a canvas port of `tap-locator-2d/sketch.js` (hardware 3 disc map: ch 1 bottom-left, then clockwise). Adds board online/offline, tap count with lost taps from seq gaps, and a round-trip time from a ping every 5 s. (Restyled and given demo modes later on 9 Dec, below; the tap count and round-trip time are no longer shown.)
- **C3 firmware:** new build `c3-cloud` (links2004/WebSockets 2.7.1, TLS checked against the core's root CA bundle). Reconnects with backoff 1 → 30 s and sends `H` every 3 s. TLS took the default 1.31 MB app partition to 94 %, so this build uses the 3 MB no-OTA layout (39 %). `c3-wifi` (UDP) stays for local, low-latency use.
- **Mac:** `taplink.py --radio cloud` runs the L1 tests as a viewer through the relay; `tools/esp_link/test_cloud.py` checks the relay with a fake C3 (W1–W5); `tools/esp_link/cloud_watch.py` logs every line with its arrival time.

**Protocol and criteria (stated before running):**

| Test | Protocol | Pass |
|---|---|---|
| W1–W5 relay checks | `test_cloud.py`, fake C3 and viewer, against `wrangler dev` and then the deployed relay | All checks pass: wrong or missing token refused (W1), lines relayed and `H`/`#` lines dropped (W2), allow-list (W3), offline on silence ≤ 15 s and on close ≤ 2 s (W4), new C3 replaces the old (W5) |
| C1 | `taplink.py --radio cloud test1`, C3 on the Mac's USB for power: 500 pings at 20 Hz, 1000 generator taps at 5 Hz | 100 % delivery; RTT median and p95 reported against L1-c, no latency pass mark |
| C2 | Wrong device token; viewer with no or wrong token | Refused (403), no command reaches the C3 |
| C3 | C3 on the Bela running `tap-locator-2d`; unplug the C3, wait, plug it back in | Page shows offline within ~10 s and comes back by itself |
| C4 | Board page opened on a phone on mobile data (Wi-Fi off) | Page loads, taps visible |

**Results:**
- **W1–W5:** 19/19 against `wrangler dev` and 19/19 against the deployed relay. W5 first failed locally: the old C3 socket did get close code 4000 at once, but the Python client only reports the close after the server drops TCP, which `wrangler dev` does slowly. The test now reads the received close frame and keeps the new fake C3 alive with `H` every 3 s, as the firmware does.
- **C1: PASS** (T47). 1000/1000 taps, 500/500 pings. RTT median 56.8 ms against 6.9 ms on local Wi-Fi (L1-c); p95 131 ms against 80.7 ms. The relay adds about 50 ms to the typical loop (two trips to Cloudflare and back), but the tail grows less, because local Wi-Fi already had its own ~0.5 s bursts. A viewer sees about half the loop after a tap.
- **C2: PASS:** covered by W1 and W3 on the deployed relay.
- **C3: PASS on its criterion, but the full log showed a relay bug (below, Appendix C 29)** (`cloud-watch-20261209-184305.csv`). Unplugged twice: `O,0` at 98.2 s and 255.7 s, back to `O,1` at 103.3 s and 267.9 s with no action from the Mac. 589 lines from the Bela relayed, **0 seq gaps while the C3 was online**. The 121 missing seq numbers all fall in the two unplugged windows.
- **C4: PASS:** the user opened the page on a phone on mobile data and saw taps.

T47 (`make_figures.py cloud`):

| Run | Path | Pings answered | RTT median / p5 / p95 / max (ms) | Fake taps delivered | Interval jitter p95 (ms) | Delivery (C1) |
|---|---|---|---|---|---|---|
| `wifi-test1-20261208-020526` | L1-c (reference): local Wi-Fi UDP | 500/500 | 6.9 / 5.1 / 80.7 / 114.5 | 1000/1000 | 79.4 | PASS |
| `cloud-test1-20261209-184027` | C1: through the Cloudflare relay, C3 on the Mac's USB | 500/500 | 56.8 / 47.2 / 131.0 / 159.3 | 1000/1000 | 76.8 | PASS |

**Finding on the way: phantom triggers.** During C3 the page showed taps arriving with nobody touching the board: Bela seq 38 → 747 in 452 s (about 1.3/s while the user was in the room), 563 of the 589 relayed "not sure", median match 0.33. Each line carries the Bela's own tap number, and the Bela console shows the same taps, so the link and the page don't create them. The page just makes them obvious, because its counter includes unsure taps; the Bela GUI shows an unsure tap only as text for 2 s. **Control** (one change, the C3; nobody at the table; counts from the Bela console, `labbook/esp_link/phantom-control-20261209.txt`): **C3 in, 15 triggers in 60 s; C3 out, 45 in 60 s.** Removing the C3 didn't reduce them, so the C3 and the cloud firmware are not the cause. Caveat: window B ran after another session restarted `tap-locator-2d` with new templates. Detection happens before matching, so that shouldn't change the trigger count, but the two windows aren't a perfectly matched pair. A first attempt at B was spoiled by that restart and isn't used. The triggers are a detector or threshold matter (open question 00g), passed to the main session.

**Relay bug found in the rest of the C3 log, then fixed (W6).** The watcher ran 15 min; the first 452 s are analysed above. Later, the C3 was unplugged for the phantom-trigger control at about 650 s. The relay timed it out at 662.8 s (`O,0`, 10 s after its last line), as designed. The C3 reconnected at 856.1 s (`O,1`) and its taps came through (seq 119–149), but the relay then sent `O,0` every 2.5 s until the end. Cause: a C3 that loses power never answers the relay's close frame, so its socket stays in the Room's list. Each offline check then found that dead socket again, called the board offline, and set the next check. A viewer command could also have gone to the dead socket. W1–W5 missed it, because their fake C3 always answers a close. **Test first:** W6 makes a fake C3 on a raw socket that goes silent and ignores the close, then connects a real one. **Pass:** no `O,0` while the new C3 sends, and commands reach it. On the old code W6 failed (4 false `O,0` in 12 s; the command went to the dead socket). **Fix (one change):** the Room marks a device socket as closed when it closes it, and every device check uses only open, unmarked sockets. Locally 22/22 checks pass (W1–W6). Deployed to the live relay on 9 Dec. W1–W6 were **not** rerun against it, because that needs the real C3 off the relay; the last live run (19/19, W1–W5) was on the code before the fix.

**Status:** the cloud relay passes C1–C4 and is the way to show the board remotely (decision 51). Local UDP (`c3-wifi`) stays the low-latency path.

#### Board displays restyled, and demo modes on the remote page (9 Dec, evening)

**What changed (display only; nothing on the Bela's locating code, the C3 or the Worker).** Both displays now share one flat, light look: off-white page, white board, faint 50 mm grid lines, quiet grey disc outlines, all four drawn the same (ch 3 was first drawn hollow while it is unused, decision 52; the user asked for it to look like the others), the latest tap red, earlier taps grey and fading (×0.8 per newer tap, and out over 10 s), the x / y readout in fixed-width slots bottom-left so it doesn't jump as values change, and a Rotate button (↻) that turns the board 90° clockwise with a short animation. The ±17 mm ring around the latest tap was removed: it showed the 8 Dec offline error, which is out of date (13.5 mm RMS, T45), and the shrinking pulse on arrival read as decoration. A busier first version (cards, statistics, an in-page accuracy test) was rejected by the user as too much and was not kept. Files: `projects/tap-locator-2d/sketch.js` (Bela GUI), `cloud/public/index.html` (remote page).

**Remote page modes** (`cloud/public/demos.js`): Locator, Colour, Home, Noughts and crosses, Drum pad, chosen from a bar at the top and remembered by the browser. They show what a located tap can drive. Every mode uses the relay's tap lines (`T,seq,x,y,score,sure,src`) unchanged. The demos ignore "not sure" taps and taps outside the 250 mm square between the disc centres, ignore a repeat on the same target within 500 ms (double triggers), and briefly show a red dot where each tap really landed, so viewers can see the accuracy. Targets are at least 62.5 mm (a 4 × 4 cell) because the locator puts 96 % of taps within 20 mm (T45); the colour wheel's four corner buttons are smaller (about 35 mm from the corner to the wheel).
- **Colour:** wheel of radius 125 mm (hue = angle, saturation = distance from the centre); corners darker, lighter, undo, save; swatch, hex code and the last 5 saved colours.
- **Home:** phone-style quick settings on the 4 × 4 grid (rooms, lamp, heating Off/18°/20°/22°, music play / previous / next, fan, blinds, Movie and All off scenes). On screen only, with no real devices.
- **Noughts and crosses:** against the computer (wins or blocks when it can, otherwise random, so it can be beaten) or two players.
- **Drum pad:** 16 synthesised sounds (Web Audio, no sample files) in rows of kicks, snares, hats and percussion, at a fixed volume. Browsers only start sound after a click on the page.

"Tap with mouse" (on by default without a viewer token) turns clicks on the board into taps for trying the page without the hardware. The board-connection status is a single line under the mode's panel. **Checked** in a browser with mouse taps at desktop and phone widths: every mode responds, no console errors; all 16 drum sounds play without errors; the game finds the winning line and restarts; the Movie scene leaves only the lamp and blinds on; a double tap on a tile counts once. **Not yet checked** with the board and the relay live. These are application demos, with no new accuracy claims; hits were not logged.

## 16. Open questions and next steps

- **00h (9 Dec): remote demo modes, live.** Deploy the restyled page (`cd cloud && npx wrangler deploy`) and try each mode with the board on the relay. Watch whether the colour wheel's small corner buttons (≈ 35 mm) are hit reliably, and whether relay delay (57 ms median, p95 131 ms, T47) is noticeable on the drum pad.
- **00f (10 Dec): continuous false triggers with the enclosure lid on.** About 0.8 per second, all "not sure", above the 15 mV gate (L4). Also seen twice overnight on USB. Test: a 30 s hands-off recording with and without the lid to find the channel and frequency.
- **00e (9 Dec): what changed overnight, and does the day-2 calibration hold tomorrow?** **10 Dec update (CHK-D3-1):** partly: three-channel median score 0.883 minutes after power-on (control 0.965, first overnight 0.82–0.85), all channels shifted together again; a repeat after ≈ 30 min warm-up would separate drift from warm-up (not done; locator put back live instead). Check tomorrow with one free camera run against today's templates. Also: all four biases moved together on 9 Dec (1.61–2.06 V), so check the shared reference and ground.
- **00g (9 Dec): phantom triggers.** With nobody touching the table, `tap-locator-2d` fires 0.25–0.75 triggers/s (1.3/s with people in the room), almost all "not sure". Not the C3 (control: more with it unplugged). Likely cause (main session, hands-off capture `piezo-20261209-185748.wav`): 50 Hz hum and harmonics on channel 3 at 89.7 mV RMS, about 35× this afternoon. The notch removes 50 Hz but not the harmonics, leaving a 1.6 mV floor in the detector band against 0.1 mV on the other channels. **Answered 9 Dec (main session, its T46):** the fault was the board's ch3 input path, not the disc (swap test: disc 3 on ch2 read 3.2 mV, while ch3 with nothing plugged in read 142 mV). After the user inspected the board, ch3 reads 4.4 mV. The remaining hands-off triggers were real vibrations at 1.4–9.3 mV, so a 15 mV strength gate (`kMinPeakMv`) now drops them. The weakest of 3046 labelled taps peaks at 21 mV. Remote view latency (C1, 57 ms median loop) is fine for a display; no criterion set.
- **00c (8 Dec, T43): which live method?** Answered 9 Dec by T45 and decision 48 (shortlist + template matching); 30 ms per tap measured on the Bela; still to do: check it live against the camera. Original question: On unseen runs template matching places 95.6 % of taps within 20 mm (750 ms per tap), nearest neighbours on features 93.5 % (≈ 5 ms, not yet on the Bela), kernel ridge 88.6 % (10 ms, live). A fourth option, not yet tested: a fast model to shortlist the ≈ 100 most similar taps, then template matching on those only (≈ 70 ms). **00d: why are runs 1–2 different?** Every method does 2–4× worse on them.

### S7 first build: channels 1 and 4 (6 Dec, evening)

**Setup:** S7 with channels 1 and 4 built (op-amps A and D), new 20 mm discs on analog in 0 and 3, Rb 1 MΩ, Rs 100 kΩ, gain 3. Discs loosely placed on the board, not bonded; no marks yet. Recorder now saves analog in 0–3 (in1 and in2 are unconnected pins).

**Test and pass criteria** (from step 12a/12d): 50 Hz no worse than the home check (1.19 / 1.60 mV); tap-band background ≤ 0.2 mV; bias 1.55–1.75 V with the two channels within 20 mV (Vref can't be measured on its own).

**Run S7-1** (`piezo-20261206-191520`, untouched 8 s), from T21:

| | in0 (disc 1) | in3 (disc 4) | Pass? |
|---|---|---|---|
| Bias | 1748 mV | 1720 mV | yes (28 mV apart: borderline) |
| Bias drift over 8 s (1 s means) | 29 mV | 31 mV | — |
| 50 Hz hum | **16.5 mV** | **7.2 mV** | **no** (14× / 4.5× the home check) |
| Tap-band background | 0.45 mV | 0.36 mV | **no** |
| 5–22 kHz | 0.21 mV | 0.49 mV | — |

**Findings:**
1. **Hum fails**, and the tap-band background is about 2× the target. The rest of the circuit works: both outputs sit at the bias and aren't stuck at a rail.
2. Both biases rose by about 30 mV together over 8 s, as at home (§13). Two channels moving together points to the shared 3.3 V supply, not either channel.
3. Possible causes of the hum, not yet separated: (a) Rb 1 MΩ: at 50 Hz the 14 nF disc is ≈ 227 kΩ, so the input node is ≈ 185 kΩ with 1 MΩ against ≈ 69 kΩ with 100 kΩ. That predicts only ≈ 2.7× (8.6 dB) more pickup, less than the 4.5–14× seen. (b) The new discs' small capacitance (higher impedance than the old discs at any Rb). (c) Lead layout: untwisted or long extensions (open question 1c). (d) More hum at the bench now: the unconnected pins in1/in2 show 2.4–2.7 mV of 50 Hz.
4. **Next test (one change):** Rb on channel 1 → 100 kΩ, channel 4 unchanged as the control, same quiet protocol. If Rb is the main path, in0's hum falls by ≈ 2.7× relative to in3.
5. **Lead layout (reported after S7-1):** both discs' leads are long and untwisted, extended through an in-line connector; disc 1's leads are ≈ 2.5× as long as disc 4's. This alone could explain in0 having 2.3× the hum of in3.

**Run S7-2** (`piezo-20261206-192348`, untouched 8 s): Rb on channel 1 changed to 100 kΩ, channel 4 unchanged as the control. From T21:

| | in0 (disc 1, Rb → 100 kΩ) | in3 (disc 4, control) | Ratio in0 / in3 |
|---|---|---|---|
| 50 Hz, S7-1 | 16.5 mV | 7.2 mV | 2.30 |
| 50 Hz, S7-2 | 8.2 mV | 5.2 mV | **1.57** |
| Tap band, S7-2 | 0.44 mV | 0.16 mV | — |

**Findings:**
1. **Rb is a minor cause.** Relative to the control, in0's hum fell by 2.30 / 1.57 = 1.5× (3.3 dB), about half the ≈ 2.7× (8.6 dB) predicted if Rb were the whole path.
2. **The hum varies with time by itself:** the untouched control channel went from 7.2 to 5.2 mV (−28 %) and its tap band from 0.36 to 0.16 mV, about 8 minutes apart. Comparisons are therefore made against the control channel in the same run, not between runs.
3. in0 still has 1.6× the control's hum with the same Rb effect removed, in line with its leads being ≈ 2.5× longer. **Main suspect now: the long untwisted leads.**
4. Keeping Rb at 100 kΩ isn't worth it: it gains ≈ 3 dB of hum but cuts the disc's response below ≈ 114 Hz, inside the tap band. Rb goes back to 1 MΩ (decision pending the lead test).
5. Both biases moved down ≈ 70 / 37 mV between runs, again together: the 3.3 V supply (still to check with a meter).
6. **Next test (one change from S7-1):** Rb on channel 1 back to 1 MΩ, and twist disc 1's two leads together along their whole length (≈ 1 twist per cm), length unchanged. Disc 4 stays untwisted as the control. Pass: the in0 / in3 hum ratio falls from 2.30 (S7-1) to ≤ 1.0, i.e. twisting removes at least the length difference.

**Run S7-3** (`piezo-20261206-192749`, untouched 8 s): Rb on channel 1 back to 1 MΩ, disc 1's leads twisted, disc 4 unchanged. From T21: 50 Hz 11.5 / 4.9 mV, **ratio 2.36** (S7-1: 2.30); tap band 0.31 / 0.15 mV.

**Findings:**
1. **Not a valid test of twisting.** in0's bias is **1607 mV against in3's 1760 mV**, 153 mV apart (S7-1: 28 mV, S7-2: 7 mV), and in0 crept up 13 mV during the run while in3 stayed within 1 mV. The S7 output equals the + input at DC, so the + input is sitting ≈ 150 mV below Vref: the likeliest cause is the refitted 1 MΩ not making contact (or in the wrong hole), which would leave the + input floating through Rs and the disc, and a floating input also picks up more hum. The twisting result can't be judged until the bias is back.
2. Taken at face value the ratio didn't move (2.30 → 2.36), so twisting disc 1's leads did nothing measurable. If that holds once the bias is fixed, the pickup is not mainly in the leads, and the next suspect is the disc itself (its + electrode facing up acts as an antenna) or its position.
3. **Next:** reseat channel 1's 1 MΩ (d16–d17) and check in0 comes back to within 20 mV of in3; then repeat S7-3.

**Run S7-4** (`piezo-20261206-193050`, untouched 8 s): as S7-3 with channel 1's 1 MΩ reseated. From T21: bias **1680 / 1759 mV** (79 mV apart); 50 Hz 12.5 / 6.7 mV, **ratio 1.88**; tap band 0.34 / 0.19 mV.

**Findings:**
1. **Bias still fails** (79 mV apart, target ≤ 20 mV), though half the S7-3 gap. Reseating helped but didn't fix it, so a bad Rb contact isn't the whole story.
2. **A leak to ground would explain all four runs.** The + input sits at Vref × Rb / (Rb + R_leak); a leak of ≈ 20 MΩ from the + input to GND gives ≈ 80 mV with Rb = 1 MΩ but only ≈ 8 mV with 100 kΩ, which matches S7-2 (7 mV apart with 100 kΩ). The gap varies between runs (+28, −7, −153, −79 mV), as a leak through the leads, the in-line connector or the disc would. It first got worse after the leads were twisted and handled.
3. Hum ratio 1.88 (S7-1: 2.30): twisting may have helped a little, but not to the ≤ 1.0 pass, and the leak makes the comparison uncertain.
4. **Next test (control, one change):** unplug disc 1's red lead from e16, leaving Rb 1 MΩ to Vref. Two predictions: if the leak is in the disc or its leads, in0's bias returns to within 20 mV of in3; and in0's 50 Hz shows how much hum is picked up on the board itself, with no disc attached (if it falls to about in3's level or below, the hum comes in through disc 1 and its leads).

**Run S7-5** (`piezo-20261206-193341`, untouched 8 s): control, disc 1's red lead unplugged from e16, so channel 1's + input sees only Rb 1 MΩ to Vref. From T21: bias **1742 / 1753 mV (11 mV apart)**; 50 Hz 6.7 / 4.8 mV; tap band 0.64 / 0.14 mV.

**Findings:**
1. **Bias passes with disc 1 removed** (11 mV apart, against 79 mV in S7-4 a few minutes earlier). The breadboard, Rb and Vref are fine: **the leak is in disc 1, its leads or the in-line connector.**
2. **Most of channel 1's hum comes in through disc 1 and its leads.** Without the disc, the + input node is 1 MΩ at 50 Hz instead of ≈ 185 kΩ with it, so it is ≈ 5× *more* sensitive to pickup on the breadboard, yet its hum fell from 12.5 to 6.7 mV. Scaled to the 185 kΩ the disc leaves, the breadboard contributes only ≈ 1.2 mV of S7-4's 12.5 mV.
3. **Why twisting didn't help much:** the input is single-ended (black lead at GND, red lead at a high-impedance node). Twisting cancels pickup from magnetic fields, which needs a low-impedance loop; here the pickup is mostly electric-field coupling onto the long red lead and the disc's upper electrode, which twisting doesn't cancel. The remedies for that are **shorter leads**, a **shield** (screened cable with the screen at GND), or a lower input impedance (Rb, at a cost to the tap band, S7-2).
4. **Next (proposed):** move the breadboard to the centre of the board and remake all disc leads short and equal (≈ 20 cm reaches every disc: centre to a disc is ≈ 177 mm), twisted, with a clean, dry joint instead of the in-line connector. Pass: both biases within 20 mV, 50 Hz no worse than the home check (1.19 / 1.60 mV), tap band ≤ 0.2 mV. A decisive alternative for the leak alone is to swap discs 1 and 4 between channels (the fault should follow the disc).

**Run S7-6** (`piezo-20261206-194442`, untouched 8 s). Changed together (the user's rebuild): breadboard moved to the centre of the board so both leads are the same length; each disc's leads go to a screw terminal on the breadboard, jumpered to GND and the + input (no in-line connector); discs now ≈ 200 mm apart. From T21:

| | in0 (disc 1) | in3 (disc 4) | Pass? |
|---|---|---|---|
| Bias | 1730 mV | 1814 mV | **no** (84 mV apart) |
| 50 Hz hum | **15.1 mV** | **3.5 mV** | in3: improved (S7-4: 6.7) but still above 1.60; in0: **no** |
| Tap band | **1.74 mV** | 0.25 mV | **no** / borderline |

**Findings:**
1. **Channel 4 improved** with the rebuild: 50 Hz 3.5 mV (lowest so far on S7) and tap band 0.25 mV, close to the 0.2 mV target.
2. **Channel 1 did not:** with equal leads it now has 4.3× channel 4's hum (S7-1: 2.3×), the bias is 84 mV off again, and its tap band is 7× channel 4's, with extra content at 5–25 Hz. Lead length is no longer a difference between the channels, and S7-5 cleared the breadboard side, so **the fault is in disc 1 itself or its original thin leads and their joint** (the part common to S7-1 to S7-6).
3. **Next test (one change):** swap the two discs at the screw terminals (disc 1 → channel 4, disc 4 → channel 1). Prediction: if the bias offset and high hum move to in3, disc 1 (or its own leads) is faulty and gets replaced from the spare discs; if they stay on in0, look again at channel 1's terminal and jumpers.

**Run S7-7** (`piezo-20261206-194738`, untouched 8 s): disc 1 replaced with a spare disc (instead of the swap). From T21: bias 1752 / 1806 mV (54 mV apart); 50 Hz **9.7 / 28.4 mV**; tap band 0.88 / 3.83 mV.

**Findings:**
1. **Channel 1 improved with the new disc** (50 Hz 15.1 → 9.7 mV, tap band 1.74 → 0.88 mV, bias gap 84 → 54 mV) but still fails every criterion.
2. **Channel 4, which wasn't meant to change, got 8× worse** (50 Hz 3.5 → 28.4 mV; output swinging ±80 mV). Its 50 Hz has sidebands at 46.5 and 53.7 Hz, i.e. the hum is being modulated at ≈ 3.6 Hz, as by something moving near the board or a contact being disturbed.
3. **So this run can't separate the disc from the surroundings.** Something other than disc 1 changed between S7-6 and S7-7: disc 4's wiring was disturbed during the swap, or the hum around the board changed (e.g. a person close to it). The hum level clearly depends on more than the circuit.
4. **Next (control, nothing changed):** repeat the same quiet run with nobody within ≈ 1 m of the board or leads. If in3 goes back to ≈ 3.5 mV, the S7-7 jump was the surroundings; if not, check disc 4's terminal.

**Run S7-8** (`piezo-20261206-195011`, untouched, nobody within ≈ 1 m): during the first 4 s both biases fell ≈ 70 mV together and in3's hum was 6.2 mV, then both settled; the table uses 5–8.7 s. From T21: bias 1769 / 1812 mV (43 mV apart); 50 Hz **19.4 / 3.4 mV**; tap band 0.38 / 0.25 mV.

**Findings:**
1. **Channel 4 is back to its S7-6 level** (3.4 mV against 3.5 mV), so the S7-7 jump came from the surroundings, most likely the user near the board. The first 4 s of this run (in3 at 6.2 mV, both biases falling together while the user moved away) show the same effect. **From now on, nobody stays near the board during quiet runs.**
2. **Channel 1 is bad with both discs:** 19.4 mV with the spare disc in a quiet room, 5.8× channel 4; its bias is 43 mV below channel 4's again. Replacing the disc did not fix it, so the earlier conclusion that disc 1 was faulty (S7-6, finding 2) is **not supported** (Appendix C, item to add once the cause is known).
3. What channel 1 has had in every run: its breadboard parts and contacts, its lead route, and the disc's position on the board. S7-5 (disc unplugged) cleared the bias side of the breadboard, but not a bad contact between the disc lead and the + input.
4. One explanation fits the numbers: **if the disc isn't actually connected** (a loose terminal or jumper), channel 1's + input sees only 1 MΩ at 50 Hz instead of ≈ 185 kΩ, ≈ 5.4× more pickup, close to the 5.8× measured, and any small leak shifts the bias.
5. **Next test (one change):** swap the two discs' connections at the breadboard (disc 4's leads into channel 1's terminal, and the other way round). If the high hum stays on in0, the fault is on channel 1's side of the breadboard (terminal, jumpers, Rb); if it moves to in3, it's the lead route or the disc position. A tap next to each disc at the end of the run checks that each disc is actually connected.

*Clarification from the user:* each disc has its own screw terminal, so S7-7 had replaced disc 1 **and** its terminal. S7-9 therefore swaps whole disc + terminal units between the channels; each channel keeps its own jumpers from the terminal position to its + input and GND, and the discs stay where they are on the board.

**Run S7-9** (`piezo-20261206-195534`, untouched, nobody near; a disturbance at ≈ 4 s, so the table uses 5–8.7 s). Channel 1 now has disc 4's unit, channel 4 the spare's. From T21: bias 1746 / 1544 mV; 50 Hz **19.9 / 3.6 mV**; tap band 0.37 / 0.21 mV.

**Findings:**
1. **The hum stays on channel 1** (19.9 mV, against 19.4 mV in S7-8), and channel 4 stays low (3.6 mV) with the spare disc that had been on channel 1. **So the hum is on channel 1's side of the breadboard** (its jumpers from the terminal, Rb, Rs, the +in jumper, or op-amp A's input), not the disc, terminal or lead route.
2. **The bias offset moved with the unit:** channel 4 is now the low one (1544 mV, ≈ 200 mV below channel 1, and drifting 31 mV), and channel 1 is normal. This is a second, separate effect that follows the spare disc + terminal.
3. ≈ 5.8× more hum is what channel 1 would show if its + input weren't connected to the disc at all (1 MΩ alone instead of ≈ 185 kΩ). A tap test checks this directly.
4. **Next (tap check):** 3 firm taps next to each disc. Pass: each disc's taps appear on its own channel well above the noise. If channel 1 barely responds, its terminal-to-input jumper isn't making contact.

**Plan: channel and disc swap tests (written 7 Dec, before channels 2 and 3 are built).** These separate faults in the channels from faults in the discs, which S7-1 to S7-9 kept mixing up.
- **Common protocol for every run:** nobody within ≈ 1 m for 8 s of quiet, then 3 coin drops (the same coin from the same height, e.g. 100 mm, onto a mark 25 mm from the disc under test), then stand back. A coin drop is far more repeatable than a finger tap. Each disc + terminal unit keeps its own screw terminal; only the unit moves.
- **M1, one disc on every channel:** the same disc unit (one that has been quiet so far) on channels 1, 2, 3, 4 in turn, the disc itself staying put on the board. Then repeat channel 1 at the end to measure drift in the room. Pass: 50 Hz within ±3 dB across channels and ≤ 1.6 mV; coin-drop peak within ±1 dB across channels (same gain ×3; 1 % resistors give ≈ ±0.2 dB); all biases within 20 mV of each other.
- **M2, every disc on one channel:** each disc unit in turn on the best channel from M1, each placed at the same spot on the board with the same coin-drop mark, so position doesn't change. Pass: 50 Hz within ±3 dB across discs; coin-drop peak within ±3 dB (capacitance tolerance ±30 % and loose mounting, §13 saw 7.8 dB from mounting alone); bias within 20 mV of the channel's own M1 value. A disc that fails is set aside.

**Run S7-10** (`piezo-20261207-145911`, 7 Dec, 22.5 s; same wiring as S7-9: the disc at position 1 feeds channel 4, the disc at position 4 feeds channel 1). Quiet part (0.5–15 s, T21): 50 Hz 12.7 / 3.5 mV, tap band 1.45 / 0.19 mV. Then three taps next to position 1 at ≈ 16.3, 17.3 and 18.3 s; the second set (next to position 4) came after the recording ended.

| Tap-band peak (mV) | Tap 1 | Tap 2 | Tap 3 | Between taps |
|---|---|---|---|---|
| in3 (disc at position 1, tapped) | 12.2 | 38.1 | 50.7 | 1.0–1.5 |
| in0 (disc at position 4, ≈ 200 mm away) | 4.9 | 5.0 | 5.0 | 4.8–5.3 |

**Findings:**
1. **Channel 1 shows nothing at all from the taps**, not even the small response a disc 200 mm away always gave before (§9, taps 250 mm away still reached ≥ 30 dB above the noise). Channel 4 shows all three clearly, up to 34 dB above its background. Together with the hum ratio, this supports **channel 1's + input not being connected to its disc**. Not conclusive, because the taps next to channel 1's own disc were missed.
2. Channel 4 passes the tap-band criterion (0.19 mV ≤ 0.2 mV); its 50 Hz (3.5 mV) still fails the 1.6 mV mark.
3. **Next:** check channel 1's path from the screw terminal to the op-amp with a meter or by reseating: terminal → e16 jumper, Rs 100k (c16–c14), +in jumper (a14–a32), and the GND jumper from the terminal. M1 (one disc on every channel) then retests it with coin drops.

**Run S7-11** (`piezo-20261207-150406`, 33.8 s, wiring as S7-10, tap check repeated). Quiet part (0.5–9 s, T21): 50 Hz 16.9 / 2.7 mV, tap band 1.26 / 0.07 mV. Two sets of three taps:

| Tap-band peak (mV) | Set 1 (≈ 9.5–11.3 s) | Set 2 (≈ 14.8–16.3 s) |
|---|---|---|
| in0 (channel 1, disc at position 4) | **18, 38, 34** | 14, 13, 33 |
| in3 (channel 4, disc at position 1) | 5, 11, 11 | **27, 24, 74** |

**Findings:**
1. **Channel 1 is connected:** each set is largest on the channel of the disc next to it, and channel 1's response to taps at its own disc (up to 38 mV) is comparable to channel 4's (up to 74 mV; finger taps vary by several dB). **S7-10's finding 1 (channel 1 not connected) is not supported**; in S7-10 the taps at position 1 didn't reach channel 1 at all, which is still unexplained (Appendix C).
2. **The hum problem on channel 1 is real and separate from the disc:** 6× channel 4's 50 Hz, with every disc and terminal unit tried. The input-disconnected explanation is ruled out, so the remaining candidates are on channel 1's breadboard side: a pickup path near op-amp A's input (the long +in jumper a14–a32, Rb, Rs), or the output lead from e26 to Bela analog in 0 running near a mains source.
3. Channel 4: tap band 0.07 mV (passes), 50 Hz 2.7 mV (still above 1.6 mV).

### M1: one disc on every channel (7 Dec, all four channels built)

**Setup:** channels 2 and 3 built to the same S7 layout. One disc + screw-terminal unit moved between channels; the disc stays put on the board; the other three channels have no disc. 20 s runs, nobody within ≈ 1 m.

**Protocol change (agreed with the user before the runs):** the coin drops planned for M1 were dropped. M1 now measures hum only, as four quiet runs (one per channel) plus a repeat of the first channel to measure room drift. Gain matching across channels is left for a later tap or coin test.

**Pass criterion (from the plan):** 50 Hz within ±3 dB across channels and ≤ 1.6 mV. Because the room's level drifts, each channel is also judged by the ratio of its hum to the mean of the three empty channels in the same run.

**Before the valid runs:** a first attempt with coin drops (`161442`) and three quiet runs on channel 4 (`161631`, `161750`, `161913`) got steadily worse, up to 1.9 V p-p at 5–40 Hz and 117 mV in the tap band. The user reseated the connections and the next run (`162059`) was clean. These runs show an intermittent connection, not hum; they are in Appendix A as fault evidence only. `162210` caught the disc being swapped and is not used.

**Results (T22):**

| Disc on | 50 Hz (mV) | Ratio to empty channels | Tap band (mV) |
|---|---|---|---|
| Ch 4 (M1-1) | 5.8 | 1.61 | 0.37 |
| Ch 1 (M1-2) | 6.1 | 1.73 | 0.22 |
| Ch 2 (M1-3) | **1.9** | **0.58** | 0.10 |
| Ch 3 (M1-4, disturbed) | 2.7 | 0.81 | 2.04 |
| Ch 4 again (M1-5) | 3.1 | 1.58 | 0.43 |

**Findings:**
1. **Channels 2 and 3 pick up ≈ 2.5× less hum than channels 1 and 4** (ratio 0.58–0.81 against 1.58–1.73; ≈ 8 dB). M1 fails the ±3 dB criterion. Channel 2 (1.9 mV) is closest to the 1.6 mV target. Same disc, same op-amp chip and part values, so the difference is in the wiring of each pair (input jumper route, output lead to the Bela, or position on the breadboard).
2. **The method holds:** channel 4's ratio repeated (1.61 → 1.58) although the room's level fell ≈ 1.8× between M1-1 and M1-5.
3. **Channel 1 is no longer worse than channel 4** (1.73 vs 1.61). Its 6× excess in S7-1 to S7-11 is gone after the rebuild and reseat, so it was a wiring fault, not the channel's design.
4. **Empty channels don't hold their bias:** with no disc connected, a channel's output sits at 0.6–1.2 V and drifts down by tens of mV over 20 s; with the disc connected it sits at 1.86–1.96 V and is steady. With Rb 1 MΩ to Vref an empty input should sit at Vref. So Rb or Vref isn't connected as drawn on the channels. Not yet checked with a meter.
5. **Next:** compare channel 2's wiring with channel 1's and 4's and copy the quieter route. Meter Vref and each + input with and without a disc. Then M2 (every disc on channel 2).

### Burst fault after rewiring channels 1 and 4 (7 Dec)

**Layout check (before any change):** in the S7 layout, channels 1 and 4 are the left half of the breadboard (columns 14–32) and channels 2 and 3 the right half (34–52), mirrored with equal jumper and part lengths. So M1's 2.5× difference isn't the circuit; it is something on or near the left half.

**Change:** the user rewired several connections on channels 1 and 4 to make them more secure (more than one change at once; details not recorded). Test: quiet run, disc on channel 4. Pass: ratio to empty channels ≤ 0.8 (channels 2/3 level).

| Run | Setup | Disc channel 50 Hz (mV) | Disc channel filtered 60 Hz–1 kHz | Result |
|---|---|---|---|---|
| `164452` | Disc on ch 4 after rewiring | 9.0 (ratio 2.78) | bursts 100–500 mV throughout; ch 3 copies ≈ 10 % | **Fail**, worse than M1-5 (1.58) |
| `164702` | Wiggle test, ch 4 | — | bursts 100–740 mV almost the whole run | Inconclusive (flawed test, see below) |
| `164907` | Disc unplugged from ch 4's terminal | 24 (open input) | **6–7 mV peaks, steady** | Bursts gone: fault is in the disc unit |
| `165104` | Disc unit (disc + terminal) on ch 2 | **2.0** | mostly 1–7 mV, sporadic bursts 15–57 mV; tap band 1.5 mV | Bursts follow the disc, ≈ 10× smaller |

**Findings:**
1. **The bursts come from the disc unit** (disc, its leads or its screw terminal), not channel 4's breadboard side: they stop when the disc is unplugged and follow it to channel 2. They are smaller on channel 2, consistent with an intermittent contact that changes each time it is moved. The same disc was clean on channel 2 in M1-3 (tap band 0.10 mV), so the fault appeared after M1.
2. **The wiggle test was badly designed:** with the disc connected, moving its leads shakes the disc, which then picks up the movement as signal, so every wiggle shows. To find a bad joint, wiggle with the disc unplugged (or replaced by a fixed capacitor).
3. **Channel 2 keeps its low hum** (2.0 mV, against 1.9 mV in M1-3).
4. **Channel 3 copies channel 4 at ≈ 10 %** during the bursts (`164452`, `164702`). For TDOA a tap on disc 4 would then also show on channel 3. Channels 3 and 4 share the bottom half of the board; not yet investigated.
5. **An empty screw terminal is an antenna:** channel 4 with the terminal still attached but no disc read 24 mV of hum (`164907`); with the terminal unit removed it read 2.75 mV (`165104`).
6. **Empty channels 1–3 sit at 0.5–0.75 V** while empty channel 4 sits at 1.65–1.75 V. An empty input should sit at Vref through Rb, so the + inputs of channels 1–3 seem to be held low by something other than Rb. Meter check pending.
7. **Next:** check the disc's solder joints and tighten its screw terminal, then a quiet run on channel 2 (pass: tap band ≤ 0.2 mV, no bursts). Then M2.

### M2: every disc on channel 2 (7 Dec)

**Setup:** channel 2 (the quietest in M1). Each disc + its own screw terminal in turn, at the same spot on the board. Reflowing disc 1's joints wasn't possible, so it was tested as it was. Discs labelled 1–4 by the user; backups not yet tested.

**Protocol:** 25 s runs. Stand ≥ 1 m away, then 3 drops of a small object from ≈ 100 mm onto a mark ≈ 25 mm from the disc (repeatable strength, unlike finger taps), then stand back. The drops came at the user's own timing, so the analysis finds them in the recording (filtered peaks > 100 mV) and measures quiet only in 1 s slices at least 1 s from any event (`m2_discs()` in `make_figures.py`).

**Pass criteria (from the plan):** hum ratio to the empty channels within ±3 dB across discs; drop peak within ±3 dB of the middle disc; tap band ≤ 0.2 mV with no bursts.

**Results (T23):**

| Disc | 50 Hz (mV) | Ratio | Tap band (mV) | Drop peaks (mV) | vs middle (dB) | Verdict |
|---|---|---|---|---|---|---|
| 1 | 1.93 | 0.63 | 0.19 | 127, 127, 136 | −3.9 | Hum pass; sensitivity just outside ±3 dB (see finding 2); showed bursts earlier (B-1 to B-4) |
| 2 (first run) | **13.6** | **3.65** | 1.48 | 149, 173, 194 | −1.2 | **Fail: hum +14 dB** |
| 3 | 2.66 | 0.84 | 0.32 | 210, 221, 250 | +1.0 | Pass (tap band marginal) |
| 4 | 2.20 | 0.70 | 0.27 | 146, 174, 177 | −1.1 | Pass (tap band marginal) |
| 2, terminal redone | 2.38 | 0.76 | 0.47 | 230, 244, 250 | +1.8 | Pass (tap band raised by movement near the board, 1–7 s) |

"vs middle" is against the median of the current four discs (198 mV), counting disc 2 after its terminal was redone. Before the redo, the middle was 174 mV and disc 1 sat at −2.7 dB.

**Findings:**
1. **Disc 2's hum was its screw terminal.** First run: ratio 3.65, 5× the others on the same channel, with normal sensitivity. After the user redid its screw terminal (nothing else changed): ratio 0.76, in line with discs 1, 3, 4 (0.63–0.84). All four discs now pass on hum.
2. **Sensitivity spread is ≈ 5.7 dB** (disc 1 lowest at 127 mV, disc 2 highest at 244 mV). Disc 1 falls 3.9 dB below the middle, just outside ±3 dB. But the drop method's run-to-run repeatability isn't measured: within a run the three drops agree within ≈ 2 dB, while disc 2 changed by 3.0 dB between its two runs (partly the terminal, partly drop variation; can't separate them). So ≈ 3 dB differences are at the method's resolution. Decision 25: keep all four and calibrate gain per channel in software.
3. **Disc 1 showed no bursts this time** (largest quiet peak 3.9 mV) after bursts of up to 500 mV earlier. Its fault is intermittent; it is the first to replace with a backup if bursts return or if its low sensitivity matters.
4. **Tap band 0.27–0.47 mV on discs 2–4 is slightly over 0.2 mV** without bursts; hum harmonics at 100–150 Hz and movement near the board fall in this band, so this is marginal, not a disc fault.
5. **Next:** fit the four discs to the four channels for the 2D grid. Channels 1 and 4's extra hum (M1), channel 3 copying channel 4 at ≈ 10 %, and the empty-channel bias are still open. A repeat of one disc's drops in a second run would measure the drop method's run-to-run repeatability.

### Four discs mounted: quiet checks (7 Dec, step 12d shortened)

**Decision (time):** steps 12c (bonding stability) and the full 12d crosstalk test were cut to save time; instead a quiet check of all four channels, repeated after each fix, before recording the grid (decision 26).

**Setup:** discs 1–4 bonded at the corners of the 250 mm square, disc *n* on channel *n*. Pass: no bursts (filtered 60 Hz–1 kHz peaks of a few mV only) and 50 Hz ≤ 12 mV on every channel.

**Results (T24):** ten 20 s runs (one 120 s) while faults were found and fixed:

| Run | What changed | Result |
|---|---|---|
| Q1 | Mounted | Ch 4 hum 27.5 mV (others 0.5–4.0) |
| Q2–Q4 | Disc 4 rechecked, power/GND reseated | Bursts on all four channels at once, ratio 2 : 1 : 1 : 2 (ch 1, 4 double), up to 474 mV; gone after reseating except when someone moved |
| Q5 | Disc 4 → backup B1 | Ch 4 unchanged (26.2 mV): not the disc |
| Q6 | Jumper doubling each lead in turn (done on ch 1 by mistake) | Ch 4 unchanged; ch 1's leads intact |
| Q7 | Ch 1's disc leads reversed (meant for ch 4) | **Ch 1 hum 4 → 16.4 mV**: polarity matters (brass on + input ≈ 4×) |
| Q8 | Ch 1 restored; ch 4's leads checked | Ch 4 26 → ≈ 11 mV in still seconds; shared bursts while the user moved |
| Q9 | Still check | Ch 3 100 mV (lead knocked during work on ch 4) |
| Q10 | Ch 3's leads reseated | **Pass:** 4.2 / 0.5 / 1.6 / 10.4 mV, filtered peaks ≈ 1–2 mV, no bursts |
| Q11 | Next session, workspace cleared, user reported sitting still | **Fail:** quiet for 15 s (3.1 / 1.0 / 2.1 / 7.6 mV), then a slow (few Hz) shared burst from 16 s to the end, up to 920 / 480 / 490 / 850 mV, ratio 2 : 1 : 1 : 2 |
| Q12 | Rerun, nothing changed | **Pass, marginal:** hum 3.3 / 1.2 / 2.4 / 7.0 mV; small shared bursts up to 13 / 6 / 6 / 11 mV in the first 10 s (after the 30 mV start-up transient), then 0–4 mV |
| SYN-CAM | none (generated in a temporary folder by `make_figures.py camera`, seed 1) | Synthetic video + 4-channel WAV, known truth | 30 taps at 9 points, 1 silent burst, 1 extra click | Tool test only, not evidence about the board | TC1, fig. C1, §13a |
| LIVE-1 | `live-taps-20261207-224432.csv` (live mode log, no audio/video kept) | Free tapping, first live use | Wire blobs detected off the board, each tap retriggered 2–3× | **Fault only**: shows the off-board detection and retrigger problems fixed in §13a | §13a first live use |
| LIVE-2 | `live-taps-20261207-225748.csv` | Free tapping, 32 points, before guided mode; `b` not pressed | First 32 taps 2.8 / 7.0 mm corrected; strays after F5 pushed max to 14.8 mm | Superseded by LIVE-4 (taps not tied to points, strays scored) | §13a |
| LIVE-3 | `live-taps-20261207-230127.csv` | Free tapping, old code | 32 taps, then 3 min of no-finger clicks (no_tip) | **Not used**: user restarted the calibration from scratch | — |
| LIVE-4 | `live-taps-20261207-231258.csv` + `live.camsetup.json` | Guided round A2 → F5, fresh disc-centre reference, yellow band | 32/32 points, corrected RMS 2.9 mm, max 6.5 mm | **Valid evidence** for live labelling accuracy (one tap per point; F row retaken twice, kept attempt the worst) | TC2, §13a |
| FREE-1 | `piezo-20261207-233823.wav` + `live-taps-20261207-233717.csv` → `labels-piezo-20261207-233823.csv` | Free finger tapping, live camera labels + Bela, 120 s (recorder cap) | 105 events, 94 labelled, sync 5.1 ms RMS | **Valid**: training data (first 2 min only; 11 real taps unlabelled by the dip test) | TC3, §13a |
| CTRL-1 | `piezo-20261208-000317.wav` + `live-taps-20261208-000306.csv` → `labels-piezo-20261208-000317.csv` | Guided known points B2, B5, C3, D4, E2, E5 × 3, camera + Bela, 120 s | 16 events, all matched (5.0 ms); camera vs nominal median 4.9 mm, max 6.9 mm | **Valid**: control for the grid-vs-FREE-1 question (locator scoring in the main session) | §13a |

**Findings:**
1. **All four channels pass in Q10.** Channel 4 has the most hum (10.4 mV) but its filtered noise is ≈ 1–2 mV, ≈ 100× below a tap.
2. **Shared bursts** (all channels at once, ratio 2 : 1 : 1 : 2) appear when someone moves near the board or touches cables, and after the power and ground leads were disturbed. At up to 500 mV they are as large as a tap, so the grid must be recorded without touching the breadboard, Bela or cables, tapping with a pen or stick. The 2 : 1 ratio matches M1's left-half/right-half hum difference, so both probably share one coupling path on the left half (open question).
3. **Disc polarity matters:** reversing channel 1's leads raised its hum ≈ 4× (Q7), consistent with disc 2's terminal fault in M2.
4. **The wiring is fragile:** fixing one channel repeatedly disturbed another (Q2, Q9). Every grid session should start with a 20 s quiet check.
5. **Shared bursts also happen with nobody moving** (Q11, Q12). Their cause isn't found. Q11's burst was as large as a firm tap, so a burst during a grid run would look like a false tap: every grid run must be checked for shared, slow (few Hz) events and redone if it has one. Q12's small bursts (≤ 13 mV) are below the 20 mV event threshold.

### 2D grid (step 12e)

**Setup:** four discs mounted, circuit S7 on all channels, quiet check Q12 passed. The grid is 6 × 6 points at 50 mm spacing covering the 250 mm square between the disc centres: rows A–F at 35, 85, 135, 185, 235 and 285 mm from the top edge (the disc 1 and disc 2 side), columns 1–6 at the same distances from the left edge (disc 1's side). This replaced a first 5 × 5 plan (60–260 mm), which left the outer 25 mm band next to the discs uncovered (decision 29).

**Protocol:** one recording per row (110 s). Wait 5 s, then for each point in turn 5 moderate fingertip taps about 1 s apart, with a 3 s pause between points. Nobody touches the breadboard, Bela or cables. Taps are split into points offline: events are filtered peaks ≥ 20 mV (60 Hz–1 kHz), and a gap over 2 s starts a new point. Each point must have 5 events. An event whose 1–10 Hz content is more than 0.25 of its tap-band peak is flagged as a possible shared burst. Real taps on the board measured ≤ 0.22, and Q11's burst 0.3–60.

**Results:**

| Row | Recording | Points | Notes |
|---|---|---|---|
| A | `piezo-20261207-201716` | A2–A5: 5 taps each, slow ratio ≤ 0.22 | A1 and A6 (on the disc centres) not usable: 9 and 6 events for 5 taps, the disc under the finger swings 1.2–2 V (30–60× the other channels) with slow ratio 2–85; no clipping (raw 214–3392 mV) |
| B | `piezo-20261207-202306` | B1, B2, B3, B6: 5 taps each, slow ratio ≤ 0.18. B4: 4 usable (one tap at 32.3 s only 17 mV, below threshold; the tap at 33.5 s has a slow step on ch 4 alone, 89 mV, flagged). B5: 4 usable | B5's first tap (36.65 s) coincides with a shared burst (1–10 Hz 76 / 47 / 47 / 78 mV, the 2 : 1 : 1 : 2 pattern) and is dropped |
| C | `piezo-20261207-202621` | C2, C3, C5, C6: 5 taps each, slow ratio ≤ 0.11. C1: 6 events (an extra, weaker first event at 6.0 s, 26 mV; the last 5 are used). C4: 4 detected (one tap below the 20 mV threshold; C4 is near the centre, so all channels are small, 20–70 mV) | No bursts. On the middle row, ch 1 ≈ ch 4 and ch 2 ≈ ch 3, as the symmetry predicts |
| D | `piezo-20261207-202901` | D1, D2, D3, D5, D6: 5 taps each, slow ratio ≤ 0.12. D4: 3 detected (two taps below the 20 mV threshold; near the centre, peaks only 13–57 mV) | No bursts. Ch 4 is largest on the left (D1, D2), ch 3 on the right (D5, D6), so ch 4 is the bottom-left disc and ch 3 the bottom-right |
| E | `piezo-20261207-203121` | All six points: 5 taps each, slow ratio ≤ 0.22 | No bursts. Unexpected: at E6 (and D6) ch 4, the far bottom-left disc, is as large as ch 3, the nearest disc (E6: 96–184 vs 107–197 mV), while at E5 ch 4 is half of ch 3. Not yet explained (open question) |
| F | `piezo-20261207-203350` | F2–F5: 5 taps each, slow ratio ≤ 0.07 | No bursts. F4 (right of centre) is larger on ch 4 than on ch 3, the same pattern as D6 and E6 |

**Findings:**
1. **Tapping directly on a disc doesn't give a board tap.** The fingertip presses the disc itself, which gives a large slow swing and a second event on release. The four corner points are left out for now, so the grid has 32 points (decision 30). They could later be added 15 mm in along the row, just off the disc.
2. **Away from the discs the taps are clean,** and the channel sizes follow the distances as expected: A2 largest on channels 1 and 4, A4 similar on all four, A5 largest on channels 2 and 3.
3. **The grid is complete: 155 usable taps on 32 points,** at least 3 per point (A 20, B 28, C 29, D 28, E 30, F 20). Only one shared burst landed on a tap (B5), and the slow-content check caught it.
4. **Points near the centre lose taps** (C4: 4, D4: 3), because every channel is small there (13–70 mV against the 20 mV threshold). The locator will need a lower threshold or a summed-channel detector near the centre.
5. **Channel 4 reads high on the right half** (D6, E6, F4: ch 4 ≈ or > ch 3, though disc 3 is nearer). The likely cause is the per-disc sensitivity difference found in M2 (decision 25), which the templates absorb because they're per channel. It matters for any method that compares channel levels, so it is listed as an open question.

### Offline method comparison (step 12f)

**Test and pass criterion** (from the plan, 12f): locate taps at points the method hasn't seen; RMS error ≤ 20 mm. The better method goes live. There's no separate off-grid test set (it was skipped for time), so "leave one point out" stands in for it: every tap at a point is removed from the calibration data, and that point's taps are located from the other 31 points.

**Data:** the 12e grid, 154 taps on 32 points (the two burst-flagged taps excluded: B4 at 33.5 s with a slow step on ch 4, and B5's first tap). Discs at (35, 35), (285, 35), (285, 285) and (35, 285) mm from the top-left corner for channels 1, 2, 3 and 4.

**Methods** (`grid_methods()` in `make_figures.py`):
- **Template matching:** each tap's 4-channel tap-band window (5 ms before its start to 15 ms after), concatenated; score = peak normalised cross-correlation with a stored tap, lags ±2 ms (as in §10). *Nearest tap:* the position of the best-scoring other tap. *Best point / 3 best:* each point scored by its best tap; the position is that point, or a score-weighted mean of the 3 best points (to interpolate).
- **TDOA:** time differences for the 6 disc pairs, position by least squares on a 2 mm grid, wave speed chosen (leaving the point out) from 10–400 m/s. Two ways of getting the time differences: cross-correlation of the tap-band windows (the best 1D method, T14), and first arrival on the raw signal (first sample beyond 10× the baseline SD after removing a fitted 50 Hz sine).

**Results** (T25, per point in T26):

| Method | Test | RMS error | Median | Within 25 mm |
|---|---|---|---|---|
| Template matching, nearest tap | Point seen (one tap out) | 20.9 mm | 0 mm | 88% |
| Template matching, best point | Point unseen | 59.5 mm | 50 mm | 0% |
| Template matching, 3 best points | Point unseen | 53.8 mm | 49 mm | 11% |
| TDOA, cross-correlation | Point unseen | 125 mm | 115 mm | 8% |
| TDOA, first arrival | Point unseen | 74.8 mm | 66 mm | 6% |

![2D methods](figures/fig_grid_methods.png)

**Findings:**
1. **No method meets the ≤ 20 mm criterion at unseen points.** The best, template matching with the 3 best points, has 54 mm RMS. It lands on a neighbouring grid point instead of between points: the tap signatures change too much over 50 mm to interpolate.
2. **Template matching works at calibrated points:** 88% of taps within 25 mm (median 0 mm), so it recognises which of the 32 points was tapped. Most of its errors are one step along a row; the largest is one A3 tap matched to B1 (112 mm).
3. **TDOA fails, as in 1D.** 54% of cross-correlation lags sit at the ±3.5 ms search limit: the waveforms at discs 50 and 300 mm away are too different (dispersion, reflections) to line up. First arrivals do pick the nearest disc first, but the far discs trigger late because their signal is weaker and spread out, so the best-fitting speed is an implausible 40 m/s and the error is 75 mm.
4. **What would meet the criterion:** calibration points closer together than 50 mm, so an unseen tap is always near a template. A 25 mm grid needs about 4× the taps (≈ 120 points); the camera tool (§13a) was built to collect dense labelled taps without marking a grid.

**Decision 31:** template matching goes live (12g), reporting the nearest of the 32 grid points. It's the better method on every test, but it only resolves the grid's 50 mm spacing; interpolation needs denser calibration (open question).

### Interpolation test: calibrated TDOA and calibrated amplitude (7 Dec)

**Question:** can a feature measured at the grid points be interpolated between them? TDOA should interpolate in principle (it's a smooth physical model), but its measured lags are biased (far discs trigger late). Calibrating the lags from the grid would remove the bias, *if* they're repeatable.

**Test and pass criterion:** (1) repeatability: a feature's change between neighbouring points (50 mm) must be much larger than its spread between taps at one point; (2) leave one point out, as in T25: each feature's per-point median is interpolated from the other 31 points (thin-plate spline) and the left-out taps are placed where the maps match best. Pass: RMS ≤ 20 mm. Results for all points and for the 16 inner points (neighbours on all sides, as for a tap between calibrated points). Code: `grid_interpolation()`.

**Results** (T27, T28):

| Feature or method | Change over 50 mm ÷ spread at one point | Unseen points, all 32: RMS / median | Inner 16: RMS / median / within 25 mm |
|---|---|---|---|
| First-arrival lags (calibrated TDOA) | 1.3–1.5 | 64 / 51 mm | 64 / 54 mm / 14% |
| Relative size at each disc (calibrated amplitude) | 7.2–8.3 | 67 / 66 mm | 36 / 14 mm / 69% |
| Amplitude + lags | — | 63 / 61 mm | **32 / 13 mm / 69%** |
| Template matching, 3 best points (T25) | — | 54 / 49 mm | 46 / 38 mm / 23% |

**Findings:**
1. **First-arrival lags aren't repeatable enough to calibrate.** Taps at the same point spread by 0.9–1.3 ms, almost as much as the lags change over 50 mm (1.2–2.0 ms). Calibrating them doesn't help (64 mm).
2. **The relative size of the tap at each disc is very repeatable** (change over 50 mm ≈ 8× the spread) and interpolates well between points with neighbours all round: median 13–14 mm, 69% within 25 mm. That is the best result at unseen points so far, ahead of template matching (38 mm median).
3. **It still fails the RMS ≤ 20 mm criterion** (32 mm on inner points), because of a few large errors, and it extrapolates badly to the outer ring (67 mm RMS over all points). A denser grid, or calibration points outside the 250 mm square, would address both.
4. This suggests a live locator that interpolates an amplitude (+ lag) map for continuous positions, with template matching as the check at calibrated points (open question; decision 31 stands until tested).

### Is TDOA limited by the hardware? (7 Dec)

**Question:** the time differences vary by about 1 ms between taps at one point (T27). Is that the hardware (ADC timing, bandwidth) or the board?

**ADC timing (from the Bela design, not measured here):** the four discs share the cape's single 8-channel ADC, sampled one channel after another on one clock at 44.1 kHz (`-C4`). The fixed offset between channels is at most ≈ 17 µs, and one sample is 23 µs. Both are ≈ 50× smaller than the 1 ms spread, and the offset is constant, so it would calibrate out. There are no separate converters to synchronise.

**Bandwidth (test):** the leading edge of a bending wave is its high frequencies, which the circuit's output RC (≈ 1.6 kHz) and the 60 Hz–1 kHz analysis band remove. If they were what blurred the arrivals, arrival times taken from higher bands of the same recordings (attenuated but not removed by the RC) should be more repeatable. Pass: lag spread at one point clearly below 0.9 ms. Code: `grid_hf_arrivals()`.

**Results** (T29):

| Band | Weakest disc: peak / noise | Onset on all 4 discs | Lag spread at one point |
|---|---|---|---|
| 60 Hz–1 kHz | 18 | 94% | 0.9–1.4 ms |
| 1–3 kHz | 11 | 55% | 5.4–8.5 ms |
| 2–8 kHz | 10 | 47% | 5.1–9.1 ms |
| 5–15 kHz | 4 | 0% | — |

**Findings:**
1. **Higher bands are worse, not better.** Above 1 kHz the farthest disc's signal is only ≈ 10× its noise, so its onset is missed on about half of taps and, when found, is often noise (5–9 ms spread).
2. **Removing the output RC wouldn't fix it.** It attenuates 1–3 kHz by only ≈ 3–6 dB, and 8 kHz by ≈ 14 dB; the far discs would need many times more high-frequency signal than that. MDF absorbs high frequencies over 250–350 mm, so the limit is the board, not the electronics.
3. **TDOA's limit is the wave in the board:** dispersion spreads the front, so a threshold catches it at a point that depends on the signal's size (distance, tap strength, disc sensitivity), and edge reflections arrive within about 1 ms. Neither faster sampling nor syncing changes that.

**Decision 32:** keep the front end (10k/10n output RC, 44.1 kHz, `-C4`); no hardware change for TDOA.

### Combined locator (7 Dec)

**Question:** template matching is reliable at calibrated points, the map between them. Does using template matching when a tap closely matches a stored tap, and the map otherwise, beat both?

**Test:** the same grid taps, scored on calibrated points (one tap left out; the map's per-point medians also leave that tap out) and on unseen points (the whole point left out). The switch threshold is the template score that gives the lowest seen + unseen RMS (chosen on the same taps, so slightly optimistic). Code: `grid_combination()`.

**Results** (T30), RMS / median / within 25 mm:

| Method | Point seen | Point unseen, all 32 | Point unseen, inner 16 |
|---|---|---|---|
| Template matching (nearest tap) | 21 / 0 mm / 88% | 59 / 50 mm / 0% | 56 / 50 mm / 0% |
| Map (amplitude + lags) | **19 / 5 mm / 92%** | 63 / 61 mm / 37% | **32 / 13 mm / 69%** |
| Combined (template if score ≥ 0.976) | **14 / 0 mm / 92%** | 60 / 50 mm / 25% | 38 / 50 mm / 43% |

**Findings:**
1. **The map is as good as template matching at calibrated points** (19 mm RMS, 92% within 25 mm, against 21 mm and 88%), so it passes the ≤ 20 mm criterion there, and it's much better between inner points. It's the best single method.
2. **The combination helps only on calibrated points** (14 mm). Template scores overlap too much (median 0.994 seen, 0.962 unseen): 40% of taps at unseen points still pass the threshold and get snapped to a grid point 50 mm away, which makes the inner-point result worse (38 mm against 32 mm).
3. The camera test with random taps (planned) is needed to choose between the map alone and the combination on taps that are neither exactly on nor exactly between grid points.


### Camera ground truth: every locator on free finger taps (7 Dec, late)

**Setup:** the camera labeller from the camera-ground-truth branch (iPhone camera, yellow band on the fingertip; TC2 passed at 2.9 mm RMS over the 32 grid points). The Bela recorded 4 channels with `piezo-recorder` while the user tapped freely anywhere on the board with a fingertip for 120 s (the recorder's limit). `camlabel.py livelog` matched camera taps to piezo events: 94 of the 96 camera taps inside the WAV matched, residual 5.1 ms RMS, not ambiguous. Labels: `recordings/labels-piezo-20261207-233823.csv`.

**Test:** every locator from 12f is calibrated on all 154 grid taps (12e, fingertip, ≈ 3 h earlier) and places each of the 94 free taps. Error = distance from the camera position. Nothing is tuned on these taps; the combined threshold is the one from T30. **Pass criterion** (as before): RMS ≤ 20 mm. **Control** (because the result was much worse than T28–T30): the same features calibrated on the other free taps of the same run, leaving one tap out (T32). Code: `free_taps()`, `free_tap_test()`.

**Results** (T31, T32), RMS / median / within 25 mm:

| Method | Calibrated on the grid (T31) | Calibrated on the other free taps (T32) |
|---|---|---|
| Map, amplitude + lags | 53 / 31 mm / 40% | 33 / 20 mm / 59% (3 nearest taps) |
| Map, amplitude only | 50 / 27 mm / 48% | 36 / 25 mm / 49% (3 nearest taps) |
| Template matching, nearest tap | 51 / 41 mm / 18% | **27 / 19 mm / 64%** |
| Template matching, weighted 3 best points | 44 / 32 mm / 23% | — |
| Combined (T30 threshold) | 52 / 32 mm / 36% | — |
| Calibrated TDOA (lag map) | 68 / 54 mm / 13% | — |
| TDOA, first arrival, 40 m/s | 57 / 51 mm / 7% | — |
| Baseline: always the centre | 89 / 84 mm / 3% | — |

Floor for the T32 column: the nearest other free tap is 12 mm away (median), 15 mm RMS.

![Free taps: camera position to estimate for the map, template matching (3 best) and TDOA](figures/fig_free_taps.png)

**Findings:**
1. **No method passes on free taps when calibrated on the grid.** All are 44–57 mm RMS, against 19–32 mm in the grid's own tests (T28, T30). Even taps within 10 mm of a grid point are placed 28–49 mm off (median, T31). Every method still beats the centre baseline (89 mm), so the grid calibration carries some information.
2. **The methods work when calibration and test come from the same session.** Calibrated on the other free taps, they reach 27–36 mm RMS from only 93 randomly placed taps (median 19–25 mm, against a 12 mm floor set by how sparse they are). Template matching gains most (51 → 27 mm), so the tap waveforms changed between the grid and this run more than the relative amplitudes did.
3. **Cause** (found by the known-points control below: the setup changed). Both sets are fingertip taps (Appendix C 21). Candidates: (a) the setup changed in the ≈ 3 h between them (camera rig, cables, discs or board moved, temperature); (b) tap style: the grid was 5 deliberate taps per point, free tapping is quicker and varies in strength, and the fingertip now wears the camera band; (c) camera label errors in free mode, which TC2 didn't test. **Control to separate them:** with the camera running, tap a handful of known grid points (e.g. B2, B5, C3, D4, E2, E5, 3 taps each). If the grid calibration places these well, the setup hasn't changed and (b) is the cause; if not, (a). The camera's positions for those known points check (c).
4. **TDOA is still the worst** on real random taps (57–68 mm), confirming decision 31's rejection with independent ground truth.
5. **Implication:** the grid's interpolation results (T28: 13 mm median between inner points) don't yet hold for taps in general. Calibrating from camera-labelled free taps in the live setup works and is cheap (≈ 90 labelled taps per 2-minute run), so more runs should move the T32 results toward the floor (decision 33).


### Known-points control (8 Dec, just after midnight)

**Question:** FREE-1 placed badly with the grid calibration (T31). Is that because the setup changed since the grid (≈ 3 h earlier, with the camera set up in between), because of how the free taps were made, or because of the camera's labels?

**Test:** with the camera and Bela both recording, the user tapped six grid points, B2, B5, C3, D4, E2 and E5, with 3 deliberate fingertip taps each, the same style as the grid. The camera tool guided each point (`live.py --points … --repeat 3`) and wrote the point into the labels CSV. **Pass criteria, set before recording:** camera within 10 mm of the nominal point (checks the labels); grid-calibrated map median ≤ 25 mm (setup unchanged). Code: `control_known_points()`.

**Results** (T33; 15 taps kept: 16 matched, 1 burst; one soft E5 tap under 20 mV and one E2 touch with no strike had no piezo event):

| Method (grid calibration) | RMS | Median | Max | Pass? |
|---|---|---|---|---|
| Camera position vs nominal point | 4.9 mm | 4.8 mm | 6.8 mm | **yes** (≤ 10 mm) |
| Map, amplitude + lags | 57 mm | 40 mm | 100 mm | **no** |
| Template matching, weighted 3 best points | 37 mm | 35 mm | 65 mm | **no** |
| Template matching, nearest tap | 41 mm | 50 mm | 71 mm | **no** |
| TDOA, first arrival | 65 mm | 47 mm | 140 mm | no |

Map error per point (median): C3 10, B2 25, E2 38, B5 47, E5 69, D4 100 mm. In the grid's own test the same taps would be expected at ≈ 19–21 mm RMS (T30).

**Findings:**
1. **The camera labels are good** (4.9 mm RMS at known points in free mode), so they are not why FREE-1 placed badly.
2. **The setup changed between the grid and the camera runs.** Deliberate taps on the grid's own points, the same style as the grid, are placed 35–40 mm off (median) by the grid calibration. Tap style isn't the explanation.
3. **The change is in the amplitude pattern, not a simple gain.** Against the grid's medians at the same points, ch 4 is relatively ≈ 2 dB louder, but the change varies by point (spread 3–5 dB per channel). Examples: at E5, ch 3 was 2× ch 4 on the grid and is now about equal; at C3 all channels are about half the grid's level. Something about how the board or discs are coupled moved. The cause (a disc bond, the board's supports, cables resting on it, or the board itself being moved while setting up the camera) is not known.
4. **Consequence:** a calibration only holds while the setup doesn't change, as on the second table (§12). The live locator must be calibrated in the setup it is used in, just before use. Camera-labelled free-tap runs make that quick (≈ 90 labelled taps per 2 minutes), which supports decision 33. How long a calibration lasts when nothing is touched is not yet measured: repeating this control later without touching anything would tell.


### Live 2D locator (step 12g, 8 Dec)

**Aim:** a live 2D display of where each tap lands, with the best method so far, calibrated on everything recorded.

**Design** (`projects/tap-locator-2d`; the stage 9 two-disc locator extended to four channels and two dimensions):
- `locator2d.h` holds the whole algorithm, with no Bela dependencies. The board runs it, and `tools/locator2d_tool.cpp` builds the same header on the Mac to make the template file and run the offline tests. The offline numbers therefore come from the code that runs live, not from a separate Python version.
- **In the audio thread:** a causal 60 Hz–1 kHz band-pass per channel (4th-order Butterworth high- and low-pass, as stage 9). A trigger fires when the sum of the four channels' noise-normalised levels exceeds 20, with 0.3 s between triggers. Then a 30 ms window (10 ms before the trigger to 20 ms after), decimated by 4.
- **In an auxiliary task:** normalised cross-correlation of the 4-channel window with every template, with lags ±2 ms and all channels shifted together. The position is the score-weighted mean of the camera or grid positions of the 5 best templates. A best score below 0.8 is shown as "not sure".
- **Calibration:** 262 taps, made up of the 153 grid taps (nominal points) plus the 94 FREE-1 and 15 CTRL-1 taps (camera positions). Grid label times are exported from `grid_taps()` to `labbook/calibration/grid-*.csv`.
- **Display:** `sketch.js` at http://192.168.7.2/gui shows the board, the discs, the 50 mm grid and the last 10 taps. The latest tap carries a ±17 mm ring for the typical error.

**Offline test** (T34; error against the camera; pass criterion RMS ≤ 20 mm):

| Calibration | k | Free taps (94, each left out) | Control taps (15, unseen) |
|---|---|---|---|
| Grid only | 5 | 23 / 20 mm / 64% | 13 / 6 mm / 93% |
| FREE-1 only | 1 | 22 / 16 mm / 73% | 20 / 14 mm / 67% |
| FREE-1 only | 5 | 18 / 14 mm / 86% | 12 / 8 mm / 93% |
| **Grid + FREE-1** | 5 | **17 / 13 mm / 86%** | **8 / 8 mm / 100%** |

![Live locator against the camera](figures/fig_live_locator.png)
*Figure: the live locator (grid + FREE-1 calibration, top 5) on the camera-labelled taps, from the per-tap output of the same C++ (`make_figures.py locator`). Left: each line joins the camera position to the estimate; free taps (red) each left out of their own match, control taps (blue) not in the calibration. Right: cumulative error. Free taps 17 mm RMS / 13 mm median, max 53 mm; control 8 / 8 mm, max 15 mm. The largest errors are scattered over the board, not clustered in one region.*

Detection: all 109 camera-labelled taps trigger (0 missed at threshold 20; threshold 40 misses 4). There are about 13 extra triggers in 2 minutes of free tapping, mostly second events after a tap. On the board, 12 s of quiet gave no triggers.

**Findings:**
1. **The live locator passes the ≤ 20 mm target** on free taps (17 mm RMS, 86% within 25 mm), the first 2D method to pass on taps that aren't on calibration points.
2. **Calibrating on everything helps a little** (17 mm against 18 mm with FREE-1 alone, 8 mm against 12 mm on the control), so the live templates use all of it. Averaging the 5 best templates beats taking the single best (18 against 22 mm).
3. **This pipeline is much better than the offline template matching in 12f** with the same data: the grid alone gives 23 mm on free taps here, against 51 mm in T31. The differences are a causal filter applied the same way to calibration and test taps, windows aligned on the trigger rather than on an onset walked back through a zero-phase-filtered signal, and top-5 averaging. This changes the reading of T31 and T33 (Appendix C 22).
4. **Speed:** the first build took 1.49 s per tap to match on the board, so the display lagged. Computing the window's norm once per lag instead of once per template, and accumulating in float with 4 partial sums, cut it to 0.20 s (self-test at start-up) with identical offline results (T34). Decimating by 8 instead of 4 would roughly quarter it again, but would need retesting.
5. **Display:** a "Rotate board 90°" button turns the drawing so it matches how the board sits in front of the user; the choice is remembered by the browser.
6. **Not yet tested:** accuracy live on the board, logged against the camera. The user confirmed it works and places taps plausibly (8 Dec).


### Wireless link to an ESP32-C3: design, test plan and first results (8 Dec)

**Idea:** make the table a wireless peripheral. The Bela keeps all sensing and matching; an ESP32-C3 Super Mini only carries the result (one line per tap, about 30 bytes, at most ≈5 taps/s because a match takes 0.2 s). A second ESP32 can't replace the Bela: its ADC is noisy and non-linear and can't sample four channels in sync at 44.1 kHz, which the template matching needs.

**Setup:**
- **Link:** the C3 plugs into the BeagleBone's USB-A host port: one cable for data and 5 V, no jumpers. It enumerates as `/dev/ttyACM0` (USB-Serial/JTAG, standard `cdc_acm` driver), so the Bela writes to it with its `Serial` library from an auxiliary task, never from `render()`.
- **Firmware** (`esp/`, PlatformIO): one source, two builds, `c3-wifi` (UDP port 4210, mDNS `taplink.local`, modem sleep off) and `c3-ble` (Nordic UART service, name `taplink`). One radio per build because Wi-Fi and BLE share the C3's antenna and would time-share it if both ran. The C3 forwards every line from the Bela unchanged, answers pings (`P,<id>` → `Q,<id>`), and has a generator of fake taps (`G,<hz>,<n>`) so the radio can be tested without the Bela.
- **Line format** (also what `tap-locator-2d` will send): `T,<seq>,<x mm>,<y mm>,<score>,<sure>,<src>`. The receiver counts gaps in `seq`; BLE notifications have no delivery report.
- **Receiver:** `tools/esp_link/taplink.py` on the Mac (`bleak` for BLE). One-way latency is taken as RTT / 2 from pings. Logs go to `labbook/esp_link/`.
- **Circuit:** unchanged (S7). The MCP6004 and the Vref dividers run from the Bela's 3.3 V regulator, while the C3 draws from the USB 5 V, so its transmit current spikes (≈300 mA on Wi-Fi, ≈100 mA on BLE) reach the analog side only through the regulator and the shared ground. That is better than the old LM358 on SYS_5V, but it has to be measured.

**Tests** (one change at a time, each radio separately):

| Test | Setup | Pass criterion |
|---|---|---|
| L1 link only | C3 on the Mac's USB (power only); `taplink.py --radio <r> test1`: 500 pings at 20 Hz, then 1000 fake taps at 5 Hz | Delivery ≥ 99.9 % and one-way p95 < 30 ms |
| L2 Bela → C3 | C3 on the Bela; `./bela.sh run serial-link <s>` (fake taps at 5 Hz from the Bela); `taplink.py listen` | Same as L1 |
| L3 noise (done, below) | `piezo-recorder` (unchanged), quiet table, 30 s each: N0 C3 unplugged / N1 plugged into the Bela, Wi-Fi joined, idle / N2 plugged, sending continuously (`taplink.py --radio wifi busy --hz 23`) / N3 unplugged again. Analysis: T36 (`make_figures.py noise`), method of T24 | Tap band within ±1 dB of the mean of N0 and N3 on every channel, and the filtered max peak at most 2× theirs. N0 and N3 must agree within 1 dB |
| L4 floating | As L3 with the Bela on a power bank (Mac unplugged) | Tap-band noise within 3 dB of grounded; else "wireless data, wired power" |
| L5 real taps | `tap-locator-2d` sending over the link; short known-points run | Locator error unchanged; every tap delivered |

L4 is the real risk, not the radio: T3 (§7) showed hum rising from 0.04 to 4.2 mV, with harmonics in the tap band, when the system floats, which is why the system is run grounded through the Mac's earthed charger (decision 7). A battery-powered table floats.

**L4 result (10 Dec, 00:36–00:46, functional test).** Bela moved from the Mac's USB to a power bank, so the whole system floated; `tap-locator-2d` (three channels, decision 52; strength gate 15 mV) set to run on boot (`make startuploop`); output only through the C3 and the Cloudflare relay, logged on the Mac by `cloud_watch.py` (`labbook/esp_link/cloud-watch-20261210-003610.csv`). The relay saw the board go offline at 25 s and back at 103 s (boot and locator start ≈ 78 s; tap numbers restart at 1). No recording was made on battery, so the planned noise criterion (within 3 dB) was **not measured**; what was measured is the locator's own confidence:

| Phase | Confident taps (score) | "Not sure" triggers |
|---|---|---|
| USB, grounded (0–25 s) | 3 (0.93–0.95) | 0 |
| Power bank (103–168 s) | 43 (0.86–0.99, median 0.96) | 0 |
| Power bank, enclosure lid fitted (168–599 s) | 138 (0.80–0.98, median 0.93) | 355 (0.8 per second, scores 0.1–0.7) |

Findings: on battery the locator works as on USB (no loss of confidence), so the floating supply did not cost locating performance. Every tap was delivered over the relay. From the moment the user fitted the enclosure lid, the detector also fired up to every 0.3 s (the refractory limit) with nobody tapping. These triggers pass the 15 mV gate (so they are not the small vibrations of T46), land mostly near (180, 45) and (175, 270), and are all flagged "not sure", so the display ignores them; real taps between them still scored 0.80–0.98. The same pattern (stretches of continuous ≈ 0.3 scores) appeared twice in the overnight log on USB (9–10 Dec), so the lid is the likely trigger but the mechanism (lid pressing or rattling on the board, cables or breadboard) is not established (open question 00f). User's judgement: acceptable, since performance was not affected.

**Build:** the firmware builds with the `pioarduino` platform 55.03.311 (Arduino core 3.3.11, BLE on NimBLE). The stock `espressif32` platform's RISC-V toolchain is x86-only and this Mac has no Rosetta; 54.03.21's esptool 5.0 fails with click 8.3; releases after 55.03.311 need PlatformIO Core 6.2 (installed: 6.1.19). Sizes: `c3-ble` 1.03 MB flash / 41 kB RAM, `c3-wifi` 0.76 MB / 26 kB. The BLE receiver has to be started from the app's Terminal panel: run from the agent's shell, macOS kills it (TCC, exit 134) because that process has no Bluetooth usage description, whatever the permission setting.

#### L1 results: link only (8 Dec)

**Setup:** C3 on the Mac's USB for power only, on the desk next to the Mac. BLE: Mac as central, `bleak`. Wi-Fi: home network, RSSI −53 dBm, C3 modem sleep off. **Protocol:** `taplink.py --radio <r> test1`, i.e. 500 pings at 20 Hz then 1000 generator taps at 5 Hz; one change between runs. **Pass:** delivery ≥ 99.9 % and one-way p95 < 30 ms.

| Run | Radio / setting | Pings answered | RTT median / p95 / max (ms) | One-way median / p95 (ms) | Fake taps delivered | Interval jitter p95 (ms) | Slow pings (RTT > 20 ms) | Verdict |
|---|---|---|---|---|---|---|---|---|
| L1-a | BLE, interval left to the Mac | 500/500 | 50.4 / 70.0 / 124.7 | 25.2 / 35.0 | 1000/1000 | 21.0 | 100 % | FAIL |
| L1-b | BLE, C3 asks for 15 ms; Mac kept 30 ms | 500/500 | 50.2 / 68.6 / 128.2 | 25.1 / 34.3 | 1000/1000 | 21.0 | 100 % | FAIL |
| L1-c | Wi-Fi UDP, modem sleep off | 500/500 | 6.9 / 80.7 / 114.5 | 3.5 / 40.3 | 1000/1000 | 79.4 | 19 % | FAIL |
| B2 | `labbook/esp_link/wifi-gen-20261208-021457.csv` | Wi-Fi bridge firmware, C3 on the Mac's USB | 125 fake taps at 5 Hz over 25 s | Yes (keepalive check) | §16 Wi-Fi bridge |
| N0x | `piezo-20261208-022538` (deleted) | S7, C3 unplugged | First N0 attempt | No: truncated, the board's disk was full | §16 L3 incidents |
| N0 | `piezo-20261208-022700` | S7, quiet, C3 unplugged | 30 s | Yes (control) | §16 L3, T36 |
| N1 | `piezo-20261208-023325` | S7, quiet, C3 on the Bela's USB, Wi-Fi idle | 30 s | Fault evidence: a disturbance of the table at 24 s on all four discs | §16 L3, T36 |
| N2 | `piezo-20261208-023423` | S7, quiet, C3 sending at 23 Hz | 30 s, 1840/1840 messages | Yes | §16 L3, T36 |
| N3 | `piezo-20261208-023632` | S7, quiet, C3 unplugged again | 30 s | Yes (control) | §16 L3, T36 |
| N1b | `piezo-20261208-023957` | S7, quiet, C3 on the Bela's USB, Wi-Fi idle (repeat of N1) | 30 s | Yes | §16 L3, T36 |
| L2-a | `labbook/esp_link/wifi-listen-20261208-024919.csv` | Bela `serial-link` → C3 on the Bela's USB → Wi-Fi → Mac | 1056 fake taps at 5 Hz | Yes (FAIL: 99.62 %) | §16 L2 |
| L1-d | `labbook/esp_link/wifi-test1-20261208-025346.csv` | As L1-c, C3 powered from the Bela's USB (control for L2-a) | 500 pings, 1000 fake taps | Yes | §16 L2, T35 |
| L2-b | `labbook/esp_link/wifi-listen-20261208-025753.csv` | As L2-a, `serial-link` sends a `#` line after opening the port | 1056 fake taps at 5 Hz | Yes (PASS: 100 %) | §16 L2 |
| R1 | `labbook/esp_link/wifi-live-20261208-030500.csv` | `live --gen 5`, C3 on the Bela | 100 fake taps | Yes (FAIL: seq 1, 2 lost at start) | §16 L5 |
| R1b | `labbook/esp_link/wifi-live-20261208-032614.csv` | As R1, C3 firmware sends `#hello` to a new client | 100 fake taps | Yes (PASS) | §16 L5 |
| L5 | `labbook/esp_link/wifi-live-20261208-032914.csv` + `l5-bela-console-20261208-032914.log` | `tap-locator-2d` with the wireless patch, real taps | 45 taps in 120 s | Yes (PASS) | §16 L5 |
| C1 | `labbook/esp_link/cloud-test1-20261209-184027.csv` | Cloud relay, `c3-cloud`, C3 on the Mac's USB, deployed Worker | 500 pings, 1000 fake taps | Yes (PASS) | §16 cloud relay, T47 |
| C3 | `labbook/esp_link/cloud-watch-20261209-184305.csv` | Relay watched for 15 min; C3 on the Bela with `tap-locator-2d`; C3 unplugged at 98 s and 256 s; phone on mobile data (C4) | 589 Bela lines | Yes for C3 (offline/recovery, 0 seq gaps online); after 856 s it shows the relay bug fixed by W6 (Appendix C 29); the taps themselves are phantom triggers, not user taps | §16 cloud relay |
| PH-A, PH-B | `labbook/esp_link/phantom-control-20261209.txt` | Phantom-trigger control: Bela console counts, 60 s hands off, C3 in (A) / out (B) | 15 / 45 triggers | Yes (B0 attempt invalid: program restarted by another session mid-window) | §16 cloud relay |

*From T35 in `tables.md`.*

**Findings:**
1. **Both radios deliver everything.** 1500 of 1500 messages each way on every run, with no duplicates or reordering. Delivery is not what separates them.
2. **Both fail only the latency criterion, for different reasons.**
   - **BLE is slow but steady.** Every round trip waits for connection events, and the C3's status line shows the Mac granted a **30 ms** interval. RTT clusters at about 50 ms, so one-way is about 25 ms, with a short tail. Asking for 15 ms (L1-b) changed nothing: the Mac kept 30 ms, so L1-b is a repeat of L1-a, not a test of 15 ms. macOS appears to give short intervals only to some device types (HID, for example), which is still to be tested.
   - **Wi-Fi is fast with a heavy tail.** 81 % of pings return in under 20 ms (median of those 6.1 ms), but 19 % take 20–115 ms, and the slow ones come in bursts about **0.5 s apart**. A regular pattern like that points to a scheduled event on the Mac or the access point rather than random interference. Suspects: the Mac's AWDL (AirDrop/Continuity) radio taking the Wi-Fi chip off-channel, or power saving on the Mac. The C3's own modem sleep is already off.
3. **The 30 ms criterion may be stricter than the application needs.** It was set before any measurement. A tap is shown about 200 ms after it happens anyway, because a match takes 0.2 s, so 25–40 ms more may not be noticeable. The criterion stays as it is until there's evidence (open question below), rather than being moved to fit the results.

**Decision (decision 36):** Wi-Fi. It is 7× faster typically and just as reliable. Its tail (p95 40 ms) is a little worse than BLE's (35 ms), and its cause was not tested: the AWDL-off run was dropped. Neither radio meets the 30 ms criterion, so that stays an open question for the application (see finding 3).

**Next (Wi-Fi only):** L3 noise with Wi-Fi busy, then L2 (Bela → C3, `serial-link`), which matters more now because Wi-Fi draws ≈300 mA peaks against BLE's ≈100 mA. Open: the cause of the Wi-Fi bursts (AWDL off on the Mac, or a different access point), and whether the 30 ms criterion is the right one for a display that already lags 200 ms.


#### Wi-Fi bridge for the Bela (8 Dec)

**What was built** (one firmware, `c3-wifi`):
- **Two-way line bridge.** Every line from the Bela is forwarded to the computer. The computer sends `B,<text>` to have `<text>` written to the Bela as one line, so a later app can take commands without the USB network.
- **Client keepalive.** The receiver sends `H` every 2 s. The C3 forgets a client after 10 s of silence and counts lines it couldn't send in `no client`. It logs losing and rejoining the network on USB.
- **`tap-locator-2d` was not changed until L5 (decision 39).** The code that makes it send each tap to the C3 (`T,<tap #>,<x>,<y>,<score>,<sure>,b` from the auxiliary task; without the C3 it runs as before and looks again every 5 s) is kept as `esp/patches/tap-locator-2d-wireless.patch`. It was first written straight into the working app, then taken out: the working implementation stays as it is until L3 shows the C3 doesn't add noise and L2 shows the link works from the Bela (user's call, 8 Dec).
- **Mac:** `taplink.py --radio wifi live` draws each tap on the board (last tap ringed, red if sure, orange if not; the last 10 fading) and logs to `labbook/esp_link/wifi-live-*.csv`. `send "<text>"` passes a line to the Bela.

**Bench checks** (C3 on the Mac's USB, its USB output logged, `c3-wifi`):

| Check | Pass criterion | Result |
|---|---|---|
| B1 command to the Bela | `send "hello bela"` arrives on the C3's USB as that exact line | Pass: line arrived 0.6 s after the C3's status line |
| B2 keepalive | Generator 125 taps at 5 Hz (25 s, longer than the 10 s timeout): all delivered | Pass: 125/125, lost 0 |
| B3 client timeout | C3 drops the client ≈10 s after the receiver stops | Pass: "client timed out" 10.0 s after the last packet |

**Next, in this order:** L3 noise (no new Bela software: `piezo-recorder` as it is, the C3 only powered by the Bela and made to send from the Mac); then L2 (`serial-link`, a separate test project); only then L5, applying the patch to `tap-locator-2d`. All need the Bela on USB and the C3 in its USB-A port.


#### L3 results: does the C3 add noise? (8 Dec)

**Setup:** circuit S7, four discs mounted, quiet table, Mac on its earthed charger. `piezo-recorder` unchanged, 30 s per run. The C3 (`c3-wifi`, bridge firmware) was plugged into and out of the Bela's USB-A port with the Bela running. Its only power and data connection is the Bela. For "sending", the Mac ran `taplink.py --radio wifi busy --hz 23` for 80 s from 5 s before the recording (1840 of 1840 messages arrived). For "idle", the C3 had joined Wi-Fi with no client for at least 12 s.

**Protocol:** N0 unplugged → N1 plugged, idle → N2 plugged, sending → N3 unplugged, then N1b, a repeat of N1 because N1 failed (below). Analysis: T36 (`make_figures.py`, method of T24).

**Pass criterion:** as written in this lab book before the runs, the tap band must be within ±1 dB of the mean of N0 and N3 on every channel. The test was first stated as noise rising by less than 1 dB (Appendix C 23), so T36 gives both verdicts. In both cases the filtered max peak must be at most 2× the controls'.

| Run | Tap band vs controls (dB), ch 1 / 2 / 3 / 4 | 50 Hz (mV) | Filtered peak, max (mV) | ±1 dB | Rise < 1 dB |
|---|---|---|---|---|---|
| N0 C3 unplugged | −0.1 / −0.4 / −0.2 / +0.2 | 2.95 / 0.86 / 2.11 / 7.10 | 2.6 / 0.6 / 1.9 / 35.9 | control | control |
| N1 plugged, idle | −1.2 / +0.2 / **+2.0** / −1.5 | 2.61 / 0.85 / 2.13 / 7.21 | **11.8 / 7.7 / 12.8 / 17.9** | FAIL | FAIL |
| N2 plugged, sending at 23 Hz | −1.0 / +0.2 / −0.0 / −0.2 | 2.49 / 0.83 / 2.04 / 6.95 | 1.4 / 0.5 / 1.4 / 4.4 | PASS | PASS |
| N3 C3 unplugged again | +0.1 / +0.3 / +0.2 / −0.2 | 2.90 / 0.85 / 2.09 / 7.66 | 2.6 / 0.8 / 2.1 / 6.9 | control | control |
| N1b plugged, idle (repeat) | **−1.5** / +0.1 / −0.2 / −0.8 | 2.40 / 0.80 / 1.99 / 6.79 | 1.0 / 0.3 / 0.9 / 3.1 | FAIL | PASS |

*From T36 in `tables.md`.*

**Findings:**
1. **The controls agree** (within 0.4 dB on every channel), so the room didn't change during the set and the comparison is valid.
2. **Transmitting adds no measurable noise.** In N2, the worst case (sending continuously), every channel is within ±1 dB and the peaks are no bigger than the controls'. Nothing shows at 23 Hz or its multiples (0.0 ± 0.3 dB above the local floor in N0, N2 and N3), where traffic-related interference would appear.
3. **N1's failure was a disturbance of the table, not the C3.** All its large peaks fall in one second (24 s), on all four discs at once, with disc 3 ringing for 3 s. Interference from the C3 would recur through the run. N0 has one such event too (36 mV on disc 4 at 20 s). The repeat, N1b, has no peak above 4 mV on any channel; its peaks are the lowest of the set. N1 is kept as fault evidence.
4. **With the C3 plugged in, disc 1 is slightly quieter, not noisier.** Its tap band is −1.2, −1.0 and −1.5 dB in N1, N2 and N1b. Its 50 Hz is 2.4–2.6 mV against 2.9–3.0 mV unplugged; disc 4 is a little lower too. The runs alternate plugged and unplugged, so this follows the C3, not time. The cause was not tested. One possibility is that the C3 and its antenna add capacitance from the Bela's ground to the room, which changes how hum couples in. It fails the two-sided ±1 dB criterion only because the noise went down.
5. **Verdict:** by the criterion that matches the aim, "the C3 must not add noise", L3 passes for idle (N1b) and sending (N2). By the two-sided criterion written into this lab book, N1b fails on disc 1 by going 1.5 dB quieter. Both are reported.

**Incidents during L3** (not evidence about noise):
- **The Bela's audio failed to start once.** It reported "unrecognized Bela hardware" after a boot with the C3 already plugged in: the codec's I2C bus timed out from 39 s after boot, and unplugging the C3 didn't help. A power cycle with the C3 out fixed it. Hot-plugging the C3 afterwards, twice, caused no I2C errors. One occurrence doesn't show that the C3 at boot is the cause (open question).
- **The Bela's disk was full** (3.4 GB, 137 recordings), which truncated the first N0 attempt. The 78 recordings from 30 Oct–3 Nov were deleted from the board, after checking that each has a Mac copy of the same size, along with the truncated file. 269 MB is now free.

**Next:** L2 (`serial-link`: Bela → C3 → Mac), then L5 (apply `esp/patches/tap-locator-2d-wireless.patch`). L4 (floating supply) is still open.


#### L2 results: Bela → C3 → Mac (8 Dec)

**Setup:** as L3, with the C3 on the Bela's USB-A port. **Protocol:** the Mac listens (`taplink.py --radio wifi listen --secs 225`); 5 s later the Bela runs `serial-link` for 212 s, sending one fake tap line every 200 ms with seq 0, 1, 2 … The Bela, the C3 (`from Bela`, `sent`, `send failed`) and the Mac each count. **Pass:** ≥ 99.9 % of the Bela's events reach the Mac.

| Hop | Sent | Received | Lost |
|---|---|---|---|
| Bela → C3 (USB) | 1056 (seq 0–1055), 0 write errors | 1055 | 1: seq 0, the first line after the port was opened |
| C3 → Mac (Wi-Fi) | 1055, 0 send failures | 1052 | 3: seq 516, 566, 616 |
| End to end | 1056 | 1052 | **99.62 %: FAIL** |

**Findings:**
1. **The first line after the Bela opens the port is lost.** The C3 counted one line fewer than the Bela wrote, and the Mac's first event is seq 1. A likely cause is that the C3's USB port only accepts data once the open has settled (its line state changes). In the real app the first tap after a start would be lost. Not yet tested: a throwaway `#` line right after opening (the C3 doesn't forward `#` lines).
2. **Three packets were lost over Wi-Fi, exactly 10.0 s apart** (103, 113, 123 s into the run), and none in the other 100 s. The C3 reported no send failures, so they were lost in the air or at the Mac. The regular spacing suggests something scheduled, such as a Wi-Fi scan on the Mac or the access point, rather than random interference. L1 lost nothing in 1500 messages with the C3 on the Mac's power. Whether the C3 on the Bela's power matters is tested next.
3. The run logs are `labbook/esp_link/wifi-listen-20261208-024919.csv` (Mac) and the C3's status lines (Bela console).

**Control (one change from L1-c: the C3 powered from the Bela's USB):** the L1 test passes on delivery, 1000/1000 taps and 500/500 pings, with latency as L1-c (RTT median 6.9 ms, p95 77.8 ms; T35). So powering the C3 from the Bela doesn't cause loss, and the three Wi-Fi losses in L2-a look like a 30 s disturbance of the network. Over all Wi-Fi runs so far, 3 of 4055 messages from the C3 were lost (0.07 %).

**L2-b (one change: `serial-link` writes `# serial-link open` right after opening the port):** 1056/1056 events, seq 0–1055, no gaps. Bela: 0 write errors. C3: 1056 lines from the Bela, 0 send failures. **PASS.** The same opening line was added to `esp/patches/tap-locator-2d-wireless.patch`.

**Status:** L1 (delivery), L2 and L3 pass. Latency still misses the 30 ms p95 criterion on Wi-Fi (open question). L4 (floating supply) and L5 (the real app) are still to do. L5 means applying the patch to the working `tap-locator-2d`.

#### Receiver check and L5: the real app over Wi-Fi (8 Dec)

**R1, receiver self-test:** `taplink.py --radio wifi live --gen 5 --secs 25`, with the C3 on the Bela and its generator making 100 fake taps. **Pass:** all 100 drawn and logged. **Result:** 98/100. Seq 1 and 2 were lost at the very start, while the window was opening. Likely cause: the C3 sent its first packets to the Mac while still resolving the Mac's address (ARP), and lwIP keeps only one packet waiting for that. L1 never showed it because its pings resolved the address first.

**Change (one):** the C3 sends a `#hello` line to a new client as soon as it hears from it; the receiver ignores `#` lines. **R1b:** 100/100, seq 0–99. **PASS.** That supports the address-resolution explanation; it wasn't tested directly.

**L5 setup:** `esp/patches/tap-locator-2d-wireless.patch` applied to `tap-locator-2d` (decision 39), with no other change. The patch file was then removed, since the change is now in `render.cpp`. The C3 is on the Bela's USB-A port and the Mac runs `taplink.py --radio wifi live`. **Protocol:** the app ran 120 s while the user tapped anywhere on the board. **Pass:** every tap the Bela locates reaches the Mac with identical x, y and score; no added delay in matching.

**Result:**

| Count | Value |
|---|---|
| Taps located on the Bela | 45 (0 dropped while busy) |
| Sent on the wireless link | 45, 0 write errors |
| Received on the Mac | 45, 0 lost, 0 extra |
| x, y, score identical (to the printed precision) | 45 / 45 |
| Match time | 163–164 ms on every tap (start-up self-test 190 ms; 0.20 s in T34) |

**PASS.** Tap 1 (match 0.31, "not sure") came 53 s before the others, probably a knock before tapping started. It went over the link like the rest. Logs: `labbook/esp_link/wifi-live-20261208-032914.csv` (Mac), `labbook/esp_link/l5-bela-console-20261208-032914.log` (Bela).

**Status of the wireless link:** delivery passes in L1, L2, L3, R1b and L5. The latency criterion (p95 < 30 ms) is still missed on Wi-Fi (40 ms p95, 3.5 ms median) and remains an open question. L4 (battery, floating) is not done.


### Hardware 3: board flipped, felt feet, electronics in a case (8 Dec)

**Change:** the board is flipped so the discs are underneath and the tapping surface is clean, raised ≈ 5 mm on four felt feet at the extreme corners (outside the discs), and the electronics moved into a case. Nothing under the board touches the table (checked by the user). ~~The flip mirrors the board left to right, so seen from the tapping side: ch 1 top-right, ch 2 top-left, ch 3 bottom-left, ch 4 bottom-right.~~ **Corrected (C 27):** seen from where the user taps (top = far edge, electronics box on the left), **ch 1 bottom-left (35, 285), then clockwise: ch 2 top-left (35, 35), ch 3 top-right (285, 35), ch 4 bottom-right (285, 285)**. The user reports the board is noticeably more resonant, most at the centre.

**Why corner feet** (decision 43): each foot is a contact that damps and reflects bending waves, and a contact that can change between taps. Four at the corners sit where the edge already reflects, are fixed, and keep the board free; many feet would deaden the board and add contacts that shift with every tap.

**Test H3-1** (`piezo-20261208-180919`, 120 s): quiet ≥ 8 s, then 5 soft + 5 firm taps at the centre, 3 firm taps ≈ 40 mm in from each disc (ch 1 → 4), 3 firm taps 30 mm in from the middle of each edge. **Pass criteria, set before recording:** (1) no clipping (output within ≈ ±1.6 V of bias); (2) one trigger per tap with the live detector (`locator2d_tool triggers`); (3) quiet 50 Hz and tap-band background no worse than Q12 (3.3 / 1.2 / 2.4 / 7.0 mV 50 Hz).

**Results:**

| Check | ch 1 | ch 2 | ch 3 | ch 4 | Pass? |
|---|---|---|---|---|---|
| Bias (quiet, mV) | 1694 | 1589 | 1738 | 1743 | — |
| Output range over the run (mV) | 1229–1918 | 1299–1839 | 1465–1957 | 1013–2310 | **yes** (largest swing −730 mV, ch 4) |
| 50 Hz, quiet 2–9 s (mV; Q12) | **153 (3.3)** | 0.8 (1.2) | 3.4 (2.4) | 11.3 (7.0) | **no**: ch 1 46×, ch 4 1.6× |
| Tap-band background RMS (mV) | **24** | 0.06 | 0.09 | 0.23 | **no** (ch 1) |
| Firm-tap peaks (tap band, mV) | 64–220 | 65–261 | 37–242 | 124–595 | — |

Triggers: 29, one per firm tap (5 at the centre and 8 groups of 3), with no double triggers at the 0.65–0.85 s the user left between taps. The soft centre taps (≈ 9.6–11.3 s, 3–16 mV on ch 2–4) were **not detected**.

**Findings:**
1. **Channel 1 has a fault after the rebuild.** Its 50 Hz is 153 mV against 3.3 mV in Q12, with harmonics, while it still responds normally to taps (64–220 mV). That pattern (normal signal, huge hum) is what a disconnected disc ground or screen gave before (§5), so the likeliest cause is disc 1's black lead or its terminal coming loose in the move to the case. Channel 4's hum is also up (11.3 against 7.0 mV).
2. **The hum costs sensitivity.** The detector's causal 60 Hz high-pass leaves part of the 50 Hz in, and its noise estimate tracks that, so soft taps of a few mV no longer reach the trigger level. Fixing channel 1 (and 4) should restore them; this is retested after the fix.
3. **No clipping**, even for firm centre taps on the more resonant board: the largest swing is 730 mV against ≈ 1.6 V of headroom.
4. **Ringing is long but does not double-trigger.** After a firm tap the band-passed signal stays above 20× the (FFT-filtered) background for about 1 s or more, so the board does ring much longer than before. The live detector still gave one trigger per tap here. Taps closer together than ≈ 1 s will overlap the previous tap's ring, which may affect matching; to be checked when calibrating.
5. **Next:** check disc 1's (top-right) ground lead and terminal, and channel 4's, then a short quiet check plus the soft centre taps again.

**Test H3-2** (`piezo-20261208-181546`, 30 s), after the user fixed disc 1's lead: 10 s quiet, 5 soft then 3 firm centre taps. Same criteria. Both runs in T37 (`hw3_checks()`):

| Run | 50 Hz, quiet (mV) | Tap-band RMS, quiet (mV) | Largest swing (mV) | Triggers |
|---|---|---|---|---|
| Q12 (before the flip) | 3.3 / 1.2 / 2.4 / 7.0 | — | — | — |
| H3-1 | **153.4** / 0.8 / 3.4 / 11.3 | **24.06** / 0.06 / 0.09 / 0.23 | 465 / 290 / 273 / 729 | 29 (firm taps only) |
| H3-2 | 3.8 / 0.8 / 3.5 / 11.3 | 0.26 / 0.06 / 0.11 / 0.25 | 632 / 126 / 144 / 466 | **8 = 5 soft + 3 firm** |

**Findings (H3-2):**
1. **Channel 1 is fixed:** 50 Hz back to 3.8 mV (Q12 3.3) and its tap-band background down 90× to 0.26 mV, confirming the loose lead.
2. **Soft taps are detected again:** all 5 soft centre taps triggered, one trigger each, as finding 2 of H3-1 predicted.
3. **Channels 3 and 4 still carry ≈ 1.5× Q12's hum** (3.5 against 2.4 mV, 11.3 against 7.0 mV). That fails the "no worse than Q12" criterion strictly, but their tap-band backgrounds (0.11, 0.25 mV) are far below a soft tap and the soft taps are detected. The likely cause is the new lead routing to the bottom-left and bottom-right discs in the case. Accepted for now and listed as an open question; worth a lead-routing check before the big dataset.
4. **No clipping** (largest swing 632 mV), and no double triggers.
5. **Next:** recalibrate in the new configuration with camera-labelled free-tap runs (the old templates are for the unflipped board), with disc positions updated to the new channel map.

**Test H3-3** (`piezo-20261208-182027`, 20 s, quiet only), asked for by the user to recheck channels 3 and 4 (lead check suggested: terminals, routing away from power/USB, twisting, no loops). **Pass criterion:** 50 Hz on ch 3 and 4 within 20 % of Q12 (≤ 2.9 and ≤ 8.4 mV). T37: 50 Hz 3.9 / 0.9 / 3.6 / 11.7 mV, tap-band RMS 0.11 / 0.05 / 0.10 / 0.23 mV. **Fails**: ch 3 and 4 unchanged from H3-2 (3.5, 11.3 mV), so whatever raised them is still there. Two triggers at 16.0 and 17.0 s (largest swing 78 mV, on ch 1) in what should have been silence: an unlogged event (movement near the board or a shared burst), not investigated. Channels 3 and 4's extra hum stays an open question; it does not stop soft taps being detected (H3-2).

**Test H3-4: softest taps** (`piezo-20261208-182542`, 30 s): 5 s still, then 5 super-soft fingertip taps at the centre (the point farthest from all four discs), ≈ 2 s apart. Question: are they detected at all? (No pass criterion: this finds the limit.) T38 (`soft_tap_limit()`):
- **The live detector triggered on none of them.**
- Offline, four events stand out clearly (8.7, 10.2, 12.3 and 15.0 s): 1.5–13 mV in the tap band, **25–43 dB above the quiet background** on every channel, largest on ch 1 and ch 4. The fifth tap is probably the event at 7.0 s (0.2–1 mV, 11–19 dB), at the level of several other small events in the run that are not taps.
- **So the limit is the detector, not the signal.** The live detector's causal 60 Hz high-pass lets part of the 50 Hz through, so its running noise estimate sits well above the true tap-band background (most on ch 1 and ch 4, which have the most hum), and a tap must be ≈ 20× that inflated level. A 50 Hz notch in the live filter, or a lower trigger threshold, could catch these taps; to be tested offline against false triggers (H3-3, FREE-1) before changing the Bela code.

**Test: 50 Hz notch and trigger threshold** (offline, the Bela's detector code via `locator2d_tool`, T39 `detector_notch_test()`). Added an optional biquad notch at 50 Hz (Q 5) after the band-pass. **Pass criteria, set before running:** catch the H3-4 super-soft taps; no extra triggers in H3-2's quiet start and 8 triggers for its 8 taps; FREE-1 still 94/94 detected with no worse error.

| Notch | Threshold | Super-soft (H3-4) | H3-2 (8 taps) | H3-3 "quiet" | FREE-1 error (RMS / median) |
|---|---|---|---|---|---|
| off | 20 (current) | 0 / 5 | 8 | 2 | 17.4 / 13.3 mm |
| off | 12 | 3 / 5 | 8 | 4 | 17.8 / 14.0 mm |
| on | 20 | 5 / 5 | 20 (6 in the quiet start) | 10 | 16.0 / 11.7 mm |
| on | 30 | 5 / 5 | 11 (2 in the quiet start) | 10 | 15.7 / 11.5 mm |
| **on** | **40** | **5 / 5** | **8** | 8 | **16.3 / 11.5 mm** |
| on | 50 | 5 / 5 | 8 | 7 | 16.4 / 11.4 mm |

**Findings:**
1. **The notch fixes the sensitivity.** With it, all five super-soft taps trigger even at a higher threshold; without it, lowering the threshold to 12 still misses two and adds false triggers.
2. **Notch on, threshold 40 passes every criterion:** 5/5 super-soft taps, exactly 8 triggers in H3-2 with none in its quiet start, FREE-1 94/94 detected, and slightly better accuracy (16.3 against 17.4 mm RMS, median 11.5 against 13.3 mm), because the templates no longer carry hum.
3. **H3-3 was not actually quiet.** Six of its 8 triggers at threshold 40 are real events the size of super-soft taps (21–53 dB above background), probably the user settling or the table moving; the other two follow a large event at 17.0 s. **Consequence:** the detector now responds to anything as small as a feather-light tap, including handling the table, so the "not sure" score and live use will show whether that matters.
4. **Not yet on the Bela:** the templates must be rebuilt with the same filter, and the flipped board needs recalibrating anyway, so the notch (threshold 40) goes in with the recalibration (decision 44).


### Camera recalibration on hardware 3 (8 Dec, evening)

**Why:** flipping the board moved it and the camera, so the old camera setup (TC2) no longer applies. Every training label for the hardware 3 recalibration comes from the camera, so its accuracy has to be shown again before any Bela recording.

**Setup:** camera 1 = iPhone on Continuity Camera, ≈ 45° from the far side; mic 2 = MacBook microphone (the iPhone mic recorded silence before); yellow fingertip band, HSV 20–35 / 110–255 / 120–255. **Reference points: the four disc centres the user drew on the tapping side**, clicked in channel order 1 → 4 (`live.py --ref channels`, added for this; decision 45). The preset used for TC4 had the wrong channel map, so TC4's frame is mirrored across the board's diagonal; its accuracy numbers are unaffected and the setup has since been re-mapped (C 27), because the user trusts the drawn marks more than the board corners being square. Setup file `recordings/live-hw3-discs.camsetup.json`.

**Protocol (as TC2):** guided round over the 32 grid points (6 × 6 at 50 mm without the four disc corners), one fingertip tap per point when the tool highlights it; `z` undoes a bad tap and it is retaken. **Pass criterion, set before the round (TC2's):** bias-corrected RMS ≤ 5 mm and max ≤ 12.5 mm. A second round was run with the first round's mean error removed, so its raw error tests whether that single correction holds.

**Results** (TC4, `camera_hw3_check()`):

| Round | Bias applied | Points | Retakes | Mean error dx, dy (mm) | Raw RMS / max (mm) | Corrected RMS / max (mm) | Lag median (ms) |
|---|---|---|---|---|---|---|---|
| CAM-H3-1 | none | 32 / 32 | 31 | +2.5, +4.1 | 5.3 / 8.9 | **2.4 / 4.7** | 123 |
| CAM-H3-2 | CAM-H3-1's (−2.5, −4.1) | 32 / 32 | 1 | −1.4, +0.6 | **3.6 / 6.5** | 3.5 / 6.1 | 121 |

![Camera accuracy on hardware 3](figures/fig_cam4_hw3_accuracy.png)
*Fig. TC4: camera error at each of the 32 grid points. Left: round 1 after removing its own mean error. Right: round 2 raw, with round 1's correction applied in advance. Dashed circles 5 and 12.5 mm.*

**Findings:**
1. **The camera passes on hardware 3**, with the same margin as before the flip (TC2 2.9 mm): 2.4 mm corrected in round 1, and 3.6 mm raw in round 2 with a correction fixed in advance. The held-out round is the stronger evidence: a single constant offset, measured once, keeps every point within 6.5 mm.
2. **The constant offset is mostly in y (≈ 4 mm towards the top edge).** That fits the band sitting above the board plane and seen from the far side, as in TC2. After both rounds the saved correction is (−1.1, −4.7) mm (round 2's small residual added), so new labels use that.
3. **The lag is steady at ≈ 120 ms** (IQR 110–137 ms) in both rounds, inside the tool's search window, so each tap is matched to its own frames.
4. **The ≥ 95 % "labelled" rule is not met as written** (86 and 45 mic clicks with no finger in view: talking, keyboard, hand movement between taps), but every one of the 32 targets got a label in both rounds. For the free-tapping runs this does not matter: labels are only kept where a Bela piezo event matches (TC3's sync), and these clicks make no piezo event.
5. **Faults along the way** (not evidence for accuracy; Appendix A and C 26): a first round with the board corners as references, an overhead camera and a yellow object in view; the live view falling to ≈ 14 fps whenever the band left the board (fixed in the camera tool, 3–5 ms per frame now); and one start where the iPhone sent no frame within 1 s (fixed: waits up to 10 s).

6. **Second setup (CAM-H3-3, after calibration run 5):** the user set the camera up again; 4.0 mm corrected, max 7.6 mm: passes. Its errors grow steadily across the board in x (−2 mm at the right column to −9 mm at the left, ≈ 2.6 % scale), which a constant correction cannot remove, so the left-hand disc marks were probably clicked a little off. Runs 6–10 use this setup; up to ≈ ±3.5 mm of disagreement between the two setups' labels near the left and right edges is part of T40's label error.

**Next (done, T40):** the hardware 3 calibration runs (2-minute free-tapping runs, camera + Bela), with the notch and threshold 40 switched on (decision 44), then rebuild the templates and update the display's disc positions to the new channel map.

### Hardware 3 calibration data and the learning curve (8 Dec, late evening)

**Aim:** recalibrate the locator for the flipped board, and measure how its accuracy depends on the amount of training data for five methods, to see whether the methods are reaching a limit (the user's plan).

**Setup:** hardware 3 as above, detector with the 50 Hz notch and threshold 40 (decision 44). Camera labels as TC4: runs 1–5 with the first camera setup (`live-hw3-discs.camsetup.json`, log `live-taps-hw3-cal1.csv`); the user then set the camera up again (CAM-H3-3, 4.0 mm corrected, TC4) for runs 6–10 (`live-hw3-discs-2.camsetup.json`, log `live-taps-hw3-cal2.csv`). Bela: `piezo-recorder`, 2-minute runs. Labels by `camlabel.py livelog` (piezo events matched to camera taps).

**Protocol:** ten 2-minute runs of free fingertip tapping anywhere on the board, about one tap per second, firm and soft mixed, with coverage checked after each run and the next run aimed at thin areas. **Run 10 is the test set**, recorded last with taps spread evenly over the board and never trained on. Holding out a whole run rather than random taps avoids testing on taps made seconds apart from training taps at the same spot, and tests whether a calibration holds over time (here ≈ 1 h). For each number of training runs (1–9), up to 20 random choices of which runs train; mean and range over them. Methods: (1) template matching, best match; (2) template matching, weighted top 5 (the live method, decision 34); (3) amplitude map, k-NN on channel level ratios; (4) TDOA with one fitted wave speed; (5) kernel ridge regression on pairwise cross-correlations (a learned model; scikit-learn not installed, so written in numpy). All five use the same taps through the Bela's own detector (`locator2d_tool dump`); the numpy template matching gives identical numbers to the Bela code.

**Pass criterion (the project target):** RMS ≤ 20 mm on the held-out run. **Reading the curve:** a method that flattens has reached its limit for this kind of data; the floor no method can be scored below is the camera's own label error, ≈ 3–4 mm (TC4).

**Data** (Appendix A, CAL-1 to CAL-10): 1119 labelled taps through the detector, 105 / 100 / 44 / 90 / 130 / 119 / 119 / 131 / 119 / **162 (test)** per run; 5 off-board labels dropped (the band seen past the edge: wrong labels, worth ≈ 3 mm RMS if kept). Run 3 stopped at 57 s when the Bela's storage filled (Appendix A).

**Results** (T40, `learning_curve()`): test RMS error (mm), mean over the picks of training runs:

| Training runs (taps) | TM best match | **TM top 5 (live)** | Amplitude map | TDOA | **Kernel ridge** |
|---|---|---|---|---|---|
| 1 (106) | 24.8 | 23.0 | 38.4 | 64.5 | 42.4 |
| 2 (217) | 16.7 | 12.9 | 32.6 | 64.2 | 24.3 |
| 3 (314) | 15.1 | 11.2 | 31.2 | 64.2 | 19.5 |
| 5 (522) | 13.2 | 9.6 | 27.6 | 64.3 | 14.6 |
| 7 (754) | 12.0 | 8.8 | 26.5 | 64.2 | 10.8 |
| 9 (957) | 11.4 | **8.3** | 26.4 | 64.1 | **9.0** |

![Learning curve](figures/fig_learning_curve.png)
*Fig. T40: test RMS error on the held-out run against the number of training taps (whole runs), mean and range over the picks. Dotted: camera label error; dashed: 20 mm target.*

**Findings:**
1. **The live method passes by a wide margin on the flipped board: 8.3 mm RMS** on 162 held-out taps, trained on runs 1–9 (≈ 960 taps), against 17 mm before hardware 3 (T34, 262 templates) and the 20 mm target. Two runs (≈ 220 taps) already reach 13 mm.
2. **Template matching is close to its limit.** From 4 to 9 runs (425 → 957 taps) it improves only 10.2 → 8.3 mm, and each extra run now gains ≈ 0.3 mm. Averaging the top 5 matches is worth ≈ 3 mm over the best match alone at every size.
3. **The learned model has not reached its limit.** Kernel ridge starts worst (42 mm on one run) but falls fastest (15.7 → 9.0 mm from 4 to 9 runs, still ≈ 0.8 mm per run at the end). It is within 0.7 mm of template matching at 9 runs and on course to pass it with more data. This is the evidence for collecting more data if a learned model is the goal.
4. **TDOA does not learn and does not work here:** 64 mm whatever the data (fitted wave speed ≈ 108 m/s), as before (T25, T29): the board's bending waves are dispersive and reflect off the edges within about 1 ms.
5. **The amplitude map is limited by ringing:** it only works on the first 3–5 ms of a tap (the window chosen by cross-validation on the training taps), and flattens at ≈ 26 mm.
6. **The camera's error is not yet the limit:** the best method is at 8.3 mm against ≈ 3–4 mm of label error, so the remaining error is mostly the method and the taps themselves (finger contact, tap strength), not the labels.

**Next:** build the Bela's templates from all ten runs (with the notch, off-board labels excluded), deploy, and check live against the camera; decide whether to collect more data for the learned model.

### Accuracy across the board (T41, 8 Dec, late)

**Question (the user's):** where on the board is the live method accurate, so that future training can be aimed where it is weak? **Method:** every tap of the ten runs is placed by templates from the other nine runs (leave one run out), so all 1119 taps get an honest error; errors and tap counts binned on a 6 × 6 grid (≈ 53 mm cells; cells with < 5 taps left blank). `error_heatmap()`.

![Accuracy across the board](figures/fig_error_heatmap.png)
*Fig. T41: left, RMS error per cell; middle, labelled taps per cell; right, each tap's error. Seen from where the user taps (top = far edge, electronics box on the left); discs ch 1–4 circled.*

| Region | Taps | RMS (mm) | Median (mm) | Within 25 mm |
|---|---|---|---|---|
| All taps | 1119 | 14.4 | 6.9 | 97 % |
| Within 40 mm of a disc | 110 | 19.1 | 8.8 | 95 % |
| Within 30 mm of an edge (not near a disc) | 40 | 18.3 | 15.6 | 85 % |
| Interior | 969 | 13.5 | 6.4 | 98 % |

**Findings:**
1. **The interior is accurate and well covered** (6–13 mm per cell, 40–69 taps per cell). **The outer ≈ 50 mm ring is both thin and worse:** 8–23 taps per cell and 12–42 mm. Free tapping naturally avoids the edges, so the edge cells have a third of the interior's data.
2. **The weakest areas are the left edge between ch 2 and ch 1** (x 0–53 mm, y 53–160: 42 and 26 mm) and **the bottom edge between ch 1 and ch 4** (x 213–267, y 267–320: 65 mm, from a few taps placed far away). Near the discs the median is fine (8.8 mm) but a few taps go badly wrong (19 mm RMS).
3. **Leave-one-run-out (14.4 mm) is worse than the held-out run 10 (8.3 mm, T40).** Run 10 had more even coverage and was tapped last; the other runs include the partial run 3, runs 1–5 under the first camera setup and runs with more edge taps. The median (6.9 mm) shows most taps are placed well and the RMS is driven by a small number of large errors (97 % within 25 mm).
4. **For future training:** aim at the outer ring, especially the left edge and the bottom edge between ch 1 and ch 4, e.g. a run that taps only within 50 mm of the edges; then repeat this map to see if those cells improve.

### Learned model on the Bela (T42, 8 Dec, late)

**Why:** with all ten runs as templates (1119), template matching took ≈ 0.75 s per tap on the Bela (self-test 0.50 s), so taps less than 0.75 s apart were dropped. Kernel ridge (T40) needs far less arithmetic per tap: 270 correlations plus one distance to each training tap, against 1119 templates × 45 lags × 1324 products, ≈ 200× less. The user asked to try it.

**Change:** the model's channel levels are now taken from the decimated detector window (the Bela has no full-rate copy); T40's kernel ridge numbers are unchanged by this to 0.1 mm. `export_krr()` trains the model and writes `krr.bin` (1119 × 274 features + weights, 1.2 MB; gamma and lambda by 3-fold CV: g = 1.0, λ = 0.01). `locator2d.h` gained `features()` and `KRR`; `render.cpp` uses it when `kUseKRR` (templates remain as the fallback). "Not sure" = largest kernel value < 0.8 (the 1st percentile on the held-out run is 0.82).

**Tests and results:**

| Check | Pass criterion | Result |
|---|---|---|
| C++ = Python | Same predictions on the held-out run 10 (model trained on runs 1–9) | 162 taps, largest difference 0.008 mm; RMS 9.04 mm in both (`locator2d_tool krrtest`) |
| Speed on the Bela | Fast enough for one tap per 0.3 s (the detector's refractory time) | **10 ms per tap** (self-test 10.5 ms), against 750 ms for template matching with the same 1119 taps |
| Accuracy (held-out run, T40) | ≤ 20 mm | 9.0 mm, against 8.3 for template matching |

**Findings:** the learned model is 75× faster for 0.7 mm more error on the held-out run, and (T40) it is the method still improving with more data. It is now the live method (decision 47), trained on all ten runs. Not yet done: a live check against the camera.

### Day-2 recalibration, channel 3 fault and the strength gate (T46, 9 Dec, evening)

**Recalibration.** After the next-day check (below), the user first tried one guided camera run over all 36 grid points, one tap each (CAL-D2-G, 104 taps) as the only templates. Scores came back up (today's check taps median 0.92, against 0.85 with last night's templates), but positions "snapped" to the grid points: with templates only at the grid points, the top-5 average lands near one of them. The user then chose to recalibrate from scratch: new camera setup (CAM-D2-1/2), then ten free 2-minute runs as on 8 Dec.

**Camera check** (new setup, `--ref channels`, guided rounds over all 36 points including the four disc corners): round 1 raw 2.7 mm RMS, max 5.9 mm; round 2 with round 1's bias removed 3.3 / 5.9 mm (corners 1.1–4.8 mm). Pass (≤ 5 mm RMS, ≤ 12.5 mm max).

**Data:** CAL-D2-1 to CAL-D2-10, 1500 usable labels (133 / 139 / 143 / 141 / 152 / 161 / 152 / 155 / 141 / **183 (test)**), every run PASS in `livelog` (91–100 % of camera taps matched, residual 5–6 ms). Run 4's sync was flagged ambiguous (runner-up offset 118 against 143); checked by locating run 4 from runs 1–3: median 7.4 mm against 6.6–9.0 mm for the other runs, so the offset is right. Runs 6–10 were recorded back to back (the user pressing Enter for each) and labelled afterwards.

**Held-out test** (templates from runs 1–9, test run 10, `locator2d_tool test`):

| Templates | RMS (mm) | Median | Within 25 mm | Not sure |
|---|---|---|---|---|
| Today's runs 1–9, shortlist 25 (decision 48) | **9.6** | 6.7 | 98 % | 9 / 182 |
| Today's runs 1–9, every template | 51.6 | 6.8 | 93 % | 6 |
| Last night's ten runs, shortlist 25 | 15.4 | 13.1 | 94 % | 14 |

Today's calibration is as good on its own held-out run as last night's was (8.3 mm). Last night's templates still work on today's taps, but more roughly: the overnight change shifts the response rather than destroying it. The shortlist again removes the wild misses of every-template matching (max 32 against 253 mm). Live templates: all ten day-2 runs (1488).

**Channel 3 fault.** The ESP32 session reported phantom taps with nobody touching the table (0.25–0.75 per second; unplugging the C3 did not stop them). A 60 s hands-off recording showed 50 Hz hum on channel 3 had grown 35× since the afternoon. A swap test (disc 3 on ch 2, ch 3 input empty) put the fault in the board's channel 3 input path, not the disc. After the user inspected the board, the hum was back to normal. Table T46 in `tables.md`. All four biases also moved together during the evening (1.61–2.06 V), which points at the shared reference or ground; not resolved.

**Strength gate.** With channel 3 fixed, 30 s hands-off still gave 9 detector triggers: small vibrations on all four channels at once (1.4–9.3 mV in 60 Hz–1 kHz), i.e. the board really moving (footsteps, the desk). The detector's threshold is relative to each channel's noise, so on a quiet board it fires on them. Real taps are far stronger: the weakest of the 3046 labelled taps from both days peaks at 21 mV (0.1 % below 30 mV). **Change:** the detector drops a window whose loudest channel stays below 15 mV after the trigger (`kMinPeakMv`, locator2d.h step 4; counted in `Detector::gated()` and printed at exit). **Test:** hands-off triggers 9 → 0 (HUM-4) and 1 → 0 (HUM-1); today's labelled taps found 1488 / 1500 with and without the gate; last night's 1118 / 1137 (one tap lost). Pass.

**Second break and the channel test (19:20).** About ten minutes after the channel 3 repair, live scores fell again (0.1–0.8, every tap "not sure"; the user had only touched wiring). A 20 s recording of taps near each disc (CHK-D2-4) was scored against the templates with each channel left out in turn (median best joint score; control = that day's held-out run 10 against runs 1–9):

| Test | All 4 | Without ch1 | Without ch2 | Without ch3 | Without ch4 |
|---|---|---|---|---|---|
| Night control (8 Dec) | 0.985 | 0.988 | 0.986 | 0.987 | 0.990 |
| Overnight: 9 Dec 16:17 taps vs 8 Dec templates | 0.821 | 0.822 | 0.822 | 0.818 | 0.850 |
| Day-2 control | 0.965 | 0.957 | 0.966 | 0.970 | 0.979 |
| After the ch 3 repair: 19:24 taps vs day-2 templates | 0.738 | 0.665 | 0.730 | **0.950** | 0.685 |
| Second overnight: 10 Dec 14:07 taps vs day-2 templates (CHK-D3-1, minutes after power-on) | 0.775 | 0.784 | 0.772 | **0.883** | 0.783 |

Findings: the second break is channel 3 alone (the repair changed what reaches it; the day-2 templates learned it through the failing connection). The overnight change is not one channel: all four changed together, so it has a different, shared cause (still open, 00e). A per-channel score (each channel free to pick its own best template) was tried first and is misleading: it gives 0.96–0.98 per channel on taps whose joint score is 0.74 (C30).

**Is the overnight change channel 3?** No. Held-out day-2 run 10 (`locator2d_tool test`, shortlist 25):

| Templates | 4 channels: RMS / median / within 25 mm | Without ch 3: RMS / median / within 25 mm |
|---|---|---|
| 8 Dec (ten runs) | 15.4 / 13.1 mm / 94 % | 36.2 / 14.4 mm / 85 % |
| 9 Dec runs 1–9 | 9.6 / 6.7 mm / 98 % | 20.4 / 6.9 mm / 97 % |

Dropping channel 3 does not rescue the 8 Dec templates (median error stays about twice today's), so the overnight change is in channels 1, 2 and 4 too, consistent with the channel test above.

**Three-channel locator.** Leave-one-run-out on the ten day-2 runs, without channel 3 (its pair features and level dropped, joint score over channels 1, 2, 4): shortlist 96.4 % within 20 mm (14.9 mm RMS, median 6.6), against 97.0 % (12.4 mm, 6.3) with all four. C++ (`SKIP_CH=3`, held-out run 10): median 6.9 mm, 97 % within 25 mm, RMS 20.4 mm from one 236 mm miss (9.6 mm with four channels). Deployed as `kSkipCh = 2` (render.cpp) with templates rebuilt without channel 3, as a stopgap until a recalibration with the repaired channel 3. **Live check (user, 19:45):** "completely working"; the last 33 live taps scored median 0.948, lowest 0.884 (all above kMinScore 0.8), against 0.74 with four channels.

**Second overnight check (10 Dec, CHK-D3-1).** Test: does the day-2 calibration survive a night? Same protocol as the channel test (20 s, taps near each disc, unlabelled, minutes after power-on; scored by the same script, row added to the table above). Pass: median about 0.93 or higher (day-2 control 0.965, three-channel live 0.948); fail if it looks like the first overnight (0.82–0.85). Result: **0.883 without channel 3** (the deployed three-channel locator), 0.775 with all four (channel 3 still differs from its templates, as expected after the repair). Between the two: better than the first overnight but clearly below the day-2 control, and all channels again moved together (ch 1, 2 and 4 each leave-out at 0.77–0.78 with ch 3 in). The user saw good live results at the same time, which fits: most taps still clear kMinScore 0.8. Not yet separated from warm-up (on 9 Dec, 30 min of warm-up raised 0.82 to 0.88, CHK-D2-3). Only 20 taps. **Back live (14:10):** the boot locator was stopped for the recording (`./bela.sh stop`) and restarted afterwards (`systemctl start bela_startup`): three-channel day-2 templates, self-test score 1.000, wireless link up; run-on-boot still enabled. The warm-up repeat was not done.

### Next-day check: live scores collapsed (9 Dec)

**Symptom:** after the Bela was powered back on (9 Dec), every live tap scored 0.1–0.85 with the shortlist locator (live taps the night before: ≈ 0.98), so nearly all were shown as "not sure".

**Checks (no change to the code between the two days):**

| Check | Pass criterion | Result |
|---|---|---|
| Matching code | Self-test window found at its own position, score 1 | Pass (score 1.000) |
| Channels alive, tap strength (CHK-D2-2, 40 s, taps near each disc) | Loudest-channel peak similar to the calibration taps (median 227 mV) | Pass: median 240 mV (32 taps); bias 1.81–1.85 V (night before 1.72–1.78 V); 50 Hz similar |
| Same waveforms as last night | Best template score ≈ 0.97, as run 10 against runs 1–9 | **Fail**: median 0.82 (range 0.48–0.90). Per channel, each channel on its own: 0.91–0.96 against 0.99 the night before. All four channels changed, ch 2 least |
| Channel swap | Some channel order restores ≈ 0.97 | No: the recorded order is the best of all 24 (0.82) |
| Software (the user asked): kernel ridge on the same taps (model trained on runs 1–9) | Kernel score as run 10 (median 0.97) | **Fail too**: median 0.82. Kernel ridge flags fewer taps "not sure" (12.5 %) only because its threshold sits lower, not because it matches better |

| Gradual drift? Each run's taps against each other run's templates (median best score) | Similarity falls with time between runs | **No drift within the evening**: run 1 against run 10 templates 0.959, as high as neighbouring runs (0.90–0.98 for all pairs). Today's taps against every run: 0.71–0.79. **A step change overnight**, not a slow drift |
| Spectrum (tap energy per band, frequency shift between days) | — | No clear change: most tap energy below 500 Hz on both days; apparent shifts no larger than between run 1 and run 10 |

| Warm-up? (CHK-D2-3, 30 s, ≈ 30 min after power-on, same taps as CHK-D2-2) | Scores back to last night's (template 0.987, kernel 0.967) | **Partly**: template 0.821 → 0.881, kernel 0.818 → 0.855 ("not sure" 12 % → 0 %), still well below last night |
| Is today self-consistent? CHK-D2-2 taps against CHK-D2-3 taps and back | ≈ 0.95 or more | **Yes**: 0.952 / 0.950, with only 26–32 taps on each side |

| Which frequencies changed? Full-rate windows filtered to each band, best score against last night's runs 8–9 (today's 58 taps; last night's run 10 as the reference) | — | 100–500 Hz: 0.82 today against 0.98; 2–8 kHz: 0.95 against 0.99. **The low band changed most** |
| Where is the position information? Run 10 located against runs 1–9 using one band only | — | 100–8000 Hz: 8.1 mm RMS, 98 % within 20 mm. 1–8 kHz: 49 mm, 47 %; 2–8 kHz: 50 mm, 37 %. **The position information is in the low band**; the high band is stable but nearly useless for position |

**The user reports nothing was moved or changed on the board.** So the response changed by itself between 23:00 and 16:00 the next day, with a power cycle in between. The locator works on the board's low-frequency vibration (below ≈ 500 Hz, where most of the tap energy is): the whole board ringing in its modes, which is what makes each spot's waveform distinct, and which is also what changed. Those modes depend on the board's stiffness and on how it is supported, so the candidates are mechanical first: how the board sits on the table (contact points move if the MDF warps slightly), room temperature and humidity (MDF absorbs moisture and its stiffness changes; the low board modes that carry most of the tap energy depend on it), the disc glue still curing, or the electronics after the power cycle (all four biases rose by ≈ 90 mV, so the shared reference or supply changed).

**Finding:** the change is in the board's vibration response, not in the software, the channels or the tap strength. Both methods see today's taps as unlike every calibration tap, but today's taps match each other well, so the board is stable today, in a different state from last night. Warm-up after power-on accounts for a small part (0.82 → 0.88). **A calibration of hardware 3 does not survive overnight**; this is the first test of calibration over days (open question 00b). Consequence for the design: calibrate in the session where the board is used, after ≈ 30 min of warm-up, or find which quantity changed and correct for it.

### Shortlist then template matching (T45, 9 Dec)

**Why:** T43–T44: template matching is the most accurate method (95.6 % within 20 mm on unseen runs) but takes 750 ms per tap; the fast feature-based methods are less accurate. Most of template matching's time goes on templates that are obviously wrong. Idea: a fast first stage keeps only the N most promising templates, and template matching ranks those.

**Two first stages tested:** (a) the N training taps whose features (T43's 274 numbers, standardised) are nearest the tap's; (b) the N training taps whose labelled positions are nearest kernel ridge's predicted position.

**Protocol:** leave one run out, as T43. N = 5 to 400. Pass criterion: within-20-mm share no worse than every-template matching (95.6 %), at ≤ 100 ms per tap.

**Results:** table T45 in `tables.md`.

![Shortlist size](figures/fig_shortlist.png)

**Bela code:** `loc2d::Shortlist` (standardised template features, from `templates-feat.bin`, which `locator2d_tool build` now writes next to `templates.bin`) and `loc2d::matchShortlist`; `render.cpp` uses it with N = 25 (`kShortlist`; 0 = every template). Check: C++ = Python on runs 1–9 → run 10 (162 taps, largest difference 0.5 mm, RMS 8.3 mm in both).

**Findings:**
1. **A feature shortlist of 25 passes:** 96.3 % within 20 mm and 13.5 mm RMS, against 95.6 % and 14.4 mm for every template. It is slightly better, not just as good: dropping templates that are unlike the tap removes some of the wrong matches that pull the top-5 average away.
2. **Measured 30 ms per tap on the Bela** (self-test, 9 Dec; estimate was ≈ 22 ms), 25× faster than every template (750 ms) and well inside the detector's 300 ms refractory time. The self-test window (template 0) is found at its own position with score 1.000.
3. **Accuracy is flat from N = 10 to 400** (95.4–96.3 %). N = 5 starts to lose (94.8 %).
4. **Shortlisting by kernel ridge's position is worse** (93.5 % at N = 25): when kernel ridge is wrong (T43, edge taps pulled towards the centre), the shortlist is in the wrong place, and template matching cannot recover.
5. Why kernel ridge loses (T43, asked by the user): 34 of its 41 misses over 40 mm are in runs 1–2, mostly edge taps (median 133 mm from the centre) placed towards the middle (median 76 mm). Its answer is a weighted blend of all training taps, which drifts to the board's middle when a tap is unlike all of them; template matching always answers with the positions of real stored taps.

### Which method is still improving? Learning curve on every run (T44, 8 Dec, late)

**Question:** T40's learning curve tested on run 10 only (C28). Redone with every run taking a turn as the test run, for seven methods, to see which methods are still improving with more data (worth more recording) and which have levelled off.

**Protocol:** for each of the ten test runs and each count of training runs (1–9, chosen at random from the other nine; 2 picks per count, 1 at nine), locate the test taps; pool the errors per count. Same features and settings as T43. Measures: RMS (mm) and share of taps within 20 mm.

**Results:** table T44 in `tables.md`.

![Learning curve, every run tested](figures/fig_learning_curve_loro.png)

**Findings:**
1. **Template matching (top 5) levels off early.** It reaches 15.9 mm and 92 % within 20 mm with 3 runs (≈ 350 taps), and 14.4 mm and 96 % with 9. More data buys about 1 mm.
2. **The feature-based methods are still improving at 9 runs.** Nearest neighbours went 25.4 → 17.6 mm (89 → 93.5 % within 20 mm) from 4 to 9 runs. Kernel ridge (24.5 → 20.3 mm) and the neural network (26.1 → 19.4 mm) improved more slowly. Nearest neighbours is closing the gap to template matching fastest, and it is the cheapest of the fast methods.
3. **Kernel ridge has the best median from 4 runs on** (6.2 mm at 9 runs against 6.9 for template matching). Its RMS is worse because of a minority of large misses (T43).
4. **Amplitude map (33 mm, 45 % within 20 mm) and TDOA (71 mm, 17 %) do not improve with data.** They are dead ends on this board.

**What this suggests (not yet decided, open question 00c):** pursue the fast feature-based methods, nearest neighbours first, together with more calibration runs; or keep template matching's accuracy and get its speed from a shortlist (a fast method picks ≈ 100 candidates, and template matching ranks only those).

### Choosing the model: comparison on unseen runs (T43, 8 Dec, late)

**Question:** T42 made the learned model live on one held-out run (run 10). Is it the best model, and can cleaning or augmenting the training data help? This is the evidence for the method decision.

**What the models are** (every learned model gets the same features: for each of the 6 disc pairs, how well the two signals line up at 45 relative delays, plus each disc's level; 274 numbers per tap):
- **Template matching** (decision 46): compares the new tap's waveforms with every stored calibration tap and averages the positions of the 5 most similar. No training; all the work happens at tap time.
- **Nearest neighbours:** the same idea, but compares the 274 features instead of whole waveforms, so it is ≈ 100× cheaper.
- **Linear ridge regression:** position = a weighted sum of the features. A straight-line fit with a penalty on large weights.
- **Kernel ridge regression (KRR, live since decision 47):** position = a weighted sum over all training taps, each weighted by how similar the new tap is to it (the "kernel", here exp(−distance²), RBF). The weights are solved once at training so that the training taps are fitted, with a penalty λ so that noise is not fitted exactly. It acts like a smooth, learned nearest-neighbour average. The on-screen score is the similarity to the closest training tap.
- **Neural network:** two hidden layers of 64 units, trained by gradient descent.

**Data treatments (applied to training taps only):** dropping the 5 % or 10 % of training taps the model fits worst (likely bad labels); mirrored copies (the board reflected left-right, channels 1↔4 and 2↔3 swapped); level-jittered copies (each channel's level moved by ±2 dB, as if the gains drifted).

**Protocol:** leave one run out: each of the ten runs is located in turn by a model trained on the other nine, so all 1119 taps get a prediction from a model that never saw that run. This is a fairer test than T40's single held-out run. Accuracy is reported as RMS and median error and as **the share of taps within 10 mm and within 20 mm** (the 20 mm target). Pass criterion for replacing template matching: at least as many taps within 20 mm, at a speed that keeps up with the detector (≤ 300 ms).

**Results:** table T43 in `tables.md`; figure below.

![Model comparison](figures/fig_model_comparison.png)

**Findings:**
1. **On unseen runs, template matching is still the most accurate:** 95.6 % of taps within 20 mm against 88.6 % for kernel ridge (RMS 14.4 against 20.3 mm). Kernel ridge has the best median (6.2 mm), so its typical tap is as good, but it makes more large mistakes (90th percentile 23 mm against 15 mm). T40's single held-out run (9.0 against 8.3 mm) hid this: run 10 is one of the easiest runs.
2. **Runs 1 and 2 are hard for every method** (RMS 27–41 mm, against 10–15 mm on runs 3–10). It is not a label offset (mean error < 3 mm on both) and not the channel levels (removing them leaves kernel ridge at 43 mm on these runs). Something about the first two runs' waveforms differs from the other eight, perhaps the board settling after the hardware 3 change. Template matching degrades least on them; the learned models extrapolate badly.
3. **Nearest neighbours on the features is nearly as good as template matching** (93.5 % within 20 mm, RMS 17.6) at an estimated 5 ms per tap.
4. **The other models are no better than kernel ridge:** the exponential kernel and the neural network are within 2 mm of it. The linear model fails (49 mm): position is not a linear function of these features.
5. **Cleaning and augmentation did not help:** dropping the worst 5–10 % of training taps or adding mirrored or level-jittered copies changed the RMS by +0.2 to +2.0 mm (all worse), and none moved the within-20-mm share above 89.5 %. The taps that fit worst are mostly at the edges and in runs 1–2, so they are real but hard taps rather than bad labels; removing them takes away the only examples of those places. Mirroring assumes the four discs respond alike, which they do not in detail.
6. **The on-screen score does predict the error, for both methods:** the quarter of taps with the lowest score has RMS 25 mm (template matching) and 35 mm (kernel ridge), against 7 and 9 mm for the highest quarter. So "not sure" is meaningful, and accuracy can be tracked as "share within 20 mm" alongside it.

**Decision:** pending (the user to choose between template matching, kernel ridge and nearest neighbours; see open question 00c).

### Plan: four discs (written 6 Dec, before any of it was built)

**Decision:** stop active sensing at §13 and spend the remaining days on a four-disc locator. Active sensing needs bonding, a driver and averaging before it can be judged, and a press changed the response by only ~0.5 dB. The four-disc locator builds on the method that already works (template matching). Time difference alone is tested again on the same data, not assumed: it failed in §10 (37 mm RMS at best) because of dispersion, which more discs don't remove.

**New parts:** MCP6004 quad op-amp, AB2065B 20 mm piezo discs, a Grove IMU (later); details in §1. Each is brought in as its own step, so its effect can be measured on its own.

**Layout:** board 320 × 320 mm, touch area 300 × 300 mm. Discs at the corners of a 250 mm square centred on the board (centres 35 mm in from each edge), so neighbouring discs are the same 250 mm apart as in every test so far.

**Circuit S7** (drawn before building; the breadboard layout and hole list are generated from one parts table by `schematics/make_s7.py`, which also checks that no hole is used twice and no flat jumper crosses a used hole):

![S7 four-channel MCP6004 front end](schematics/s7_four_channel_mcp6004.svg)
*Schematic S7: one channel, built four times on one MCP6004, with the pin table.*

![S7 breadboard layout](schematics/s7_breadboard.svg)
*S7 on an 830-hole breadboard. Hole-by-hole list: [`schematics/breadboard_s7_holes.md`](schematics/breadboard_s7_holes.md).*

Changes from S5, each with its reason:
- **LM358 → MCP6004 at 3.3 V**: reasons below.
- **Input protection: 1N4148 clamps → Rs 100 kΩ in series with each + input** (decision 23). Only four 1N4148 are on hand and four channels need eight. The MCP6004 has its own protection diodes on each input; the datasheet (DS20001733, absolute maximum ratings) allows inputs to VDD + 1.0 V **and** input current up to ±2 mA, so a series resistor that limits the current is enough: with 100 kΩ, 2 mA would need about 200 V from the disc. Cost: 100 kΩ adds 40 nV/√Hz (×3 gain ≈ 5 µV over the tap band, against a ≈ 0.2 mV background), 0.1 µV offset (1 pA bias), and with the ≈ 6 pF input capacitance a low-pass near 270 kHz: all negligible. All four channels get the same protection, so they stay identical. The diodes showed no measurable effect on signals in §12, so removing them shouldn't change the comparison with S5.
- **Bias resistor 100 kΩ → 1 MΩ for the new discs.** With the disc's 14 nF, 100 kΩ forms a high-pass at 1/(2π·100 kΩ·14 nF) ≈ 114 Hz, inside the tap band (tap energy 50–300 Hz, §3). 1 MΩ moves it to ≈ 11 Hz. Possible with the MCP6004 because its 1 pA bias current gives 1 µV of offset across 1 MΩ (an LM358's ~45 nA would give ~45 mV). Higher impedance may pick up more hum, so step 12b measures it.
- **Gain 3.0 on all four channels to start** (Rf 5 kΩ, Rg 2 kΩ); set per disc after step 12b.
- **Leads:** the discs' own leads are 100 mm of AWG 30, too short and too thin for the breadboard. Extend each with twisted pair, soldered or through the terminal blocks (open question 1c: twisting reduces hum).

**Why the MCP6004** (to confirm against the datasheet before wiring):
- Four op-amps in one chip, so all four channels fit on one IC. The standard quad pinout: pins 1/7/8/14 are the outputs A/B/C/D, pin 4 is V+ and pin 11 is GND.
- Rail-to-rail output. The LM358's output only got down to ≈0.37 V, which limited headroom below the bias to ≈1.36 V and made the hardest taps clip (§9, §12).
- Runs from 1.8–6 V, so it can run from Bela's **3.3 V**. Its output then can't exceed the 4.096 V analog input range at all, and Vref and the op-amp share one rail. Swing ≈ ±1.6 V around 1.65 V, symmetric.
- CMOS input with picoamp bias current, so the 100 kΩ bias resistor adds no offset. 1 MHz gain-bandwidth, ample for gain 3–5 at 1 kHz.

| Step | Change (one at a time) | Test and pass criterion (set before recording) |
|---|---|---|
| 12a | LM358 → MCP6004 on channels 1–2. Same discs, same gains, supply 5 V → 3.3 V, clamps → Rs 100 kΩ | Health check (as §13): biases within ±20 mV of their Vref; tap-band background ≤ 0.2 mV and hum no worse than the home check (1.19 / 1.60 mV). Five hardest taps 25 mm from disc 1: no samples at either rail (LM358: clipped) |
| 12b | One new disc (Rb 1 MΩ) on channel 3, next to an old disc | Taps at points equally far from both discs: compare tap-band peak and margin. Pass: soft taps 250 mm away reach ≥ 30 dB margin. Sets the gains for the new discs (firm taps 25 mm away within ±1.4 V of the bias) |
| 12c | Mounting: bond a disc (thin double-sided tape pressed hard, or glue) | 5 taps at one spot, then 2 min untouched, a press beside the disc, 5 more taps: peak within ±1 dB and shape match ≥ 0.95 between the two sets (taped: §13 saw a 7.8 dB shift) |
| 12d | Four new discs, bonded, at the corners of a square, all on the MCP6004 (analog in 0–3) | Health check per channel as 12a; crosstalk: taps on each disc, every other channel shows nothing above its noise at zero delay (as §9) |
| 12e | 2D calibration grid (e.g. 5 × 5 at 50 mm) plus a separate test set of ~10 points measured off-grid | Recorded once, used for both methods below |
| 12f | Offline comparison on the 12e data: 2D template matching with interpolation vs time difference (cross-correlation per disc pair, position by least squares) | Unseen test points: RMS error ≤ 20 mm. The better method goes live |
| 12g | Live 2D locator and display | Tap at the test points, write down the displayed positions (ground truth this time, open question 1d) |
| later | Accelerometer as a second sensor | With 4 discs on analog in 0–3, an analog 3-axis accelerometer needs 8 analog channels, which halves the rate to 22.05 kHz. An I2C accelerometer leaves the 4 channels at 44.1 kHz |

00. **Camera ground truth (§13a):** *(8 Dec: passes again on hardware 3, TC4 2.4 mm corrected, 3.6 mm raw held-out; §16 Camera recalibration on hardware 3. Calibration runs done, T40.)*
00b. **Hardware 3 locator (T40):** rebuild the Bela's templates from the ten runs (notch on, off-board labels excluded), deploy, and check live against the camera. Is the learned model worth more data? Kernel ridge was still improving ≈ 0.8 mm per run at 9 runs; ten more runs would show whether it passes template matching. Does a calibration hold over days (test on a new run tomorrow)? Edge coverage (T41): the outer 50 mm ring has a third of the interior's taps and 12–42 mm error per cell; record edge-only runs and re-map. Live labels passed TC2 (one guided round, 2.9 mm corrected RMS). Still to do: a round with the Bela recording at the same time, then `livelog` to check the sync to piezo events; 3 taps per point to measure repeatability. Pass: bias-corrected RMS ≤ 5 mm, max ≤ 12.5 mm, ≥ 95 % labelled. If the bias varies across the board by more than ~3 mm, try a narrower band or a steeper camera angle before considering a position-dependent correction. Open: does tapping with the hand (not a stick) cause more shared bursts? The camera flags them as `no_video_tap`, so their rate can be measured.
0. **Active sensing (§13), next steps in order:**
   - **Bond both discs firmly** (thin double-sided tape pressed hard, or glue), then check stability: 2 min untouched plus pressing near each disc; the response must not shift by more than ~1 dB.
   - **More drive:** an op-amp driver for disc 2 from the spare LM358s or another amplifier (+6–10 dB), aiming for single-sweep SNR ≥ 20 dB.
   - **Averaging:** decide from several sweeps (e.g. 4–8, about 1–2 s); repeat the touch test with local baselines.
   - **Higher band:** with more drive, check 5–15 kHz, where shorter wavelengths may make touches easier to tell apart (would need channel 1's 10 nF removed).
1. **After the move home (next session):** *(done 6 Dec: health check passes on noise, bias 35–45 mV low; §13)*  run the health check (still for 5 s, then 5 taps at 125 mm). It passes if the biases are within ±10 mV of 1.73 / 1.72 V, disc 2's resting level shifts < 5 mV, and the tap-band background is ≤ 0.2 mV. Then recalibrate all 9 marks before using the locator.
1b. **Disc 2 side of the calibration:** record 10 **firm** taps per mark at 150–225 mm at demo strength. Pass: live taps on that side score ≥ 0.9.
1c. **Reduce hum at the source:** twist each disc's two leads together, or use shielded cable, and keep chargers and mains leads away. Re-measure with the health check; soft taps and between-mark positions depend on it. *(6 Dec, S7-1 to S7-5: twisting disc 1's leads gave little measurable gain; the hum is mostly electric-field pickup on long leads and the disc, so short leads or a shield are the remedy, §16.)* *(7 Dec, M1: with one disc moved across channels, channels 2 and 3 have ≈ 2.5× less hum than 1 and 4, so part of the hum is in how each channel is wired; find the difference and copy it.)*
1d. **Measured live accuracy:** tap at the marks and between them, writing down the true positions, and record the displayed positions. All live results so far are without ground truth.
1e. **Built-in browser connection:** the GUI's WebSocket (port 5555) doesn't connect in the agent's built-in browser, though it works in a normal browser. Low priority.
2a. **Zero-lag component on loud taps** (§10 finding 3): look for a small common signal at zero delay, for example from the shared 5 V supply or ground, using loud taps on one disc with the other disc disconnected and its input held at Vref.
2. **Channel time offset.** The analog channels are read one after another, so each has a small fixed offset. Calibrate by tapping a point equidistant from both discs.
3. **Wave speed in the table.** First estimate ≈120–160 m/s from X1 with the crosstalk removed (§9). Measure properly with taps at known positions, using the arrival-time method from item 1. MDF is roughly uniform in every direction, but in a thin 6 mm board higher frequencies travel faster, so the speed depends on the filter band.
4. **Telling taps from background.** Music (35 dB) and handling (33 dB) exceeded the pass mark. Detection needs more than a level threshold, for example a check on the shape of the onset, the decay time, or agreement between discs.
5. **The 30 mm soft taps that didn't register** in Test B try 3 (no op-amp). Not explained; the piezo had just been reconnected, so an intermittent connection is possible.
6. **Source of the 2.3 s periodic spikes.** Now seen on both channels at once (fig. 19). Mostly filtered out, but large enough to trigger a low threshold on both discs simultaneously. Source (USB, the board's own activity) unknown.
7. **Mounting.** The loud taps in the connectivity check (28–55 mV) were weaker than R05's (107–204 mV), suggesting the disc's contact with the table had changed. Compare tape, clamp and glue under the same tapping.
8. **Input protection.** Done in S5 (1N4148 clamps on both + inputs, §12). S7 uses Rs 100 kΩ in series with each + input instead (decision 23).
9. **Headroom.** Channel 1 gain lowered to 3 (§12); firm taps within ~50 mm of disc 1 still touch the low rail briefly, about 13 ms after the onset. Moving Vref up to ≈2 V would centre the swing.
10. **Two more discs.** Planned on one MCP6004 instead of a second LM358 (see *Plan: four discs* above), each channel still with its own Vref divider.

---

## Appendix A: Recording index

Two-channel runs (D, X) store in0 and in1 as WAV channels 1 and 2. Times are the board's clock, set from the Mac on every push from 30 Oct onward. Analog runs: `-C4`, 44.1 kHz. "Valid" means it is used as evidence of the circuit's behaviour; invalid runs are kept as evidence of faults.

| ID | File | Input / circuit | Conditions | Valid? | Used in |
|---|---|---|---|---|---|
| R01 | `piezo-20261030-183258` | Audio L | Taps | No: piezo not on input | T1 |
| R02 | `piezo-20261030-183403` | Audio L | Signal wire only | Fault evidence | T1, fig. 2 |
| R03 | `piezo-20261030-183658` | Audio L | Intermittent ground | Fault evidence | T1, fig. 3 |
| R04 | `piezo-20261102-225938` | Audio L | 10 taps | Yes | T1, T2, fig. 4 |
| R05 | `piezo-20261102-231919` | Analog 0, S1 | 5 taps | Yes | §4, fig. 5 |
| A1 | `piezo-20261102-232510` | Analog 0, S1, no piezo | Untouched | Yes | T3, fig. 6, 10 |
| A2-1 | `piezo-20261102-232604` | S1 + piezo | Ground not connected | Fault evidence | T4 |
| A2-2 | `piezo-20261102-232707` | S1 + piezo | Bad contact | Fault evidence | T4, fig. 8 |
| A2 | `piezo-20261102-232858` | S1 + piezo | Untouched | Yes | T3, T4 |
| B-1 | `piezo-20261102-232949` | S1 + piezo | Soft taps; loose resistor | Fault evidence | fig. 9 |
| H3 | `piezo-20261102-233215` | S1 + piezo | Untouched; loose resistor | Fault evidence | T4 |
| H4 | `piezo-20261102-233400` | S1 + piezo | Untouched; loose resistor | Fault evidence | T4 |
| H5 | `piezo-20261102-233529` | S1 + piezo | Untouched, after reseating | Yes | T3, T4, fig. 10 |
| B-2 | `piezo-20261102-233839` | S1, piezo disconnected | Taps 250/30 mm | Fault evidence | fig. 10 |
| CC | `piezo-20261102-234058` | S1 + piezo | 6 loud taps (connectivity check) | Yes | §5 |
| B-3 | `piezo-20261102-234249` | S1 + piezo | Soft 250 / 30 mm | Yes | T5, fig. 11, 16 |
| L1 | `piezo-20261102-234507` | S1 + piezo | Loud 250 / 30 mm | Yes | T6, fig. 12, 16 |
| A0 | `piezo-20261102-235132` | S2 (1 k bias), no piezo | Charger | Yes | T3, fig. 6 |
| A0c | `piezo-20261102-235706` | S2, no piezo | **Battery** | Yes | T3, fig. 6 |
| A0d | `piezo-20261102-235823` | S2, no piezo | Charger again | Yes | T3, fig. 6 |
| G0 | `piezo-20261103-003752` | S3, no piezo | Untouched | Yes | T3, §8 |
| G-s0 | `piezo-20261103-003959` | S3, piezo miswired | Soft taps | Fault evidence | §8 |
| G-m | `piezo-20261103-004117` | S3, piezo miswired | Loud 250 mm | Fault evidence | T7, fig. 13 |
| G-L | `piezo-20261103-004254` | S3 | Loud 250 mm, then music | Yes | T8, fig. 14 |
| G-S | `piezo-20261103-004436` | S3 | Soft 250 / 30 mm, handling | Yes | T9, fig. 15–17 |
| D1 | `piezo-20261103-012322` | 2 × S3, shared Vref | Quiet, both discs; disc 2 ground loose | Fault evidence | T10, fig. 18 |
| D2' | `piezo-20261103-012620` | 2 × S3, shared Vref, discs disconnected | Quiet (cut short at 7 s by D2 starting) | Yes | T10, fig. 18 |
| D2 | `piezo-20261103-012629` | 2 × S3, shared Vref, discs disconnected | Quiet | Yes | T10, fig. 18 |
| D3 | `piezo-20261103-012912` | 2 × S3, shared Vref | Quiet, disc 2 ground reseated | Yes | T10, fig. 18, 19 |
| X1 | `piezo-20261103-013110` | 2 × S3, **shared Vref** | 5 loud taps by disc 1, 5 by disc 2 | Yes | T11, fig. 20, 21 |
| X2 | `piezo-20261103-014410` | S4, **separate Vrefs** | 5 loud taps by disc 1, 5 by disc 2 | Yes | T11, T12, fig. 22, 23 |
| C025 | `piezo-20261103-015418` | S4 | 5 soft + 5 loud taps at 25 mm | Yes | Cal 25, T13–T15, fig. cal_025, 24, 25 |
| C075 | `piezo-20261103-015746` | S4 | 5 soft + 5 loud taps at 75 mm | Yes | Cal 75, T13–T15, fig. cal_075, 24, 25 |
| C125 | `piezo-20261103-015918` | S4 | 5 soft + 5 loud taps at 125 mm | Yes | Cal 125, T13–T15, fig. cal_125, 24, 25 |
| C175 | `piezo-20261103-020042` | S4 | 5 soft + 5 loud taps at 175 mm | Yes | Cal 175, T13–T15, fig. cal_175, 24, 25 |
| C225 | `piezo-20261103-020221` | S4 | 5 soft + 5 loud taps at 225 mm | Yes | Cal 225, T13–T15, fig. cal_225, 24, 25 |
| M1 | `piezo-20261103-021243` | S4, both discs re-taped | 5 taps at 125 mm | Yes | T16, fig. 26 |
| M2 | `piezo-20261103-021545` | S4, **disc leads swapped** (disc 1 → in1, disc 2 → in0) | 5 taps at 125 mm | Yes | T16, fig. 26 |
| M3 | `piezo-20261103-021823` | S4, channels normal, disc 2 lead reseated | 5 taps at 125 mm | Yes | T16, fig. 26 |
| L1–L9 | `piezo-20261103-022103` … `-022648` | S4, first table | 9-mark calibration (25 → 225 mm) | Fault evidence: loose contact on disc 2 | T17, fig. 27 |
| ST | `piezo-20261103-023201` | S4, contact fixed | 10 loud taps at 125 mm (stability test) | Yes | T17, T18 |
| K1–K9 | `piezo-20261103-024853` … `-025311` | S4, first table | 9-mark calibration (25 → 225 mm) | Yes: locator templates (first table) | §11, T17 |
| N1 | `piezo-20261103-163345` | S4, new table | Health check | Yes | T18 |
| N2 | `piezo-20261103-163655` | S4, new table, other charger moved | Health check | Yes | T18 |
| U1 | `piezo-20261103-172537` | S5, wiring faults | Health check | Fault evidence | T18 |
| U2 | `piezo-20261103-172845` | S5, fixed | Health check | Yes | T18 |
| D-in, D-out, D-in2 | `piezo-20261103-173003`, `-173114`, `-173631` | S5 | Quiet, diodes in / out / in | Yes | T18, §12 |
| C25a, C25b | `piezo-20261103-173847`, `-174020` | S5, both gains ×5 | 25 mm calibration | Fault evidence: clipping | §12 |
| C1–C9 | `piezo-20261103-174201` … `-174846` | S5, channel 1 ×3 | 9-mark calibration, new table | Yes: locator templates (new table) | §12 |
| HOME | `piezo-20261206-131823` | S5 rebuilt at home (S6) | Health check | Yes | §13 |
| A1 | `active-20261206-132524` | Disc 2 on audio out L | 200 Hz–1.4 kHz sweep, touch protocol | Yes (fails: signal too weak) | T19, §13 |
| A2 | `active-20261206-132823` | Disc 2 on audio out L | 200 Hz–15 kHz, untouched | Yes | T19, fig. 29 |
| A3 | `active-20261206-133220` | Disc 2 disconnected (control) | 200 Hz–15 kHz, untouched | Yes | T19, fig. 29 |
| A4 | `active-20261206-133846` | Disc 2 bridged L/−R | 200 Hz–15 kHz, untouched (disturbed at 13–21 s and 42–52 s) | Yes, clean parts only | T19, fig. 29 |
| A5 | `active-20261206-134142` | Disc 2 bridged L/−R | 2–5 kHz, touch protocol | Yes | T20, fig. 30 |
| S7-1 | `piezo-20261206-191520` | S7, ch 1 + 4, Rb 1 MΩ, discs loose | Untouched 8 s | Yes (fails on hum; circuit otherwise working) | T21, §16 |
| S7-2 | `piezo-20261206-192348` | As S7-1, Rb ch 1 → 100 kΩ | Untouched 8 s | Yes (Rb test; ch 4 = control) | T21, §16 |
| S7-3 | `piezo-20261206-192749` | Rb ch 1 back to 1 MΩ, disc 1 leads twisted | Untouched 8 s | Fault evidence: in0 bias 153 mV below in3 (Rb contact suspected) | T21, §16 |
| S7-4 | `piezo-20261206-193050` | As S7-3, ch 1 Rb reseated | Untouched 8 s | Partly: bias still 79 mV off (leak suspected), hum ratio indicative only | T21, §16 |
| S7-5 | `piezo-20261206-193341` | Control: disc 1 red lead unplugged | Untouched 8 s | Yes (control: locates the leak and most of the hum in disc 1 / its leads) | T21, §16 |
| S7-6 | `piezo-20261206-194442` | Breadboard at centre, equal leads, screw terminals, discs ≈ 200 mm apart | Untouched 8 s | Yes (ch 4 improved; ch 1 still faulty) | T21, §16 |
| S7-7 | `piezo-20261206-194738` | Disc 1 replaced with a spare | Untouched 8 s | Partly: ch 1 improved, but ch 4 (unchanged) 8× worse, so surroundings or ch 4 wiring changed too | T21, §16 |
| S7-8 | `piezo-20261206-195011` | As S7-7, nobody near the board | Untouched; first 4 s excluded (user moving away) | Yes (control: S7-7's ch 4 jump was the surroundings; ch 1 bad with both discs) | T21, §16 |
| S7-9 | `piezo-20261206-195534` | Disc + terminal units swapped between channels | Untouched; disturbance at ≈ 4 s, 5–8.7 s used | Yes (hum stays on ch 1; bias offset follows the unit) | T21, §16 |
| S7-10 | `piezo-20261207-145911` | As S7-9 | Quiet 15 s, 3 taps at position 1 (position 4 taps missed) | Yes (ch 1 shows no response to taps 200 mm away) | T21, §16 |
| S7-11 | `piezo-20261207-150406` | As S7-9 | Quiet 9 s, 3 taps at each disc | Yes (ch 1 connected and responds; hum 6× ch 4) | T21, §16 |
| M1-a | `piezo-20261207-161442` | All four channels built, disc on ch 4 | 60 s, coin drops not done (protocol changed) | No (fault: intermittent connection, empty-channel bias drift) | §16 M1 |
| M1-b | `piezo-20261207-161631` | As M1-a | Quiet 19 s | No (ch 4 hum 23.6 mV, tap band 2.7 mV, connection fault) | §16 M1 |
| M1-c | `piezo-20261207-161750` | As M1-a | Quiet 19 s | No (tap band 13.5 mV, connection fault) | §16 M1 |
| M1-d | `piezo-20261207-161913` | As M1-a | Quiet 19 s | No (ch 4 swings 1.9 V p-p, 5–40 Hz; fixed by reseating) | §16 M1 |
| M1-1 | `piezo-20261207-162059` | Reseated, disc on ch 4 | Quiet 19 s | Yes | T22 |
| — | `piezo-20261207-162210` | Disc being moved to ch 1 | Quiet 19 s | No (recorded during the swap) | — |
| M1-2 | `piezo-20261207-162252` | Disc on ch 1 | Quiet 19 s | Yes | T22 |
| M1-3 | `piezo-20261207-162425` | Disc on ch 2 | Quiet 19 s | Yes | T22 |
| M1-4 | `piezo-20261207-162533` | Disc on ch 3 | Quiet 19 s | Partly (tap band 2 mV: disturbed or settling) | T22 |
| M1-5 | `piezo-20261207-162733` | Disc back on ch 4 | Quiet 19 s | Yes (room drift check) | T22 |
| B-1 | `piezo-20261207-164452` | Ch 1/4 rewired, disc on ch 4 | Quiet 19 s | No as hum evidence (burst fault); yes as fault evidence | §16 burst fault |
| B-2 | `piezo-20261207-164702` | As B-1 | Wiggle test, 34 s | No (test can't separate joints from disc pickup) | §16 burst fault |
| B-3 | `piezo-20261207-164907` | Disc unplugged from ch 4's terminal | Quiet 19 s | Yes (bursts gone; open-terminal hum 24 mV) | §16 burst fault |
| B-4 | `piezo-20261207-165104` | Disc unit on ch 2 | Quiet 19 s | Yes (bursts follow the disc; ch 2 hum 2.0 mV) | §16 burst fault |
| M2-1 | `piezo-20261207-165623` | Disc 1 on ch 2 | Quiet + 3 drops, 24 s | Yes (pass) | T23 |
| M2-2 | `piezo-20261207-165820` | Disc 2 on ch 2 | Quiet + 3 drops, 24 s | Yes (fail: hum 13.6 mV) | T23 |
| M2-3 | `piezo-20261207-170102` | Disc 3 on ch 2 | Quiet + 3 drops, 24 s | Yes (pass; small events at 22–24 s, likely movement) | T23 |
| M2-4 | `piezo-20261207-170239` | Disc 4 on ch 2 | Quiet + 3 drops, 24 s | Yes (pass) | T23 |
| M2-2b | `piezo-20261207-170715` | Disc 2 on ch 2, screw terminal redone | Quiet + 3 drops, 24 s | Yes (pass; only 8 s quiet, movement 1–7 s) | T23 |
| Q1 | `piezo-20261207-175630` | Four discs mounted | Quiet 19 s | Yes (ch 4 fault: 27.5 mV) | T24 |
| Q2 | `piezo-20261207-180141` | Disc 4 rechecked | Quiet 19 s | Fault evidence only (shared bursts) | T24 |
| Q3 | `piezo-20261207-180604` | Power/GND reseated | Quiet 19 s | Partly (bursts 14–16 s) | T24 |
| Q4 | `piezo-20261207-180840` | As Q3 | Quiet 19 s | Partly (shared bursts while user moved) | T24 |
| Q5 | `piezo-20261207-181704` | Disc 4 → backup B1 | Quiet 19 s | Yes (ch 4 unchanged: not the disc) | T24 |
| Q6 | `piezo-20261207-182505` | Jumper-doubling test on ch 1 (meant for ch 4) | 120 s with swaps | Yes for ch 1 leads intact; not a ch 4 test | T24 |
| Q7 | `piezo-20261207-182921` | Ch 1 disc leads reversed | Quiet 19 s | Yes (polarity: ch 1 4 → 16.4 mV) | T24 |
| Q8 | `piezo-20261207-183159` | Ch 1 restored, ch 4 checked | Quiet 19 s | Partly (shared bursts 1–6, 9–13 s) | T24 |
| Q9 | `piezo-20261207-183432` | Still check | Quiet 19 s | Yes (ch 3 fault: 100 mV) | T24 |
| Q10 | `piezo-20261207-183624` | Ch 3 leads reseated | Quiet 19 s | Yes (all four pass) | T24 |
| Q11 | `piezo-20261207-194555` | Workspace cleared, before grid | Quiet 19 s, user still | Shows a fault: shared burst ≤ 920 mV from 16 s, cause unknown | T24 |
| Q12 | `piezo-20261207-194837` | Rerun of Q11, no change | Quiet 18 s, user still | Yes (pass; small shared bursts ≤ 13 mV) | T24 |
| — | `piezo-20261207-201246` | Row A started before the user was ready | 130 s, no planned taps | No (not used) | — |
| G-A | `piezo-20261207-201716` | Grid row A | 6 points × 5 taps | A2–A5 yes; A1, A6 no (tapped on the discs) | §16 2D grid |
| G-B | `piezo-20261207-202306` | Grid row B | 6 points × 5 taps | Yes; 2 taps dropped (one under threshold, one with a shared burst), one flagged | §16 2D grid |
| G-C | `piezo-20261207-202621` | Grid row C | 6 points × 5 taps | Yes; C1 has one extra event (dropped), C4 one tap under threshold | §16 2D grid |
| G-D | `piezo-20261207-202901` | Grid row D | 6 points × 5 taps | Yes; D4 has only 3 taps above threshold | §16 2D grid |
| G-E | `piezo-20261207-203121` | Grid row E | 6 points × 5 taps | Yes (30 / 30) | §16 2D grid |
| G-F | `piezo-20261207-203350` | Grid row F | 4 points × 5 taps | Yes (20 / 20) | §16 2D grid |
| FREE-1 | `piezo-20261207-233823` + `labels-piezo-20261207-233823.csv` | Free fingertip taps anywhere on the board, camera-labelled | 105 events in 120 s (recorder limit; tapping went on longer), 94 matched to the camera | Yes: ground truth for T31/T32. 1 burst and 10 camera-rejected taps excluded. Recorded ≈ 3 h after the grid with the camera rig in place | §16 Camera ground truth |
| CTRL-1 | `piezo-20261208-000317` + `labels-piezo-20261208-000317.csv` | Known-points control: B2, B5, C3, D4, E2, E5, 3 guided fingertip taps each, camera-labelled | 16 events, all matched; 15 kept (1 burst at B5); 2 camera taps with no event (one 19.7 mV soft tap, one touch without a strike) | Yes: T33. Shows the setup changed since the grid |
| H3-1 | `piezo-20261208-180919` | Hardware 3 check: quiet, then soft and firm centre taps, taps near each disc and edge | 29 triggers, one per firm tap; soft taps missed | Valid for clipping and double triggers; **fault evidence** for channel 1 (50 Hz 153 mV) and the noise criterion | §16 Hardware 3 |
| H3-2 | `piezo-20261208-181546` | Hardware 3 recheck after fixing disc 1's lead: 10 s quiet, 5 soft + 3 firm centre taps | 8 triggers, one per tap | Yes: ch 1 fixed (3.8 mV), soft taps detected; ch 3/4 hum ≈ 1.5× Q12 | §16 Hardware 3 |
| H3-3 | `piezo-20261208-182027` | Quiet only, recheck of ch 3/4 hum | 2 unexplained events at 16–17 s | Yes for hum (fails the ch 3/4 criterion); the 2 events are not taps | §16 Hardware 3 |
| H3-4 | `piezo-20261208-182542` | 5 super-soft centre taps | 0 live triggers; 4 clear events 25–43 dB above background offline | Yes: sensitivity limit of the live detector | §16 Hardware 3 |
| CAM-H3-0 | `live-taps-hw3-check.csv`, `-r3` (main checkout) | First camera round on hardware 3: references = board corners, camera overhead | Yellow object tracked, taps logged twice ≈ 0.3 s apart, no dips | **Fault only**: wrong references and camera position (C 26) | §16 Camera recalibration on hardware 3 |
| CAM-H3-x | `live-taps-hw3-check2-r3.csv` | Disc-centre setup, before the frame-rate fix | Most "taps" at y ≈ −160 mm (yellow at the near edge, sounds with the hand off the board) | **Fault only**: shows the 14 fps slowdown and near-edge detections | §16 Camera recalibration on hardware 3 |
| CAM-H3-1 | `live-taps-hw3-check2.csv` | Guided 32-point camera round, disc-centre references, no bias | 32/32 points, 31 retakes; 2.4 mm corrected RMS, max 4.7 | **Valid**: TC4 | §16 Camera recalibration on hardware 3 |
| CAM-H3-2 | `live-taps-hw3-check2-r2.csv` | Same, with CAM-H3-1's mean error removed in advance | 32/32 points, 1 retake; 3.6 mm raw RMS, max 6.5 | **Valid**: TC4, held-out test of the correction | §16 Camera recalibration on hardware 3 |
| CAL-1 | `piezo-20261208-215629` + `labels-piezo-20261208-215629.csv` | Free fingertip taps, 2 min, camera + Bela, notch on (1st camera setup) | 110/116 camera taps matched (95 %), sync 6.2 ms; 105 taps through the detector | **Valid**: training | §16 Hardware 3 calibration data |
| CAL-2 | `piezo-20261208-220001` + `labels-piezo-20261208-220001.csv` | Free fingertip taps, 2 min, camera + Bela, notch on (1st) | 88 % matched (FAIL of the 90 % rule: hand resting on the edges made camera clicks with no piezo event), sync 6.1 ms, runner-up offset 39 vs 111; 100 taps | **Valid**: training (sync unambiguous; only matched taps used) | §16 Hardware 3 calibration data |
| CAL-3 | `piezo-20261208-220454` + `labels-piezo-20261208-220454.csv` | Free fingertip taps, 2 min, camera + Bela, notch on (1st) | **Stopped at 57 s: the Bela's storage was full** (3.4 GB; its 70 recordings, all already on the Mac, were then deleted from the board with the user's OK). 84 % matched, sync 7.6 ms, runner-up 27 vs 46; 44 taps | **Valid** but partial: training | §16 Hardware 3 calibration data |
| CAL-4 | `piezo-20261208-221027` + `labels-piezo-20261208-221027.csv` | Free fingertip taps, 2 min, camera + Bela, notch on (1st) | 89 % matched, sync 6.9 ms, runner-up 24 vs 93; 90 taps | **Valid**: training | §16 Hardware 3 calibration data |
| CAL-5 | `piezo-20261208-221909` + `labels-piezo-20261208-221909.csv` | Free fingertip taps, 2 min, camera + Bela, notch on (1st) | 99 % matched, sync 7.7 ms; 130 taps (3 off-board labels dropped) | **Valid**: training | §16 Hardware 3 calibration data |
| CAL-6 | `piezo-20261208-223658` + `labels-piezo-20261208-223658.csv` | Free fingertip taps, 2 min, camera + Bela, notch on (2nd camera setup (CAM-H3-3)) | 97 % matched, sync 7.6 ms; 119 taps | **Valid**: training | §16 Hardware 3 calibration data |
| CAL-7 | `piezo-20261208-224225` + `labels-piezo-20261208-224225.csv` | Free fingertip taps, 2 min, camera + Bela, notch on (2nd) | 100 % matched, sync 5.9 ms; 119 taps | **Valid**: training | §16 Hardware 3 calibration data |
| CAL-8 | `piezo-20261208-224608` + `labels-piezo-20261208-224608.csv` | Free fingertip taps, 2 min, camera + Bela, notch on (2nd) | 94 % matched, sync 6.2 ms; 131 taps | **Valid**: training | §16 Hardware 3 calibration data |
| CAL-9 | `piezo-20261208-225008` + `labels-piezo-20261208-225008.csv` | Free fingertip taps, 2 min, camera + Bela, notch on (2nd) | 99 % matched, sync 6.5 ms; 119 taps (centre-heavy) | **Valid**: training | §16 Hardware 3 calibration data |
| CAL-10 | `piezo-20261208-225449` + `labels-piezo-20261208-225449.csv` | Free fingertip taps, 2 min, camera + Bela, notch on (2nd) | 99 % matched, sync 6.1 ms; 162 taps, even coverage | **Valid**: **held-out test set** of T40, never trained on | §16 Hardware 3 calibration data |
| CHK-D2-1 | `piezo-20261209-161531` | Day-2 check, 20 s, intended taps near each disc | No taps captured (the user could not see when recording started) | **Fault only**: shows the four channels powered and quiet (bias 1.81–1.85 V) | §16 Next-day check |
| CHK-D2-2 | `piezo-20261209-161725` | Day-2 check, 40 s, taps near discs 1–4 in turn, no camera | 32 taps, median peak 240 mV | **Valid** for tap strength and waveform comparison with the calibration runs; no position labels | §16 Next-day check |
| CHK-D2-3 | `piezo-20261209-162852` | Day-2 check, 30 s, ≈ 30 min after power-on, taps near discs 1–4 in turn, no camera | 26 taps | **Valid** for the warm-up comparison with CHK-D2-2; no position labels | §16 Next-day check |
| CAL-D2-G | `piezo-20261209-165426` + `labels-piezo-20261209-165426.csv` | Guided camera run, all 36 grid points one tap each (4 rounds), 2 min | 105 labels, 98 % matched | **Valid**, but grid points only; used briefly as the only templates (positions snapped to the grid) | §16 Day-2 recalibration |
| CAL-D2-x | `piezo-20261209-164941`, `piezo-20261209-165144` | Recordings cut short while the camera was being set up | — | **Fault only**: no usable camera log | §16 Day-2 recalibration |
| CAM-D2-1/2 | `live-taps-hw3-day2-check.csv`, `-r2.csv` | New camera setup, two guided 36-point rounds | 2.7 / 3.3 mm raw RMS | **Valid**: camera accuracy for day 2 | §16 Day-2 recalibration |
| CAL-D2-1 | `piezo-20261209-170556` + `labels-piezo-20261209-170556.csv` | Free fingertip taps, 2 min, camera + Bela | PASS | **Valid** | §16 Day-2 recalibration |
| CAL-D2-2 | `piezo-20261209-170920` + `labels-piezo-20261209-170920.csv` | Free fingertip taps, 2 min, camera + Bela | PASS | **Valid** | §16 Day-2 recalibration |
| CAL-D2-3 | `piezo-20261209-171237` + `labels-piezo-20261209-171237.csv` | Free fingertip taps, 2 min, camera + Bela | PASS | **Valid** | §16 Day-2 recalibration |
| CAL-D2-4 | `piezo-20261209-171712` + `labels-piezo-20261209-171712.csv` | Free fingertip taps, 2 min, camera + Bela | PASS | **Valid** | §16 Day-2 recalibration |
| CAL-D2-5 | `piezo-20261209-173048` + `labels-piezo-20261209-173048.csv` | Free fingertip taps, 2 min, camera + Bela | PASS | **Valid** | §16 Day-2 recalibration |
| CAL-D2-6 | `piezo-20261209-173758` + `labels-piezo-20261209-173758.csv` | Free fingertip taps, 2 min, camera + Bela | PASS | **Valid** | §16 Day-2 recalibration |
| CAL-D2-7 | `piezo-20261209-174017` + `labels-piezo-20261209-174017.csv` | Free fingertip taps, 2 min, camera + Bela | PASS | **Valid** | §16 Day-2 recalibration |
| CAL-D2-8 | `piezo-20261209-174237` + `labels-piezo-20261209-174237.csv` | Free fingertip taps, 2 min, camera + Bela | PASS | **Valid** | §16 Day-2 recalibration |
| CAL-D2-9 | `piezo-20261209-174606` + `labels-piezo-20261209-174606.csv` | Free fingertip taps, 2 min, camera + Bela | PASS | **Valid** | §16 Day-2 recalibration |
| CAL-D2-10 | `piezo-20261209-174829` + `labels-piezo-20261209-174829.csv` | Free fingertip taps, 2 min, camera + Bela | PASS | **Valid**: **held-out test** run | §16 Day-2 recalibration |
| HUM-1 | `piezo-20261209-185748` | 60 s hands off | see T46 | **Valid** for the channel 3 fault and the strength gate | §16 Day-2 recalibration |
| HUM-2 | `piezo-20261209-190315` | 30 s hands off | see T46 | **Valid** for the channel 3 fault and the strength gate | §16 Day-2 recalibration |
| HUM-3 | `piezo-20261209-190828` | 30 s hands off, disc 3 on ch 2 | see T46 | **Valid** for the channel 3 fault and the strength gate | §16 Day-2 recalibration |
| HUM-4 | `piezo-20261209-191304` | 30 s hands off, after the fix | see T46 | **Valid** for the channel 3 fault and the strength gate | §16 Day-2 recalibration |
| CHK-D2-4 | `piezo-20261209-192429` | 20 s, taps near each disc after the ch 3 repair | 16 taps | **Valid** for the channel test (no labels) | §16 Day-2 recalibration |
| L4-BAT | `labbook/esp_link/cloud-watch-20261210-003610.csv` | Power bank, locator on boot, taps through the C3 and cloud relay; lid fitted at 168 s | 184 confident taps, 355 not sure after the lid | **Valid** for locating on battery (confidence unchanged); **fault shown** for false triggers with the lid on; no noise measurement | §16 L4 |
| CHK-D3-1 | `piezo-20261210-140718` | 10 Dec, 22.6 s, taps near discs 1–4 in turn, minutes after power-on, no camera | 20 taps | **Valid** for the second overnight check (score vs day-2 templates); no position labels | §16 Second overnight check |
| CAM-H3-3 | `live-taps-hw3-check3.csv` | Guided 32-point camera round, second camera setup | 32/32 points; 4.0 mm corrected RMS, max 7.6; x error grows from −2 to −9 mm right to left (≈ 2.6 % scale) | **Valid**: TC4; passes, though worse than the first setup | §16 Camera recalibration on hardware 3 |
| L1-a | `labbook/esp_link/ble-test1-20261208-015631.csv` | Wireless link, BLE (`c3-ble`), C3 on the Mac's USB | 500 pings, 1000 fake taps | Yes | §16 wireless L1, T35 |
| L1-b | `labbook/esp_link/ble-test1-20261208-020041.csv` | As L1-a, `c3-ble-15ms` | 500 pings, 1000 fake taps | Yes as a repeat of L1-a; **not** a test of a 15 ms interval (the Mac kept 30 ms) | §16 wireless L1, T35 |
| L1-c | `labbook/esp_link/wifi-test1-20261208-020526.csv` | Wireless link, Wi-Fi UDP (`c3-wifi`), home network, −53 dBm | 500 pings, 1000 fake taps | Yes | §16 wireless L1, T35 |

---

## Appendix B: Software

| File | Purpose |
|---|---|
| `bela.sh` | Push, build, run and fetch (`./bela.sh run piezo-recorder 30`, `./bela.sh fetch`) |
| `projects/piezo-recorder/render.cpp` | Recorder: `kUseAnalog`, `kInputChannel`; level printout once a second |
| `projects/piezo-recorder/settings.json` | Run options; `-C 4` (4 analog channels, 44.1 kHz) |
| `tools/plot_wav.py` | Four-panel plot (waveform, zoom, spectrogram, spectrum) of one recording |
| `labbook/make_figures.py` | Regenerates every figure and `tables.md` from the recordings |
| `labbook/build_html.py` | Rebuilds `lab-book.html` from this file (needs `pip install markdown`) |
| `projects/tap-locator/` | Live locator: `locator.h` (algorithm), `render.cpp` (Bela app), `sketch.js` (browser display), `templates.bin` (calibration) |
| `tools/tap_locator_ref.py` | Reference algorithm; `build` makes `templates.bin` from calibration runs, `test` runs the leave-one-out tests |
| `tools/test_locator.cpp` | Runs `locator.h` on a recording on the Mac, to check it matches the reference |
| `projects/tap-locator-2d/` | Live 2D locator (four discs): `locator2d.h` (whole algorithm, also built on the Mac), `render.cpp` (Bela app; also sends each tap to the ESP32-C3 on `/dev/ttyACM0` if present), `sketch.js` (board display), `templates-feat.bin` (features of each template, for the shortlist, decision 48; written by `locator2d_tool build`), `krr.bin` (the learned model, live in decision 47 only; from `labbook/make_figures.py` `export_krr`), `templates.bin` (1119 hardware 3 taps, the template-matching fallback) |
| `tools/locator2d_tool.cpp` | Mac build of `locator2d.h`: `build` makes `templates.bin` from labelled taps (camera CSVs, `labbook/calibration/grid-*.csv`), `test` scores a calibration set on labelled taps (used by T34), `dump` writes every labelled tap's detector and full-rate windows for the offline methods (T40, T41), `krrtest` scores a `krr.bin` on labelled taps (T42); `SHORTLIST=N` makes `test` use the shortlist (T45) |
| `projects/active-sense/` | Active sensing: repeating sweep out (bridged L/−R), records analog in 0/1 and the sweep sent |
| `tools/active_sense.py` | Touch analysis of an active-sense recording (`--segments`, `--band`) |
| `tools/active_characterise.py` | Link response, single-sweep SNR and impulse response (`--range`) |
| `esp/` | ESP32-C3 Super Mini firmware (PlatformIO, pioarduino 55.03.311): `c3-wifi` (the chosen radio) / `c3-ble` / `c3-ble-15ms`; two-way line bridge to the Bela, ping echo, fake-tap generator. Wi-Fi details in `esp/include/secrets.h` (not in git) |
| `tools/esp_link/taplink.py` | Mac receiver for the wireless link: `test1`, `ping`, `gen`, `listen`, `busy`, `live` (taps drawn on the board), `send` (a line to the Bela); logs to `labbook/esp_link/` (`test_taplink.py`: helper tests) |; `--radio cloud` runs the same tests through the cloud relay
| `cloud/` | Cloudflare relay: Worker + Durable Object (`src/worker.js`), board page (`public/index.html`) and its demo modes (`public/demos.js`), `wrangler.toml`; secrets in `.dev.vars` (git-ignored) and Wrangler |
| `tools/esp_link/test_cloud.py` | Relay checks W1–W6 with a fake C3 and viewer (`--url` for the deployed relay) |
| `tools/esp_link/cloud_watch.py` | Viewer that logs every relayed line with its arrival time (C3 test) |
| `projects/serial-link/` | Bela side of link test L2: fake taps to the C3 on `/dev/ttyACM0` at 5 Hz |
| `tools/camlabel/camlabel.py` | Camera ground truth: `setup` (click corners and band), `overlay`, `taps`, `swipes`, `validate`, `livelog` (needs `pip3 install opencv-python`) |
| `tools/camlabel/live.py` | Live mode: iPhone/webcam + microphone, on-screen tap accuracy, tap log (needs `pip3 install sounddevice`) |
| `tools/camlabel/synth.py`, `test_camlabel.py` | Synthetic video/WAV with known truth; unit and end-to-end tests |

**Recalibrating:** record one run per mark (`./bela.sh run piezo-recorder 25`: still for 3 s, 5 soft + 5 firm taps), then
`python3 tools/tap_locator_ref.py build projects/tap-locator/templates.bin REC:25 REC:50 … REC:225` (add `:TMAX` to ignore late events), and run the app with `./bela.sh start tap-locator`.

**Recalibrating the 2D locator:** record 2-minute camera-labelled free-tap runs (camera branch, `live.py --free` and `camlabel.py livelog`), then
`clang++ -std=c++11 -O2 tools/locator2d_tool.cpp -o /tmp/l2d && /tmp/l2d build projects/tap-locator-2d/templates.bin labbook/calibration/grid-*.csv recordings/labels-piezo-*.csv` (paths comma-separated or as separate arguments), and run `./bela.sh start tap-locator-2d`. **Hardware 3 (decisions 44, 46, 47):** label CSVs with off-board labels removed are in `labbook/calibration/hw3-*.csv`; templates: `NOTCH50=1 TRIGGER_X=40 /tmp/l2d build projects/tap-locator-2d/templates.bin labbook/calibration/hw3-*.csv`; learned model: `python3 -c "import sys; sys.path.insert(0, 'labbook'); import make_figures as m; m.export_krr('projects/tap-locator-2d/krr.bin')"` (to add runs, append them to `HW3_CAL_RUNS`).

The raw WAV recordings are **not in the repository itself**. The ten 8 Dec hardware 3 runs (the evidence set, T40–T45) are attached to the [data-hw3 release](https://github.com/Noah-Hett/touchpoint/releases/tag/data-hw3); the rest are available on request. The camera labels, live-check logs and camera setups that go with them are in `recordings/`. The figures and numbers can only be regenerated with the WAVs.

---

## Appendix C: Corrections to the live notes

Some readings made during the sessions were later corrected. They are recorded here so the report doesn't repeat them.

1. **Hum swells in Test B try 1 were not caused by the hand being near the disc.** They were first put down to body capacitance. Untouched runs H3 and H4 then showed the same swells with nobody nearby, and reseating a breadboard resistor removed them. The cause was a loose resistor.
2. **Margins were recomputed with one consistent method** (§2: whole-file robust noise, tapered filter, peak-based events). Numbers quoted during the sessions came from quick analyses with slightly different windows and filters, so values here can differ by a few dB. The conclusions are unchanged: soft taps without gain 0/5 pass, with gain 4/5 at each distance; loud taps 10/10.
3. **An early event-detection version used a sharp-edged filter** that rang before large taps, mistiming onsets by about 60 ms and under-reading peaks. It was replaced before any table here was produced.
4. **The "dominant frequency" label on the four-panel plot** picks up hum or slow drift when the analysis window extends past the end of the tap. It isn't used as evidence anywhere in this lab book.
5. **Onset analysis must use unfiltered data.** A first look at X1 used an FFT high-pass filter, which is non-causal: it spreads part of each tap to before its real start. Combined with the crosstalk, that made the detector pick the wrong disc as "first" on some taps. The tables use onsets taken from the unfiltered, baseline-removed signal.
6. **Crosstalk estimate against measurement.** Predicted about −20 dB, inverted, for a shared Vref; measured −16 dB, inverted. The direction and order of magnitude were right; the simple model ignored the piezo's own impedance at the + input.
7. **The single-channel event picker missed loud taps** on the 25 mm calibration run: their long ringing kept the signal above its threshold. Calibration runs use a two-channel picker instead (both discs' tap-band envelopes, normalised to their own noise, summed).
8. **Cross-correlation with a ±6 ms lag range locked onto the wrong wave cycle** (225 mm gave −4.4 ms against a geometric maximum of about −1.5 ms). The lag range was limited to ±3 ms, the physical maximum plus a margin, before the tables were made.
9. **The soft-tap close-up first used a baseline window that overlapped the tap.** Soft taps peak well after they start, so the tap start is now found by tracing the envelope back from the peak.
10. **An agent test run interrupted a calibration recording.** The tap locator was started while the 200 mm run (`022558`) was still recording, which cut it to 14.3 s (all 10 taps were already in) and caused audio-driver errors in the test. Since then, the board isn't used without confirming it's free.
11. **The first hum-subtraction evaluation looked better than it was:** most of its "taps" were false triggers on hum residue, which inflated the shape-match figure (0.99). Scoring against the real tap times gave the results in §12.
12. **The new-table drop in shape match was first put down to hum.** The tap margins (30–47 dB) show the hum can't explain it; the change of board support is the more likely cause (§12).
13. **A first version of the characterisation script took zero crossings of the sweep for new sweeps** (the sent signal passes through zero inside each sweep). Sweeps are now found by the 10 ms silence before them.
14. **The board reset when disc 2 was rewired for bridged drive** (6 Dec): it came back after a reboot; likely a brief short or supply dip while moving wires on the live breadboard.
15. **Disc 1 was not faulty, and channel 1 is not disconnected (7 Dec).** S7-6 put channel 1's high hum and low bias down to disc 1 itself. Replacing the disc (S7-7, S7-8) and then swapping whole disc + terminal units (S7-9) showed the hum stays with channel 1, while the bias offset follows a disc + terminal unit. S7-10 then suggested channel 1's input wasn't connected (no response to taps 200 mm away); S7-11 showed it responds normally. The cause of channel 1's hum is still open.
16. **M1's coin drops were dropped (7 Dec).** The plan asked for coin drops, but they weren't explained to the user before the first run started, so that run (`161442`) has none. M1 was changed to quiet runs only; gain matching across channels is still untested.
17. **The wiggle test on channel 4 (7 Dec) couldn't work as designed.** With the disc connected, moving any of its leads shakes the disc, which turns that into signal, so all wiggles showed. Unplugging the disc (B-3) was the test that separated the disc unit from the breadboard.
18. **The jumper-doubling and lead-swap tests (Q6, Q7) were done on channel 1, not channel 4** (the user was looking at the wrong channel on the board). They are kept as channel 1 evidence (leads intact; reversed polarity ≈ 4× hum), not as channel 4 results.
19. **Camera tool, first synthetic runs (7 Dec).** The first sync pattern had taps 0.2 s apart. The ±0.25 s event picker merged them into one piezo event, so the pattern now needs gaps over 0.3 s. The first tap-position rule took the median over two frames after contact. A fingertip stays down only ~60 ms, so the second frame often caught the finger lifting. It now uses the frame where the band is lowest in the image. Both were found and fixed on synthetic data before any real run.
20. **The first 2D TDOA run (7 Dec) had two analysis bugs, fixed before T25 was kept.** The wave speed was divided by 1000 again after converting m/s to mm/ms, so every tap solved to the board centre (113 mm RMS whatever the method). Then first arrivals taken from the tap-band filtered signal came out at 0 ms on most channels, because the zero-phase filter spreads each tap backwards in time. They are now taken from the raw signal, as the 1D threshold method did (§10).
21. **The grid was tapped with a fingertip, not a pen.** The 12e protocol in §16 said "an upright pen" because that was the instruction written before the run; the user tapped every point with a fingertip. The first write-up of the camera test (commit 42e057d) blamed the pen/finger difference for the poor transfer from the grid to free taps (T31) and made decision 33 about the tap tool. That explanation was wrong: the cause is open (§16, camera ground truth, finding 3). The protocol, findings, decision 33 and the T31/T32 notes were corrected.
22. **T33's conclusion that the setup changed is not supported.** T31 and T33 used the offline template and map code from 12f. The live locator's code (T34), calibrated on the grid alone, places the control taps at 6 mm median (13 mm RMS) and the free taps at 23 mm RMS, against 35–51 mm for the offline code. The control taps' amplitude pattern does differ from the grid's by 3–5 dB, which hurts the amplitude map, but the live template matching tolerates it. The poor T31/T33 results came mainly from the offline method (zero-phase filtering, windows aligned on a walked-back onset, single best template), not from the board. Decision 33 (calibrate in the live setup) still holds as good practice, and calibrating on camera taps did improve the result (T34).
23. **The L3 pass criterion was stated two ways.** In the plan given in conversation it was "tap-band noise rises by less than 1 dB". In this lab book's test table (§16, written before the runs) it became "within ±1 dB". The difference only matters because disc 1 got quieter with the C3 plugged in (−1.5 dB in N1b). T36 reports both verdicts rather than choosing the one that passes.
24. **The camera tool first assumed a 5 × 5 grid at ±100 mm** (from the task brief), but the grid actually recorded is 6 × 6 at 50 mm, rows A–F and columns 1–6 at 35–285 mm from the top and left edges (§16). The tool now uses that frame (origin at the board centre, +y towards the disc 1 / disc 2 edge, points at −125…+125 mm). Its default reference points are the four disc centres (the grid's corners), and it scores against `6x6:50`. No real labels had been made with the old default.
25. **Live mode's log lost information (7 Dec, found during TC2).** `z` (undo) removed taps from the log, so retakes left no trace, and `x` (new round) rewrote the same log file, so a finished round was overwritten by the next one. The first scoring of LIVE-4 (corrected RMS 2.2 mm) was of a round the user then replaced. The reported TC2 (2.9 mm) is the round left in the file. Now undone taps stay in the log flagged `undone`, `x` starts a new file (`…-r2.csv`), and a copy of the TC2 log and setup was kept (`live-taps-20261207-231258-TC2-copy.csv`, `live.camsetup-TC2-copy.json`) in case the running session rewrites the original. Also, `camlabel.py`'s 2-fold checkerboard used half-integer indices on the 6 × 6 grid (all points in one half); it now uses integer column/row indices (test `test_score_fold_on_even_grid`).
26. **The first camera round on hardware 3 was set up wrongly (8 Dec).** It used `--ref corners` (the tool's default), when the user wanted the drawn disc centres, with the camera straight overhead and a yellow object in view. The tool tracked the object, an overhead view gives no dip when the finger strikes, and each tap was logged twice. None of it is used (CAM-H3-0). The disc-centre preset `--ref channels` was then added. Two tool faults showed up on the next attempts and were fixed in the camera session before TC4: band finding scanned the whole frame once per same-coloured blob off the board (37–213 ms per frame, so ≈ 14 fps whenever the band left the board; now 3–5 ms, labels identical), and threaded capture first gave up if the iPhone's first frame took over 1 s (now waits up to 10 s). The user also undid and retook 31 taps in round 1, including whole rows D–F; the undone taps stay in the log flagged `undone` and are not scored.
27. **The hardware 3 channel map was wrong (8 Dec).** From the user's remark that the flip swapped channels 1 & 2 and 3 & 4, the lab book, the `--ref channels` preset and the display assumed ch 1 top-right, ch 2 top-left, ch 3 bottom-left, ch 4 bottom-right. The user then gave the layout directly: seen from where they tap (top = far edge, electronics box on the left), **ch 1 bottom-left, then clockwise ch 2 top-left, ch 3 top-right, ch 4 bottom-right**. Effects: (a) TC4's camera frame was the true frame mirrored across the top-left–bottom-right diagonal (camera (x, y) = true (−y, −x)). A mirrored frame is still a valid homography, the guided targets were in that same frame, and the 32 points are symmetric under that mirror, so TC4's errors stand; only its point names refer to mirrored positions. The saved setup was re-mapped to the true frame without re-clicking (same clicked pixels, true disc positions; bias (−1.1, −4.7) → (+4.7, +1.1) mm; the old file kept as `live-hw3-discs-TC4-mirrored-copy.camsetup.json`), and checked: the four clicked pixels map to the true disc centres. (b) H3-1/H3-2's "disc 1 (top-right)" should read bottom-left, and H3-2 finding 3's "bottom-left and bottom-right discs" (ch 3, 4) should read top-right and bottom-right; the measurements are per channel and unaffected. (c) The display's disc markers were updated before any hardware 3 calibration data was taken.
28. **Decision 47 rested on a single held-out run (8 Dec).** T40 and T42 compared kernel ridge with template matching on run 10 only (9.0 against 8.3 mm), and kernel ridge was made live on that basis and on its speed. T43 tested all ten runs (leave one run out): kernel ridge places 88.6 % of taps within 20 mm against 95.6 % for template matching (RMS 20.3 against 14.4 mm). Run 10 is one of the easiest runs. Decision 47's speed finding stands; its accuracy claim ("0.7 mm more error") was too favourable, and the method is being chosen again (open question 00c).
29. **C3 (cloud relay offline/recovery) was first written up as a clean pass from the first 452 s of the log (9 Dec).** The rest of the same log showed the relay falsely announcing "offline" every 2.5 s after the C3 came back from a power-cut-style disconnect. Fixed and covered by W6 (§16 cloud relay). The pass on C3's stated criterion stands; the "recovers on its own" part held for the data but not for the online indicator until the fix.
30. **Per-channel scores hid the second break (9 Dec, 19:25).** Scoring each channel separately against the templates gave 0.96–0.98 for every channel, read at first as "each channel still matches, only their relative levels drifted". Wrong: each channel was free to pick its own best of 1300 templates, and something always fits. With all channels required to match the same template, the score was 0.74, and leaving out one channel at a time showed the change was channel 3 alone (§16, channel test). (C29 is used on the wireless branch.)
