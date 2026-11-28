# 03. Mission 2: Sampling, Quantisation & Storage

## 1. Mathematical Quantisation & Scaling

Audio signals from `team_audio.py` arrive as normalized 32-bit floating point arrays in the interval $[-1.0, 1.0]$. To stream them efficiently over bandwidth-limited links, we quantise them to fixed-point integer representations.

### The Quantisation Equations
For $b$ bits ($b = 16$ or $b = 8$) and full-scale range $S > 0$:
$$q_{\max} = 2^{b-1} - 1, \quad q_{\min} = -2^{b-1}$$
$$q = \text{clip}\left( \text{round}\left( \frac{x}{S} \cdot q_{\max} \right), q_{\min}, q_{\max} \right)$$
$$\hat{x} = q \cdot \frac{S}{q_{\max}}$$

- **16-bit (`int16`)**: $q_{\max} = 32767, q_{\min} = -32768$. Represented as little-endian `<i2`.
- **8-bit (`int8`)**: $q_{\max} = 127, q_{\min} = -128$. Represented as signed 8-bit integers `int8`.

### Python Implementation (`doorbell.py`)
```python
import numpy as np

def quantise(x, bits: int = 16, S: float = 1.0):
    x = np.asarray(x, dtype=np.float32)
    qmax = 2 ** (bits - 1) - 1
    qmin = -2 ** (bits - 1)
    q = np.clip(np.round(x / S * qmax), qmin, qmax)
    return q.astype("<i2" if bits == 16 else np.int8)

def dequantise(q, bits: int = 16, S: float = 1.0):
    qmax = 2 ** (bits - 1) - 1
    return (np.asarray(q, dtype=np.float32) * (S / qmax)).astype(np.float32)

def pack(q, bits: int = 16) -> bytes:
    return q.tobytes()

def unpack(buf: bytes, bits: int = 16, S: float = 1.0):
    dtype = "<i2" if bits == 16 else np.int8
    q = np.frombuffer(buf, dtype=dtype)
    return dequantise(q, bits, S)
```

---

## 2. Aliasing, Spectra & The Anti-Alias Filter

### The Sampling Theorem & Frequency Folding
The Nyquist theorem states that an audio signal sampled at $f_s$ can only represent frequencies up to the Nyquist limit $f_{\text{Nyq}} = f_s / 2$. Any spectral component at frequency $f > f_s / 2$ folds back into the baseband at:
$$f_{\text{alias}} = \left| f - f_s \cdot \text{round}\left( \frac{f}{f_s} \right) \right|$$

### Case Study: Team 20 Switching-Regulator Whine
Team 20's audio pool includes a background switching-regulator whine at **$f_{\text{whine}} = 6,405.8 \text{ Hz}$**.

1. **At $f_s = 48,000$ Hz**:
   - $f_{\text{Nyq}} = 24,000$ Hz.
   - The whine is well below Nyquist and appears cleanly at **6,405.8 Hz**.
2. **At $f_s = 8,000$ Hz without filter (`antialias=False`)**:
   - $f_{\text{Nyq}} = 4,000$ Hz.
   - Nearest multiple of $f_s$: $\text{round}(6405.8 / 8000) \times 8000 = 8000$ Hz.
   - Folded alias frequency:
     $$f_{\text{alias}} = |6405.8 - 8000| = \mathbf{1,594.2 \text{ Hz}}$$
   - **Observation**: A loud, artificial tone appears at **1,594.2 Hz** — directly in the core frequency range of human speech formants (F2)!
3. **At $f_s = 8,000$ Hz with anti-alias filter (`antialias=True`)**:
   - A windowed-sinc low-pass filter with a cutoff at 3.6 kHz is applied prior to downsampling.
   - The whine is attenuated by **$> 45 \text{ dB}$**, eliminating the false peak from the baseband.

```
       UNFILTERED 8 kHz SAMPLING:
       High Frequency (6405 Hz) ------------+
                                            |
                                            v (folds across 4 kHz Nyquist boundary)
       Baseband Spectrum:       [ 0 Hz ... 1594 Hz ... 4000 Hz ]
                                           ^
                                           | Alias appears as a real tone!
```

> **Why the filter must be analogue / pre-sampling:** Once a continuous sound has been converted by an ADC or downsampled digitally without filtering, the aliased tone is mathematically identical to an original 1594 Hz acoustic wave. No post-processing filter can remove the alias without also notching out legitimate speech frequencies.

---

## 3. Signal-to-Quantisation-Noise Ratio (SQNR)

Quantisation error is the discrepancy between the continuous analogue value $x$ and its reconstructed value $\hat{x}$.

$$\text{SQNR (dB)} = 10 \log_{10} \left( \frac{\frac{1}{N}\sum x^2}{\frac{1}{N}\sum (x - \hat{x})^2} \right)$$

### Experimental Measurements Across Formats & Scale Factors

| Audio Clip | Bit Depth | Scale Factor ($S$) | SQNR (dB) | Percentage Clipped | Analysis |
|---|---|---|---|---|---|
| **Spoken Word** | 16-bit | 1.00 | **79.65 dB** | 0.00% | Pristine studio quality, virtually zero noise floor. |
| **Spoken Word** | 8-bit | 1.00 | **31.45 dB** | 0.00% | Audible hiss, but speech remains intelligible. |
| **Spoken Word** | 8-bit | 0.50 | **37.44 dB** | 0.00% | +6 dB gain in resolution; speech peaks stay under 0.5. |
| **Spoken Word** | 8-bit | 0.25 | **14.70 dB** | **2.77%** | **Catastrophic clipping**: Speech peaks $> 0.25$ flat-top. |
| **Room Silence**| 16-bit | 1.00 | **72.29 dB** | 0.00% | Accurately preserves ambient room reverberation. |
| **Room Silence**| 8-bit | 1.00 | **24.02 dB** | 0.00% | Quiet signals fall into lowest few quantization steps. |
| **Room Silence**| 8-bit | 0.50 | **30.07 dB** | 0.00% | +6 dB improvement in quiet resolution. |
| **Room Silence**| 8-bit | 0.25 | **36.07 dB** | 0.00% | Highest resolution on silence, but clips speech! |

### The Scale Factor ($S$) Trade-off
Reducing $S$ acts like an analogue pre-amplifier: it shrinks the step size $\Delta = \frac{S}{q_{\max}}$, improving quiet SQNR by $\approx 6 \text{ dB}$ for every halving of $S$. However, if $|x| > S$, the signal clips harshly, ruining accuracy.

#### Production Doorbell Scale Selection:
In a real deployment, the doorbell cannot know the volume of a spoken word in advance. The firmware should continuously buffer 100 ms of pre-roll ambient audio, compute the 99.9th percentile amplitude, and choose:
$$S = \min\left(0.9, 1.1 \times \text{percentile}_{99.9}(|x|)\right)$$
For our dataset where all audio is normalized to $[-1, 1]$, **$S = 1.0$ in 16-bit** is optimal.

---

## 4. Storage Architecture: SRAM vs PSRAM vs Flash

The client requires the doorbell to store the full 144-clip recording (4.608 MB) and ensure it survives a power cut.

```
+-----------------------------------------------------------------------------------------+
|                                    ESP32-S3 MEMORY MAP                                  |
|                                                                                         |
|  1. Internal SRAM (~512 KB Total)                                                       |
|     - Largest Contiguous Allocatable Block: ~140 KB - 180 KB                            |
|     - Max 16 kHz i16 Recording: ~4.5 - 5.6 seconds (Fails 144 clips!)                   |
|                                                                                         |
|  2. External Octal PSRAM (8 MB Total, MALLOC_CAP_SPIRAM)                                 |
|     - Allocatable Heap: > 7.5 MB contiguous                                            |
|     - Stores all 144 clips in RAM during live streaming (4.608 MB)                      |
|     - Volatile: Lost when power is disconnected                                         |
|                                                                                         |
|  3. LittleFS on 16 MB NOR Flash (7.2 MB Partition)                                      |
|     - Non-Volatile: Survives power cycle and firmware restarts                          |
|     - SAVE command writes PSRAM buffer to /rec.bin                                      |
+-----------------------------------------------------------------------------------------+
```

### Implementing `cmdSave()` in `doorbell_board_starter.ino`
```cpp
static void cmdSave(Stream &s) {
  if (!fsOk) { s.printf("ERR no filesystem\n"); return; }
  if (!storeBuf || !storeLen) { s.printf("ERR nothing stored\n"); return; }
  
  // 1. Remove previous recording to release LittleFS blocks
  if (LittleFS.exists(REC_PATH)) {
    LittleFS.remove(REC_PATH);
  }
  
  // 2. Verify sufficient free space
  size_t freeb = LittleFS.totalBytes() - LittleFS.usedBytes();
  if (storeLen > freeb) {
    s.printf("ERR flash full need=%u free=%u\n", (unsigned)storeLen, (unsigned)freeb);
    return;
  }
  
  // 3. Write in 4096-byte chunks and calculate CRC-32
  uint32_t t0 = micros();
  File f = LittleFS.open(REC_PATH, "w");
  if (!f) { s.printf("ERR cannot open %s\n", REC_PATH); return; }
  
  static uint8_t ch[4096];
  size_t off = 0;
  uint32_t c = 0xFFFFFFFFu;
  while (off < storeLen) {
    size_t k = min(sizeof(ch), storeLen - off);
    memcpy(ch, storeBuf + off, k);
    if (f.write(ch, k) != k) {
      f.close();
      s.printf("ERR short write at %u\n", (unsigned)off);
      return;
    }
    c = crcRaw(c, ch, k);
    off += k;
  }
  f.close();
  uint32_t us = micros() - t0;
  
  s.printf("OK SAVE n=%u us=%u crc=%08x\n", (unsigned)storeLen, (unsigned)us, (unsigned)~c);
}
```

### Power-Cycle Survival Test
1. Stream 3 clips (96,000 bytes) into PSRAM (`store="psram"`).
2. Execute `b.save()` $\to$ writes to Flash `/rec.bin`.
3. Check CRCs:
   - Python transmitted CRC: `652e7834`
   - Board PSRAM CRC: `652e7834`
   - Board Flash CRC: `652e7834`
4. Disconnect USB power completely (or trigger a hardware DTR/RTS reset).
5. Reconnect and inspect:
   - `b.crc("psram")` $\to$ Returns $0$ bytes (RAM wiped clean on power loss).
   - `b.crc("flash")` $\to$ Returns **`652e7834`** (100% byte-for-byte persistence!).
   - `b.dump("flash")` matches the original Python bytes identically.
