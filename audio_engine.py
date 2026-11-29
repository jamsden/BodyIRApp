# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Audio recording and playback engine using sounddevice (PortAudio)."""

import queue
import numpy as np
import sounddevice as sd
from PyQt6.QtCore import QObject, QTimer, pyqtSignal


class AudioEngine(QObject):
    """Handles audio recording and playback with device selection.

    Uses sounddevice's callback-based I/O. Audio data is bridged to the
    Qt GUI thread via a thread-safe queue polled by a QTimer.
    """

    # Emitted during recording with each audio chunk (MxN float32 array)
    chunk_ready = pyqtSignal(object)
    # Emitted when recording completes (full Nx2 array, sample rate)
    recording_finished = pyqtSignal(object, int)
    # Emitted when playback ends
    playback_finished = pyqtSignal()
    # Emitted during monitoring with each audio chunk for meters
    monitor_chunk_ready = pyqtSignal(object)
    # Emitted during playback with fractional position (0.0-1.0)
    playback_position_changed = pyqtSignal(float)
    # Internal: emitted from the PortAudio thread when an output stream ends;
    # carries that playback's sequence number. Queued to the GUI thread.
    _stream_finished = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._input_device = None
        self._output_device = None
        self._sample_rate = 48000
        self._duration = 30.0
        self._stream = None
        self._is_recording = False
        self._is_playing = False

        # Channel assignments (0-based)
        self._piezo_channel = 0
        self._mic_channel = 1
        self._out_left_channel = 0
        self._out_right_channel = 1

        # Recording state
        self._recording_buffer = []
        self._chunk_queue = queue.Queue()
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll_recording_data)
        self._stop_timer = None

        # Monitoring state (armed metering)
        self._monitor_stream = None
        self._monitor_queue = queue.Queue()
        self._monitor_timer = QTimer(self)
        self._monitor_timer.timeout.connect(self._poll_monitor_data)
        self._monitor_restart_timer = QTimer(self)
        self._monitor_restart_timer.setSingleShot(True)
        self._monitor_restart_timer.timeout.connect(self.start_monitoring)

        # Playback state
        self._playback_audio = None
        self._playback_position = 0
        self._playback_pos_timer = QTimer(self)
        self._playback_pos_timer.timeout.connect(self._emit_playback_position)
        self._playback_length = 0
        # Incremented on every start and user stop, so a late 'stream finished'
        # callback from an earlier or user-stopped playback is ignored.
        self._playback_seq = 0
        self._stream_finished.connect(self._playback_cleanup)

    # ── Device Enumeration ──────────────────────────────────────────

    @staticmethod
    def get_input_devices():
        """Return list of (index, name, max_input_channels) for input devices."""
        devices = sd.query_devices()
        result = []
        for i, d in enumerate(devices):
            if d['max_input_channels'] >= 1:
                result.append((i, d['name'], d['max_input_channels']))
        return result

    @staticmethod
    def get_output_devices():
        """Return list of (index, name, max_output_channels) for output devices."""
        devices = sd.query_devices()
        result = []
        for i, d in enumerate(devices):
            if d['max_output_channels'] >= 1:
                result.append((i, d['name'], d['max_output_channels']))
        return result

    # ── Configuration ───────────────────────────────────────────────

    def set_input_device(self, device_index):
        self._input_device = device_index
        self._restart_monitoring()

    def set_output_device(self, device_index):
        self._output_device = device_index

    def set_sample_rate(self, rate):
        self._sample_rate = int(rate)
        self._restart_monitoring()

    def set_duration(self, seconds):
        self._duration = float(seconds)

    def set_piezo_channel(self, ch):
        self._piezo_channel = ch
        self._restart_monitoring()

    def set_mic_channel(self, ch):
        self._mic_channel = ch
        self._restart_monitoring()

    def set_output_left_channel(self, ch):
        self._out_left_channel = ch

    def set_output_right_channel(self, ch):
        self._out_right_channel = ch

    @property
    def piezo_channel(self):
        return self._piezo_channel

    @property
    def mic_channel(self):
        return self._mic_channel

    @property
    def sample_rate(self):
        return self._sample_rate

    @property
    def is_recording(self):
        return self._is_recording

    @property
    def is_playing(self):
        return self._is_playing

    @property
    def _required_input_channels(self):
        return max(self._piezo_channel, self._mic_channel) + 1

    # ── Monitoring (Armed Metering) ──────────────────────────────────

    def start_monitoring(self):
        """Open an input stream for live level metering."""
        self.stop_monitoring()
        if self._input_device is None:
            return
        try:
            self._monitor_stream = sd.InputStream(
                device=self._input_device,
                channels=self._required_input_channels,
                samplerate=self._sample_rate,
                blocksize=2048,
                dtype='float32',
                callback=self._monitor_callback,
            )
            self._monitor_stream.start()
            self._monitor_timer.start(50)
        except Exception:
            self._monitor_stream = None

    def stop_monitoring(self):
        """Stop the monitoring stream."""
        self._monitor_timer.stop()
        if self._monitor_stream is not None:
            try:
                self._monitor_stream.stop()
                self._monitor_stream.close()
            except Exception:
                pass
            self._monitor_stream = None
        while not self._monitor_queue.empty():
            try:
                self._monitor_queue.get_nowait()
            except queue.Empty:
                break

    def _restart_monitoring(self):
        """Debounced monitoring restart."""
        if not self._is_recording and not self._is_playing:
            self._monitor_restart_timer.start(100)

    def _monitor_callback(self, indata, frames, time, status):
        """PortAudio callback for monitoring — runs in audio thread."""
        self._monitor_queue.put(indata.copy())

    def _poll_monitor_data(self):
        """Dequeue monitor chunks and emit the latest for meters."""
        latest = None
        while not self._monitor_queue.empty():
            try:
                latest = self._monitor_queue.get_nowait()
            except queue.Empty:
                break
        if latest is not None:
            self.monitor_chunk_ready.emit(latest)

    def cleanup(self):
        """Stop all streams. Call from MainWindow.closeEvent."""
        self.stop_monitoring()
        if self._is_recording:
            self.stop_recording()
        if self._is_playing:
            self.stop_playback()

    # ── Recording ───────────────────────────────────────────────────

    def start_recording(self):
        """Start recording from the selected input device."""
        if self._is_recording or self._is_playing:
            return

        self.stop_monitoring()

        self._recording_buffer = []
        self._chunk_queue = queue.Queue()
        self._is_recording = True

        try:
            self._stream = sd.InputStream(
                device=self._input_device,
                channels=self._required_input_channels,
                samplerate=self._sample_rate,
                blocksize=2048,
                dtype='float32',
                callback=self._recording_callback,
            )
            self._stream.start()
        except Exception as e:
            self._is_recording = False
            raise RuntimeError(f"Failed to start recording: {e}") from e

        # Poll for new data at ~33 fps
        self._poll_timer.start(30)

        # Auto-stop after duration
        self._stop_timer = QTimer(self)
        self._stop_timer.setSingleShot(True)
        self._stop_timer.timeout.connect(self.stop_recording)
        self._stop_timer.start(int(self._duration * 1000))

    def stop_recording(self):
        """Stop recording and emit the completed audio."""
        if not self._is_recording:
            return

        self._is_recording = False
        self._poll_timer.stop()

        if self._stop_timer:
            self._stop_timer.stop()
            self._stop_timer = None

        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None

        # Drain remaining data from queue
        while not self._chunk_queue.empty():
            try:
                chunk = self._chunk_queue.get_nowait()
                self._recording_buffer.append(chunk)
            except queue.Empty:
                break

        if self._recording_buffer:
            raw = np.concatenate(self._recording_buffer, axis=0)
            p_ch = min(self._piezo_channel, raw.shape[1] - 1)
            m_ch = min(self._mic_channel, raw.shape[1] - 1)
            audio = np.column_stack([raw[:, p_ch], raw[:, m_ch]])
            self.recording_finished.emit(audio, self._sample_rate)
        else:
            self.recording_finished.emit(np.zeros((0, 2), dtype='float32'), self._sample_rate)

        # Delay monitoring restart to let audio thread release device resources
        QTimer.singleShot(100, self.start_monitoring)

    def _recording_callback(self, indata, frames, time, status):
        """PortAudio callback — runs in audio thread. Must not block."""
        self._chunk_queue.put(indata.copy())

    def _poll_recording_data(self):
        """Qt timer callback — dequeue audio chunks and emit to GUI."""
        while not self._chunk_queue.empty():
            try:
                chunk = self._chunk_queue.get_nowait()
                self._recording_buffer.append(chunk)
                self.chunk_ready.emit(chunk)
            except queue.Empty:
                break

    # ── Playback ────────────────────────────────────────────────────

    def start_playback(self, audio, sample_rate, start_fraction=0.0):
        """Play back an audio array through the selected output device.

        Args:
            audio: 1D (mono) or 2D (stereo) numpy array of float32 audio.
                Mono is sent to both the left and right output channels.
            sample_rate: Sample rate in Hz.
            start_fraction: Where to start, as a fraction (0.0-1.0) of the audio.
                At or past the end, playback starts from the beginning.
        """
        if self._is_recording or self._is_playing:
            return

        self.stop_monitoring()

        # Ensure audio is 2D
        if audio.ndim == 1:
            audio = audio.reshape(-1, 1)

        self._playback_audio = audio.astype('float32')
        self._playback_length = len(audio)
        start = int(min(max(start_fraction, 0.0), 1.0) * self._playback_length)
        self._playback_position = start if start < self._playback_length else 0
        self._is_playing = True
        self._playback_seq += 1
        seq = self._playback_seq

        required_out = max(self._out_left_channel, self._out_right_channel) + 1
        out_channels = max(required_out, 2)

        try:
            self._stream = sd.OutputStream(
                device=self._output_device,
                channels=out_channels,
                samplerate=sample_rate,
                blocksize=2048,
                dtype='float32',
                callback=self._playback_callback,
                finished_callback=lambda: self._stream_finished.emit(seq),
            )
            self._stream.start()
            self._playback_pos_timer.start(50)
        except Exception as e:
            self._is_playing = False
            raise RuntimeError(f"Failed to start playback: {e}") from e

    def switch_playback_source(self, audio):
        """Hot-swap the audio source while playback continues at same position."""
        if audio.ndim == 1:
            audio = audio.reshape(-1, 1)
        self._playback_audio = audio.astype('float32')
        self._playback_length = len(audio)

    def seek_playback(self, fraction):
        """Seek to a fractional position (0.0-1.0) during playback."""
        if self._playback_length > 0:
            self._playback_position = int(fraction * self._playback_length)

    def _emit_playback_position(self):
        """Emit current playback position as a fraction."""
        if self._playback_length > 0:
            frac = self._playback_position / self._playback_length
            self.playback_position_changed.emit(min(1.0, frac))

    @property
    def playback_fraction(self):
        """Current playback position as a fraction (0.0-1.0) of the audio."""
        if self._playback_length <= 0:
            return 0.0
        return min(1.0, self._playback_position / self._playback_length)

    def stop_playback(self):
        """Stop any active playback (user stop: does not emit playback_finished)."""
        if not self._is_playing:
            return

        self._is_playing = False
        self._playback_seq += 1  # the stream's finished callback is now stale
        self._playback_pos_timer.stop()
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        QTimer.singleShot(100, self.start_monitoring)

    def _playback_callback(self, outdata, frames, time, status):
        """PortAudio callback — feeds audio data for playback."""
        remaining = len(self._playback_audio) - self._playback_position
        if remaining <= 0:
            outdata[:] = 0
            raise sd.CallbackStop()

        n = min(frames, remaining)
        chunk = self._playback_audio[self._playback_position:self._playback_position + n]

        outdata[:] = 0

        out_ch = outdata.shape[1]
        src_ch = chunk.shape[1] if chunk.ndim > 1 else 1
        l_ch = min(self._out_left_channel, out_ch - 1)
        r_ch = min(self._out_right_channel, out_ch - 1)

        if src_ch == 1:
            mono = chunk.flatten()
            outdata[:n, l_ch] = mono
            outdata[:n, r_ch] = mono
        else:
            outdata[:n, l_ch] = chunk[:n, 0] if chunk.ndim > 1 else chunk[:n].flatten()
            if chunk.shape[1] > 1:
                outdata[:n, r_ch] = chunk[:n, 1]

        self._playback_position += n

    def _playback_cleanup(self, seq):
        """GUI thread: an output stream ended. Only the current playback reaching
        the end of its audio counts; late callbacks from a stopped or replaced
        playback are ignored."""
        if seq != self._playback_seq or not self._is_playing:
            return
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
