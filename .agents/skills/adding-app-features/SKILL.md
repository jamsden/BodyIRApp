---
name: adding-app-features
description: Use when adding any new feature, control, or capability to the Body IR Generator app - covers the full stack from widget creation through state machine updates and signal wiring
---

# Adding Features to Body IR Generator

## Overview

Every feature in this app touches multiple layers: widgets, audio engine, state machine, and signal wiring. Missing any layer causes silent failures or broken UI state.

**Core principle:** Follow the layer checklist. No shortcuts.

## When to Use

- Adding a new button, slider, or control
- Adding a new audio processing mode
- Adding a new display element (plot, meter, visualization)
- Extending existing functionality (new playback mode, new export format)
- Adding configuration options

## The Layer Checklist

Every feature must be evaluated against all layers. Skip none.

### Layer 1: Widget (UI)

**Where:** `widgets/` directory or existing widget modification

```
□ New widget needed?
  → Create in widgets/, subclass QWidget
  → Follow QPainter pattern from pyqt6-audio-widgets skill
  → Use dark-theme-styling skill for colors
  → Define pyqtSignals for user interactions
  → Public methods for receiving data updates

□ Modifying existing widget?
  → Read current widget code COMPLETELY first
  → Add new signals for new user interactions
  → Add new public methods for new data flows
  → Don't break existing paintEvent() rendering
```

### Layer 2: Audio Engine (I/O)

**Where:** `audio_engine.py`

```
□ Needs audio I/O changes?
  → Follow audio-engine skill for thread safety
  → Callback → queue → poll timer → signal pattern
  → Always .copy() indata in callbacks
  → Never touch Qt from audio thread
  → Add new signals for new data flows

□ No audio changes needed?
  → Skip this layer
```

### Layer 3: DSP Processing

**Where:** `ir_processor.py`

```
□ Needs signal processing changes?
  → Follow dsp-ir-processing skill
  → Run in QThread if computation > 100ms
  → Emit results via signals, never return to caller
  → Handle errors with error signal

□ No DSP changes needed?
  → Skip this layer
```

### Layer 4: State Machine

**Where:** `app.py` — `_set_state()` and `TransportBar.set_state()`

```
□ New state needed?
  → Add to the state string set: idle, recording, recorded, generating, ir_ready, playing
  → Update TransportBar.set_state() enable/disable rules
  → Ensure all transitions into and out of new state are handled

□ Existing state behavior changes?
  → Update button enable/disable in TransportBar.set_state()
  → Verify no broken transitions
```

### Layer 5: Signal Wiring

**Where:** `app.py` — `_connect_signals()`

```
□ New signals to connect?
  → Widget signals → MainWindow handler methods
  → Engine signals → MainWindow handler methods
  → Follow naming: _on_<action>() for handlers

□ Wire in _connect_signals(), not in _build_ui()
```

### Layer 6: Layout

**Where:** `app.py` — `_build_ui()`

```
□ New widget to add to layout?
  → Add to appropriate row or create new row
  → Use QHBoxLayout for horizontal grouping
  → Use stretch and spacing consistently
  → Store reference as self._widget_name
```

### Layer 7: Persistence

**Where:** `widgets/device_selector.py` — `save_settings()` / `restore_settings()`

```
□ New persistent setting?
  → Add to save_settings() with QSettings("BodyIRApp", "BodyIRApp")
  → Add to restore_settings() with type-safe value retrieval
  → Save by name/value (not index) for device-like settings
```

## Handler Method Pattern

```python
def _on_<action>(self):
    """Triggered by <widget>.<signal>."""
    # 1. Guard: check state prerequisites
    if self._recording_data is None:
        return

    # 2. Update state
    self._set_state("new_state")

    # 3. Perform action (or delegate to engine/worker)
    try:
        self._engine.do_something()
    except RuntimeError as e:
        QMessageBox.critical(self, "Error Title", str(e))
        return

    # 4. Update UI
    self._transport.set_status("Status message")
```

## Common Mistakes

| Mistake | Fix |
|---------|-----|
| Adding button without disabling it in irrelevant states | Update `TransportBar.set_state()` for ALL states |
| Connecting signal in `_build_ui()` | Connect in `_connect_signals()` |
| Calling widget methods from audio thread | Use queue → timer → signal pattern |
| Forgetting to update `closeEvent()` | Add cleanup for any new streams/workers |
| Not normalizing audio before processing | Use `_normalize_to_db(audio, -12.0)` |
| Adding a widget without dark theme colors | Reference dark-theme-styling skill |

## Quick Verification

After implementing a feature, verify:
1. All states: does the button enable/disable correctly in every state?
2. Error path: what happens if the operation fails?
3. Cleanup: is the feature cleaned up on app close?
4. Theme: does it match the dark theme?
5. Signals: are all connections made in `_connect_signals()`?
