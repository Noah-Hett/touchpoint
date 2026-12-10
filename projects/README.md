# Bela projects

Code that runs **on the Bela board** (C++, compiled on the board by `../bela.sh`). Each folder is one program. Run options (block size, number of analog channels) are in its `settings.json`.

| Project | What it does | Used in lab book |
|---|---|---|
| [`tap-locator-2d/`](tap-locator-2d) | **The final system.** Detects taps on four discs and locates them in 2D (shortlist + template matching), shows them in the Bela's browser GUI, and sends each tap to the ESP32-C3 if one is plugged in | §16 (12g onwards), decisions 34, 48, 52 |
| [`piezo-recorder/`](piezo-recorder) | Records 1–4 inputs to a WAV on the board (no file I/O in the audio thread). Every experiment's raw data came from this | all stages |
| [`tap-locator/`](tap-locator) | Earlier 1D locator: two discs on a line (first proof of concept) | §11–§12 |
| [`active-sense/`](active-sense) | Experiment: drive one disc with a sweep and listen on another to sense a resting touch. Tested, not used in the final design | §13 |
| [`serial-link/`](serial-link) | Bench test for the wireless link: sends fake taps to the ESP32-C3 at 5 Hz | §16 L2 |

## Inside `tap-locator-2d`

| File | Role |
|---|---|
| `render.cpp` | Bela entry point: reads the four analog inputs, runs detection in the audio thread, hands each tap to a background task that locates it and sends it on |
| `locator2d.h` | The whole algorithm (filters, detector, features, shortlist, template matching). Header-only, so the same code is built on a laptop by `tools/locator2d_tool.cpp` to test it offline |
| `sketch.js` | Browser display served by the Bela at http://192.168.7.2/gui |
| `templates.bin` | Calibration: 1119 camera-labelled taps (four-channel windows + positions) |
| `templates-feat.bin` | Feature vector of each template, used for the shortlist |
| `krr.bin` | A learned model (kernel ridge regression) that was tested and kept as an option (`kUseKRR`); not the live method |

Run it with `./bela.sh run tap-locator-2d 60` from the repository root.
