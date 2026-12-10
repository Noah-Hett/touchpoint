# Camera labels for taps and swipes

A phone films the board while the Bela records. Afterwards, on the Mac, `camlabel.py` works out
where your fingertip was at each piezo event (taps) or along a swipe, in board millimetres, on
the WAV's clock. These labels are the reference positions for training and testing the locator.

## The plan in one paragraph

You wear a small band of bright green tape on the tapping finger. A phone on a stand, which
doesn't touch the board, films the board at an angle. Once per video you click the four board
corners on one frame, which tells the tool how to turn pixels into millimetres. Nothing is stuck
on the board. Every tap makes a click that the phone's microphone hears, so the tool lines up
the video's sound with the piezo events (same detector as the lab book: 60 Hz–1 kHz, ≥ 20 mV)
and gets the time offset and clock drift between phone and Bela. For each piezo event it finds
the frame where your fingertip touched and reads the band's position. A piezo event with no
click in the video is flagged `no_video_tap`; these are likely shared bursts (hand near the
wiring), not taps.

## Live mode (see the accuracy while you tap)

Board frame (same as the main grid, lab book §16): origin at the board centre, +x to the right, +y towards the top edge (the disc 1 / disc 2 side). The 6 × 6 grid's points sit at −125 … +125 mm; its corner points are the disc centres.

Uses the iPhone as a webcam (Continuity Camera: iPhone near the Mac, same Apple ID, phone locked in
landscape on its stand), or any webcam. Taps are heard on the iPhone's microphone.

```bash
python3 tools/camlabel/live.py --list
python3 tools/camlabel/live.py --camera 1
```
The first time, macOS asks to let the terminal use the camera and microphone: allow both, then run it
again. In the window:
1. Click the centres of the 4 discs in the order shown (red text): disc 1 (top-left), disc 2 (top-right), bottom-right, bottom-left. A right-click undoes. Press Enter.
2. Click the green band 1–6 times, then press Enter.
3. Tap the ringed point (cyan ring and name, "Next: A2"). Each tap is assigned to that point and locked in;
   the ring moves on: A2–A5, B1–B6, … E1–E6, F2–F5 (32 points; the disc corners A1, A6, F1, F6 are skipped).
   Dots: green within 5 mm of their point, orange within 12.5 mm, red further, grey for "off target" (more than 25 mm from the ringed point, e.g. a re-tap of the
   previous point: not assigned) or "no dip" (a click
   while the finger wasn't coming down, such as a knock or talking: not assigned, so tap the point again).
   After F5 the round locks: more taps are logged as `after_round` and never scored, until `x`.
   The top lines show the live fingertip position, progress, the bias, the raw and bias-corrected RMS, and PASS.
   `--points B2,B5,C3 --repeat 3` runs a guided round over chosen points only (each tapped 3 times).
   `--free` turns the guidance off (each tap is scored against its nearest grid mark).

**Key presses never count as taps.** The keyboard's own click is loud enough to trigger the microphone, so
any click from 0.4 s before to 0.4 s after a key press is dropped.

**Slow camera start.** The iPhone over Continuity Camera can fail its first reads or take a few seconds to
send the first frame. Live mode waits up to 10 s for the first frame, and after that stops only when no frame
has arrived for 5 s. If it gives up, it says why (no frame at all, or the stream stalled).

Keys: `z` undo the last tap (the ring goes back one point); `b` apply the current bias as a correction, then
`x` start a new round; `r` redo the disc-centre clicks; `c` re-pick the band colour; `k` mask an area, `u` remove
masks; `+`/`-` microphone sensitivity; `q` quit. The setup is kept in `live.camsetup.json` (delete or rename it
to start from scratch), and every tap goes to `live-taps-<time>.csv` with its point name (`point` column).

**As reference positions.** If the Bela records at the same time, attach the live labels to the piezo events:
```bash
python3 tools/camlabel/camlabel.py livelog live-taps-20261207-200000.csv recordings/piezo-20261207-200000.wav
```
This finds the piezo events exactly as the lab book's `grid_taps()` does (≥ 20 mV in 60 Hz–1 kHz on any channel,
next event ≥ 0.3 s later; slow 1–10 Hz bursts flagged `burst`), matches the camera taps to them (same sync as
for video), and writes `recordings/labels-piezo-<stamp>.csv` next to the WAV: one row per piezo event with
`wav, t_peak_s, x_mm, y_mm, conf, match_resid_ms, matched, burst, peak_mV_ch1..4, tool`, positions in the
top-left board frame (discs at 35 / 285 mm, y down). Unmatched events are kept with `matched = 0`.
It prints PASS when ≥ 90 % of camera taps matched with residual RMS ≤ 10 ms and no ambiguity.
For free tapping use `live.py --free` and leave about 1 s between taps. No video file is needed.
Unlike the offline mode, live mode keeps no video, so a label can't be rechecked later. For runs used as
evidence, also film them on another device, or use the offline mode.

## One-time setup (≈10 min)

1. **Install OpenCV** on the Mac (ffmpeg is already installed):
   ```bash
   pip3 install opencv-python sounddevice
   ```
2. **Finger band.** Wrap a ~1 cm strip of bright **green** tape round the tapping finger, just
   behind the fingertip. Keep it off the pad: the pad touches the board, not the tape. Use the
   same finger and the same way of tapping in every run. Keep other green things out of view.
3. **Phone position.**
   - On a stand or a pile of books on the table or floor, **not touching the board, breadboard or cables**.
   - On the **far side of the board from you**, looking back at your fingertip from about
     50–70 cm away and 40–60 cm up, about 45° down. Your hand is then behind your finger, not
     between the camera and the band.
   - Landscape, with **all four board corners in frame** and the board filling most of it.
4. **Camera settings.** Video at **1080p, 60 fps**: a fingertip is on the board for only
   30–80 ms, so 60 fps gives 2–5 frames of contact against 1–2 at 30 fps. Before recording,
   tap and hold on the board to lock focus and exposure (AE/AF lock on iPhone). Turn off
   Action mode and Cinematic mode. Even lighting, with no hard shadow over the board.
5. **Don't move the phone** during a session. If it moves, redo `setup` for the next video.

## Recording a run

1. Start the piezo recording as usual. The Bela side doesn't change.
2. Start the video.
3. **Sync pattern:** tap the board centre three times with uneven gaps:
   *tap … tap ……… tap* (roughly 0.4 s, then 0.7 s). Gaps must be over 0.3 s, or the piezo
   detector merges the taps.
4. Do the run (taps or swipes).
5. Do the sync pattern again (this gives the clock drift).
6. Stop the video, then stop the piezo recording. The video should start after the WAV and end
   before it.
7. AirDrop the video to the Mac. Save it in `recordings/camera/` with the WAV's name, for example
   `recordings/camera/piezo-20261207-153000.mov` next to `recordings/piezo-20261207-153000.wav`.
   `recordings/` isn't in git, so keep a copy.

Talking is fine. The tool ignores clicks that don't line up with a piezo event. A regular
metronome-like rhythm is not fine: the tool then can't tell which tap is which, and warns
`AMBIGUOUS`. The uneven sync pattern and the pauses between grid points prevent that.

For **swipes**, do the sync pattern before and after, and keep the finger on the board for the
whole swipe. Swipe contact is taken from the piezo signal (friction keeps the tap band above
8 mV, `--contact-mv`).

## Labelling (on the Mac)

```bash
cd recordings/camera
python3 ../../tools/camlabel/camlabel.py setup piezo-20261207-153000.mov
```
A frame opens. Click four reference points **in the order the title says**, then click 3–6
times on the green band and press Enter. Two choices of reference points:
- `--ref discs` (default): the **centres of the four discs** (±125 mm; the corners A1, A6, F6, F1 of the 6 × 6 grid). Recommended, because they're easy to see and hit.
- `--ref corners`: the four **board corners** (±160 mm).
- `--ref marks`: marks at ±100 mm (only if you drew them).

Point 1 is top-left (disc 1), then top-right (disc 2), bottom-right, bottom-left, where top is the disc 1 / disc 2 edge.
Clicking the band matters on real video: it sets the colour range for your tape and lighting.
Enter. This writes `….mov.camsetup.json`. Check it:
```bash
python3 ../../tools/camlabel/camlabel.py overlay piezo-20261207-153000.mov
```
Open `….overlay.png`: the red outline must sit on the board edge and the yellow crosses on the
grid marks. If they don't, redo `setup`; you can zoom in the window before clicking.

```bash
python3 ../../tools/camlabel/camlabel.py taps piezo-20261207-153000.mov ../piezo-20261207-153000.wav
python3 ../../tools/camlabel/camlabel.py swipes piezo-20261207-153000.mov ../piezo-20261207-153000.wav
```
Taps writes `….mov.taps.csv` with one row per piezo event:

| column | meaning |
|---|---|
| `t` | event time in the WAV (s): the band-passed peak, as in the lab book |
| `x_mm`, `y_mm` | fingertip position on the board (mm, origin at the centre) |
| `confidence` | 0–1: share of contact frames where the band was found × penalty for movement |
| `flag` | `ok`; `no_video_tap` (no click heard: likely a shared burst, not a tap); `no_tip` (band not seen) |
| `peak_mv`, `peak_ch0_mv`… | event peak, overall and per channel |
| `t_video`, `sync_resid_ms` | contact time in the video, and how far the event sits from the sync fit |

The sync line it prints must show a residual RMS ≤ 10 ms and no `AMBIGUOUS`.

Swipes writes `….mov.swipes.csv`: `t` (WAV clock), `x_mm`, `y_mm`, `in_contact` and the band
area for every frame where the band is visible.

## Validation protocol (do this before using any label as evidence)

**Test.** Do the labels land on points whose positions we know?

**Protocol (one recording, ≈2 min).** Camera set up as above. Sync pattern, then **3 firm taps
on each of the 32 grid points** (the main 6 × 6 grid at 50 mm without the 4 disc corners), row A to F,
with the finger pad centred on the mark and a short pause between marks. Sync pattern again.
Then:
```bash
python3 ../../tools/camlabel/camlabel.py taps VAL.mov ../VAL.wav
python3 ../../tools/camlabel/camlabel.py validate VAL.mov.taps.csv --grid 6x6:50
```
Each label is compared with its nearest grid mark. The band sits a few mm above the finger
pad, so labels have a constant offset (bias). It is measured on half of the marks (a
checkerboard) and removed from the other half, then the other way round. The bias is never
fitted to the taps it is scored on.

**Pass criterion (fixed now, before any data):**
- bias-corrected RMS error **≤ 5 mm** and largest error **≤ 12.5 mm**;
- **≥ 95 %** of the taps heard in the video labelled `ok` with confidence ≥ 0.5;
- sync residual RMS **≤ 10 ms**, no `AMBIGUOUS` warning.

On a pass, `validate` prints `--bias dx,dy`. Add it to every `taps`/`swipes` command for videos
taken with that camera position and finger band. Add the run to the lab book with
`python3 labbook/make_figures.py camera recordings/camera/VAL.mov.taps.csv:6x6:50`.

**Why 5 mm.** The locator's best measured accuracy is 5–8.5 mm RMS (lab book §11). Truth with
5 mm RMS error adds to the locator's error in quadrature (8.5 mm locator → ≈ 9.9 mm measured),
so it is the loosest truth worth using. A finger pad is itself about 10 mm across.

**If it fails.** Look at the overlay first (corner clicks). Then look at whether the error
depends on the row: the band height projects differently near and far. Possible fixes, one at a
time: a narrower band nearer the tip, a steeper camera angle, or 60 fps if it was 30.

**Every grid run doubles as a check.** When you tap known grid marks on camera, run `validate`
on that run too. Re-validate after moving the camera or changing the band.

## Files

| file | what |
|---|---|
| `camlabel.py` | the tool (setup, overlay, taps, swipes, validate) |
| `live.py` | live mode: camera + microphone, on-screen accuracy, tap log |
| `synth.py` | makes a synthetic video, audio and 4-channel WAV with known truth |
| `test_camlabel.py` | tests: `python3 -m unittest tools/camlabel/test_camlabel.py -v` (≈40 s) |

Known limits: the WAV-clock time of video frames is about 5 ms late, because sync uses the
piezo peak, which lags contact (half a millimetre at 100 mm/s swipes). Lens distortion is
ignored (small on phone main cameras; the validation covers it). The bias varies a little
across the board: on synthetic data it is 3 mm on the near row and 5 mm on the far row.
