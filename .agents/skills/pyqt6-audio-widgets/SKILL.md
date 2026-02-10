---
name: pyqt6-audio-widgets
description: Guidelines for creating and modifying custom PyQt6 widgets in the Body IR Generator app. Covers QPainter rendering, signal patterns, waveform display, level meters, and matplotlib embedding.
---

# PyQt6 Audio Widget Development

Use this skill when creating or modifying widgets in the `widgets/` directory. All widgets follow consistent patterns for rendering, theming, and communication.

## Widget Conventions

### Base Pattern

Every widget in this project:
- Subclasses `QWidget`
- Uses custom `QPainter` rendering in `paintEvent()` (not QSS/stylesheets for visual elements)
- Emits `pyqtSignal`s for user interactions — never calls parent methods directly
- Receives data updates via public methods called by `MainWindow`
- Uses the dark color palette (see Dark Theme section)

### Minimal Widget Template

```python
"""Description of what this widget displays."""

import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QFont, QPen
from PyQt6.QtWidgets import QWidget


class MyWidget(QWidget):
    """One-line description."""

    # Signals for user interactions
    value_changed = pyqtSignal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._data = None
        self.setMinimumHeight(100)
        self.setMinimumWidth(200)

    def set_data(self, data):
        """Public method called by MainWindow to push data."""
        self._data = data
        self.update()  # triggers repaint

    def clear(self):
        """Reset display state."""
        self._data = None
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        w = self.width()
        h = self.height()

        # Background
        p.fillRect(0, 0, w, h, QColor(25, 25, 30))

        # ... custom rendering ...

        p.end()
```

## Existing Widget Reference

### WaveformWidget (`widgets/waveform_widget.py`)

Two display modes:
- **Scroll mode** (recording): Rolling buffer of recent audio, `append_chunk(chunk)` called per audio chunk
- **Static mode** (post-recording): Full waveform shown, `set_audio(audio, sr)` called once

Key techniques:
- **Downsampling**: Min/max per pixel column for efficient waveform rendering at any zoom
- **Playhead**: Vertical white line at fractional position, drawn in static mode only
- **Mouse interaction**: Click/drag emits `playhead_dragged(float)` signal for seeking
- **Clip detection**: Red border when any sample >= 0.999

```python
def _downsample(self, data, width):
    """Downsample to min/max per pixel — key pattern for waveform rendering."""
    bucket_size = max(1, n // width)
    trimmed = data[:bucket_size * width]
    reshaped = trimmed.reshape(width, bucket_size)
    return reshaped.min(axis=1), reshaped.max(axis=1)
```

### LevelMeter (`widgets/level_meter.py`)

- Fixed width (32px), vertical bar
- dB scale: -60 dB to 0 dB
- Color gradient: green (< -12 dB), yellow (-12 to -3 dB), red (> -3 dB)
- Peak hold indicator (white line, 1.5s hold time)
- Clip indicator (red block at top)
- Renders per-scanline for the gradient effect

### IRPlotWidget (`widgets/ir_plot_widget.py`)

- Embeds matplotlib in Qt via `FigureCanvasQTAgg`
- Semilog X axis (frequency), linear Y axis (dB)
- Musical frequency labels: 50, 100, 200, 500, 1k, 2k, 5k, 10k Hz
- Dark themed via matplotlib figure/axes properties (not QSS)
- Call `plot_frequency_response(freq_x, freq_y)` to update
- Call `clear()` to reset

### TransportBar (`widgets/transport_bar.py`)

- Uses standard Qt widgets (QPushButton, QSpinBox, QSlider, QLabel)
- Styled via QSS from MainWindow's stylesheet
- `set_state(state)` enables/disables buttons based on app state
- Emits one signal per button click — no logic in the transport bar itself

### DeviceSelector (`widgets/device_selector.py`)

- Combo boxes for input/output device, channel assignments, sample rate
- Queries devices via `AudioEngine.get_input_devices()` / `get_output_devices()`
- Persists selections via `QSettings("BodyIRApp", "BodyIRApp")`
- Uses `blockSignals(True/False)` during programmatic updates to prevent signal cascades

## Dark Theme Color Palette

Use these colors consistently across all widgets:

| Element | Color | Hex |
|---------|-------|-----|
| Widget background | Near-black | `#19191e` / `QColor(25, 25, 30)` |
| Panel background | Dark gray | `#1e1e22` |
| Center/grid lines | Subtle gray | `QColor(60, 60, 70)` |
| Primary waveform | Cyan | `#00b4ff` / `QColor(0, 180, 255)` |
| Secondary waveform | Green | `QColor(0, 220, 100)` |
| Text labels | Light gray | `QColor(200, 200, 200)` |
| Secondary text | Medium gray | `QColor(120, 120, 130)` |
| Meter green | Safe level | `QColor(0, 200, 0)` |
| Meter yellow | Caution | `QColor(255, 200, 0)` |
| Meter red | Hot/clip | `QColor(255, 0, 0)` |
| Playhead | White | `QColor(255, 255, 255)` |
| Plot line | Cyan | `#00ccff` |

## Performance Guidelines

- `paintEvent()` is called frequently during recording/playback — keep it fast
- Pre-compute expensive operations (downsampling, dB conversion) in data update methods when possible
- Use `self.update()` (deferred) not `self.repaint()` (immediate)
- For waveforms: downsample to widget pixel width, never render every sample
- Avoid allocations in `paintEvent()` — reuse arrays where practical

## Adding a New Widget

1. Create `widgets/my_widget.py` following the template above
2. Import and instantiate in `MainWindow._build_ui()`
3. Connect any signals in `MainWindow._connect_signals()`
4. If it needs state-dependent behavior, add cases to `set_state()`
5. Use `QColor` constants from the palette above
