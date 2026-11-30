# 05. Mission 4: Nothing Lost (Loss Accounting, Label Alignment & Data Card)

## 1. Mathematical Predictions for the Full 144-Clip Run

The audio dataset consists of 144 one-second clips at 16 kHz:
- **Total Audio Duration**: 144.00 seconds.
- **Total Samples**: $144 \times 16,000 = \mathbf{2,304,000 \text{ samples}}$.
- **Packets Sent** ($spp = 320$ samples/packet):
  $$\text{Packets} = \frac{2,304,000}{320} = \mathbf{7,200 \text{ packets}}$$
- **Total Raw Payload** (16-bit `int16`):
  $$\text{Payload Bytes} = 2,304,000 \times 2 = \mathbf{4,608,000 \text{ bytes}}$$
- **Expected Feature Frames** ($\text{win} = 480, \text{hop} = 320$):
  $$\text{Frames} = 1 + \left\lfloor \frac{2,304,000 - 480}{320} \right\rfloor = 1 + \frac{2,303,520}{320} = \mathbf{7,199 \text{ frames}}$$

---

## 2. Full Zero-Loss Run Results (`speed=1.0`)

Streaming the complete 144 clips at real-time speed (`speed=1.0`) on COM at 2,000,000 baud with PSRAM storage:

| Metric | Predicted Value | Board Measured Value | Difference / Status |
|---|---|---|---|
| **Packets Sent** | 7,200 | 7,200 | 0 (100% delivered) |
| **Board `frames_ok`** | 7,200 | 7,200 | 0 (No frames dropped) |
| **Damaged Frames (`bad_crc`)** | 0 | 0 | 0 (No bit flips) |
| **Sequence Gaps (`seq_gaps`)** | 0 | 0 | 0 (Perfect continuity) |
| **Audio Samples Processed** | 2,304,000 | 2,304,000 | 0 (Complete audio) |
| **Bytes Stored in PSRAM** | 4,608,000 | 4,608,000 | 0 (Full recording in RAM) |
| **Feature Frames Received** | 7,199 | 7,199 | 0 (Zero lost features) |
| **UART Error Interrupts** | 0 | 0 | 0 (No hardware FIFO overflow) |

---

## 3. Handling Packet Loss & Preventing Label Shifting

### The Vulnerability in Naive Firmware
In the starter sketch, `first_sample` was computed by counting the samples actually received:
```cpp
// VULNERABLE CODE:
uint32_t first = st.samples - feat.c.win;
```
**Why this is dangerous:** If packet #10 is dropped on the wire, the board's sample counter lags behind by 320 samples. Consequently, **every subsequent feature frame from packet 11 to 7200 has its timestamp shifted by -320 samples**, causing downstream ML labels to become misaligned with the audio clips!

### The Firmware Fix
In `doorbell_board_starter.ino`, we derive the sample index directly from the **packet sequence number**:
```cpp
// ROBUST CODE in doorbell_board_starter.ino:
static void pushSamples(Stream &s, const uint8_t *p, size_t nbytes, uint32_t base) {
  // base is passed as: (uint32_t)seq * st.spp
  ...
  uint32_t first = base + i + 1 - feat.c.win;
  ...
}

// And in runStream():
if (gap) {
  st.seqGaps += seq - st.lastSeq - 1;
  fcount = 0; // NEVER splice a window across missing audio!
}
pushSamples(s, buf + 9, len, (uint32_t)seq * st.spp);
```

### Verification with `skip=(10, 11, 200)`
When tested with artificial drops on packets 10, 11, and 200:
1. `seq_gaps` correctly registered **3 missing packets** (960 samples).
2. `samples` received was exactly $2,304,000 - 960 = 2,303,040$.
3. Every single `first_sample` remained a strict multiple of 320 ($k \times 320$). **Zero label drift occurred**.

---

### Follow-up evidence

The [live 10-second repeat](../team_20_module2/results/mission4_skip_check.json)
detected three missing packets and five missing feature windows. Every
surviving timestamp and feature value matched the saved baseline.

| Link and setting | Best measured board rate | Loss in the sweep |
|---|---:|---|
| UART, 2 Mbaud, 20 ms hop | 5.83x | No loss observed within the tested rates |
| Native USB, 20 ms hop | 4.26x | 6x requested pacing and faster trials lost data |
| UART stress test, 10 ms hop | 3.79x | Loss started at 5x requested pacing |

The sweep uses accepted samples and board elapsed time. The logs record
requested pacing separately.

## 4. Labelling & Boundary Straddling Frames

A clip is exactly 16,000 samples (1.00 second) long. A feature window spans 480 samples (30 ms).
- A frame starting at `first` ends at `last = first + 480 - 1`.
- If `first // 16000 != last // 16000`, the window contains audio from the end of clip $C$ and the start of clip $C+1$.
- Across 144 consecutive clips, there are **143 clip boundaries**, creating exactly **143 straddling frames**.

### The Straddling Policy: Drop Them!
Because a straddling frame contains a hybrid mixture of two distinct acoustic events (e.g. half "on" and half "off"), assigning it a single class label introduces label noise.
```python
def label_frames(first_sample, win=480, clip_len=16000):
    first = np.asarray(first_sample, dtype=np.int64)
    cid_start = first // clip_len
    cid_end = (first + win - 1) // clip_len
    keep = (cid_start == cid_end) & (cid_start >= 0) & (cid_start < len(CLIPS))
    labels = np.array([CLIPS[i][1] for i in cid_start], dtype=object)
    return keep, cid_start, labels
```

### Dataset Statistics:
- **Total Frames Received**: 7,199 frames
- **Straddling Frames Dropped**: 143 frames
- **Retained Clean Frames**: $\mathbf{7,056 \text{ frames}}$
- **Frames Per Class** (6 classes: `on`, `off`, `stop`, `go`, `_unknown`, `_silence`):
  $$\frac{7,056}{6} = \mathbf{1,176 \text{ frames per class}}$$
  Exactly 49 clean, unambiguous feature frames per clip $\times$ 24 clips per class = **1,176 frames/class**!

---

## 5. Dataset File Generation: `team_20_features_i16_16k.npz`

Run `python mission4.py --offline` to verify and rebuild the labels from the
stored raw feature rows. Expand `class_summary` in the NPZ viewer to see
the dataset totals.

```python
np.savez_compressed(
    "team_20_features_i16_16k.npz",
    features=feats[keep].astype(np.float32),      # (7056, 40) log-mel dB
    label=np.asarray(labels[keep], dtype="U8"),   # (7056,) string class labels
    clip_id=cid[keep].astype(np.int32),           # (7056,) clip indices (0..143)
    first_sample=first[keep].astype(np.int64),    # (7056,) sample offsets
    features_all=feats.astype(np.float32),        # (7199, 40) raw unpruned
    first_sample_all=first.astype(np.int64)       # (7199,) raw sample offsets
)
```

---

## 6. Official Data Card

```markdown
# Data Card: Team 20 Doorbell Acoustic Acquisition Dataset

## 1. Dataset Overview
- **File Name:** `team_20_features_i16_16k.npz`
- **Authors:** Team 20 (Alapati Asrith, Tejas Kurnool, Adithya P, Mali Harsh Sanjay)
- **Subject:** Edge sensor acquisition sanity-check dataset for smart doorbell wake-word detection.
- **Hardware Platform:** ESP32-S3-DevKitC-1 N16R8 running at 240 MHz.

## 2. Acoustic Composition
- **Total Duration:** 144 one-second audio clips (144.0 s total).
- **Class Breakdown:** 24 clips each of `on`, `off`, `stop`, `go`, `_unknown`, and `_silence`.
- **Acoustic Environment:** Synthetic speech corpus mixed with team-specific room impulse response, 50/100 Hz mains hum, and a 6,405.8 Hz switching regulator whine.

## 3. Acquisition & Feature Parameters
- **Sampling Rate:** 16,000 Hz with windowed-sinc anti-aliasing filter enabled.
- **Format & Scale:** Signed 16-bit integer (`int16`), scale $S = 1.0$.
- **Window & Hop:** 480 samples (30 ms) symmetric Hann window, 320 samples (20 ms) hop.
- **Spectral Decomposition:** 512-point Radix-2 Cooley-Tukey FFT.
- **Mel Filterbank:** 40 triangular filters spaced on HTK scale from 20 Hz to 8,000 Hz.
- **Log Energy:** $10 \log_{10}(\max(\text{energy}, 10^{-10}))$.

## 4. Verification & Loss Accounting
- **Packets Transmitted:** 7,200 | Packets Received: 7,200 (100.0% delivery).
- **CRC Failures:** 0 | Sequence Gaps: 0 | Hardware UART FIFO Overflows: 0.
- **Boundary Handling:** Exactly 143 straddling frames spanning clip boundaries were dropped.
- **Final Clean Frames:** 7,056 frames (1,176 frames per class perfectly balanced).

## 5. Limitations & Intended Use
- **Intended Use:** Validating hardware streaming, on-chip feature extraction, and numerical consistency.
- **Do Not Use For:** Training a production deployment model (synthetic speech lacks human vocal variability) or evaluating microphone analog front-ends.
```
