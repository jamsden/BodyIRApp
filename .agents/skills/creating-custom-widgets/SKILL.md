---
name: creating-custom-widgets
description: Use when creating a new custom-painted widget for the Body IR Generator app - guides the full process from QPainter rendering through signal wiring and layout integration
---

# Creating Custom Widgets

## Overview

Custom widgets in this app use QPainter for rendering, not QSS. Follow this process to create widgets that match the existing visual style and integrate correctly with the state machine.

**Core principle:** Widget emits signals, MainWindow handles logic, MainWindow pushes data back.

## Process

### Step 1: Define the Widget Contract

Before writing code, answer:
1. **What data does it display?** (waveform, level, frequency, etc.)
2. **What user interactions does it support?** (click, drag, hover)
3. **What signals does it emit?** (one per interaction type)
4. **What public methods does it expose?** (one per data update type)

### Step 2: Create the Widget File

Create `widgets/my_widget.py`:

```python
"""One-line description of what this widget displays."""

import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QFont, QPen
from PyQt6.QtWidgets import QWidget


class MyWidget(QWidget):
    """Displays [description]."""

    # Signals — one per user interaction
    value_changed = pyqtSignal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        # Internal state
        self._data = None
        self._highlight = False

        # Size constraints
        self.setMinimumHeight(100)
        self.setMinimumWidth(200)

    # ── Public API (called by MainWindow) ──

    def set_data(self, data):
        """Push new data for display."""
        self._data = data
        self.update()

    def clear(self):
        """Reset to empty state."""
        self._data = None
        self.update()

    # ── Mouse Interaction ──

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            value = self._pixel_to_value(event.position().x())
            self.value_changed.emit(value)

    # ── Rendering ──

    def paintEvent(self, event):
        p = QPainter(self)
        w = self.width()
        h = self.height()

        # 1. Background (always first)
        p.fillRect(0, 0, w, h, QColor(25, 25, 30))

        # 2. Grid/reference lines
        p.setPen(QPen(QColor(60, 60, 70), 1))
        # ...

        # 3. Data rendering
        if self._data is not None:
            p.setPen(QPen(QColor(0, 180, 255), 1))  # cyan for primary data
            # ...

        # 4. Interactive elements (playhead, cursor)
        # ...

        # 5. Labels (always last, on top)
        p.setPen(QColor(200, 200, 200))
        p.setFont(QFont("Helvetica", 10, QFont.Weight.Bold))
        p.drawText(6, 14, "Label")

        p.end()

    # ── Internal Helpers ──

    def _pixel_to_value(self, x):
        """Convert pixel coordinate to data value."""
        return max(0.0, min(1.0, x / max(1, self.width())))
```

### Step 3: Wire Into MainWindow

In `app.py`:

```python
# 1. Import
from widgets.my_widget import MyWidget

# 2. Instantiate in _build_ui()
self._my_widget = MyWidget()
# Add to layout — use existing row or create new one
main_layout.addWidget(self._my_widget)

# 3. Connect signals in _connect_signals()
self._my_widget.value_changed.connect(self._on_my_value_changed)

# 4. Add handler
def _on_my_value_changed(self, value):
    # Handle the interaction
    pass

# 5. Update in relevant state transitions
# If widget needs clearing: add to _on_record()
# If widget needs data: add to _on_recording_finished() or _on_ir_finished()
```

### Step 4: State-Dependent Behavior

If the widget should be enabled/disabled based on state:

```python
# In TransportBar.set_state() or directly in MainWindow._set_state()
self._my_widget.setEnabled(state in ("ir_ready", "playing"))
```

## Paint Order Convention

Always paint in this order within `paintEvent()`:
1. **Background** — `p.fillRect(0, 0, w, h, bg_color)`
2. **Grid / reference lines** — subtle gray guidelines
3. **Data** — waveform, bars, curves in signal colors
4. **Interactive elements** — playhead, selection, cursor
5. **Overlays** — clip borders, warnings
6. **Labels** — text on top of everything

## Color Reference (Quick)

| Element | Color |
|---------|-------|
| Background | `QColor(25, 25, 30)` |
| Grid lines | `QColor(60, 60, 70)` |
| Primary data | `QColor(0, 180, 255)` cyan |
| Secondary data | `QColor(0, 220, 100)` green |
| Labels | `QColor(200, 200, 200)` |
| Subtle text | `QColor(120, 120, 130)` |
| Warning | `QColor(255, 0, 0)` |
| Interactive | `QColor(255, 255, 255)` white |

## Performance Rules

- Use `self.update()` (deferred, coalesced) not `self.repaint()` (immediate)
- Downsample data to pixel width — never iterate over every sample
- Pre-compute expensive transforms in `set_data()`, cache results
- Avoid allocations in `paintEvent()` — no array creation, no string formatting in hot path
- For waveforms: min/max per pixel column (see WaveformWidget._downsample)

## Common Mistakes

| Mistake | Fix |
|---------|-----|
| Forgetting `p.end()` | Always call at end of `paintEvent()` |
| Using QSS for custom rendering | Use QPainter — QSS is only for standard Qt widgets |
| Calling parent methods from widget | Emit signals instead |
| Not handling empty/None data in paintEvent | Guard: `if self._data is None: ...` |
| Hard-coding pixel sizes | Use `self.width()` / `self.height()` |
| White or light background | Use `QColor(25, 25, 30)` — dark theme |
