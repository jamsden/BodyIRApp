---
name: dsp-ir-processing
description: Guidelines for working with the spectral deconvolution, H1 transfer function estimation, FFT/IFFT processing, and impulse response generation code in the Body IR Generator app.
---

# DSP & IR Processing

Use this skill when modifying `ir_processor.py` or working with any signal processing code in the Body IR Generator app. This covers the spectral deconvolution algorithm, convolution, and audio normalization.

## What This App Does (DSP Context)

The app captures two simultaneous signals from an acoustic instrument:
1. **Piezo pickup** (contact transducer on the instrument body) — "dry" electric sound
2. **Reference microphone** — captures the acoustic character of the instrument body

By computing the **transfer function** between these signals, we extract an **impulse response (IR)** that represents the body's acoustic coloring. Convolving the piezo signal with this IR makes it sound closer to the mic'd tone.

## H1 Transfer Function Estimator

The core algorithm in `generate_ir_from_array()` uses the **H1 estimator**:

```
H(f) = Sxy(f) / Sxx(f)
```

Where:
- `Sxy(f) = conj(X(f)) * Y(f)` — cross-spectral density (piezo × mic)
- `Sxx(f) = |X(f)|²` — auto-spectral density of piezo (input)
- `X(f)` = FFT of piezo, `Y(f)` = FFT of mic

H1 minimizes noise on the **output** (mic) signal, which is the right choice here because the mic captures more ambient noise than the piezo.

### Why H1 and Not H2?

- **H1** = `Sxy / Sxx` — assumes noise on the output (mic). Best when the input (piezo) is clean.
- **H2** = `Syy / Syx` — assumes noise on the input. Would be used if piezo had more noise.
- For body IR capture, the piezo has a strong direct signal while the mic picks up room noise, so H1 is correct.

## Algorithm Parameters

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| Segment size (N) | 2^17 = 131072 | ~3 seconds at 44.1kHz, long enough for good frequency resolution |
| Window | Hann | Standard for spectral analysis, good sidelobe suppression |
| Segments averaged | Up to 8 | Reduces noise variance by √8 |
| Start segment | 3 (~6s in) | Skips initial transients/silence |
| Max segment | 15 | Upper search bound |
| Clip threshold | > 0.999 | Rejects clipped segments |
| Too-quiet threshold | < 0.178 (~-15 dB) | Rejects segments with insufficient SNR |
| Max gain cap | +100 dB | Prevents extreme amplification at frequencies with no piezo energy |
| Output IR length | 2048 samples | Sufficient for body resonance; keeps convolution fast |

## Gain Capping

At frequencies where the piezo has minimal energy, `Sxx` approaches zero and the transfer function blows up. The gain cap prevents this:

```python
eps = np.max(acc_sxx) * 10 ** (-max_gain_db / 10)  # regularization floor
h_fft = acc_sxy / (acc_sxx + eps)                    # regularized division

# Also clip magnitude directly
h_mag = np.clip(np.abs(h_fft), 0, max_gain)
h_fft = h_mag * np.exp(1j * np.angle(h_fft))        # preserve phase
```

This uses **two** safeguards: Tikhonov regularization (`eps` term) and hard magnitude clipping.

## Convolution

```python
def convolve_with_ir(piezo_audio, ir):
    result = fftconvolve(piezo_audio, ir, mode='full')  # scipy FFT-based
    result = result[:len(piezo_audio)]                   # truncate to original length
    result = result * (0.95 / np.max(np.abs(result)))    # normalize to -0.45 dB
    return result
```

Uses `scipy.signal.fftconvolve` for efficient frequency-domain convolution. The result is truncated to original length (discarding the convolution tail) and peak-normalized.

## Background Processing Pattern

IR generation runs in a `QThread` to avoid blocking the GUI:

```python
class IRWorker(QThread):
    finished = pyqtSignal(object, object, object, object)  # ir, freq_x, freq_y, info
    error = pyqtSignal(str)

    def run(self):
        try:
            ir, freq_x, freq_y, info = generate_ir_from_array(self._audio, self._sr)
            self.finished.emit(ir, freq_x, freq_y, info)
        except Exception as e:
            self.error.emit(str(e))
```

**Rules for QThread workers:**
- Never touch Qt widgets from the worker thread
- Emit results via signals — MainWindow handles them on the main thread
- Catch all exceptions and emit `error` signal
- Store reference to worker on MainWindow (`self._ir_worker`) to prevent garbage collection

## Frequency Response Plotting

The frequency response is computed from the final IR (not the raw transfer function):

```python
fftir4096 = fft(ir4096)
freq_y = 20 * np.log10(np.abs(fftir4096[0:2048]) + 1e-10)  # magnitude in dB
freq_x = sample_rate * np.arange(1, 2049) / 4096             # frequency axis in Hz
```

Plotted range: **40 Hz to 16 kHz** — covers the musically relevant range for acoustic instruments.

## Modifying the Algorithm — Guidelines

1. **Changing segment size**: Must be a power of 2 for FFT efficiency. Larger = better frequency resolution but fewer segments from a given recording.
2. **Changing IR length**: Longer IRs capture more reverb/resonance but increase convolution latency. 2048 samples at 48kHz = 42ms, which is suitable for body resonance.
3. **Alternative estimators**: If implementing H2 or Hv, maintain the same accumulator pattern but change the spectral density ratios.
4. **Overlap**: Currently uses non-overlapping segments. Adding 50% overlap would double the effective segment count but requires adjusting the loop logic.
5. **Normalization**: Both channels are normalized to -12 dB peak before IR generation (done in `MainWindow._on_generate_ir()`, not in `ir_processor.py`).

## Key scipy/numpy Functions Used

| Function | Import | Usage |
|----------|--------|-------|
| `fft` / `ifft` | `scipy.fft` | Forward/inverse FFT for spectral deconvolution |
| `fftconvolve` | `scipy.signal` | Efficient frequency-domain convolution |
| `hann` | `scipy.signal.windows` | Windowing function for spectral analysis |
| `np.conj` | `numpy` | Complex conjugate for cross-spectral density |
| `np.angle` | `numpy` | Phase extraction for gain-capped reconstruction |
