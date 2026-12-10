# Generated tables

Written by `labbook/make_figures.py`; do not edit by hand.

### T1  Audio input (day 1–2): background level, 2–5 s

| Recording | Background RMS (dBFS) | 50 Hz (dBFS) | Peak (dBFS) | Samples clipped (%) |
|---|---|---|---|---|
| R01 piezo not on input L | -78.6 | -84.7 | -42.8 | 0.0 |
| R02 signal wire only (no ground) | -5.3 | -7.0 | 0.0 | 6.2 |
| R03 ground intermittent | -24.1 | -27.0 | 0.0 | 0.0 |
| R04 ground fixed (first clean) | -47.8 | -47.8 | -2.2 | 0.0 |

Audio input L, +10 dB input gain. dBFS = relative to the codec's full scale.

### T2  R04 first clean audio recording: taps

| Time (s) | Peak (full scale) | Margin (dB) |
|---|---|---|
| 7.33 | 0.271 | 53.8 |
| 8.68 | 0.401 | 57.2 |
| 10.05 | 0.550 | 60.0 |
| 12.81 | 0.368 | 56.5 |
| 13.27 | 0.331 | 55.5 |
| 13.72 | 0.342 | 55.8 |
| 16.43 | 0.487 | 58.9 |

Tap-band noise 0.00055 of full scale; events above 30 dB listed.

### T3  Noise-source tests (no tapping): band levels in mV RMS

| Run | Window (s) | Total | 50 Hz | 100–500 Hz harmonics | Tap band 60 Hz–1 kHz | 1–5 kHz | 5–22 kHz |
|---|---|---|---|---|---|---|---|
| A1  100 k bias, no piezo | 0.5–8.5 | 1.583 | 0.467 | 0.088 | 0.287 | 0.586 | 1.349 |
| A2  100 k bias + piezo | 0.5–4.5 | 0.800 | 0.530 | 0.035 | 0.105 | 0.224 | 0.492 |
| H5  100 k bias + piezo (hum test, clean) | 0.5–13.5 | 0.705 | 0.466 | 0.039 | 0.242 | 0.180 | 0.394 |
| A0  1 k bias, no piezo, charger | 0.5–8.5 | 0.930 | 0.562 | 0.091 | 0.153 | 0.254 | 0.652 |
| A0c 1 k bias, no piezo, battery | 0.5–8.5 | 4.384 | 4.185 | 0.836 | 0.983 | 0.374 | 0.709 |
| A0d 1 k bias, no piezo, charger again | 0.5–8.5 | 0.701 | 0.039 | 0.018 | 0.079 | 0.175 | 0.645 |
| G0  LM358 x5, no piezo | 0.5–8.5 | 0.604 | 0.167 | 0.019 | 0.068 | 0.157 | 0.521 |

Converter step (1 LSB) = 0.0625 mV. G0 is measured at the op-amp output (gain 5).

### T4  Hum with good vs faulty connections (50 Hz, mV RMS per 1 s window)

| Run | Min | Median | Max |
|---|---|---|---|
| A2 try 1: ground not connected | 26.04 | 33.57 | 39.76 |
| A2 try 2: bad contact | 3.51 | 6.77 | 16.15 |
| A2 try 3: clean | 0.46 | 0.57 | 1.53 |
| H3: untouched, loose resistor | 0.55 | 8.66 | 50.60 |
| H4: untouched, loose resistor | 6.48 | 10.97 | 18.03 |
| H5: untouched, clean | 0.47 | 0.48 | 0.59 |

### T5  Soft taps, no op-amp (Test B try 3)

| Window | Time (s) | Peak (mV) | Margin (dB) | ≥ 30 dB |
|---|---|---|---|---|
| still | 0.43 | 2.39 | 25.8 | fail |
| still | 1.50 | 1.98 | 24.1 | fail |
| soft 250 mm | 4.98 | 3.66 | 29.5 | fail |
| soft 250 mm | 5.76 | 1.44 | 21.4 | fail |
| soft 250 mm | 6.49 | 0.63 | 14.2 | fail |
| soft 250 mm | 8.07 | 0.74 | 15.6 | fail |
| soft 250 mm | 10.88 | 2.23 | 25.2 | fail |
| soft 250 mm | 12.28 | 0.71 | 15.2 | fail |
| soft 30 mm | 27.41 | 0.63 | 14.2 | fail |

Tap-band noise 0.123 mV RMS. Events = peaks above 5x noise (14 dB), largest within ±0.25 s. Events in the 'still' window are movement, not taps.

### T6  Loud taps, no op-amp (benchmark)

| Window | Time (s) | Peak (mV) | Margin (dB) | ≥ 30 dB |
|---|---|---|---|---|
| loud 250 mm | 3.41 | 25.21 | 44.5 | pass |
| loud 250 mm | 4.25 | 64.05 | 52.6 | pass |
| loud 250 mm | 5.06 | 77.42 | 54.2 | pass |
| loud 250 mm | 5.89 | 88.77 | 55.4 | pass |
| loud 250 mm | 6.71 | 103.60 | 56.8 | pass |
| loud 30 mm | 9.64 | 105.04 | 56.9 | pass |
| loud 30 mm | 10.37 | 82.24 | 54.8 | pass |
| loud 30 mm | 11.09 | 129.62 | 58.7 | pass |
| loud 30 mm | 11.80 | 110.13 | 57.3 | pass |
| loud 30 mm | 12.53 | 121.20 | 58.1 | pass |

Tap-band noise 0.150 mV RMS.

### T7  LM358 stage, piezo miswired (on Vref side of 100 k)

| Window | Time (s) | Peak (mV) | Margin (dB) | ≥ 30 dB |
|---|---|---|---|---|
| loud 250 mm | 2.64 | 4.59 | 36.1 | pass |
| loud 250 mm | 3.50 | 4.78 | 36.5 | pass |
| loud 250 mm | 4.49 | 5.36 | 37.5 | pass |
| loud 250 mm | 5.33 | 8.01 | 41.0 | pass |
| loud 250 mm | 6.15 | 6.24 | 38.8 | pass |

Tap-band noise 0.072 mV RMS.

### T8  LM358 stage: loud taps, then background music

| Window | Time (s) | Peak (mV) | Margin (dB) | ≥ 30 dB |
|---|---|---|---|---|
| loud 250 mm | 0.77 | 452.82 | 62.9 | pass |
| loud 250 mm | 1.19 | 386.68 | 61.5 | pass |
| loud 250 mm | 1.69 | 735.15 | 67.1 | pass |
| loud 250 mm | 2.18 | 653.37 | 66.1 | pass |
| loud 250 mm | 2.67 | 879.68 | 68.7 | pass |
| music in room, no taps | 5.27 | 1.85 | 15.1 | fail |
| music in room, no taps | 6.16 | 1.83 | 15.0 | fail |
| music in room, no taps | 12.46 | 18.62 | 35.2 | pass |

Tap-band noise 0.324 mV RMS. Every event in the music window is a false trigger.

### T9  LM358 stage: soft taps

| Window | Time (s) | Peak (mV) | Margin (dB) | ≥ 30 dB |
|---|---|---|---|---|
| soft 250 mm | 3.51 | 1.07 | 15.1 | fail |
| soft 250 mm | 3.91 | 13.80 | 37.4 | pass |
| soft 250 mm | 4.55 | 3.81 | 26.2 | fail |
| soft 250 mm | 5.24 | 13.22 | 37.0 | pass |
| soft 250 mm | 5.90 | 10.91 | 35.3 | pass |
| soft 250 mm | 6.58 | 35.60 | 45.6 | pass |
| soft 30 mm | 8.74 | 5.71 | 29.7 | fail |
| soft 30 mm | 9.28 | 7.68 | 32.3 | pass |
| soft 30 mm | 9.90 | 17.03 | 39.2 | pass |
| soft 30 mm | 10.48 | 9.40 | 34.0 | pass |
| soft 30 mm | 11.10 | 66.75 | 51.1 | pass |
| not taps (handling?) | 19.80 | 4.04 | 26.7 | fail |
| not taps (handling?) | 20.23 | 4.58 | 27.8 | fail |
| not taps (handling?) | 20.53 | 8.36 | 33.0 | pass |
| not taps (handling?) | 21.17 | 7.39 | 32.0 | pass |
| not taps (handling?) | 21.93 | 0.98 | 14.4 | fail |
| not taps (handling?) | 23.54 | 6.05 | 30.2 | pass |
| not taps (handling?) | 23.82 | 6.88 | 31.3 | pass |
| not taps (handling?) | 24.12 | 8.70 | 33.4 | pass |
| not taps (handling?) | 24.89 | 4.55 | 27.7 | fail |
| not taps (handling?) | 25.31 | 2.76 | 23.4 | fail |

Tap-band noise 0.186 mV RMS.

### T10  Two-channel quiet baseline (mV RMS, 0.5–6.5 s)

| Run | Channel | 50 Hz | 100–500 Hz harmonics | Tap band | 1–5 kHz | 5–22 kHz |
|---|---|---|---|---|---|---|
| D1  both discs, disc 2 ground loose | in0 (disc 1) | 0.797 | 0.031 | 0.096 | 0.187 | 0.731 |
| D1  both discs, disc 2 ground loose | in1 (disc 2) | 2.749 | 0.387 | 0.646 | 1.134 | 1.070 |
| D2  discs disconnected (stages only) | in0 (disc 1) | 0.076 | 0.015 | 0.064 | 0.193 | 0.553 |
| D2  discs disconnected (stages only) | in1 (disc 2) | 0.191 | 0.030 | 0.109 | 0.886 | 0.762 |
| D2' discs disconnected, repeat | in0 (disc 1) | 0.070 | 0.014 | 0.061 | 0.180 | 0.492 |
| D2' discs disconnected, repeat | in1 (disc 2) | 0.160 | 0.028 | 0.110 | 0.927 | 0.680 |
| D3  both discs, disc 2 ground reseated | in0 (disc 1) | 0.940 | 0.030 | 0.081 | 0.205 | 0.829 |
| D3  both discs, disc 2 ground reseated | in1 (disc 2) | 0.937 | 0.029 | 0.087 | 0.355 | 0.849 |

LM358 x5 stages on both channels, shared Vref, no tapping.

### T11  Crosstalk: loud taps ~10 mm from one disc, discs 250 mm apart

| Run | Time (s) | Tapped | Tapped peak, first 0.3 ms (mV) | Other disc peak, first 0.3 ms (mV) | Other disc pre-tap SD (mV) | Copy gain, first 1 ms | Copy gain (dB) | Correlation, first 1 ms |
|---|---|---|---|---|---|---|---|---|
| X1 shared Vref | 1.94 | disc 1 | 46.1 | 9.50 | 1.22 | -0.143 | -16.9 | -0.80 |
| X1 shared Vref | 2.68 | disc 1 | 49.0 | 11.69 | 1.22 | -0.151 | -16.4 | -0.85 |
| X1 shared Vref | 3.44 | disc 1 | 44.4 | 7.56 | 1.23 | -0.136 | -17.3 | -0.88 |
| X1 shared Vref | 4.13 | disc 1 | 67.1 | 12.75 | 1.30 | -0.152 | -16.4 | -0.93 |
| X1 shared Vref | 4.84 | disc 1 | 52.2 | 7.50 | 1.23 | -0.130 | -17.8 | -0.84 |
| X1 shared Vref | 8.71 | disc 2 | 83.7 | 13.44 | 1.22 | -0.152 | -16.4 | -0.78 |
| X1 shared Vref | 9.37 | disc 2 | 97.7 | 17.75 | 1.20 | -0.168 | -15.5 | -0.96 |
| X1 shared Vref | 10.02 | disc 2 | 81.8 | 14.19 | 1.25 | -0.172 | -15.3 | -0.89 |
| X1 shared Vref | 10.68 | disc 2 | 79.5 | 11.38 | 1.20 | -0.154 | -16.3 | -0.90 |
| X1 shared Vref | 11.33 | disc 2 | 90.5 | 15.94 | 1.10 | -0.168 | -15.5 | -0.95 |
| X2 separate Vrefs | 2.87 | disc 1 | 27.8 | 2.50 | 1.36 | +0.042 | -27.5 | +0.28 |
| X2 separate Vrefs | 3.59 | disc 1 | 28.8 | 2.69 | 1.36 | +0.039 | -28.1 | +0.20 |
| X2 separate Vrefs | 4.29 | disc 1 | 37.8 | 1.81 | 1.37 | +0.012 | -38.5 | +0.14 |
| X2 separate Vrefs | 4.98 | disc 1 | 64.8 | 1.62 | 1.42 | +0.012 | -38.4 | +0.15 |
| X2 separate Vrefs | 5.77 | disc 1 | 72.8 | 3.31 | 1.39 | +0.008 | -41.8 | +0.35 |
| X2 separate Vrefs | 8.16 | disc 2 | 73.9 | 2.44 | 1.25 | -0.051 | -25.8 | -0.27 |
| X2 separate Vrefs | 8.82 | disc 2 | 120.6 | 3.19 | 1.34 | -0.009 | -40.6 | -0.42 |
| X2 separate Vrefs | 9.53 | disc 2 | 154.1 | 1.94 | 1.49 | -0.012 | -38.4 | -0.10 |
| X2 separate Vrefs | 10.23 | disc 2 | 126.9 | 4.00 | 1.22 | +0.004 | -47.1 | -0.24 |
| X2 separate Vrefs | 10.93 | disc 2 | 158.1 | 1.88 | 1.41 | -0.007 | -43.5 | -0.25 |

No vibration can reach the other disc within 0.3 ms (it would need > 800 m/s). Copy gain = least-squares scale of the tapped disc's signal found in the other disc's signal.

### T12  Separate Vrefs: arrival at the far disc by simple threshold (10x pre-tap SD)

| Time (s) | Tapped | Tapped peak, first 1 ms (mV) | Delay (samples) | Delay (ms) | Apparent speed over 0.24 m (m/s) |
|---|---|---|---|---|---|
| 2.87 | disc 1 | 76 | 159 | 3.61 | 67 |
| 3.59 | disc 1 | 104 | 121 | 2.74 | 87 |
| 4.29 | disc 1 | 197 | 61 | 1.38 | 174 |
| 4.98 | disc 1 | 379 | 36 | 0.82 | 294 |
| 5.77 | disc 1 | 611 | 22 | 0.50 | 481 |
| 8.16 | disc 2 | 74 | 74 | 1.68 | 143 |
| 8.82 | disc 2 | 238 | 49 | 1.11 | 216 |
| 9.53 | disc 2 | 314 | 38 | 0.86 | 279 |
| 10.23 | disc 2 | 294 | 31 | 0.70 | 341 |
| 10.93 | disc 2 | 514 | 37 | 0.84 | 286 |

Louder taps are detected earlier at the far disc: the threshold catches faster, higher-frequency parts of the wave (bending waves in a plate are dispersive), so a simple threshold is not a reliable arrival time.

### Cal 25 mm  (20261103-015418)

| Tap | Time (s) | Disc 1 peak (mV) | Disc 2 peak (mV) | Disc 1 margin (dB) | Disc 2 margin (dB) | Threshold onset, disc 2 − disc 1 (ms) |
|---|---|---|---|---|---|---|
| 1 | 2.09 | 18.8 | 9.2 | 31 | 25 | — |
| 2 | 2.70 | 14.1 | 7.2 | 25 | 18 | — |
| 3 | 3.35 | 21.1 | 9.8 | 29 | 20 | — |
| 4 | 4.12 | 34.9 | 12.1 | 38 | 28 | — |
| 5 | 4.98 | 41.5 | 13.6 | 40 | 30 | — |
| 6 | 6.61 | 333.2 | 88.9 | 66 | 55 | +3.74 |
| 7 | 7.45 | 488.0 | 128.2 | 69 | 59 | +2.74 |
| 8 | 8.34 | 928.1 | 233.6 | 74 | 64 | +2.15 |
| 9 | 9.27 | 1132.6 | 289.1 | 76 | 66 | +1.00 |
| 10 | 10.15 | 1226.4 | 314.2 | 76 | 67 | +1.00 |
| x11 (extra) | 18.32 | 15.4 | 11.9 | 25 | 22 | — |

Threshold onset = first raw sample beyond 10x pre-tap SD; '—' = not crossed (tap too soft at that disc). Not yet the chosen arrival-time method (see stage 8).

### Cal 75 mm  (20261103-015746)

| Tap | Time (s) | Disc 1 peak (mV) | Disc 2 peak (mV) | Disc 1 margin (dB) | Disc 2 margin (dB) | Threshold onset, disc 2 − disc 1 (ms) |
|---|---|---|---|---|---|---|
| 1 | 3.08 | 19.1 | 11.1 | 35 | 31 | — |
| 2 | 3.92 | 47.6 | 20.4 | 48 | 42 | +4.85 |
| 3 | 4.84 | 80.3 | 33.0 | 52 | 47 | +3.63 |
| 4 | 5.75 | 149.6 | 55.7 | 58 | 52 | +3.36 |
| 5 | 6.67 | 133.4 | 50.8 | 57 | 51 | +3.15 |
| 6 | 9.08 | 702.4 | 221.2 | 71 | 65 | +0.18 |
| 7 | 10.01 | 756.2 | 240.8 | 72 | 65 | +0.18 |
| 8 | 10.94 | 842.4 | 268.2 | 73 | 66 | +0.20 |
| 9 | 11.92 | 1038.3 | 398.8 | 75 | 70 | +0.16 |
| 10 | 12.83 | 868.7 | 295.2 | 73 | 67 | +0.20 |
| x11 (extra) | 18.15 | 10.3 | 7.3 | 35 | 32 | — |
| x12 (extra) | 19.33 | 5.8 | 4.0 | 25 | 19 | — |

Threshold onset = first raw sample beyond 10x pre-tap SD; '—' = not crossed (tap too soft at that disc). Not yet the chosen arrival-time method (see stage 8).

### Cal 125 mm  (20261103-015918)

| Tap | Time (s) | Disc 1 peak (mV) | Disc 2 peak (mV) | Disc 1 margin (dB) | Disc 2 margin (dB) | Threshold onset, disc 2 − disc 1 (ms) |
|---|---|---|---|---|---|---|
| 1 | 2.20 | 39.8 | 18.8 | 46 | 42 | +6.60 |
| 2 | 3.40 | 55.6 | 23.6 | 50 | 44 | +3.20 |
| 3 | 4.54 | 63.0 | 29.4 | 50 | 45 | +2.52 |
| 4 | 5.63 | 20.1 | 11.8 | 39 | 35 | — |
| 5 | 6.89 | 33.5 | 16.1 | 45 | 40 | +7.39 |
| 6 | 8.02 | 747.3 | 331.6 | 73 | 68 | -0.68 |
| 7 | 9.06 | 535.4 | 210.2 | 70 | 64 | -1.11 |
| 8 | 10.14 | 491.4 | 148.2 | 69 | 61 | -0.73 |
| 9 | 11.24 | 697.1 | 254.7 | 72 | 66 | -0.70 |
| 10 | 12.35 | 901.7 | 396.2 | 75 | 69 | -0.09 |

Threshold onset = first raw sample beyond 10x pre-tap SD; '—' = not crossed (tap too soft at that disc). Not yet the chosen arrival-time method (see stage 8).

### Cal 175 mm  (20261103-020042)

| Tap | Time (s) | Disc 1 peak (mV) | Disc 2 peak (mV) | Disc 1 margin (dB) | Disc 2 margin (dB) | Threshold onset, disc 2 − disc 1 (ms) |
|---|---|---|---|---|---|---|
| 1 | 3.19 | 37.0 | 20.2 | 46 | 40 | +5.62 |
| 2 | 4.14 | 20.9 | 12.2 | 42 | 36 | — |
| 3 | 5.13 | 55.2 | 22.4 | 51 | 43 | +5.08 |
| 4 | 6.35 | 71.1 | 30.6 | 53 | 45 | +0.70 |
| 5 | 7.42 | 27.9 | 14.1 | 44 | 37 | — |
| 6 | 9.15 | 467.0 | 92.8 | 70 | 57 | -1.45 |
| 7 | 10.15 | 550.3 | 109.4 | 71 | 58 | -1.45 |
| 8 | 11.11 | 766.8 | 215.9 | 74 | 64 | -1.27 |
| 9 | 11.99 | 748.2 | 204.5 | 74 | 63 | -1.34 |
| 10 | 12.96 | 950.6 | 379.0 | 76 | 68 | -0.95 |
| x11 (extra) | 15.25 | 5.0 | 5.2 | 27 | 18 | — |

Threshold onset = first raw sample beyond 10x pre-tap SD; '—' = not crossed (tap too soft at that disc). Not yet the chosen arrival-time method (see stage 8).

### Cal 225 mm  (20261103-020221)

| Tap | Time (s) | Disc 1 peak (mV) | Disc 2 peak (mV) | Disc 1 margin (dB) | Disc 2 margin (dB) | Threshold onset, disc 2 − disc 1 (ms) |
|---|---|---|---|---|---|---|
| 1 | 2.90 | 21.2 | 22.3 | 45 | 34 | -2.93 |
| 2 | 3.65 | 11.2 | 25.0 | 37 | 33 | — |
| 3 | 4.65 | 28.1 | 25.5 | 47 | 36 | -3.40 |
| 4 | 5.55 | 44.1 | 29.8 | 51 | 41 | -3.51 |
| 5 | 6.40 | 39.8 | 30.8 | 51 | 40 | -2.79 |
| 6 | 7.64 | 591.2 | 211.5 | 74 | 61 | -2.97 |
| 7 | 8.59 | 320.2 | 122.8 | 68 | 55 | -2.63 |
| 8 | 9.60 | 507.9 | 197.0 | 72 | 60 | -2.63 |
| 9 | 10.61 | 706.8 | 313.1 | 75 | 65 | -2.95 |
| 10 | 11.59 | 574.2 | 211.7 | 74 | 60 | -3.02 |
| x11 (extra) | 12.41 | 15.0 | 12.6 | 32 | 24 | — |
| x12 (extra) | 12.77 | 5.8 | 8.9 | 29 | 20 | — |

Threshold onset = first raw sample beyond 10x pre-tap SD; '—' = not crossed (tap too soft at that disc). Not yet the chosen arrival-time method (see stage 8).

### T13  Arrival-time difference t(disc 2) − t(disc 1) by method, ms (mean ± SD, soft / loud)

| Method | 25 mm | 75 mm | 125 mm | 175 mm | 225 mm |
|---|---|---|---|---|---|
| threshold (raw, 10x SD) | — / +2.13 ± 1.05 | +3.75 ± 0.66 / +0.19 ± 0.02 | +4.93 ± 2.10 / -0.66 ± 0.33 | +3.80 ± 2.20 / -1.29 ± 0.18 | -3.16 ± 0.31 / -2.84 ± 0.17 |
| cross-correlation | +2.24 ± 0.26 / +1.87 ± 0.38 | +0.31 ± 0.58 / +0.88 ± 0.35 | +0.82 ± 0.30 / +0.01 ± 0.02 | -1.99 ± 0.64 / -2.92 ± 0.15 | -2.66 ± 0.47 / -2.99 ± 0.00 |
| GCC-PHAT | +1.79 ± 0.06 / +0.09 ± 0.04 | +0.04 ± 0.07 / +0.01 ± 0.05 | -0.12 ± 0.09 / -0.00 ± 0.03 | -1.33 ± 0.25 / -0.08 ± 1.47 | -1.09 ± 0.49 / -1.90 ± 0.97 |
| envelope cross-correlation | +2.02 ± 0.50 / +0.08 ± 0.17 | -0.00 ± 0.00 / +0.00 ± 0.00 | +0.35 ± 0.30 / -0.24 ± 0.31 | -0.88 ± 0.49 / +0.16 ± 0.14 | -1.48 ± 0.97 / +0.21 ± 0.10 |
| Amplitude ratio disc 1 / disc 2 (median) | 3.4 | 2.7 | 2.3 | 2.5 | 1.9 |

Expected for a non-dispersive wave at ~140 m/s: +1.43, +0.71, 0, −0.71, −1.43 ms. Cross-correlation methods use the 60 Hz – 1 kHz band, a 20 ms window (5 ms before to 15 ms after the tap start) and lags limited to ±3 ms.

### T14  Position from a straight-line fit, leave-one-position-out

| Method | Taps used | RMS error (mm) | Max error (mm) | Within ±20 mm | Implied speed (m/s) |
|---|---|---|---|---|---|
| threshold (raw, 10x SD) | 40 | 79.4 | 135 | 4/40 | 26 |
| cross-correlation | 50 | 37.1 | 69 | 9/50 | 67 |
| GCC-PHAT | 50 | 63.5 | 205 | 14/50 | 89 |
| envelope cross-correlation | 50 | 72.3 | 135 | 9/50 | 83 |

Each position is predicted from a fit to the other four, so the error reflects positions the fit has not seen.

### T15  Template matching (nearest stored tap, both channels), leave one tap out

| Templates allowed | Correct mark |
|---|---|
| all other taps | 45/50 |
| soft taps matched against loud templates only | 10/25 |
| loud taps matched against soft templates only | 14/25 |

Score = peak normalised cross-correlation of the concatenated two-channel windows, lags ±2 ms.

### T16  Sensor match at the midpoint (125 mm), tap band

| Run | Taps | Amplitude ratio in0 / in1, median (range) | Shape correlation, median (range) | Ratio 0.7–1.4 | Correlation > 0.9 |
|---|---|---|---|---|---|
| before: original taping (C125) | 10 | 2.45 (2.15–3.34) | 0.95 (0.84–0.98) | fail | pass |
| after: re-taped with electrical tape (M1) | 5 | 3.86 (1.45–4.34) | 0.94 (0.92–0.97) | fail | pass |
| swap: disc leads swapped at the circuit (M2) | 5 | 0.41 (0.38–0.48) | 0.93 (0.93–0.94) | fail | pass |
| disc 2 lead reseated, channels normal (M3) | 5 | 2.31 (2.06–2.74) | 0.96 (0.94–0.97) | fail | pass |

in0 / in1 = channel 0 ÷ channel 1. In C125, M1 and M3 that is disc 1 ÷ disc 2; in M2 the leads are swapped, so it is disc 2 ÷ disc 1. Shape correlation = peak normalised cross-correlation of the two tap-band windows, lags ±3 ms. Pass criteria set before the test.

### T17  Disc 2 resting level during calibration runs (0.5 s medians), old table

| Set | Mark (mm) | Recording | Range (mV) | Spread (mV) | < 5 mV |
|---|---|---|---|---|---|
| before fix | 25 | `20261103-022103` | 1722–1724 | 2.2 | pass |
| before fix | 50 | `20261103-022231` | 1721–1728 | 7.3 | fail |
| before fix | 75 | `20261103-022306` | 1723–1739 | 15.5 | fail |
| before fix | 100 | `20261103-022342` | 1724–1741 | 16.8 | fail |
| before fix | 125 | `20261103-022412` | 1726–1786 | 60.3 | fail |
| before fix | 150 | `20261103-022448` | 1732–1797 | 64.6 | fail |
| before fix | 175 | `20261103-022524` | 1736–1917 | 181.5 | fail |
| before fix | 200 | `20261103-022558` | 1871–1902 | 30.4 | fail |
| before fix | 225 | `20261103-022648` | 1869–1930 | 61.4 | fail |
| stability test | 125 | `20261103-023201` | 1718–1721 | 2.4 | pass |
| after fix | 25 | `20261103-024853` | 1719–1722 | 2.8 | pass |
| after fix | 50 | `20261103-024921` | 1719–1723 | 3.4 | pass |
| after fix | 75 | `20261103-024950` | 1719–1722 | 2.5 | pass |
| after fix | 100 | `20261103-025020` | 1719–1722 | 2.5 | pass |
| after fix | 125 | `20261103-025052` | 1719–1722 | 2.8 | pass |
| after fix | 150 | `20261103-025122` | 1719–1721 | 2.7 | pass |
| after fix | 175 | `20261103-025204` | 1719–1721 | 2.3 | pass |
| after fix | 200 | `20261103-025240` | 1719–1721 | 2.4 | pass |
| after fix | 225 | `20261103-025311` | 1719–1721 | 2.6 | pass |

A loose contact on disc 2's channel made its resting level jump during loud taps; reseating it fixed it.

### T18  Health checks on the new table and the circuit upgrade (quiet part of each run)

| Run | Recording | Bias in0 / in1 (mV) | 50 Hz (mV) | Tap band (mV) | 5–22 kHz (mV) | Shape match |
|---|---|---|---|---|---|---|
| old table, reference (S4) | `20261103-023201` | 1732 / 1720 | 1.06 / 1.19 | 0.10 / 0.14 | 0.91 / 0.71 | 0.94 |
| new table, other laptop charging nearby (S4) | `20261103-163345` | 1732 / 1721 | 9.33 / 8.47 | 2.08 / 1.86 | 1.03 / 0.99 | 0.47 |
| new table, after moving the charger (S4) | `20261103-163655` | 1732 / 1723 | 7.00 / 6.52 | 1.55 / 1.40 | 0.92 / 1.06 | 0.75 |
| S5 upgrade, first attempt (wiring faults) | `20261103-172537` | 1730 / 3380 | 9.71 / 66.50 | 3.12 / 47.96 | 0.15 / 1.87 | — |
| S5 upgrade, wiring fixed | `20261103-172845` | 1730 / 1718 | 10.19 / 12.23 | 3.46 / 4.02 | 0.17 / 0.70 | 0.70 |
| S5, quiet, diodes in | `20261103-173003` | 1733 / 1720 | 4.82 / 7.40 | 1.48 / 2.15 | 0.17 / 0.74 | — |
| S5, quiet, diodes out | `20261103-173114` | 1731 / 1716 | 3.16 / 11.79 | 1.19 / 3.90 | 0.17 / 1.02 | — |
| S5, quiet, diodes in again | `20261103-173631` | 1730 / 1713 | 10.00 / 12.19 | 3.34 / 4.00 | 0.17 / 0.75 | — |

Bias ≈3380 mV on in1 = op-amp B saturated (wiring fault). Shape match = median peak NCC of the two discs' tap-band windows over the taps in that run.

### T19  Active sensing: link from disc 2 to disc 1, untouched (response dB / single-sweep SNR dB)

| Run | Sweeps | 0.2–1 kHz | 1–2 kHz | 2–4 kHz | 4–6 kHz | 6–15 kHz | No-delay energy (dB) | Later energy (dB) |
|---|---|---|---|---|---|---|---|---|
| A1 200 Hz–1.4 kHz, out L only, touch protocol | 153 | -9.6 / -7.0 | -3.6 / -2.7 | — | — | — | -22.2 | -24.9 |
| A2 200 Hz–15 kHz, out L only, untouched | 147 | -7.7 / -11.4 | -5.2 / -5.6 | 2.0 / 0.7 | -0.7 / -2.6 | 2.6 / 2.2 | -1.1 | -8.0 |
| A3 control: transmitter disconnected | 72 | -9.0 / -21.3 | -18.9 / -17.1 | -17.6 / -15.4 | -8.5 / -14.1 | -11.8 / -12.8 | -19.1 | -30.9 |
| A4 200 Hz–15 kHz, bridged L/−R, 0.5–12 s | 28 | -3.4 / -15.8 | -6.1 / -6.0 | 5.1 / 8.3 | 0.9 / 1.3 | -12.0 / -14.6 | -26.0 | -3.9 |
| A4 bridged, 23–41 s | 45 | -4.9 / -18.1 | -7.9 / -7.9 | 2.8 / 3.9 | -1.6 / -3.8 | -11.9 / -15.1 | -22.5 | -6.3 |
| A4 bridged, 53–58 s | 12 | 8.7 / -10.8 | -5.6 / -5.3 | 3.9 / 6.7 | -0.7 / -0.8 | -9.8 / -11.8 | -33.8 | -5.2 |

No-delay = arriving within 0.3 ms of the 1.27 ms output-to-input delay (electrical coupling); later = vibration through the board. A1 includes touch segments and only covers 0.2–1.4 kHz.

### T20  Active sensing touch test (2–5 kHz, bridged drive), each segment vs the one before

| Time | Segment | Sweeps | Sweep-to-sweep jitter (dB) | Change vs previous segment (dB RMS) | Level change (dB) |
|---|---|---|---|---|---|
| 0.5–8 s | untouched | 25 | 1.54 | — | — |
| 8–14 s | press 75 mm | 19 | 1.47 | 0.69 | -0.42 |
| 14–20 s | untouched | 19 | 1.51 | 0.53 | +0.01 |
| 20–26 s | press 175 mm | 19 | 0.92 | 8.19 | +7.81 |
| 26–32 s | untouched | 19 | 0.83 | 0.88 | +0.70 |
| 32–38.9 s | press 75 mm | 23 | 0.90 | 0.85 | -0.50 |

The +7.8 dB jump appears at 19.75 s, as the hand reached 175 mm, and stays after release: a lasting change in the setup, not a touch effect.

### T21  S7 health checks (in0 = disc 1 / in3 = disc 4; whole run after 0.5 s unless noted)

| Run | Recording | Bias (mV) | Bias drift, 1 s means (mV) | 50 Hz (mV) | Tap band (mV) | 5–22 kHz (mV) |
|---|---|---|---|---|---|---|
| S7-1: Rb 1 MΩ both, untouched | `20261206-191520` | 1748 / 1720 | 29 / 31 | 16.51 / 7.19 | 0.45 / 0.36 | 0.21 / 0.49 |
| S7-2: Rb ch 1 → 100 kΩ (ch 4 control), untouched | `20261206-192348` | 1676 / 1683 | 10 / 10 | 8.16 / 5.21 | 0.44 / 0.16 | 0.18 / 0.16 |
| S7-3: Rb ch 1 back to 1 MΩ, disc 1 leads twisted, untouched | `20261206-192749` | 1607 / 1760 | 13 / 1 | 11.54 / 4.90 | 0.31 / 0.15 | 0.18 / 0.37 |
| S7-4: as S7-3, ch 1 Rb reseated, untouched | `20261206-193050` | 1680 / 1759 | 27 / 18 | 12.53 / 6.68 | 0.34 / 0.19 | 0.21 / 0.19 |
| S7-5: control, disc 1 red lead unplugged (Rb 1 MΩ to Vref only) | `20261206-193341` | 1742 / 1753 | 5 / 5 | 6.70 / 4.79 | 0.64 / 0.14 | 0.18 / 0.14 |
| S7-6: breadboard at centre, equal leads, screw terminals, discs ≈200 mm apart | `20261206-194442` | 1730 / 1814 | 9 / 4 | 15.12 / 3.49 | 1.74 / 0.25 | 0.21 / 0.42 |
| S7-7: disc 1 replaced with a spare | `20261206-194738` | 1752 / 1805 | 4 / 6 | 9.69 / 28.37 | 0.88 / 3.83 | 0.24 / 0.38 |
| S7-8: as S7-7, nobody within 1 m (5–8.7 s, after the drift settled) | `20261206-195011` | 1769 / 1812 | 3 / 2 | 19.43 / 3.36 | 0.38 / 0.25 | 0.23 / 0.27 |
| S7-9: disc + terminal units swapped between channels (5–8.7 s) | `20261206-195534` | 1746 / 1544 | 29 / 31 | 19.86 / 3.56 | 0.37 / 0.21 | 0.19 / 0.19 |
| S7-10: tap check, quiet part (0.5–15 s) | `20261207-145911` | 1693 / 1733 | 1 / 7 | 12.74 / 3.50 | 1.45 / 0.19 | 0.18 / 0.16 |
| S7-11: tap check repeated, quiet part (0.5–9 s) | `20261207-150406` | 1701 / 1671 | 24 / 4 | 16.85 / 2.68 | 1.26 / 0.07 | 0.17 / 0.15 |

Pass (step 12a/12d criteria, §16): 50 Hz no worse than the home check (1.19 / 1.60 mV); tap band ≤ 0.2 mV. Bias: Vref isn't measured on its own, so the check is 1.55–1.75 V and the two channels within 20 mV of each other.

### T22  M1: one disc on each channel in turn (quiet runs, 2 s slices from 2 s, median)

| Run | Recording | 50 Hz, disc channel (mV) | 50 Hz, empty channels (mV, in order) | Empty mean (mV) | Ratio disc / empty | Tap band, disc channel (mV) | Bias, disc channel (mV) |
|---|---|---|---|---|---|---|---|
| M1-1: disc on ch 4 (after reseat) | `20261207-162059` | 5.8 | 4.3 / 3.4 / 3.1 | 3.6 | 1.61 | 0.37 | 1935 → 1944 |
| M1-2: disc on ch 1 | `20261207-162252` | 6.1 | 3.1 / 3.6 / 3.9 | 3.5 | 1.73 | 0.22 | 1923 → 1922 |
| M1-3: disc on ch 2 | `20261207-162425` | 1.9 | 3.9 / 2.8 / 3.1 | 3.3 | 0.58 | 0.10 | 1864 → 1859 |
| M1-4: disc on ch 3 (disturbed: tap band 2 mV) | `20261207-162533` | 2.7 | 4.0 / 3.3 / 2.6 | 3.3 | 0.81 | 2.04 | 1919 → 1942 |
| M1-5: disc back on ch 4 (room drift check) | `20261207-162733` | 3.1 | 2.3 / 1.7 / 1.9 | 2.0 | 1.58 | 0.43 | 1962 → 1958 |

The ratio divides out the room's hum level, which fell ≈ 1.8× during the session (M1-1 vs M1-5). Pass (§16 plan): 50 Hz within ±3 dB across channels and ≤ 1.6 mV.

### T23  M2: each disc unit on channel 2 (quiet 1 s slices away from events; drops of a small object from ≈ 100 mm, 25 mm from the disc)

| Disc | Recording | 50 Hz (mV) | Ratio to empty channels | Tap band, quiet (mV) | Largest quiet peak, filtered (mV) | Drop peaks, filtered (mV) | Median drop vs middle disc (dB) | Bias (mV) |
|---|---|---|---|---|---|---|---|---|
| Disc 1 | `20261207-165623` | 1.93 | 0.63 | 0.19 | 3.9 | 127, 127, 136 | -3.9 | 1912 |
| Disc 2 | `20261207-165820` | 13.62 | 3.65 | 1.48 | 7.4 | 149, 173, 194 | -1.2 | 1865 |
| Disc 3 | `20261207-170102` | 2.66 | 0.84 | 0.32 | 16.7 | 210, 221, 250 | +1.0 | 1794 |
| Disc 4 | `20261207-170239` | 2.20 | 0.70 | 0.27 | 4.0 | 146, 174, 177 | -1.1 | 1870 |
| Disc 2, terminal redone | `20261207-170715` | 2.38 | 0.76 | 0.47 | 17.1 | 230, 244, 250 | +1.8 | 1825 |

Middle disc = median of the current four discs' medians (198 mV; disc 2 counted after its terminal was redone). Pass (§16 plan): ratio within ±3 dB across discs; drop peak within ±3 dB of the middle; tap band ≤ 0.2 mV with no bursts.

### T24  Four discs mounted: quiet checks (ch 1 / 2 / 3 / 4; medians of 1 s slices from 2 s)

| Run | Recording | 50 Hz (mV) | Filtered peak, typical 1 s (mV) | Filtered peak, max (mV) | Bias ch 1–ch 4 (mV) |
|---|---|---|---|---|---|
| Q1: four discs mounted | `20261207-175630` | 4.0 / 0.5 / 2.0 / 27.5 | 0 / 0 / 1 / 2 | 2 / 1 / 1 / 3 | 1716–1703 |
| Q2: after disc 4 recheck (shared bursts) | `20261207-180141` | 6.1 / 1.4 / 2.9 / 27.5 | 97 / 50 / 51 / 94 | 171 / 88 / 88 / 165 | 1903–1906 |
| Q3: power/GND reseated | `20261207-180604` | 3.9 / 0.4 / 5.3 / 26.5 | 1 / 1 / 18 / 2 | 474 / 244 / 249 / 464 | 1905–1909 |
| Q4: as Q3 | `20261207-180840` | 3.9 / 0.5 / 2.0 / 26.4 | 3 / 2 / 2 / 4 | 222 / 114 / 114 / 203 | 1927–1920 |
| Q5: disc 4 → backup B1 | `20261207-181704` | 4.8 / 0.4 / 2.0 / 26.2 | 2 / 1 / 1 / 3 | 11 / 11 / 10 / 18 | 1895–1891 |
| Q6: jumper-doubling test (on ch 1 by mistake), 120 s | `20261207-182505` | 4.8 / 0.6 / 2.2 / 26.8 | 4 / 1 / 1 / 3 | 712 / 333 / 338 / 693 | 1887–1891 |
| Q7: ch 1 disc leads reversed | `20261207-182921` | 16.4 / 0.4 / 2.0 / 24.6 | 1 / 0 / 0 / 1 | 12 / 1 / 20 / 19 | 1712–1704 |
| Q8: ch 1 restored, ch 4 checked | `20261207-183159` | 6.7 / 2.1 / 3.7 / 13.2 | 148 / 75 / 74 / 147 | 509 / 255 / 249 / 508 | 1828–1740 |
| Q9: still check | `20261207-183432` | 3.5 / 0.5 / 100.3 / 9.3 | 0 / 0 / 11 / 1 | 4 / 1 / 137 / 11 | 1729–1701 |
| Q10: ch 3 leads reseated | `20261207-183624` | 4.2 / 0.5 / 1.6 / 10.4 | 1 / 0 / 1 / 1 | 11 / 6 / 8 / 21 | 1814–1788 |
| Q11: workspace cleared, before grid (burst at 16 s) | `20261207-194555` | 3.1 / 1.0 / 2.1 / 7.6 | 1 / 0 / 1 / 1 | 921 / 477 / 490 / 845 | 1715–1707 |
| Q12: rerun, user still | `20261207-194837` | 3.3 / 1.2 / 2.4 / 7.0 | 5 / 3 / 3 / 5 | 27 / 26 / 25 / 28 | 1807–1794 |

Filtered = 60 Hz–1 kHz, the locator's band. A typical peak of a few mV with a max far above it means bursts.

### T25  2D locator, offline comparison on the grid (154 taps, 32 points, 50 mm spacing)

| Method | Test | Taps | RMS error (mm) | Median (mm) | Max (mm) | Within 25 mm | RMS ≤ 20 mm? |
|---|---|---|---|---|---|---|---|
| Template matching, nearest tap | leave one tap out (point seen) | 154 | 20.9 | 0.0 | 112 | 88% | no |
| Template matching, best point | leave one point out (point unseen) | 154 | 59.5 | 50.0 | 141 | 0% | no |
| Template matching, weighted 3 best points | leave one point out (point unseen) | 154 | 53.8 | 48.7 | 123 | 11% | no |
| TDOA, cross-correlation lags | speed fitted leaving the point out (all taps: 40 m/s) | 154 | 125.4 | 115.3 | 236 | 8% | no |
| TDOA, first-arrival lags (raw, 10x SD) | speed fitted leaving the point out (all taps: 40 m/s) | 154 | 74.8 | 66.3 | 160 | 6% | no |

Error = distance from the true grid point. 'Leave one point out' removes every tap of that point from the templates, so the point must be found from its neighbours: the stand-in for the planned off-grid test set. The nearest other point is 50 mm away, so 'best point' can't do better than 50 mm when it's unseen; the weighted version can interpolate. Taps flagged as shared bursts are excluded. 54% of cross-correlation lags sit at the ±3.5 ms search limit. First arrivals use the raw signal because the zero-phase tap-band filter smears each onset earlier. Taps per point: min 3, max 5.

### T26  2D locator, mean error per grid point (mm)

| Point | Taps | Template, tap out | Template, point out (3 best) | TDOA, first arrival |
|---|---|---|---|---|
| A2 | 5 | 0 | 70 | 97 |
| A3 | 5 | 37 | 106 | 75 |
| A4 | 5 | 10 | 49 | 50 |
| A5 | 5 | 0 | 49 | 82 |
| B1 | 5 | 0 | 63 | 49 |
| B2 | 5 | 0 | 30 | 65 |
| B3 | 5 | 0 | 77 | 99 |
| B4 | 3 | 33 | 35 | 44 |
| B5 | 4 | 0 | 39 | 62 |
| B6 | 5 | 0 | 44 | 79 |
| C1 | 5 | 10 | 75 | 61 |
| C2 | 5 | 10 | 7 | 20 |
| C3 | 5 | 0 | 72 | 57 |
| C4 | 4 | 0 | 51 | 57 |
| C5 | 5 | 0 | 50 | 52 |
| C6 | 5 | 0 | 45 | 72 |
| D1 | 5 | 20 | 64 | 40 |
| D2 | 5 | 30 | 30 | 53 |
| D3 | 5 | 10 | 36 | 52 |
| D4 | 3 | 0 | 70 | 54 |
| D5 | 5 | 0 | 37 | 62 |
| D6 | 5 | 0 | 36 | 73 |
| E1 | 5 | 30 | 54 | 52 |
| E2 | 5 | 10 | 37 | 46 |
| E3 | 5 | 10 | 35 | 108 |
| E4 | 5 | 0 | 6 | 65 |
| E5 | 5 | 0 | 41 | 79 |
| E6 | 5 | 0 | 36 | 131 |
| F2 | 5 | 0 | 55 | 101 |
| F3 | 5 | 10 | 49 | 76 |
| F4 | 5 | 10 | 61 | 78 |
| F5 | 5 | 0 | 52 | 94 |

### T27  Repeatability of the features: spread between taps at one point vs change over 50 mm

| Feature | Within-point RMS | Mean change between neighbouring points (50 mm) | Change / spread |
|---|---|---|---|
| First-arrival lag, 6 disc pairs (ms) | 1.34 / 1.09 / 0.91 / 1.29 / 1.25 / 1.04 | 2.00 / 1.52 / 1.24 / 1.75 / 1.71 / 1.32 | 1.5 / 1.4 / 1.4 / 1.4 / 1.4 / 1.3 |
| Relative log amplitude, ch 1–4 | 0.05 / 0.05 / 0.05 / 0.04 | 0.36 / 0.39 / 0.35 / 0.37 | 7.4 / 8.3 / 7.2 / 8.3 |

Pairs in the order 1–2, 1–3, 1–4, 2–3, 2–4, 3–4. A feature can only be interpolated if it changes between points much more than it varies between taps at the same point.

### T28  Interpolation at unseen points (leave one point out): RMS / median error (mm) / share within 25 mm

| Method | All 32 points (154 taps) | Inner 16 points, B–E × 2–5 (74 taps) |
|---|---|---|
| Calibrated TDOA (first-arrival lag maps) | 64 / 51 / 17% | 64 / 54 / 14% |
| Calibrated amplitude (relative size maps) | 67 / 66 / 34% | 36 / 14 / 69% |
| Calibrated amplitude + TDOA | 63 / 61 / 37% | 32 / 13 / 69% |
| Template matching, 3 best points (T25) | 54 / 49 / 11% | 46 / 38 / 23% |

Outer points can only be reached by extrapolating from one side; inner points have neighbours all round, which is the case for a tap between calibrated points.

### T29  Arrival times by frequency band (raw recording band-passed, onset = 10x baseline SD)

| Band | Weakest disc: median peak / noise | Taps with an onset on all 4 discs | Lag spread at one point (ms) | Change over 50 mm / spread |
|---|---|---|---|---|
| 60–1000 Hz | 18 | 94% | 0.9–1.4 | 1.5–2.9 |
| 1000–3000 Hz | 11 | 55% | 5.4–8.5 | 1.0–1.8 |
| 2000–8000 Hz | 10 | 47% | 5.1–9.1 | 0.9–1.7 |
| 5000–15000 Hz | 4 | 0% | — | — |

The circuit's output RC (10 kΩ, 10 nF) cuts above ≈ 1.6 kHz, so the upper bands are attenuated by it (≈ −3 dB at 1.6 kHz, ≈ −14 dB at 8 kHz) before the ADC.

### T30  Combined locator: RMS / median error (mm) / share within 25 mm

| Method | Point seen (one tap out, 154 taps) | Point unseen (all 32) | Point unseen, inner 16 (74 taps) |
|---|---|---|---|
| Template matching (nearest tap) | 21 / 0 / 88% | 59 / 50 / 0% | 56 / 50 / 0% |
| Map (amplitude + lags) | 19 / 5 / 92% | 63 / 61 / 37% | 32 / 13 / 69% |
| Combined: template if score ≥ 0.976, else map | 14 / 0 / 92% | 60 / 50 / 25% | 38 / 50 / 43% |

Template score = peak normalised cross-correlation with the best stored tap. Median score: seen 0.994, unseen 0.962. At the chosen threshold the template answer is used for 88% of seen-point taps and 40% of unseen-point taps. The threshold was chosen on these same taps (lowest seen + unseen RMS over 19 quantiles), so the combined row is slightly optimistic.

### T31  Camera ground truth: every locator, calibrated on the grid, tested on free finger taps (RMS / median error (mm) / share within 25 mm)

| Method | All (94 taps) | Central 210 mm square (79) | ≤ 10 mm from a grid point (22) | > 15 mm from every grid point (65) |
|---|---|---|---|---|
| Map, amplitude + lags (T28) | 53 / 31 / 40% | 47 / 29 / 43% | 62 / 28 / 45% | 51 / 33 / 37% |
| Map, amplitude only | 50 / 27 / 48% | 44 / 26 / 49% | 56 / 21 / 64% | 49 / 33 / 42% |
| Calibrated TDOA (lag map only) | 68 / 54 / 13% | 71 / 57 / 8% | 69 / 56 / 14% | 68 / 51 / 12% |
| Template matching, nearest tap | 51 / 41 / 18% | 48 / 39 / 19% | 58 / 49 / 27% | 47 / 37 / 17% |
| Template matching, weighted 3 best points | 44 / 32 / 23% | 44 / 32 / 24% | 47 / 29 / 32% | 42 / 32 / 22% |
| Combined (template if score ≥ 0.976, else map; T30) | 52 / 32 / 36% | 45 / 31 / 38% | 61 / 36 / 45% | 50 / 33 / 31% |
| TDOA, first-arrival lags (40 m/s from the grid) | 57 / 51 / 7% | 55 / 47 / 9% | 57 / 45 / 9% | 58 / 53 / 5% |
| Baseline: always the board centre (160, 160) | 89 / 84 / 3% | 80 / 81 / 4% | 85 / 80 / 0% | 91 / 89 / 2% |

Truth = camera position (TC2: 2.9 mm RMS). Run 20261207-233823: 105 piezo events, 94 kept (camera-matched, not a burst, found again by the grid detector). Calibration = all 154 grid taps (5 taps per point, recorded ≈ 3 h earlier). Both sets are fingertip taps. The central square is 60–260 mm on both axes (inner grid points ± 25 mm). Nothing is tuned on these taps; the combined threshold comes from T30.

### T32  Control: the same free taps, calibrated on the other free taps instead of the grid (RMS / median error (mm) / share within 25 mm)

| Method (leave one tap out) | Calibrated on the other free taps | Same features, calibrated on the grid (T31) | Floor: distance to the nearest other free tap |
|---|---|---|---|
| Amplitude, 3 nearest free taps | 36 / 25 / 49% | 50 / 27 / 48% | 15 / 12 / 96% |
| Amplitude + lags, 3 nearest free taps | 33 / 20 / 59% | 53 / 31 / 40% |  |
| Template matching, nearest free tap | 27 / 19 / 64% | 51 / 41 / 18% |  |

Leave one tap out over the 94 free taps: each tap is placed from the other 93, which are scattered randomly, not on a grid. The floor is how far the nearest other tap is, the error of a perfect nearest-tap lookup. Median tap-band peak: free taps 84 mV, grid taps 96 mV.

### T33  Known-points control: grid-calibrated locators on taps at six grid points, after FREE-1 (error vs the nominal point, mm)

| Method | RMS | Median | Max | Median ≤ 25 mm? |
|---|---|---|---|---|
| Camera position (check of the labels) | 4.9 | 4.8 | 6.8 | — |
| Map, amplitude + lags (T28) | 57 | 40 | 100 | no |
| Map, amplitude only | 57 | 40 | 100 | no |
| Calibrated TDOA (lag map only) | 65 | 63 | 108 | no |
| Template matching, nearest tap | 41 | 50 | 71 | no |
| Template matching, weighted 3 best points | 37 | 35 | 65 | no |
| Combined (template if score ≥ 0.976, else map; T30) | 58 | 49 | 100 | no |
| TDOA, first-arrival lags (40 m/s from the grid) | 65 | 47 | 140 | no |
| Baseline: always the board centre (160, 160) | 85 | 106 | 106 | no |

Run 20261208-000317: 15 taps kept (camera-matched, not a burst) on B2, B5, C3, D4, E2, E5. Same calibration as T31 (all 154 grid taps). If the setup were unchanged since the grid, these taps should be placed about as well as in the grid's own leave-one-tap-out test (T30: map 19 mm RMS, template 21 mm). Map error per point (median): B2 25, B5 47, C3 10, D4 100, E2 38, E5 69.

### T34  Live 2D locator (Bela code), calibration sets compared: RMS / median error (mm) / share within 25 mm

| Calibration | Top-k templates averaged | Free taps (94; each left out of its own match) | Control taps (15, not in the calibration) |
|---|---|---|---|
| Grid only (12e) | 5 | 23 / 20 / 64% | 13 / 6 / 93% |
| Free taps only (FREE-1) | 1 | 22 / 16 / 73% | 20 / 14 / 67% |
| Free taps only (FREE-1) | 5 | 18 / 14 / 86% | 12 / 8 / 93% |
| Grid + free taps (live calibration) | 5 | 17 / 13 / 86% | 8 / 8 / 100% |

Same C++ as the Bela: causal 60 Hz–1 kHz band-pass, trigger on the sum of the four channels' noise-normalised levels (> 20), 30 ms window from 10 ms before the trigger decimated by 4, normalised cross-correlation with lags ±2 ms, position = score-weighted mean of the k best templates. Error against the camera position. The live templates.bin also includes the 15 control taps (262 taps in all).

### T37  Hardware 3 checks (board flipped, felt feet, case): ch 1 / 2 / 3 / 4

| Run | Recording | 50 Hz, quiet (mV) | Tap-band RMS, quiet (mV) | Largest swing from bias (mV) | Live-detector triggers (s) |
|---|---|---|---|---|---|
| H3-1: after the flip and case | `20261208-180919` | 153.4 / 0.8 / 3.4 / 11.3 | 24.06 / 0.06 / 0.09 / 0.23 | 465 / 290 / 273 / 729 | 29: 13.9, 14.7, 15.5, 16.4, 17.3, 24.6, 25.4, 26.2, 28.9, 29.6, 30.4, 32.5 … |
| H3-2: disc 1 lead fixed | `20261208-181546` | 3.8 / 0.8 / 3.5 / 11.3 | 0.26 / 0.06 / 0.11 / 0.25 | 632 / 126 / 144 / 466 | 8: 17.8, 19.1, 20.4, 21.7, 23.2, 26.4, 27.6, 29.0 |
| H3-3: quiet only | `20261208-182027` | 3.9 / 0.9 / 3.6 / 11.7 | 0.11 / 0.05 / 0.10 / 0.23 | 78 / 53 / 13 / 30 | 2: 16.0, 17.0 |

Reference Q12 (T24, before the flip): 50 Hz 3.3 / 1.2 / 2.4 / 7.0 mV. Clipping would be a swing near ≈ 1600 mV. After the flip the channels sit at: ch 1 top-right, ch 2 top-left, ch 3 bottom-left, ch 4 bottom-right.

### T38  Super-soft taps at the centre (`20261208-182542`): ch 1 / 2 / 3 / 4

| Time (s) | Tap-band peak (mV) | Peak / quiet RMS (dB) | Live detector triggered? |
|---|---|---|---|
| 6.95 | 0.8 / 0.2 / 0.3 / 1.0 | 19 / 12 / 11 / 13 | **no** |
| 8.69 | 8.1 / 1.5 / 2.0 / 4.2 | 39 / 30 / 27 / 25 | **no** |
| 10.20 | 3.5 / 0.8 / 0.8 / 2.0 | 31 / 24 / 19 / 19 | **no** |
| 12.25 | 9.8 / 1.7 / 2.1 / 5.0 | 40 / 31 / 27 / 27 | **no** |
| 14.98 | 13.2 / 1.7 / 2.8 / 3.9 | 43 / 31 / 30 / 25 | **no** |
| 17.64 | 0.8 / 0.2 / 0.4 / 1.0 | 18 / 14 / 12 / 13 | **no** |
| 18.58 | 0.6 / 0.2 / 0.3 / 0.9 | 15 / 11 / 11 / 11 | **no** |
| 26.69 | 0.5 / 0.1 / 0.3 / 0.9 | 14 / 10 / 12 / 12 | **no** |
| 33.71 | 0.5 / 0.2 / 0.6 / 1.4 | 14 / 13 / 16 / 16 | **no** |

Quiet RMS (1–4.5 s): 0.09 / 0.05 / 0.09 / 0.23 mV. Live-detector triggers in the run: 0. The live detector triggers when the sum over channels of |y| / running mean |y| exceeds 20 (causal filter, so part of the 50 Hz stays in its noise estimate).

### T39  Live detector: 50 Hz notch and trigger threshold

| 50 Hz notch | Threshold | H3-4 super-soft taps detected | H3-2 triggers | H3-3 'quiet' triggers | FREE-1 taps detected | FREE-1 RMS / median error (mm) |
|---|---|---|---|---|---|---|
| off | 20 | 0 / 5 | 8 (8 taps; 0 in the quiet start) | 2 | 94 / 94, 105 triggers | 17.4 / 13.3 |
| off | 12 | 1 / 5 | 8 (8 taps; 0 in the quiet start) | 3 | 94 / 94, 105 triggers | 17.8 / 14.0 |
| on | 20 | 0 / 5 | 8 (8 taps; 0 in the quiet start) | 0 | 94 / 94, 105 triggers | 16.0 / 11.7 |
| on | 30 | 0 / 5 | 8 (8 taps; 0 in the quiet start) | 1 | 94 / 94, 105 triggers | 15.7 / 11.5 |
| on | 40 | 0 / 5 | 8 (8 taps; 0 in the quiet start) | 2 | 94 / 94, 105 triggers | 16.3 / 11.5 |
| on | 50 | 0 / 5 | 8 (8 taps; 0 in the quiet start) | 2 | 94 / 94, 105 triggers | 16.4 / 11.4 |

Notch: biquad at 50 Hz, Q 5, after the 60 Hz–1 kHz band-pass. H3-3 was meant to be quiet but contains six real events of the same size as the super-soft taps (21–53 dB above background at 3.3, 3.6, 4.9, 15.6, 16.0, 17.0 s); events after 17.0 s are at the background level. FREE-1 error: grid + FREE-1 templates built with the same detector setting, each tap left out (as T34).

### TC4  Camera accuracy on hardware 3 (disc-centre references, guided 32-point rounds)

| Round | Log | Bias already applied | Points labelled | Retakes (undone) | Mean error dx, dy (mm) | Raw RMS / max (mm) | Bias-corrected RMS / max (mm), 2-fold | Lag, median (IQR) ms | Mic clicks with no finger / other unassigned | Accuracy (RMS ≤ 5, max ≤ 12.5 mm) |
|---|---|---|---|---|---|---|---|---|---|---|
| CAM-H3-1 | `live-taps-hw3-check2.csv` | none (setup just made) | 32 / 32 | 31 | +2.5, +4.1 | 5.3 / 8.9 | 2.4 / 4.7 | 123 (118–137) | 86 / 25 | **PASS** |
| CAM-H3-2 | `live-taps-hw3-check2-r2.csv` | CAM-H3-1's mean error removed (-2.5, -4.1 mm) | 32 / 32 | 1 | -1.4, +0.6 | 3.6 / 6.5 | 3.5 / 6.1 | 121 (110–134) | 45 / 137 | **PASS** |
| CAM-H3-3 | `live-taps-hw3-check3.csv` | none (second setup, before runs 6-10) | 32 / 32 | 6 | -6.4, -0.5 | 7.5 / 11.8 | 4.0 / 7.6 | 119 (108–129) | 26 / 44 | **PASS** |

Truth = the grid point the tool asked for. Camera 1 (iPhone, Continuity), mic 2 (MacBook), yellow band, references = the four disc centres drawn on the tapping side, clicked in channel order. 'Mic clicks with no finger' are sounds with no band in view (talking, keyboard, hand movement); the tool's ≥ 95 % labelled rule counts them as missed taps, so it is not met as written, but every one of the 32 targets got a label.

### T40  Learning curve: test RMS error (mm) against training runs, hardware 3 (test = run 20261208-225449, 162 taps)

| Training runs | Training taps (mean) | Picks | Template matching, best match (k = 1) | Template matching, weighted top 5 (live) | Amplitude map (k-NN on channel level ratios) | TDOA (one fitted wave speed) | Kernel ridge regression (learned model) |
|---|---|---|---|---|---|---|---|
| 1 | 106 | 9 | 24.8 (18–55) | 23.0 (15–54) | 38.4 (31–54) | 64.5 (62–67) | 42.4 (34–71) |
| 2 | 217 | 20 | 16.7 (14–20) | 12.9 (12–15) | 32.6 (25–45) | 64.2 (62–66) | 24.4 (20–30) |
| 3 | 314 | 20 | 15.1 (13–18) | 11.2 (10–14) | 31.1 (26–42) | 64.2 (63–66) | 19.6 (14–24) |
| 4 | 425 | 20 | 13.8 (12–16) | 10.2 (10–11) | 29.7 (25–43) | 64.2 (63–66) | 15.7 (12–20) |
| 5 | 522 | 20 | 13.2 (12–16) | 9.5 (9–11) | 28.0 (25–38) | 64.0 (63–65) | 12.8 (11–15) |
| 6 | 644 | 20 | 12.4 (12–13) | 9.1 (9–10) | 26.7 (25–35) | 64.4 (64–65) | 11.5 (10–15) |
| 7 | 737 | 20 | 12.1 (11–13) | 8.8 (8–9) | 26.7 (25–28) | 64.1 (64–65) | 10.7 (10–12) |
| 8 | 850 | 9 | 11.7 (11–12) | 8.5 (8–9) | 26.4 (26–27) | 64.2 (64–65) | 9.8 (9–11) |
| 9 | 956 | 1 | 11.4 (11–11) | 8.3 (8–8) | 26.4 (26–26) | 64.1 (64–64) | 9.0 (9–9) |

Mean over the picks of which runs train (range in brackets). All runs: camera-labelled free fingertip taps, 2 min each; taps through the Bela's own detector (notch on, threshold 40) via `locator2d_tool dump`; 5 off-board labels dropped. Template matching = the Bela's scoring re-implemented in numpy; it gives the same numbers as `locator2d_tool test` (runs 1–4 → run 5 with every label kept, k = 5 and k = 1: RMS / median / max 51.9 / 9.5 / 347 and 59.4 / 13.8 / 368 mm in both). Off-board labels are wrong labels (the band seen past the edge), and keeping them in training costs ≈ 3 mm RMS on the on-board test taps. TDOA wave speed fitted per training set: 108 m/s median. Amplitude map level window chosen by CV on the training taps: 3 ms ×116, 5 ms ×23. Kernel ridge: RBF on 6 × 45 pairwise cross-correlations + 4 channel levels (20 ms), gamma and lambda by 3-fold CV on the training taps. Floor: camera label error ≈ 3 mm (TC4).

### T41  Live method accuracy by board region, hardware 3 (leave one run out)

| Region | Taps | RMS (mm) | Median (mm) | Within 25 mm |
|---|---|---|---|---|
| All taps | 1118 | 14.3 | 6.8 | 97% |
| Within 40 mm of a disc | 110 | 19.1 | 8.8 | 95% |
| Within 30 mm of an edge (not near a disc) | 40 | 18.3 | 15.6 | 85% |
| Interior (≥ 30 mm from edges, ≥ 40 mm from discs) | 968 | 13.5 | 6.4 | 98% |

Template matching, weighted top 5, each run placed by templates from the other nine. Worst 6 × 6 cells (≥ 5 taps): x 213–267, y 267–320 mm: 65 mm (14 taps), x 0–53, y 53–107 mm: 42 mm (14 taps), x 0–53, y 107–160 mm: 26 mm (15 taps). Figure: fig_error_heatmap.png.

### T43  Models and training-data treatments, hardware 3 (1118 taps, ten runs, leave one run out)

| Model or training data | Kind | LORO RMS (mm) | Median | 90th pct | Within 10 mm | Within 20 mm | Runs 1–2 RMS | Runs 3–10 RMS | Run 10 (T40 split) | Time per tap on the Bela |
|---|---|---|---|---|---|---|---|---|---|---|
| Template matching, weighted top 5 (decision 46) | model | 14.3 | 6.8 | 15.2 | 73 % | 95.7 % | 26.7 | 9.6 | 8.3 | 750 ms (measured) |
| Nearest neighbours on the features (k = 5) | model | 17.9 | 6.9 | 16.3 | 71 % | 93.5 % | 34.4 | 11.3 | 10.8 | ≈ 5 ms |
| Linear ridge regression on the features | model | 49.4 | 28.4 | 79.9 | 12 % | 33.2 % | 64.0 | 45.6 | 43.7 | < 1 ms |
| Kernel ridge, RBF kernel (live, decision 47) | model | 20.1 | 6.2 | 22.8 | 70 % | 88.6 % | 40.0 | 11.7 | 9.0 | 10 ms (measured) |
| Kernel ridge, exponential kernel | model | 22.0 | 6.2 | 27.8 | 70 % | 86.4 % | 40.7 | 14.9 | 13.2 | ≈ 10 ms |
| Neural network (2 x 64, tanh) | model | 19.5 | 7.2 | 20.3 | 68 % | 89.8 % | 38.1 | 11.9 | 9.3 | < 1 ms |
| KRR RBF, drop worst 5 % of training taps | data | 20.4 | 6.1 | 23.6 | 71 % | 87.6 % | 38.3 | 13.5 | 10.7 | ≈ 9 ms |
| KRR RBF, drop worst 10 % of training taps | data | 21.3 | 6.1 | 24.6 | 71 % | 87.1 % | 39.8 | 14.2 | 11.3 | ≈ 9 ms |
| KRR RBF, + mirrored copies of the training taps | data | 22.8 | 6.9 | 22.6 | 65 % | 87.3 % | 46.5 | 12.5 | 10.5 | ≈ 20 ms |
| KRR RBF, + level-jittered copies (+-2 dB per channel) | data | 20.9 | 6.1 | 20.3 | 73 % | 89.7 % | 42.3 | 11.6 | 11.8 | ≈ 30 ms |

Each tap is located by a model trained on the other nine runs, so every number is on unseen data. Cleaning and augmentation change the training taps only. Features for every model except template matching: 6 × 45 pairwise cross-correlations + 4 channel levels (`_xcorr_features`). Kernel ridge RBF: gamma, lambda by 3-fold CV on the training taps; the other kernel ridge rows use the values CV chose for all ten runs (g = 1, λ = 0.01). 'Worst taps' = largest exact leave-one-out residual of kernel ridge on the training taps. Mirrored = the board reflected left-right with channels 1↔4 and 2↔3 swapped. Bela times: measured for template matching and kernel ridge RBF (T42), the rest estimated from the arithmetic. On-screen score against error, RMS (mm) by score quartile, lowest score first: Template matching, weighted top 5: 25, 10, 8, 7; Kernel ridge, RBF kernel: 35, 14, 11, 9.

### T44  Learning curve with every run as the test run, hardware 3 (1118 taps, ten runs)

| Training runs | Training taps (mean) | Shortlist 25 + template matching (live, decision 48): RMS / median / within 20 mm | Template matching, weighted top 5: RMS / median / within 20 mm | Template matching, best match (k = 1): RMS / median / within 20 mm | Nearest neighbours on the features (k = 5): RMS / median / within 20 mm | Kernel ridge regression (RBF): RMS / median / within 20 mm | Neural network (2 x 64, tanh): RMS / median / within 20 mm | Amplitude map (k-NN on channel level ratios): RMS / median / within 20 mm | TDOA (one fitted wave speed): RMS / median / within 20 mm |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 112 | 30.1 / 13.0 / 72 % | 28.5 / 13.1 / 71 % | 27.2 / 16.8 / 61 % | 53.3 / 15.2 / 61 % | 47.3 / 15.8 / 60 % | 49.0 / 17.7 / 55 % | 40.4 / 28.7 / 32 % | 71.7 / 59.2 / 17 % |
| 2 | 221 | 20.9 / 10.2 / 84 % | 21.1 / 10.2 / 83 % | 22.5 / 13.8 / 73 % | 33.9 / 10.8 / 78 % | 33.6 / 11.9 / 69 % | 34.9 / 14.3 / 65 % | 36.2 / 24.1 / 40 % | 71.8 / 60.0 / 16 % |
| 3 | 360 | 15.8 / 8.6 / 91 % | 16.1 / 8.7 / 90 % | 19.5 / 12.4 / 80 % | 26.7 / 8.7 / 88 % | 25.0 / 9.0 / 80 % | 26.5 / 11.4 / 77 % | 35.7 / 23.5 / 41 % | 70.9 / 59.0 / 17 % |
| 4 | 452 | 15.9 / 8.3 / 92 % | 15.9 / 8.3 / 92 % | 19.1 / 11.6 / 83 % | 24.1 / 8.3 / 89 % | 24.4 / 8.2 / 82 % | 26.6 / 9.7 / 82 % | 35.2 / 23.4 / 42 % | 71.9 / 59.8 / 17 % |
| 5 | 564 | 14.9 / 7.7 / 94 % | 15.0 / 7.8 / 94 % | 18.0 / 11.2 / 85 % | 21.7 / 8.1 / 90 % | 22.1 / 7.4 / 84 % | 22.1 / 9.4 / 82 % | 34.7 / 22.7 / 43 % | 71.1 / 59.1 / 17 % |
| 6 | 673 | 14.6 / 7.4 / 95 % | 14.6 / 7.4 / 94 % | 17.9 / 10.7 / 86 % | 21.0 / 7.6 / 92 % | 21.2 / 6.8 / 85 % | 21.2 / 8.6 / 85 % | 34.2 / 22.6 / 43 % | 71.0 / 59.2 / 18 % |
| 7 | 778 | 14.5 / 6.9 / 95 % | 14.3 / 6.9 / 95 % | 17.6 / 10.4 / 88 % | 20.2 / 7.3 / 93 % | 21.0 / 6.7 / 87 % | 21.1 / 8.1 / 86 % | 34.4 / 22.4 / 43 % | 71.2 / 59.3 / 17 % |
| 8 | 884 | 14.7 / 7.0 / 96 % | 15.2 / 7.0 / 95 % | 18.0 / 10.1 / 89 % | 18.3 / 7.2 / 93 % | 20.5 / 6.6 / 87 % | 20.2 / 7.7 / 88 % | 33.8 / 22.4 / 43 % | 71.1 / 59.2 / 18 % |
| 9 | 1006 | 13.6 / 6.8 / 96 % | 14.3 / 6.8 / 96 % | 17.3 / 9.8 / 90 % | 17.9 / 6.9 / 93 % | 20.1 / 6.2 / 89 % | 19.5 / 7.2 / 90 % | 33.4 / 21.9 / 45 % | 71.1 / 59.2 / 17 % |

For each of the ten test runs and each count of training runs (chosen at random from the other nine; 2 picks per count, one at nine), errors of all test taps pooled. Same features and settings as T43. Replaces T40's single test run (C28).

### T44-D2  Learning curve with every run as the test run, hardware 3, day 2 (9 Dec) (1488 taps, ten runs)

| Training runs | Training taps (mean) | Shortlist 25 + template matching (live, decision 48): RMS / median / within 20 mm | Template matching, weighted top 5: RMS / median / within 20 mm | Template matching, best match (k = 1): RMS / median / within 20 mm | Nearest neighbours on the features (k = 5): RMS / median / within 20 mm | Kernel ridge regression (RBF): RMS / median / within 20 mm | Neural network (2 x 64, tanh): RMS / median / within 20 mm | Amplitude map (k-NN on channel level ratios): RMS / median / within 20 mm | TDOA (one fitted wave speed): RMS / median / within 20 mm |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 148 | 27.4 / 11.2 / 80 % | 27.9 / 11.1 / 81 % | 30.7 / 14.9 / 70 % | 45.7 / 14.1 / 65 % | 34.7 / 18.9 / 53 % | 37.5 / 20.8 / 48 % | 40.1 / 27.7 / 32 % | 61.9 / 53.4 / 19 % |
| 2 | 304 | 18.2 / 8.7 / 89 % | 24.7 / 8.7 / 89 % | 26.6 / 12.2 / 81 % | 29.2 / 9.2 / 82 % | 26.0 / 12.1 / 71 % | 26.2 / 12.8 / 70 % | 40.6 / 26.2 / 37 % | 62.6 / 54.0 / 19 % |
| 3 | 436 | 17.1 / 8.2 / 93 % | 23.5 / 8.2 / 92 % | 26.1 / 11.6 / 84 % | 18.9 / 8.2 / 88 % | 22.4 / 9.7 / 79 % | 23.0 / 10.7 / 78 % | 36.3 / 23.3 / 41 % | 62.3 / 53.9 / 19 % |
| 4 | 592 | 15.9 / 7.8 / 94 % | 23.6 / 7.8 / 94 % | 26.3 / 11.2 / 86 % | 16.5 / 7.5 / 91 % | 20.4 / 8.5 / 84 % | 20.3 / 9.4 / 84 % | 35.2 / 23.0 / 41 % | 62.3 / 53.7 / 18 % |
| 5 | 742 | 14.6 / 7.2 / 95 % | 22.7 / 7.3 / 94 % | 25.2 / 10.6 / 87 % | 14.7 / 7.1 / 94 % | 19.2 / 7.9 / 86 % | 18.9 / 8.4 / 87 % | 36.9 / 24.1 / 40 % | 62.3 / 54.0 / 19 % |
| 6 | 894 | 13.1 / 6.9 / 95 % | 23.0 / 6.9 / 95 % | 24.2 / 10.2 / 89 % | 14.3 / 6.7 / 95 % | 17.4 / 6.5 / 89 % | 17.9 / 7.7 / 88 % | 36.0 / 23.7 / 41 % | 62.3 / 53.8 / 19 % |
| 7 | 1047 | 12.7 / 6.7 / 96 % | 22.6 / 6.7 / 96 % | 24.7 / 9.8 / 89 % | 13.8 / 6.6 / 95 % | 16.2 / 6.0 / 91 % | 16.4 / 7.2 / 92 % | 36.2 / 23.3 / 42 % | 62.3 / 53.9 / 19 % |
| 8 | 1188 | 12.6 / 6.6 / 97 % | 22.6 / 6.6 / 96 % | 24.7 / 9.7 / 90 % | 13.6 / 6.2 / 96 % | 16.0 / 5.7 / 91 % | 16.4 / 7.1 / 92 % | 35.6 / 23.0 / 43 % | 62.3 / 53.8 / 19 % |
| 9 | 1339 | 12.4 / 6.3 / 97 % | 22.5 / 6.4 / 96 % | 24.6 / 9.4 / 91 % | 13.5 / 6.2 / 96 % | 15.3 / 5.5 / 92 % | 15.7 / 6.9 / 93 % | 35.4 / 22.7 / 43 % | 62.3 / 53.7 / 19 % |

For each of the ten test runs and each count of training runs (chosen at random from the other nine; 2 picks per count, one at nine), errors of all test taps pooled. Same features and settings as T43. Replaces T40's single test run (C28).

### T45  Shortlist then template matching, hardware 3 (1118 taps, leave one run out)

| Shortlist | N | RMS (mm) | Median | Within 10 mm | Within 20 mm | Time per tap on the Bela (est.) |
|---|---|---|---|---|---|---|
| none (every template, decision 46) | all (≈ 1000) | 14.3 | 6.8 | 73.2 % | 95.7 % | 750 ms (measured) |
| nearest features | 5 | 15.2 | 6.9 | 73.1 % | 94.9 % | ≈ 8 ms |
| nearest features | 10 | 14.0 | 6.8 | 74.1 % | 95.5 % | ≈ 12 ms |
| nearest features | 25 | 13.6 | 6.8 | 73.8 % | 96.4 % | ≈ 22 ms |
| nearest features | 50 | 13.7 | 6.8 | 73.6 % | 96.0 % | ≈ 39 ms |
| nearest features | 100 | 14.4 | 6.8 | 73.3 % | 95.9 % | ≈ 72 ms |
| nearest features | 200 | 14.3 | 6.8 | 73.2 % | 95.6 % | ≈ 139 ms |
| nearest features | 400 | 13.7 | 6.8 | 73.2 % | 95.6 % | ≈ 273 ms |
| nearest to kernel ridge's position | 5 | 19.9 | 7.0 | 68.7 % | 89.5 % | ≈ 13 ms |
| nearest to kernel ridge's position | 10 | 19.1 | 6.8 | 70.9 % | 90.8 % | ≈ 17 ms |
| nearest to kernel ridge's position | 25 | 18.0 | 6.8 | 73.3 % | 93.3 % | ≈ 27 ms |
| nearest to kernel ridge's position | 50 | 17.5 | 6.9 | 72.5 % | 94.4 % | ≈ 44 ms |
| nearest to kernel ridge's position | 100 | 16.9 | 6.9 | 72.6 % | 95.0 % | ≈ 77 ms |
| nearest to kernel ridge's position | 200 | 15.3 | 6.9 | 72.9 % | 95.1 % | ≈ 144 ms |
| nearest to kernel ridge's position | 400 | 14.8 | 6.8 | 73.2 % | 95.4 % | ≈ 278 ms |

Template matching (weighted top 5) over only the N shortlisted training taps. Times: N × 0.67 ms (template matching measured at 750 ms for 1119 templates, T42) + ≈ 5 ms for the features and distances (≈ 10 ms with kernel ridge). C++ (`loc2d::matchShortlist`, `locator2d_tool test` with SHORTLIST=25) = Python on runs 1–9 → run 10: 162 taps, largest difference 0.5 mm, RMS 8.3 mm in both.

### T46  Channel 3 hum and the strength gate, 9 Dec (ch 1 / 2 / 3 / 4)

| Check | Recording | Condition | s | Bias (mV) | 50 Hz RMS (mV) | Floor 200 Hz–8 kHz (mV) | Detector triggers (with gate) |
|---|---|---|---|---|---|---|---|
| CHK-D2-1 | `piezo-20261209-161531` | 16:15, all discs on their channels | 19 | 1848 / 1843 / 1813 / 1817 | 2.7 / 0.6 / 2.5 / 8.3 | 0.12 / 0.10 / 0.10 / 0.12 | 0 |
| CAL-D2-10 | `piezo-20261209-174829` | 17:48, last calibration run (taps) | 119 | 1759 / 1628 / 1719 / 1567 | 3.4 / 0.8 / 2.8 / 6.9 | 0.53 / 0.25 / 0.27 / 0.51 | 211 |
| HUM-1 | `piezo-20261209-185748` | 18:57, hands off | 61 | 1737 / 1614 / 1732 / 1753 | 2.9 / 0.7 / 88.3 / 9.4 | 0.12 / 0.09 / 1.60 / 0.13 | 0 |
| HUM-2 | `piezo-20261209-190315` | 19:03, hands off, after the user's first check | 30 | 1872 / 1759 / 1751 / 1884 | 3.1 / 0.7 / 138.3 / 10.0 | 0.15 / 0.12 / 2.30 / 0.16 | 0 |
| HUM-3 | `piezo-20261209-190828` | 19:08, disc 3 moved to ch 2, ch 3 input empty | 31 | 2040 / 2061 / 1804 / 1945 | 3.1 / 3.2 / 142.3 / 9.5 | 0.19 / 0.14 / 2.31 / 0.18 | 2 |
| HUM-4 | `piezo-20261209-191304` | 19:13, after the user's inspection, discs back on their channels | 31 | 1851 / 1853 / 1731 / 1698 | 2.9 / 0.7 / 4.4 / 7.4 | 0.12 / 0.10 / 0.10 / 0.11 | 0 |

Floor = median |x| after a 200 Hz–8 kHz band-pass. Triggers: `locator2d_tool triggers` (the Bela's detector, notch on, threshold 40, strength gate 15 mV). Without the gate the 19:13 recording gives 9 triggers (all four channels at once, loudest 1.4–9.3 mV in 60 Hz–1 kHz) and 18:57 gives 1.

### T35  Wireless link bench test L1 (C3 on the Mac's USB for power only)

| Run | Radio / setting | Pings answered | RTT median / p95 / max (ms) | One-way median / p95 (ms) | Fake taps delivered | Interval jitter p95 (ms) | Slow pings | Verdict |
|---|---|---|---|---|---|---|---|---|
| `ble-test1-20261208-015631` | BLE, interval left to the Mac (`c3-ble`) | 500/500 | 50.4 / 70.0 / 124.7 | 25.2 / 35.0 | 1000/1000 | 21.0 | 100 % | FAIL |
| `ble-test1-20261208-020041` | BLE, C3 asks for 15 ms (`c3-ble-15ms`); Mac kept 30 ms | 500/500 | 50.2 / 68.6 / 128.2 | 25.1 / 34.3 | 1000/1000 | 21.0 | 100 % | FAIL |
| `wifi-test1-20261208-020526` | Wi-Fi UDP, home network, C3 modem sleep off (`c3-wifi`), RSSI −53 dBm | 500/500 | 6.9 / 80.7 / 114.5 | 3.5 / 40.3 | 1000/1000 | 79.4 | 19 % | FAIL |
| `wifi-test1-20261208-025346` | Wi-Fi as L1-c, bridge firmware, C3 on the Bela's USB for power (control for L2) | 500/500 | 6.9 / 77.8 / 149.5 | 3.5 / 38.9 | 1000/1000 | 77.8 | 17 % | FAIL |

Pass: delivery ≥ 99.9 % (pings and taps) and one-way p95 < 30 ms. One-way = RTT / 2. Interval jitter: |gap between arrivals − 200 ms|, 95th percentile. Slow pings: share with RTT > 20 ms.

### T36  L3: noise with the C3 on the Bela's USB (ch 1 / 2 / 3 / 4; medians of 1 s slices from 2 s)

| Run | Recording | 50 Hz (mV) | Tap band 60 Hz–1 kHz (mV) | Tap band vs controls (dB) | 5–22 kHz (mV) | Filtered peak, max (mV) | Verdict, ±1 dB (lab book) | Verdict, rise < 1 dB (as first stated) |
|---|---|---|---|---|---|---|---|---|
| N0: C3 unplugged | `20261208-022700` | 2.95 / 0.86 / 2.11 / 7.10 | 0.074 / 0.035 / 0.061 / 0.175 | -0.1 / -0.4 / -0.2 / +0.2 | 0.787 / 0.800 / 0.797 / 0.798 | 2.6 / 0.6 / 1.9 / 35.9 | control | control |
| N1: C3 on the Bela's USB, Wi-Fi joined, idle (one disturbance at 24 s) | `20261208-023325` | 2.61 / 0.85 / 2.13 / 7.21 | 0.065 / 0.037 / 0.078 / 0.143 | -1.2 / +0.2 / +2.0 / -1.5 | 0.739 / 0.803 / 0.565 / 0.796 | 11.8 / 7.7 / 12.8 / 17.9 | FAIL | FAIL |
| N2: C3 on the Bela's USB, sending at 23 Hz | `20261208-023423` | 2.49 / 0.83 / 2.04 / 6.95 | 0.067 / 0.038 / 0.062 / 0.167 | -1.0 / +0.2 / -0.0 / -0.2 | 0.798 / 0.807 / 0.814 / 0.795 | 1.4 / 0.5 / 1.4 / 4.4 | PASS | PASS |
| N3: C3 unplugged again | `20261208-023632` | 2.90 / 0.85 / 2.09 / 7.66 | 0.075 / 0.038 / 0.064 / 0.167 | +0.1 / +0.3 / +0.2 / -0.2 | 0.766 / 0.830 / 0.793 / 0.834 | 2.6 / 0.8 / 2.1 / 6.9 | control | control |
| N1b: repeat of N1 (C3 plugged back in, idle) | `20261208-023957` | 2.40 / 0.80 / 1.99 / 6.79 | 0.063 / 0.037 / 0.061 / 0.155 | -1.5 / +0.1 / -0.2 / -0.8 | 0.571 / 0.832 / 0.796 / 0.836 | 1.0 / 0.3 / 0.9 / 3.1 | FAIL | PASS |

Reference = mean of the C3-unplugged controls (N0 and N3). Pass: tap band within ±1 dB of the reference on every channel (lab book) or less than 1 dB above it (as the test was first stated; Appendix C), and the filtered max peak at most 2× the reference (no new bursts). The two controls must agree within 1 dB, or the room changed and the set is repeated.

<!-- camera tables start -->

### TC1  Camera labeller on synthetic data (known truth)

| Quantity | True | Recovered | Pass criterion | Pass? |
|---|---|---|---|---|
| Clock offset (s) | 2.470 | 2.4753 | within 10 ms | yes |
| Clock drift (ppm) | 60 | 50 | within 20 ppm | yes |
| Sync residual RMS / max (ms) | — | 0.4 / 0.6 | RMS < 5 ms | yes |
| Events matched | 30 taps + 1 silent burst + 1 extra click | 30 of 31 piezo / 31 clicks; flags {'ok': 30, 'no_video_tap': 1} | all taps ok, burst flagged | yes |
| Position error, raw RMS / max (mm) | 0 | 4.2 / 5.4 | < 6 mm | yes |
| Mean error (bias) dx, dy (mm) | — | -0.2, +4.1 | — | — |
| Bias-corrected RMS / max (mm), 2-fold | 0 | 1.2 / 2.2 | < 2 mm | yes |

Synthetic: 960×540, 30 fps, board seen at an angle (far edge ≈1 px/mm, near edge ≈2 px/mm), 3 taps at each of 9 points plus a 3-tap sync pattern. The bias is the green band sitting a few mm above the board; it is removed using the other half of the points (2-fold), as in the validation protocol.

### TC2  Camera validation: live-taps-20261207-231258.csv, all taps

| Quantity | Value | Pass criterion |
|---|---|---|
| Events / taps (excl. piezo-only and no-dip clicks) / labelled | 41 / 33 / 32 | ≥ 95% of taps labelled |
| Bias dx, dy (mm) | -0.5, -2.0 | — |
| Raw RMS / max (mm) | 3.6 / 8.3 | — |
| Bias-corrected RMS / max (mm), 2-fold | 2.9 / 6.5 | RMS ≤ 5 mm, max ≤ 12.5 mm |
| Result | PASS |  |

<!-- camera tables end -->

### T47  Cloud relay C1 vs local Wi-Fi L1-c (round trip Mac -> C3 -> Mac)

| Run | Path | Pings answered | RTT median / p5 / p95 / max (ms) | Fake taps delivered | Interval jitter p95 (ms) | Delivery (C1 criterion) |
|---|---|---|---|---|---|---|
| `wifi-test1-20261208-020526` | L1-c (reference): local Wi-Fi UDP, Mac and C3 on the home network | 500/500 | 6.9 / 5.1 / 80.7 / 114.5 | 1000/1000 | 79.4 | PASS |
| `cloud-test1-20261209-184027` | C1: through the Cloudflare relay (TLS WebSocket both ends), C3 on the Mac's USB | 500/500 | 56.8 / 47.2 / 131.0 / 159.3 | 1000/1000 | 76.8 | PASS |

C1 pass: 1000/1000 taps and 500/500 pings. RTT is the full loop Mac -> relay -> C3 -> relay -> Mac; a viewer elsewhere sees roughly half of it after the tap. Jitter as T35.

