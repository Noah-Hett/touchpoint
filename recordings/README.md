# Recordings and labels

Each experiment run recorded the four discs to `piezo-<YYYYMMDD>-<HHMMSS>.wav` on the Bela (`projects/piezo-recorder`): 32-bit float, 44.1 kHz, one channel per disc, analog full scale 1.0 = 4.096 V. The ten 8 Dec hardware 3 WAVs (the report's evidence set) are attached to the [data-hw3 release](https://github.com/Noah-Hett/touchpoint/releases/tag/data-hw3); download them into this folder. The rest (about 2.7 GB) are listed in lab book Appendix A and available on request. The files here are the small data that goes with them.

| Files | Contents |
|---|---|
| `labels-piezo-<stamp>.csv` | Camera ground truth for the recording with the same timestamp: one row per tap, with time in the WAV (`t_peak_s`), true position (`x_mm`, `y_mm`, board coordinates from the top-left corner), camera confidence, audio/video sync residual, peak level on each channel, and the grid point name where one was used |
| `live-taps-<name>.csv` | Logs from `tools/camlabel/live.py`: live camera checks against marked points (`mark_x`, `mark_y`, `err_mm`) and calibration/check rounds (`hw3-cal*`, `hw3-check*`, `hw3-day2-*`) |
| `*.camsetup.json` | Camera setups: the board corners clicked in the image (pixels) and their positions in mm, used to map pixels to the board |

The label sets used to build the calibration templates, with off-board taps removed, are in `../labbook/calibration/` (`hw3-*` = 8 Dec hardware 3 runs, the report's evidence set; `hw3d2-*` = 9 Dec recalibration; `grid-*` = the 7 Dec 32-point grid).
