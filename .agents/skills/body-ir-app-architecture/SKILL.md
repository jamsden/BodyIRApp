---
name: body-ir-app-architecture
description: Guides development of the Body IR Generator app. Covers project structure, state machine, signal wiring between modules, and conventions for adding new features to this PyQt6 audio application.
---

# Body IR App Architecture

Use this skill when making changes to the Body IR Generator application. It describes the project structure, state machine, and conventions you must follow.

## Project Structure

```
BodyIRApp/
├── main.py                  # Entry point — creates QApplication and MainWindow
├── app.py                   # MainWindow — layout, state machine, signal wiring
├── audio_engine.py          # Audio I/O via sounddevice (recording, playback, monitoring)
├── ir_processor.py          # IR generation via spectral deconvolution (H1 estimator)
├── requirements.txt         # Python deps: PyQt6, numpy, scipy, sounddevice, soundfile, matplotlib
└── widgets/
    ├── __init__.py
    ├── device_selector.py   # Device/channel selection combo boxes with QSettings persistence
    ├── waveform_widget.py   # Custom QPainter waveform display with scroll + static modes
    ├── level_meter.py       # Vertical dB peak/RMS meter with clip indicator
    ├── transport_bar.py     # Transport controls, duration spinner, blend slider
    └── ir_plot_widget.py    # Matplotlib-embedded frequency response plot
```

## Module Responsibilities

| Module | Responsibility | Owns |
|--------|---------------|------|
| `app.py` (MainWindow) | Layout assembly, state machine, signal wiring, normalization | All application state (`_recording_data`, `_ir`, `_convolved`, `_blend`, `_state`) |
| `audio_engine.py` | Audio I/O via PortAudio/sounddevice | Stream lifecycle, device config, thread-safe chunk queuing |
| `ir_processor.py` | DSP algorithms | IR generation (H1 estimator), convolution, WAV save |
| `widgets/` | UI components | Their own display state; communicate via pyqtSignals only |

## State Machine

The app has 5 states managed by `MainWindow._set_state(state)`:

```
idle → recording → recorded → generating → ir_ready
                                              ↓
                                           playing
```

- **idle**: No recording loaded. Can record or load a file.
- **recording**: Actively recording. Waveforms scroll, meters update.
- **recorded**: Recording available. Can generate IR, play mic, save, or re-record.
- **generating**: IR computation running in background QThread.
- **ir_ready**: IR available. Can play piezo+IR, play mic, save IR, or re-record.
- **playing**: Audio playing back. Can switch sources (piezo+IR ↔ mic) without stopping.

State transitions disable/enable buttons via `TransportBar.set_state(state)`.

## Signal Wiring Pattern

All inter-module communication uses Qt signals. Never call methods across module boundaries directly except for configuration setters.

```
DeviceSelector  ──signals──►  AudioEngine (set_input_device, set_sample_rate, etc.)
TransportBar    ──signals──►  MainWindow  (record_clicked, generate_ir_clicked, etc.)
AudioEngine     ──signals──►  MainWindow  (chunk_ready, recording_finished, etc.)
WaveformWidget  ──signals──►  MainWindow  (playhead_dragged)
MainWindow      ──calls───►  Widgets     (set_audio, set_playhead, set_state, etc.)
```

**Key rule**: Widgets emit signals for user actions. MainWindow handles logic and pushes updates back to widgets via method calls.

## Audio Thread Safety

Audio callbacks run in the PortAudio thread. They must not:
- Touch Qt objects
- Allocate memory or do heavy computation
- Block

Pattern used throughout:
1. Audio callback puts data into a `queue.Queue`
2. A `QTimer` polls the queue on the main thread (30-50ms interval)
3. Main thread emits signals to update UI

## Adding a New Feature — Checklist

1. **New widget?** → Add to `widgets/`, subclass `QWidget`, use `QPainter` for custom rendering
2. **New signal?** → Define on the emitting widget/engine, connect in `MainWindow._connect_signals()`
3. **Affects state?** → Update `MainWindow._set_state()` and `TransportBar.set_state()`
4. **Persistent setting?** → Add to `DeviceSelector.save_settings()` / `restore_settings()` using `QSettings("BodyIRApp", "BodyIRApp")`
5. **Long computation?** → Run in a `QThread` (see `IRWorker` pattern in `ir_processor.py`)
6. **Audio I/O change?** → Modify `AudioEngine`, emit results via signals

## Normalization Convention

Audio is normalized to **-12 dB peak** before processing:
```python
def _normalize_to_db(audio, target_db=-12.0):
    peak = np.max(np.abs(audio))
    if peak < 1e-10:
        return audio.copy()
    target_linear = 10.0 ** (target_db / 20.0)
    return audio * (target_linear / peak)
```

This is applied:
- Before IR generation (both piezo and mic channels)
- Before playback (piezo, convolved, and mic independently)

## Playback Source Switching

During playback, audio sources can be hot-swapped without interrupting the stream:
- `AudioEngine.switch_playback_source(audio)` replaces the buffer at the current position
- Used for A/B comparison (piezo+IR ↔ mic) and blend knob changes
- The blend produces: `(1 - blend) * dry_piezo + blend * convolved`

## Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| PyQt6 | >=6.5 | GUI framework |
| numpy | >=1.24 | Array processing |
| scipy | >=1.10 | FFT, convolution, windowing |
| sounddevice | >=0.4.6 | Audio I/O via PortAudio |
| soundfile | >=0.12 | WAV file reading/writing |
| matplotlib | >=3.7 | Frequency response plotting |
