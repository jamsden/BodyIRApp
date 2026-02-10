---
name: dark-theme-styling
description: Dark theme styling conventions for the Body IR Generator app. Covers the QSS stylesheet, QPainter color palette, matplotlib theming, and guidelines for maintaining visual consistency.
---

# Dark Theme Styling

Use this skill when adding or modifying any visual element in the Body IR Generator app. All UI elements must follow the established dark theme.

## Three Styling Systems

This app uses three different styling mechanisms depending on the widget type:

| Widget Type | Styling Method | Where Defined |
|-------------|---------------|---------------|
| Standard Qt widgets (QPushButton, QComboBox, etc.) | QSS stylesheet | `MainWindow.__init__()` in `app.py` |
| Custom painted widgets (WaveformWidget, LevelMeter) | `QPainter` with `QColor` constants | Each widget's `paintEvent()` |
| Matplotlib plots (IRPlotWidget) | Matplotlib figure/axes properties | `IRPlotWidget._style_axes()` |

## QSS Stylesheet (Standard Widgets)

Applied globally in `MainWindow.__init__()`:

```python
self.setStyleSheet("""
    QMainWindow, QWidget {
        background-color: #1e1e22;
        color: #ddd;
    }
    QPushButton {
        background-color: #333;
        border: 1px solid #555;
        border-radius: 4px;
        padding: 6px 14px;
        color: #ddd;
    }
    QPushButton:hover { background-color: #444; }
    QPushButton:pressed { background-color: #555; }
    QPushButton:disabled { color: #666; border-color: #3a3a3a; }
    QComboBox {
        background-color: #333;
        border: 1px solid #555;
        border-radius: 3px;
        padding: 4px;
        color: #ddd;
    }
    QComboBox QAbstractItemView {
        background-color: #333;
        color: #ddd;
        selection-background-color: #555;
    }
    QSpinBox {
        background-color: #333;
        border: 1px solid #555;
        border-radius: 3px;
        padding: 4px;
        color: #ddd;
    }
    QLabel { color: #bbb; }
""")
```

When adding new standard widget types (QCheckBox, QSlider, QGroupBox, etc.), add matching QSS rules to this stylesheet following the same pattern:
- Background: `#333`
- Border: `1px solid #555`, radius 3-4px
- Text: `#ddd`
- Hover: `#444`
- Disabled: `#666` text, `#3a3a3a` border

## QPainter Color Palette (Custom Widgets)

### Backgrounds
| Use | Color | Code |
|-----|-------|------|
| Widget fill | Near-black | `QColor(25, 25, 30)` |
| Meter background | Dark | `QColor(30, 30, 30)` |
| Meter bar track | Darker | `QColor(20, 20, 20)` |
| App background | Dark gray | `#1e1e22` |

### Lines & Grid
| Use | Color | Code |
|-----|-------|------|
| Center line | Subtle gray | `QColor(60, 60, 70)` |
| Grid lines | Very subtle | `alpha=0.2, color='#555'` |
| Axes spines | Medium gray | `'#444'` |

### Audio Signal Colors
| Use | Color | Code |
|-----|-------|------|
| Piezo waveform | Cyan | `QColor(0, 180, 255)` |
| Mic waveform | Green | `QColor(0, 220, 100)` |
| IR plot line | Bright cyan | `'#00ccff'` |

### Meter Colors
| Level Range | Color | Code |
|-------------|-------|------|
| Safe (< -12 dB) | Green | `QColor(0, 200, 0)` |
| Caution (-12 to -3 dB) | Yellow | `QColor(255, 200, 0)` |
| Hot (> -3 dB) | Red | `QColor(255, 0, 0)` |
| Clip indicator (active) | Red | `QColor(255, 0, 0)` |
| Clip indicator (inactive) | Dark red | `QColor(60, 0, 0)` |
| Clip border (waveform) | Red | `QColor(255, 0, 0)`, 2px |

### Text
| Use | Color | Code |
|-----|-------|------|
| Primary labels | Light gray | `QColor(200, 200, 200)` |
| Secondary info | Medium gray | `QColor(120, 120, 130)` |
| Tick marks | Light gray | `QColor(160, 160, 160)` |
| Status text | Medium gray | `color: #aaa` (QSS) |

### Interactive Elements
| Use | Color | Code |
|-----|-------|------|
| Playhead line | White | `QColor(255, 255, 255)` |
| Peak hold line | White | `QColor(255, 255, 255)` |
| Record button text | Red | `color: #ff4444` (QSS) |

## Matplotlib Theme (IRPlotWidget)

```python
def _style_axes(self):
    ax = self._axes
    ax.set_facecolor('#19191e')              # plot area background
    ax.tick_params(colors='#aaa', which='both')  # tick label color
    ax.xaxis.label.set_color('#aaa')         # axis label color
    ax.yaxis.label.set_color('#aaa')
    ax.title.set_color('#ccc')               # title slightly brighter
    for spine in ax.spines.values():
        spine.set_color('#444')              # border color
    ax.grid(True, which='both', alpha=0.2, color='#555')  # subtle grid

# Figure-level:
self._figure.patch.set_facecolor('#1a1a1e')  # figure background
```

Plot data uses `color='#00ccff'` with `linewidth=0.8`.

## Fonts

| Use | Font | Size | Weight |
|-----|------|------|--------|
| Channel labels (waveform) | Helvetica | 10 | Bold |
| Duration text (waveform) | Helvetica | 8 | Normal |
| Channel labels (meter) | Helvetica | 8 | Normal |
| dB scale (meter) | Monospace | 7 | Normal |

## Guidelines for New UI Elements

1. **Never use light/white backgrounds** — everything should be dark
2. **Use the cyan/green signal colors** for data visualization, not UI chrome
3. **Red is reserved** for warnings, clip indicators, and the record button
4. **White is reserved** for playheads and peak hold indicators
5. **Keep contrast reasonable** — text at `#bbb`-`#ddd` on `#1e1e22` backgrounds
6. **Disabled state** should dim noticeably — `#666` text, `#3a3a3a` borders
7. **No gradients on buttons** — flat design with subtle borders
8. **Matplotlib plots** must use `_style_axes()` pattern, not default matplotlib theme
