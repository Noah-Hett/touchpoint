# TouchPoint

**Turning an ordinary table top into a touch surface.** Four piezo discs under a 320 × 320 mm board pick up the vibration of a finger tap. A Bela board works out where the tap landed, and an ESP32-C3 sends each tap over Wi-Fi to a computer or, through a small cloud relay, to a web page anyone can open.

Supporting code and data for the DESE71003 *Sensing and Internet of Things* coursework (Imperial College London, Design Engineering, 2026–27). Author: Noah Hett.

> 🎥 **Presentation video:** [media.noahhh.com/touchpoint/touchpoint.mp4](https://media.noahhh.com/touchpoint/touchpoint.mp4) (≤ 5 min; [backup copy on GitHub](https://github.com/Noah-Hett/touchpoint/releases/download/data-hw3/touchpoint-final.mp4)). A short clip of the live locator is also in [`media/demo.mov`](media/demo.mov).
> 📓 **Full evidence:** [`labbook/README.md`](labbook/README.md), the lab book: every test, recording, figure and design decision in order.

> [!WARNING]
> **Corrections to the presentation video.** Two statements in the video are wrong:
> - **Cloud relay latency:** the round trip through the Cloudflare Worker is **under 100 ms** (median 57 ms over 1000 taps, lab book C1), not the figure stated in the video.
> - **Locator method:** the final detection algorithm is **shortlist + template matching** (decision 48), **not kernel ridge regression**. Kernel ridge was tested and kept as an option, but it was less accurate (88.6 % vs 96.3 % of taps within 20 mm, T44–T45).

---

## Results at a glance

| | |
|---|---|
| **Accuracy** | 96.3 % of free finger taps placed within 20 mm, 13.5 mm RMS, on recording runs the locator had never seen (lab book T45) |
| **Speed** | 30 ms per tap on the Bela (measured) |
| **Camera labels** | Tap positions labelled automatically from a phone camera; the camera itself checked to within 2.4–4.9 mm of known points (TC4, CTRL-1) |
| **Calibration data** | 1119 camera-labelled taps from ten 2-minute runs (hardware 3, 8 Dec) |
| **Wireless** | Wi-Fi UDP delivered 1500/1500 test taps, 3.5 ms median one-way; through the cloud relay 1000/1000, 57 ms median round trip (L1, C1; decisions 36, 51) |
| **Method choice** | Time-difference-of-arrival (the usual approach) fails on this board (57–125 mm) because bending waves are dispersive and reflect off the edges within about 1 ms. Location template matching works, so it is what runs live (T25, T29, decisions 34, 48) |

## How it works

```mermaid
flowchart LR
  T[Finger tap on board] --> P[4 × piezo disc<br/>under the board]
  P --> A[4 × MCP6004 gain stage<br/>×3, 1.6 kHz low-pass]
  A --> B[Bela: 4 analog inputs<br/>44.1 kHz each]
  B --> D[Detect tap<br/>60 Hz–1 kHz band, 50 Hz notch]
  D --> L[Locate tap<br/>shortlist + template matching<br/>vs 1119 calibration taps]
  L --> G[Bela browser display<br/>http://192.168.7.2/gui]
  L --> E[ESP32-C3<br/>USB serial]
  E -->|Wi-Fi UDP| M[taplink.py on a laptop]
  E -->|TLS WebSocket| C[Cloudflare relay] --> W[Board page in any browser<br/>+ demo modes]
  CAM[Phone camera] -. labels true tap positions<br/>for calibration and testing .-> L
```

1. **Sensing.** Each disc feeds its own op-amp stage (schematic S7). Every component value in it was chosen from a measurement: separate references remove crosstalk, the 1 MΩ bias keeps low frequencies, the output filter cuts noise. See the lab book, §0 and the decisions log (§15).
2. **Detection.** Band-pass each channel to the tap band, then trigger when the sum of the four channels' noise-normalised levels crosses a threshold.
3. **Location.** A 30 ms, four-channel window around the tap is compared with every calibration tap that has a similar feature vector (cross-correlations and channel levels). The position is the score-weighted average of the five best matches. A low score is reported as "not sure".
4. **Camera labels.** Instead of tapping a grid by hand, a phone films the board while the user taps freely. `tools/camlabel` finds the fingertip at the moment of each tap and writes its position in mm. This gives large, honest calibration and test sets.
5. **IoT.** The Bela passes each tap (`T,<seq>,<x>,<y>,<score>,<sure>`) to an ESP32-C3. The C3 forwards it over Wi-Fi to a laptop, or to a Cloudflare Worker that relays it to a web page with demo modes (colour picker, home controls, noughts and crosses, drum pad).

## Repository map

| Folder | What is in it | Start with |
|---|---|---|
| [`labbook/`](labbook) | **The lab book** (`README.md`), its figures, schematics, results tables, calibration label files and wireless-link logs | [`labbook/README.md`](labbook/README.md) §0, then §15 decisions log |
| [`labbook/schematics/`](labbook/schematics) | Circuit schematics S1–S7, in the order they were built; S7 is the final four-channel front end; breadboard layout | `s7_four_channel_mcp6004.svg` |
| [`projects/`](projects) | Code that runs **on the Bela** (C++), one folder per program | [`projects/README.md`](projects/README.md) |
| [`esp/`](esp) | **ESP32-C3** firmware (PlatformIO): the Wi-Fi/BLE/cloud bridge | [`esp/src/main.cpp`](esp/src/main.cpp) |
| [`cloud/`](cloud) | **Cloudflare Worker** relay and the public board page with demo modes | [`cloud/src/worker.js`](cloud/src/worker.js), [`cloud/public/index.html`](cloud/public/index.html) |
| [`tools/`](tools) | Code that runs **on a laptop** (Python/C++): camera labelling, locator reference and test tools, wireless-link receiver and tests | [`tools/README.md`](tools/README.md) |
| [`recordings/`](recordings) | Data: camera tap labels and live-check logs (CSV), camera setups (JSON). Raw WAVs for the evidence set are in the [data-hw3 release](https://github.com/Noah-Hett/touchpoint/releases/tag/data-hw3) | [`recordings/README.md`](recordings/README.md) |
| [`cad/`](cad) | 3D-printed electronics case: `case-base.stl`, `case-lid-a.stl`, `case-lid-b.stl` (GitHub shows STLs in 3D in the browser) | `case-base.stl` |
| [`media/`](media) | Short clip of the live locator (the full presentation video is linked at the top) | `demo.mov` |
| `bela.sh` | Helper that pushes, builds, runs and fetches Bela projects over USB | `./bela.sh` with no arguments prints usage |

### Reading the lab book

The lab book is long (about 2,400 lines) because it records everything, including what went wrong. It is ordered by date, not by topic. To find things:

- **§0 Current design at a glance**: the final system. Each value comes with the section that justifies it.
- **§15 Decisions log**: every design decision (1–53), with its evidence and the alternatives rejected.
- **§16**: the four-disc work (7–10 Dec): grid and camera calibration, method comparisons (T25–T45), the live locator, the wireless link (L1–L5) and the cloud relay (C1–C4).
- **Appendix A**: every recording, and whether it is valid evidence or only shows a fault.
- **Appendix C**: mistakes and corrected interpretations, kept rather than silently rewritten.
- Test IDs (T*n*, L*n*, C*n*, M*n*, CTRL-*n*, CHK-*n*) and decision numbers are searchable.

## Hardware

| Part | Notes |
|---|---|
| Bela Rev C (BeagleBone Black + Bela cape) | Image v0.3.8g; 4 analog inputs at 44.1 kHz |
| 4 × PUI Audio AB2065B piezo benders | 20 mm, bonded under the board at the corners of a 250 mm square |
| 6 mm MDF board, 320 × 320 mm | On four felt feet |
| MCP6004 quad rail-to-rail op-amp | 3.3 V from the Bela; one section per disc (schematic S7) |
| Resistors, 100 nF / 10 nF capacitors, breadboard, screw terminals | Values in S7 |
| ESP32-C3 Super Mini | On the BeagleBone's USB-A port |
| Phone camera | Camera labels only; not needed to use the system |
| 3D-printed electronics case | Base and two lids, STLs in [`cad/`](cad) |

## Reproducing the work

**Run the live system** (Bela connected over USB at 192.168.7.2, ssh alias `bela`):

```bash
./bela.sh run tap-locator-2d 60     # build on the board and run for 60 s; open http://192.168.7.2/gui
```

**ESP32-C3 bridge** (copy `esp/include/secrets.example.h` to `secrets.h` and fill in your Wi-Fi details):

```bash
cd esp && pio run -e c3-wifi -t upload
python3 tools/esp_link/taplink.py --radio wifi live     # taps drawn on a board on the laptop
```

**Cloud relay** (needs a Cloudflare account; secrets are set with Wrangler, never stored in git):

```bash
cd cloud && npm install && npx wrangler deploy
```

**Rebuild the calibration templates** from the camera-labelled taps (needs the matching WAVs):

```bash
clang++ -std=c++11 -O2 tools/locator2d_tool.cpp -o /tmp/l2d
/tmp/l2d build projects/tap-locator-2d/templates.bin labbook/calibration/hw3-*.csv
```

**Regenerate every figure and table** in the lab book (Python 3 with numpy, scipy, matplotlib; needs the WAVs in `recordings/`):

```bash
python3 labbook/make_figures.py
```

Tests that run without hardware or recordings: `python3 tools/camlabel/test_camlabel.py` (camera labelling on synthetic video with known truth) and `python3 -m pytest tools/esp_link/test_taplink.py`.

## About the data

- **Included:** all camera tap labels, live-check logs and camera setups (`recordings/`); calibration label sets (`labbook/calibration/`); wireless-link test logs (`labbook/esp_link/`); the deployed calibration templates (`projects/tap-locator-2d/*.bin`); every figure and table generated from the raw data (`labbook/figures/`, `labbook/tables.md`).
- **Raw recordings:** the ten 8 Dec hardware 3 runs behind the reported accuracy (T40–T45) are attached to the [**data-hw3 release**](https://github.com/Noah-Hett/touchpoint/releases/tag/data-hw3) (800 MB, 4-channel 32-bit float WAV, 44.1 kHz). Download them into `recordings/`, where `make_figures.py` and `locator2d_tool` read them from. The other WAVs (about 2.7 GB, earlier stages and the 9–10 Dec checks) are listed by name in lab book Appendix A and are available on request.
- No personal data is recorded. The camera footage used for labelling shows only the board and a hand, and is not published; only the derived tap coordinates are.

## Use of generative AI

Throughout the project I used llm harnesses, setting up claude code as a development environment for Bela programming. It was used to create device code, and write scripts to generate figures and analysis, as well as compile latex, edit video for submission and assemble electronic components in CAD.

This claude connected environment was also used to keep a 'lab-book' of the project's development, recording tests and decisions as they were made.

Claude llm was also used to scaffold the final report, though all text is reviewed and rewritten, though proofread by AI before submission.
