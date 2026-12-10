# Laptop tools

Code that runs **on a laptop**, not on the Bela: Python 3 (numpy, scipy, matplotlib; camera tools also need `opencv-python` and `sounddevice`) and a C++ build of the Bela locator.

| Path | What it does |
|---|---|
| [`camlabel/`](camlabel) | **Camera ground truth.** Finds the fingertip in phone video at the moment of each tap and writes its board position in mm. `live.py` does it live with an on-screen accuracy readout. `synth.py` + `test_camlabel.py` test it on synthetic video with known truth. See [`camlabel/README.md`](camlabel/README.md) |
| [`locator2d_tool.cpp`](locator2d_tool.cpp) | Builds `projects/tap-locator-2d/locator2d.h` on the laptop: `build` makes `templates.bin` from labelled taps, `test` scores the locator on labelled taps, `dump` exports tap windows for the offline method comparisons |
| [`esp_link/taplink.py`](esp_link/taplink.py) | Receiver for the wireless link (Wi-Fi, BLE or the cloud relay): delivery and latency tests (`test1`, `ping`, `gen`, `listen`, `busy`) and `live`, which draws taps on a board. Logs go to `labbook/esp_link/` |
| [`esp_link/test_cloud.py`](esp_link/test_cloud.py), [`cloud_watch.py`](esp_link/cloud_watch.py) | Cloud relay checks with a fake device and viewer; a viewer that logs arrival times |
| [`tap_locator_ref.py`](tap_locator_ref.py), [`test_locator.cpp`](test_locator.cpp) | Reference and check for the earlier 1D two-disc locator |
| [`active_sense.py`](active_sense.py), [`active_characterise.py`](active_characterise.py) | Analysis for the active-sensing experiment (§13) |
| [`plot_wav.py`](plot_wav.py) | Four-panel plot of one recording: waveform, zoom, spectrogram, spectrum |

Every figure and table in the lab book comes from one script, [`../labbook/make_figures.py`](../labbook/make_figures.py), so every result is computed the same way (lab book §2).
