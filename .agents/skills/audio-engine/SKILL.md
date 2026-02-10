---
name: audio-engine
description: Guidelines for working with the sounddevice-based audio I/O engine in the Body IR Generator app. Covers recording, playback, monitoring streams, thread safety, device management, and channel routing.
---

# Audio Engine Development

Use this skill when modifying `audio_engine.py` or working with audio I/O in the Body IR Generator app.

## Architecture Overview

`AudioEngine` is a `QObject` that wraps sounddevice (PortAudio) for three modes of operation:

1. **Monitoring** — Passive input stream for live level metering ("armed" state)
2. **Recording** — Input stream that captures audio to a buffer
3. **Playback** — Output stream that plays back processed audio

Only one active operation at a time. Monitoring stops before recording/playback and restarts after.

## Thread Safety Model

**Critical rule**: PortAudio callbacks run in a real-time audio thread. They must never:
- Touch Qt objects (widgets, signals, timers)
- Allocate memory (no `list.append`, no `np.concatenate`)
- Block (no locks, no file I/O, no print)

### The Queue Bridge Pattern

All three modes use the same thread-safe pattern:

```
Audio Thread                    Main Thread
    │                               │
    │  callback(indata) ──put()──►  queue.Queue
    │                               │
    │                    QTimer ◄── poll every 30-50ms
    │                               │
    │                    emit() ──► pyqtSignal → UI update
```

```python
# Audio thread (callback) — must be fast
def _recording_callback(self, indata, frames, time, status):
    self._chunk_queue.put(indata.copy())  # .copy() is essential!

# Main thread (QTimer poll)
def _poll_recording_data(self):
    while not self._chunk_queue.empty():
        chunk = self._chunk_queue.get_nowait()
        self._recording_buffer.append(chunk)
        self.chunk_ready.emit(chunk)
```

**Always `.copy()` the `indata` array** — sounddevice reuses the buffer.

## Signals Emitted

| Signal | Payload | When |
|--------|---------|------|
| `chunk_ready` | `object` (MxN float32 ndarray) | Each recording chunk dequeued |
| `recording_finished` | `object` (Nx2 float32), `int` (sample rate) | Recording stopped |
| `playback_finished` | — | Playback reached end of audio |
| `monitor_chunk_ready` | `object` (MxN float32 ndarray) | Each monitor chunk dequeued |
| `playback_position_changed` | `float` (0.0–1.0) | Every 50ms during playback |

## Device & Channel Configuration

### Device Selection
```python
engine.set_input_device(device_index)   # int from sd.query_devices()
engine.set_output_device(device_index)
```

Changing the input device triggers a debounced monitoring restart (100ms delay via `QTimer.singleShot`).

### Channel Routing

Four independently assignable channels (0-based indices):
- `piezo_channel` — which input channel carries the piezo signal
- `mic_channel` — which input channel carries the mic signal
- `out_left_channel` — which output channel gets the left signal
- `out_right_channel` — which output channel gets the right signal

The engine opens `max(piezo_channel, mic_channel) + 1` input channels and `max(out_left, out_right) + 1` output channels (minimum 2).

### Sample Rate
```python
engine.set_sample_rate(48000)  # stored as int, triggers monitoring restart
```

## Recording Flow

```
start_recording()
    → stop_monitoring()
    → open sd.InputStream(callback=_recording_callback)
    → start poll timer (30ms)
    → start auto-stop timer (duration × 1000ms)

[chunks flow via queue → chunk_ready signal]

stop_recording()
    → stop poll timer and auto-stop timer
    → stop and close stream
    → drain remaining queue
    → extract piezo + mic columns from raw buffer
    → emit recording_finished(Nx2 array, sample_rate)
    → QTimer.singleShot(100ms, start_monitoring)  # delayed restart
```

### Stream Parameters
- `blocksize=2048` — ~43ms at 48kHz, good for responsive metering
- `dtype='float32'` — standard audio precision
- Channels: `max(piezo_ch, mic_ch) + 1`

## Playback Flow

```
start_playback(audio, sample_rate, channels=1)
    → stop_monitoring()
    → ensure audio is 2D
    → open sd.OutputStream(callback=_playback_callback)
    → start position timer (50ms)

[audio fed from buffer in callback, position emitted via timer]

_on_playback_finished()     # called by sounddevice in audio thread
    → QTimer.singleShot(0, _playback_cleanup)  # post to main thread!

_playback_cleanup()         # runs on main thread
    → close stream
    → emit playback_finished
    → restart monitoring
```

### Playback Callback Detail

```python
def _playback_callback(self, outdata, frames, time, status):
    outdata[:] = 0  # zero-fill first
    # Route source channels to configured output channels
    outdata[:n, l_ch] = mono  # or stereo mapping
    self._playback_position += n
    if remaining <= 0:
        raise sd.CallbackStop()  # signals end-of-audio
```

**Important**: The `finished_callback` from sounddevice runs in the audio thread. It must post cleanup to the main thread via `QTimer.singleShot(0, ...)` to avoid deadlocks.

### Hot-Swapping Sources

```python
engine.switch_playback_source(new_audio)
```

Replaces `_playback_audio` buffer while maintaining `_playback_position`. Used for:
- A/B switching between piezo+IR and mic playback
- Updating blended audio when the blend knob changes

### Seeking

```python
engine.seek_playback(0.5)  # seek to 50%
```

Sets `_playback_position = int(fraction * _playback_length)`. The next callback reads from the new position.

## Monitoring (Armed Metering)

Runs a lightweight input stream when idle to feed level meters:

```python
sd.InputStream(blocksize=2048, callback=_monitor_callback)
```

- Poll interval: 50ms
- Only emits the **latest** chunk (drops intermediate ones to save CPU)
- Debounced restart: changing device/rate/channels restarts after 100ms delay

## Adding New Audio Capabilities — Guidelines

1. **New stream type**: Follow the existing pattern — callback → queue → poll timer → signal
2. **Always `.copy()` indata** in callbacks
3. **Never touch Qt from callbacks** — use `QTimer.singleShot(0, ...)` for main thread work
4. **Cleanup on close**: Stop timers, stop/close streams, drain queues (see `cleanup()`)
5. **Device errors**: Wrap stream creation in try/except, raise `RuntimeError` for the UI to catch
6. **Monitoring management**: Stop monitoring before starting recording/playback, restart after with a small delay (100ms) to let PortAudio release device resources
