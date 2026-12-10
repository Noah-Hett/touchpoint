# Recordings and labels

Each experiment run recorded the four discs to `piezo-<YYYYMMDD>-<HHMMSS>.wav` on the Bela (`projects/piezo-recorder`): 32-bit float, 44.1 kHz, one channel per disc, analog full scale 1.0 = 4.096 V. **The WAVs are not in this repository** (about 3.5 GB for the four-disc runs alone). They are available on request, and each one is listed in lab book Appendix A. The files here are the small data that goes with them.

| Files | Contents |
|---|---|
| `labels-piezo-<stamp>.csv` | Camera ground truth for the recording with the same timestamp: one row per tap, with time in the WAV (`t_peak_s`), true position (`x_mm`, `y_mm`, board coordinates from the top-left corner), camera confidence, audio/video sync residual, peak level on each channel, and the grid point name where one was used |
| `live-taps-<name>.csv` | Logs from `tools/camlabel/live.py`: live camera checks against marked points (`mark_x`, `mark_y`, `err_mm`) and calibration/check rounds (`hw3-cal*`, `hw3-check*`, `hw3-day2-*`) |
| `*.camsetup.json` | Camera setups: the board corners clicked in the image (pixels) and their positions in mm, used to map pixels to the board |

The label sets used to build the calibration templates, with off-board taps removed, are in `../labbook/calibration/` (`hw3-*` = 8 Dec hardware 3 runs, the report's evidence set; `hw3d2-*` = 9 Dec recalibration; `grid-*` = the 7 Dec 32-point grid).
