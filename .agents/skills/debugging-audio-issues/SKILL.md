---
name: debugging-audio-issues
description: Use when encountering audio I/O problems, silent playback, distorted output, device errors, thread-related crashes, or PortAudio issues in the Body IR Generator app
---

# Debugging Audio Issues

## Overview

Audio bugs in this app fall into predictable categories. Most stem from thread safety violations, device misconfiguration, or buffer management errors.

**Core principle:** Identify the category first, then apply the targeted fix. Don't guess.

## When to Use

- No audio output or silent playback
- Distorted, glitchy, or clicking audio
- Device selection errors or crashes
- App hangs during record/playback transitions
- Level meters not responding
- "Failed to start recording/playback" errors
- Monitoring stream won't restart

## Diagnostic Categories

### Category 1: Thread Safety Violation

**Symptoms:** Random crashes, GUI freezes, "QObject used from different thread" warnings

**Root cause:** Audio callback touching Qt objects or blocking

**Diagnosis checklist:**
```
□ Any signal.emit() inside a _callback() method?
  → Move to poll timer handler
□ Any widget method call inside a _callback()?
  → Use queue.put() instead
□ Any print/logging inside a _callback()?
  → Remove or use thread-safe logging
□ Any lock.acquire() inside a _callback()?
  → Redesign to avoid locks in audio thread
□ Memory allocation (list.append, np.concatenate) in callback?
  → Use pre-allocated buffer or queue.put(indata.copy())
```

**Fix pattern:**
```python
# WRONG - signal from audio thread
def _recording_callback(self, indata, frames, time, status):
    self.chunk_ready.emit(indata)  # BAD: Qt signal from audio thread

# RIGHT - queue bridge
def _recording_callback(self, indata, frames, time, status):
    self._chunk_queue.put(indata.copy())  # Queue is thread-safe

def _poll_recording_data(self):  # Called by QTimer on main thread
    while not self._chunk_queue.empty():
        chunk = self._chunk_queue.get_nowait()
        self.chunk_ready.emit(chunk)  # Safe: main thread
```

### Category 2: Device Configuration Error

**Symptoms:** "Failed to start recording/playback", "Invalid number of channels", PortAudio errors

**Diagnosis checklist:**
```
□ Is _input_device / _output_device None?
  → Device combo box may not have triggered initial selection
□ Channel index exceeds device capability?
  → Check: max(piezo_ch, mic_ch) + 1 <= device max_input_channels
□ Sample rate not supported by device?
  → Some devices only support 44100 or 48000
□ Device busy (another app using it)?
  → Close other audio apps, check Activity Monitor
□ Device disconnected mid-session?
  → Call refresh_devices(), reselect
```

**Fix pattern:**
```python
# Always validate before opening stream
required = max(self._piezo_channel, self._mic_channel) + 1
info = sd.query_devices(self._input_device)
if required > info['max_input_channels']:
    raise RuntimeError(f"Device only has {info['max_input_channels']} channels")
```

### Category 3: Buffer / Playback Issues

**Symptoms:** Clicks, gaps, audio cutting off, wrong audio playing

**Diagnosis checklist:**
```
□ indata.copy() missing in callback?
  → Sounddevice reuses the buffer — must copy!
□ Playback audio not float32?
  → Ensure .astype('float32') before playback
□ Channel routing wrong in playback callback?
  → Check _out_left_channel, _out_right_channel indices
□ Audio truncated or wrong length?
  → Verify array shapes match expectations
□ Clicks at start/end?
  → Check outdata[:] = 0 before filling (zero-fill first)
□ Hot-swap causing glitch?
  → switch_playback_source() only replaces buffer, position maintained
```

### Category 4: Stream Lifecycle Issues

**Symptoms:** Monitoring won't restart, streams left open, app won't close cleanly

**Diagnosis checklist:**
```
□ Monitoring not restarting after recording/playback?
  → Must use QTimer.singleShot(100, start_monitoring) — delay is required
  → PortAudio needs time to release device resources
□ Stream not closed properly?
  → Must call stream.stop() then stream.close()
  → Wrap in try/except — stream may already be stopped
□ App hangs on close?
  → closeEvent() must call _engine.cleanup()
  → cleanup() must stop monitoring, recording, and playback
□ playback_finished deadlock?
  → finished_callback runs in audio thread
  → Must post cleanup to main thread: QTimer.singleShot(0, _playback_cleanup)
```

### Category 5: DSP / IR Issues

**Symptoms:** IR generation fails, IR sounds wrong, no segments processed

**Diagnosis checklist:**
```
□ "Zero segments processed" error?
  → Recording too quiet (< -15 dB) or clipped (> -0.01 dBFS)
  → Recording too short (need at least 3 × 131072 samples = ~9s at 44.1kHz)
  → Channels may be swapped (piezo in mic slot or vice versa)
□ IR sounds metallic / harsh?
  → Gain cap may be too high — check max_gain_db
  → May need longer IR (currently 2048 samples)
□ IR sounds muffled?
  → Gain cap may be too low
  → Check window function application
□ Convolution output clips?
  → convolve_with_ir() normalizes to 0.95 peak — check it's being called
```

## Debugging Tools

### Quick sounddevice diagnostics
```python
import sounddevice as sd
print(sd.query_devices())          # List all devices
print(sd.query_devices(device_id)) # Specific device info
print(sd.check_input_settings(device=id, channels=n, samplerate=sr))
print(sd.check_output_settings(device=id, channels=n, samplerate=sr))
```

### Add temporary logging to audio engine
```python
# In _recording_callback — safe, minimal logging
def _recording_callback(self, indata, frames, time, status):
    if status:
        print(f"Audio status: {status}")  # PortAudio warnings
    self._chunk_queue.put(indata.copy())
```

**Remember:** Remove debug prints from callbacks before production use — they can cause audio dropouts.

## Related Skills

- **audio-engine** — Full reference for stream patterns and thread safety
- **dsp-ir-processing** — Algorithm details for IR generation issues
- **body-ir-app-architecture** — State machine and signal flow context
