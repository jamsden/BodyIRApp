---
name: extending-audio-engine
description: Use when adding new audio I/O capabilities, new stream types, new device features, or modifying recording/playback/monitoring behavior in the Body IR Generator app
---

# Extending the Audio Engine

## Overview

The audio engine bridges PortAudio's real-time audio thread with PyQt6's GUI thread. Every extension must maintain this bridge correctly or the app will crash or deadlock.

**Core principle:** Audio callbacks are sacred — fast, allocation-free, Qt-free. Everything else goes through the queue bridge.

## When to Use

- Adding a new type of audio stream (e.g., loopback, MIDI, effects)
- Adding real-time audio processing during playback
- Modifying the recording pipeline
- Adding new device capabilities (aggregate devices, ASIO)
- Implementing audio file streaming (play from disk)

## The Queue Bridge Template

Every new audio capability follows this pattern:

```python
class AudioEngine(QObject):
    # 1. Define signal for the new data
    my_data_ready = pyqtSignal(object)

    def __init__(self, parent=None):
        # 2. Create queue and poll timer
        self._my_queue = queue.Queue()
        self._my_timer = QTimer(self)
        self._my_timer.timeout.connect(self._poll_my_data)

    # 3. Audio thread callback — MUST be fast
    def _my_callback(self, indata, frames, time, status):
        self._my_queue.put(indata.copy())  # .copy() is MANDATORY

    # 4. Main thread poll — safe to emit signals
    def _poll_my_data(self):
        while not self._my_queue.empty():
            try:
                data = self._my_queue.get_nowait()
                self.my_data_ready.emit(data)
            except queue.Empty:
                break

    # 5. Start method — opens stream, starts timer
    def start_my_stream(self):
        self.stop_monitoring()  # Always stop monitoring first
        self._my_stream = sd.InputStream(
            device=self._input_device,
            channels=self._required_input_channels,
            samplerate=self._sample_rate,
            blocksize=2048,
            dtype='float32',
            callback=self._my_callback,
        )
        self._my_stream.start()
        self._my_timer.start(30)  # 30ms poll interval

    # 6. Stop method — closes stream, drains queue, restarts monitoring
    def stop_my_stream(self):
        self._my_timer.stop()
        if self._my_stream:
            self._my_stream.stop()
            self._my_stream.close()
            self._my_stream = None
        while not self._my_queue.empty():
            try:
                self._my_queue.get_nowait()
            except queue.Empty:
                break
        QTimer.singleShot(100, self.start_monitoring)  # Delayed restart

    # 7. Add to cleanup()
    def cleanup(self):
        self.stop_monitoring()
        if self._is_recording:
            self.stop_recording()
        if self._is_playing:
            self.stop_playback()
        # ADD: stop_my_stream() if running
```

## Rules (Non-Negotiable)

### In Audio Callbacks

```
ALLOWED:
  ✓ self._queue.put(indata.copy())
  ✓ Reading self._playback_audio[pos:pos+n]
  ✓ Writing to outdata[:n, ch] = data
  ✓ self._playback_position += n
  ✓ raise sd.CallbackStop()
  ✓ Simple arithmetic on scalars

FORBIDDEN:
  ✗ self.signal.emit()
  ✗ self._list.append()
  ✗ np.concatenate()
  ✗ print() / logging
  ✗ lock.acquire()
  ✗ Any Qt method call
  ✗ File I/O
  ✗ Network I/O
```

### Stream Lifecycle

```
start:
  1. Stop monitoring (always)
  2. Set state flag (self._is_xxx = True)
  3. Open stream in try/except
  4. Start poll timer
  5. Start any auto-stop timers

stop:
  1. Set state flag (self._is_xxx = False)
  2. Stop poll timer
  3. Stop auto-stop timers
  4. Stop and close stream (try/except)
  5. Drain queue
  6. Emit completion signal
  7. Restart monitoring with 100ms delay
```

### Playback Completion

```python
# The finished_callback runs in the AUDIO THREAD
# NEVER do cleanup there — post to main thread

def _on_playback_finished(self):
    # This is called by sounddevice in the audio thread
    QTimer.singleShot(0, self._playback_cleanup)  # Post to main thread

def _playback_cleanup(self):
    # This runs on the main thread — safe for Qt
    self._is_playing = False
    self._playback_pos_timer.stop()
    if self._stream:
        try:
            self._stream.close()
        except Exception:
            pass
        self._stream = None
    self.playback_finished.emit()
    QTimer.singleShot(100, self.start_monitoring)
```

## Adding Real-Time Processing During Playback

If you need to process audio during playback (e.g., real-time EQ, effects):

```python
def _playback_callback(self, outdata, frames, time, status):
    # Read source audio
    n = min(frames, len(self._playback_audio) - self._playback_position)
    chunk = self._playback_audio[self._playback_position:self._playback_position + n]

    # Process (MUST be fast — no FFT, no convolution here)
    # Only simple operations: gain, pan, mix
    processed = chunk * self._gain

    # Route to output channels
    outdata[:] = 0
    outdata[:n, self._out_left_channel] = processed.flatten()
    outdata[:n, self._out_right_channel] = processed.flatten()

    self._playback_position += n
```

**For heavy processing** (convolution, FFT), pre-compute the result before playback and use `switch_playback_source()` to swap it in.

## Monitoring Interaction

Monitoring must be managed around other stream operations:

```
BEFORE starting any stream:
  → self.stop_monitoring()

AFTER stopping any stream:
  → QTimer.singleShot(100, self.start_monitoring)

The 100ms delay is REQUIRED — PortAudio needs time to release device resources.

DEBOUNCED restart for config changes:
  → self._monitor_restart_timer.start(100)
  → Prevents rapid start/stop when user changes multiple settings
```

## Checklist for New Audio Capabilities

```
□ Queue created in __init__
□ Poll timer created in __init__
□ Signal defined at class level
□ Callback uses .copy() on indata
□ Callback does no Qt, no allocation, no blocking
□ Start method stops monitoring first
□ Start method wraps stream creation in try/except
□ Stop method stops timer, closes stream, drains queue
□ Stop method restarts monitoring with 100ms delay
□ cleanup() updated to stop new stream
□ State flag prevents concurrent operations
□ Signal connected in MainWindow._connect_signals()
□ Handler added to MainWindow
```
