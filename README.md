# Body IR Generator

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
- **IR generation** via H1 transfer function estimation with Hann windowing and gain limiting
- **Real-time A/B comparison** — seamlessly switch between piezo+IR and mic playback without interruption
- **Blend control** — crossfade between dry piezo and IR-processed signal
- **Draggable playhead** — click or drag the waveform display to seek during playback
- **IR frequency response plot** — visualise the generated IR from 40 Hz to 16 kHz with musically meaningful frequency labels
- **Persistent settings** — device and channel selections are saved between sessions
- **Dark theme** UI

## Requirements

- Python 3.10+
- macOS (tested), should also work on Linux and Windows
- An audio interface with at least 2 input channels

## Installation

```bash
# Clone or download the project
cd BodyIRApp

# Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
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
3. The IR frequency response is displayed in the plot below the transport controls
4. Segments that are clipped or too quiet are automatically excluded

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
├── main.py                  # Application entry point
├── app.py                   # MainWindow — layout, state machine, signal wiring
├── audio_engine.py          # Audio I/O engine (recording, playback, monitoring)
├── ir_processor.py          # IR generation via spectral deconvolution
├── requirements.txt         # Python dependencies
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

Where `Sxy` is the cross-spectral density between piezo and mic signals, and `Sxx` is the auto-spectral density of the piezo signal. This is averaged over up to 8 non-overlapping segments (131072 samples each) with Hann windowing.

A gain cap of +100 dB prevents excessive noise amplification at frequencies where the piezo pickup has minimal energy. The resulting IR is 2048 samples long.

### Dependencies

| Package | Purpose |
|---------|---------|
| PyQt6 | GUI framework |
| numpy | Array processing |
| scipy | FFT, convolution, windowing |
| sounddevice | Audio I/O via PortAudio |
| soundfile | WAV file reading/writing |
| matplotlib | Frequency response plotting |
