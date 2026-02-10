---
name: modifying-ir-algorithm
description: Use when changing the IR generation algorithm, spectral deconvolution parameters, convolution behavior, or adding new DSP processing stages to the Body IR Generator app
---

# Modifying the IR Algorithm

## Overview

The IR algorithm is the core of this app. Changes to it directly affect audio quality. Modifications must be made carefully with clear understanding of the signal processing math.

**Core principle:** Understand the math before changing the code. Test with real audio, not just unit tests.

## When to Use

- Changing segment size, count, or selection criteria
- Modifying the H1 estimator or switching to H2/Hv
- Adjusting gain capping or regularization
- Changing IR length
- Adding pre/post-processing stages (filtering, smoothing)
- Modifying the convolution or normalization

## Before Making Changes

1. **Read `ir_processor.py` completely** — understand every line
2. **Read the dsp-ir-processing skill** — understand the theory
3. **Identify what you're changing and why** — document the goal
4. **Preserve the existing interface** — `generate_ir_from_array()` returns `(ir, freq_x, freq_y, info)`

## Safe Modification Zones

### Segment Selection Parameters

These can be tuned without changing the algorithm:

```python
N = 2 ** 17        # Segment size — must be power of 2
nstart = 3         # First segment to check
nlast = 15         # Last segment to check
num_segments = 8   # Target number of good segments
clip_threshold = 0.999    # Currently hardcoded
quiet_threshold = 0.178   # ~-15 dB, currently hardcoded
```

**Safe to change:** Thresholds, start/stop indices, segment count.
**Risk:** Changing N affects frequency resolution and minimum recording length.

### Gain Capping

```python
max_gain_db = 100   # Maximum amplification allowed
```

**Safe to change:** The dB value. Lower = less noise, more muffled. Higher = more noise, brighter.
**Risk:** Too low cuts useful frequencies. Too high amplifies noise.

### IR Length

```python
ir_2048 = ir4096[0:2048]  # Output IR length
```

**Safe to change:** The truncation point. Must be <= 4096 (half of N/2^5... actually it's set from ir4096 which is 4096 samples from the IFFT).
**Risk:** Shorter = less resonance captured. Longer = more latency in convolution.

## Dangerous Modification Zones

### The H1 Accumulator

```python
acc_sxy += np.conj(pupfft) * micfft   # Cross-spectral density
acc_sxx += np.abs(pupfft) ** 2         # Auto-spectral density
```

**Danger:** Changing the accumulation formula changes the estimator type entirely.
- `conj(X) * Y / |X|²` = H1 (noise on output)
- `|Y|² / conj(Y) * X` = H2 (noise on input)
- Getting these wrong produces unusable IRs

### Regularization

```python
eps = np.max(acc_sxx) * 10 ** (-max_gain_db / 10)
h_fft = acc_sxy / (acc_sxx + eps)
```

**Danger:** The eps calculation is tied to max_gain_db. Changing one without the other creates inconsistency between Tikhonov regularization and the hard magnitude clipping that follows.

### Phase Reconstruction

```python
h_fft = h_mag * np.exp(1j * np.angle(h_fft))
```

**Danger:** This preserves original phase while applying gain capping to magnitude only. Modifying this incorrectly (e.g., zeroing phase, using minimum phase) fundamentally changes the IR character.

## Adding a New Processing Stage

If adding pre-processing (before IR generation) or post-processing (after):

### Pre-processing (before IR generation)

Add in `MainWindow._on_generate_ir()`, after normalization but before passing to IRWorker:

```python
normalized = np.column_stack([
    _normalize_to_db(self._recording_data[:, 0], -12.0),
    _normalize_to_db(self._recording_data[:, 1], -12.0),
])

# NEW: Add pre-processing here
# normalized = my_preprocess(normalized)

self._ir_worker = IRWorker(normalized, self._recording_sr, parent=self)
```

### Post-processing (after IR generation)

Add in `MainWindow._on_ir_finished()`, after receiving the IR:

```python
def _on_ir_finished(self, ir, freq_x, freq_y, info):
    # NEW: Add post-processing here
    # ir = my_postprocess(ir)

    self._ir = ir
    self._convolved = convolve_with_ir(piezo, ir)
```

### Inside the algorithm

Add to `generate_ir_from_array()` in `ir_processor.py`. Maintain the return signature:

```python
return ir_2048, freq_x, freq_y, info
```

If adding new info, extend the `info` dict — don't change existing keys.

## Testing Changes

1. **Load a known-good recording** — use Save/Load Recording to preserve test material
2. **Generate IR with original algorithm** — save the IR
3. **Apply your change** — generate IR again
4. **A/B compare** — use Play Piezo+IR to compare old vs new IR
5. **Check frequency response plot** — look for unexpected peaks, dips, or noise floor changes
6. **Test edge cases:**
   - Very quiet recording
   - Very loud (near-clipping) recording
   - Short recording (minimum segments)
   - Different instruments / tonal characteristics

## Common Mistakes

| Mistake | Consequence |
|---------|-------------|
| Changing N without updating IR truncation | IR may exceed expected length |
| Removing regularization (eps) | Division by zero at low-energy frequencies |
| Using `fft` from numpy instead of scipy | Different normalization conventions |
| Forgetting to window segments | Spectral leakage, poor IR quality |
| Changing accumulator without understanding H1 vs H2 | Wrong estimator, noise amplification |
| Not normalizing inputs to -12 dB | Segment rejection thresholds no longer valid |
