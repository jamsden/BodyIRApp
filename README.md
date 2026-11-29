# Body IR Generator

[![Tests](https://github.com/jamsden/BodyIRApp/actions/workflows/tests.yml/badge.svg?branch=develop)](https://github.com/jamsden/BodyIRApp/actions/workflows/tests.yml)
[![Release](https://github.com/jamsden/BodyIRApp/actions/workflows/release.yml/badge.svg)](https://github.com/jamsden/BodyIRApp/actions/workflows/release.yml)

> **📋 Issue board:** <https://github.com/users/jamsden/projects/1/views/2>: features, defects and enhancements, and their status (New → In Progress → To Validate → Done).

A desktop application for generating body impulse responses (IRs) from acoustic instruments. It records simultaneously from a piezo pickup and a reference microphone, then uses spectral deconvolution to compute an IR that captures the instrument body's acoustic character. The resulting IR can be applied to the piezo signal to make it sound closer to a mic'd acoustic tone.

![BodyIRApp](image.png)

## How It Works

1. **Connect** a piezo pickup and a reference microphone to your audio interface
2. **Record** yourself playing the instrument — both signals are captured simultaneously
3. **Generate IR** — the app performs spectral deconvolution (H1 transfer function estimation) across multiple averaged segments to compute a body impulse response
4. **Compare** — play back the piezo+IR signal and the original mic recording to evaluate the result, with a blend knob to mix between dry piezo and IR-processed signal
5. **Save** — export the IR as a WAV file for use in convolution plugins or hardware

## Features

- **Dual-channel recording** with independent input channel selection for piezo and mic
- **Armed metering** — level meters display live input levels before recording starts
- **Configurable I/O** — select input/output devices, channels, and sample rate
- **IR generation** via Welch-averaged H1 transfer function estimation with coherence-based regularisation
- **Smoothing and phase options** — fractional-octave smoothing (1/12, 1/6, 1/3 octave) and measured or minimum phase, regenerated instantly for A/B comparison
- **Real-time A/B comparison** — seamlessly switch between piezo+IR and mic playback without interruption
- **Blend control** — crossfade between dry piezo and IR-processed signal
- **Draggable playhead** — click or drag the waveform display to seek during playback
- **IR frequency response plot** — visualise the generated IR from 40 Hz to 16 kHz with musically meaningful frequency labels, with piezo/mic coherence shaded behind it
- **Persistent settings** — device and channel selections are saved between sessions
- **Dark theme** UI

## Requirements

- macOS 14+ on Apple Silicon, or Windows 10/11 (64-bit). Automated tests run on both on every push; hands-on Windows audio testing is tracked in [#22](https://github.com/jamsden/BodyIRApp/issues/22)
- An audio interface with at least 2 input channels
- To run from source: Python 3.13+ (developed on 3.15)

## Download

Ready-to-run apps are attached to each [GitHub Release](https://github.com/jamsden/BodyIRApp/releases):

| Platform | File | Install |
|---|---|---|
| macOS (Apple Silicon) | `BodyIRApp-<version>-macos-arm64.dmg` | Open the `.dmg` and drag **BodyIRApp** to **Applications** |
| Windows (64-bit) | `BodyIRApp-<version>-windows-x64.zip` | Unzip anywhere and run `BodyIRApp\BodyIRApp.exe` |

**First launch:**
- The builds are not yet code-signed ([#23](https://github.com/jamsden/BodyIRApp/issues/23)), so the system will warn you once:
  - **macOS:** if the app "can't be opened" or "is damaged", open **System Settings → Privacy & Security**, scroll to the message about BodyIRApp and click **Open Anyway**.
  - **Windows:** on "Windows protected your PC", click **More info → Run anyway**.
- **macOS** asks for **microphone** access the first time; allow it, or the app can't record.
- The first launch takes about 20 seconds before the window appears while the plotting library indexes your fonts; later launches take a couple of seconds.
- To check an installation, run the built-in self-test from a terminal; it should print `self-test passed`:
  - macOS: `/Applications/BodyIRApp.app/Contents/MacOS/BodyIRApp --self-test`
  - Windows (PowerShell): `Start-Process .\BodyIRApp\BodyIRApp.exe --self-test -Wait -PassThru` (exit code 0 = passed; details of a failure are in `%TEMP%\BodyIRApp-selftest.log`)

## Installation from source

```bash
# Clone or download the project
cd BodyIRApp

# Create and activate a virtual environment (e.g. with Homebrew's python3.15)
python3.15 -m venv venv
source venv/bin/activate

# Install the exact tested versions (recommended)...
pip install -r requirements-lock.txt
# ...or the latest compatible versions
pip install -r requirements.txt
```

## Running

```bash
source venv/bin/activate
python main.py
```

## Usage

### Recording

1. Select your audio **input device** and assign the **Piezo** and **Mic** input channels
2. Select your audio **output device** and assign the **Left** and **Right** output channels
3. Set the desired **sample rate** and **recording duration**
4. Verify levels on the meters — they are active before recording starts
5. Click **Record** and play your instrument steadily for the full duration
6. Recording stops automatically after the set duration, or click **Stop** to end early

### Generating an IR

1. After recording (or loading a saved recording), click **Generate IR**
2. The app normalises both channels to -12 dB, then analyses multiple segments using spectral deconvolution
3. The IR frequency response is displayed in the plot below the transport controls. The grey shading is the piezo/mic **coherence** (0–1): where it is low the mic contains sound the piezo didn't capture, and the response there is less reliable
4. Segments that are clipped or too quiet are automatically excluded
5. Choose **Smoothing** and **Phase** to taste — changing either regenerates the IR immediately:
   - **Phase: Measured** keeps the recorded timing, including response that reaches the mic slightly before the piezo. The IR has 128 samples (2.7 ms at 48 kHz) of built-in latency; the app's Dry/IR blend compensates for it, but if you blend the saved IR with dry signal elsewhere, delay the dry signal by the same amount
   - **Phase: Minimum** gives a causal IR with zero latency and the same magnitude response
   - **Smoothing** averages the magnitude over 1/12–1/3 octave, removing detail that reflects the notes played rather than the body. Any smoothing produces a minimum-phase IR

### Playback and Comparison

- **Play Piezo+IR** — plays the piezo signal convolved with the generated IR
- **Play Mic** — plays the original microphone recording for comparison
- Switch between the two during playback for seamless A/B comparison
- Use the **Dry/IR blend slider** to mix between the raw piezo and the IR-processed signal
- Click or drag the **waveform display** to seek to any position

### Saving

- **Save Recording** — exports the stereo recording (piezo + mic) as a WAV file
- **Save IR** — exports the impulse response as a WAV file for use in convolution reverb plugins
- **Load Recording** — loads a previously saved stereo recording for re-processing

## Project Structure

```
BodyIRApp/
├── main.py                  # Application entry point (--version, --self-test)
├── version.py               # App version (release tags are v<version>)
├── app.py                   # MainWindow — layout, state machine, signal wiring
├── audio_engine.py          # Audio I/O engine (recording, playback, monitoring)
├── ir_processor.py          # IR generation via spectral deconvolution
├── requirements.txt         # Python dependencies (minimum tested versions)
├── requirements-lock.txt    # Exact tested versions
├── requirements-dev.txt     # + pytest
├── requirements-build.txt   # + PyInstaller (release builds)
├── BodyIRApp.spec           # PyInstaller build definition
├── assets/icon.png          # App icon (generated by packaging_tools/make_icon.py)
├── packaging_tools/         # Build helpers (licence collection, icon)
├── .github/workflows/       # CI tests and release builds
├── tests/                   # Tests (IR processing, widgets, release plumbing)
└── widgets/
    ├── device_selector.py   # Device and channel selection UI
    ├── waveform_widget.py   # Waveform display with playhead
    ├── level_meter.py       # Peak/RMS level meter
    ├── transport_bar.py     # Transport controls and blend slider
    └── ir_plot_widget.py    # IR frequency response plot
```

## Technical Details

### IR Generation Algorithm

The app uses the **H1 transfer function estimator** for spectral deconvolution:

```
H(f) = Sxy(f) / Sxx(f)
```

Where `Sxy` is the cross-spectral density between piezo and mic signals, and `Sxx` is the auto-spectral density of the piezo signal. Both are averaged Welch-style over every usable Hann-windowed segment of 16384 samples with 50% overlap (about 50 segments from a 10 s take), skipping the first second and any segment that clips or is too quiet.

**Regularisation.** The magnitude-squared coherence `γ² = |Sxy|² / (Sxx·Syy)` measures, per frequency, how much of the mic signal is explained by the piezo. Where it is low the estimate is noisy, so each bin is blended toward the spectrum of a short (512-sample) windowed IR: `H = γ²·H + (1−γ²)·H_short`. A +100 dB gain cap remains as a backstop.

**Windowing.** The IR is 2048 samples. With measured phase it starts 128 samples before t = 0 (the mic response typically leads the piezo slightly), fades in over 64 samples and out over 256. With minimum phase (computed from the magnitude via the real cepstrum) it starts at t = 0. Smoothing is coherence-weighted fractional-octave averaging of `|H|²`.

### Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

GitHub Actions runs the tests on macOS and Windows with Python 3.15 (exact versions from `requirements-lock.txt`) and 3.13 (latest compatible versions) on every push to `develop` and `main` and on pull requests.

### Building and releasing

Build locally:

```bash
pip install -r requirements-lock.txt -r requirements-build.txt
pyinstaller --noconfirm BodyIRApp.spec      # dist/BodyIRApp.app or dist/BodyIRApp/BodyIRApp.exe
dist/BodyIRApp.app/Contents/MacOS/BodyIRApp --self-test   # macOS
```

To make a release:
1. Set the new version in `version.py` on `develop`, then merge `develop` into `main`.
2. Tag `main` and push the tag: `git tag v0.1.0 && git push origin v0.1.0`.
3. The **Release** workflow checks the tag matches `version.py`, runs the tests, builds and self-tests both apps, and creates a **draft** GitHub Release with the `.dmg` and `.zip` attached.
4. Review the draft (download, install, try it), edit the notes, and publish.

Pushes to `develop` that change packaging files also run the build and self-test (without creating a release); the built apps can be downloaded from the workflow run.

### Dependencies

| Package | Purpose |
|---------|---------|
| PyQt6 | GUI framework |
| numpy | Array processing |
| scipy | FFT, convolution, windowing |
| sounddevice | Audio I/O via PortAudio |
| soundfile | WAV file reading/writing |
| matplotlib | Frequency response plotting |

## License

Copyright © 2026 Jim Amsden.

Body IR Generator is free software, licensed under the **GNU General Public License v3.0 only** ([LICENSE](LICENSE)). You may use, study, modify and redistribute it; modified versions you distribute must also be GPL-3.0 and include their source. GPL-3.0 is required because the app is built on PyQt6, which is GPL-3.0.

Third-party components and their licences are listed in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
