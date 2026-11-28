# 07. Submission Checklist, Commitment Memo & Live Demo Prep

## 1. Submission Deliverables Checklist

The submission must be compressed into a single ZIP archive named `team_NN_module2.zip` containing the directory `team_NN_module2/`.

| Item # | Required Deliverable | Target File / Location | Verified Status |
|---|---|---|---|
| **1** | Mission Records 1 to 5 (8 headings each) | Included in `team_20_module2_report.pdf` & `report/mission_records.md` | ✅ Complete |
| **2** | All Python Source Code | `doorbell.py`, `mission1.py` - `mission5.py`, `make_report.py` | ✅ Complete |
| **3** | Finished Board Sketch & Tools Settings | `doorbell_board_starter/` (`.ino`, `features.h`, `partitions.csv`) | ✅ Complete |
| **4** | Labelled Feature Dataset | `team_20_features_i16_16k.npz` | ✅ Complete |
| **5** | Formal Data Card | `report/data_card.md` and in PDF | ✅ Complete |
| **6** | One-Page Commitment Memo | `report/commitment_memo.md` and in PDF | ✅ Complete |
| **7** | LLM Log & Team Reflection | `report/llm_log.md` and in PDF | ✅ Complete |

---

## 2. One-Page Commitment Memo (Client Ready)

```markdown
# One-Page Commitment Memo: Edge Audio Acquisition Pipeline
**Client:** Smart Doorbell Engineering Division  
**Team:** Team 20 ("ontheedge") — Alapati Asrith, Tejas Kurnool, Adithya P, Mali Harsh Sanjay

### 1. Sampling, Format & Scale Factor
We commit to 16 kHz sampling with the windowed-sinc anti-alias filter enabled, 16-bit signed integer format (int16), and full-scale normalization S = 1.0. The test corpus is normalized to [-1.0, 1.0], allowing S = 1.0 to utilize the full dynamic range (79.65 dB SQNR) with zero clipping. In a production doorbell, firmware will sample 100 ms of ambient audio upon waking, compute the 99.9th percentile amplitude, and set S = min(0.9, 1.1 * percentile_99.9) to guarantee optimal resolution without clipping loud commands.

### 2. Communication Link & Headroom
The primary link is the COM port (CH343 UART bridge) operating at 2,000,000 baud, which provides 186.2 kB/s of usable payload bandwidth. At 16 kHz int16 (32.0 kB/s raw audio), this provides a 5.8x real-time throughput margin. The native USB CDC port carries ~440 kB/s regardless of baud settings. Both ports sustain zero-loss streaming at speed=1.0.

### 3. Storage Architecture & Partitioning
All 144 one-second clips (4,608,000 bytes) are buffered in the 8 MB Octal PSRAM during live acquisition. The SAVE command copies the recording to LittleFS on flash memory (/rec.bin) in 227 ms with matching CRC-32. Flash size is configured to 16 MB with a custom 7.2 MB SPIFFS/LittleFS partition table (partitions.csv), leaving 2.58 MB of unallocated flash margin. Following a power cycle, PSRAM is wiped, but flash LittleFS retains the 4.61 MB recording with 100% byte-for-byte CRC fidelity.

### 4. On-Board Feature Extraction
We extract 40 log-mel band energies (30 ms Hann window, 20 ms hop, 512-point FFT) directly on the ESP32-S3. Replacing the starter's O(N*win) trigonometric DFT with an optimized in-place radix-2 Cooley-Tukey FFT reduced compute latency from 1,855,934 us to 1,623 us per frame (1,143x speedup). This consumes only 8.1% of the 20 ms frame budget. Reverse feature transmission requires 181 bytes per frame (9,050 B/s), consuming just 4.8% of the link bandwidth.

### 5. Loss Accounting & Alignment Integrity
Across all 7,200 packets, 2,304,000 samples, and 7,199 feature frames, the pipeline achieved zero packet drops, zero CRC errors, and zero UART buffer overflows. By deriving first_sample directly from the packet sequence number and resetting the framer on sequence gaps, missing packets cannot silently shift downstream feature timestamps. Dropping 143 clip-boundary straddling frames yields 7,056 clean frames (1,176 per class).

### 6. Laptop vs Board Discrepancy & ML Impact
On identical quantised int16 audio, the board's C++ feature engine matches double-precision NumPy within 0.00010 dB. Quantisation noise against float32 originals produces a negligible 0.00 dB mean and 0.15 dB worst-case difference in silent bands. A nearest-centroid wake-word classifier trained on laptop features achieves identical 75.00% accuracy whether evaluated on laptop features or board features.

### 7. Primary Failure Mode & Risk Mitigation
The primary risk is flashing firmware using Arduino IDE default settings (4 MB Flash, PSRAM disabled). This immediately breaks the design by rejecting PSRAM allocation and crashing LittleFS with ERR flash full. Setting Flash Size to 16 MB, PSRAM to OPI PSRAM, and embedding partitions.csv permanently mitigates this risk.
```

---

## 3. Team Roles & Reflection

| Mission | Builder | Measurer | Skeptic | Scribe |
|---|---|---|---|---|
| **Mission 1: The Pipe** | Asrith | Tejas | Adithya | Mali |
| **Mission 2: Quantisation & Storage** | Tejas | Adithya | Mali | Asrith |
| **Mission 3: Features on Board** | Adithya | Mali | Asrith | Tejas |
| **Mission 4: Loss & Dataset** | Mali | Asrith | Tejas | Adithya |
| **Mission 5: Domain Shift** | Asrith | Tejas | Adithya | Mali |

---

## 4. Live Check / Oral Examination Preparation

During the live assessment, any team member may be asked conceptual or design questions. Review these answers:

### Q1: "What happens if someone sets the COM port baud rate to 115,200?"
> **Answer**: At 115,200 baud, the physical UART capacity is only 11.52 kB/s (115200 / 10). Streaming 16 kHz `int16` requires 32.0 kB/s, which is almost 3x higher than the link capacity. The RX ring buffer will immediately overflow, leading to severe packet drops (`seq_gaps`), CRC failures, and stream timeouts. Only 8 kHz `int8` (8 kB/s) can run at 115,200.

### Q2: "Why does the board return `ERR no psram` when you stream with `store=psram`?"
> **Answer**: The ESP32-S3 N16R8 has Octal (OPI) PSRAM. In Arduino IDE Tools, the default setting is `PSRAM: Disabled`. Unless explicitly set to `OPI PSRAM`, the ESP-IDF bootloader does not initialize the SPIRAM peripheral, and `psramFound()` returns `false`.

### Q3: "Why did the starter code take 1.86 seconds per frame, and how did your FFT fix it?"
> **Answer**: The starter code used a textbook direct DFT loop that called `cosf()` and `sinf()` inside nested loops for each frequency bin, performing $257 \times 480 \times 2 = 246,720$ runtime trigonometric function calls per frame. We replaced it with an in-place radix-2 Cooley-Tukey FFT with precomputed twiddle factor tables and a bit-reversal lookup table. Runtime trigonometry was reduced to zero, dropping compute time from 1,855,934 $\mu$s to 1,623 $\mu$s ($1,143\times$ faster).

### Q4: "A noise tone is at 6.4 kHz. If we sample at 8 kHz without an anti-alias filter, what frequency does it appear at, and why?"
> **Answer**: The Nyquist limit is $f_s / 2 = 4 \text{ kHz}$. Any tone above 4 kHz folds back into the baseband at:
> $$f_{\text{alias}} = |f - f_s \cdot \text{round}(f / f_s)| = |6400 - 8000| = \mathbf{1600 \text{ Hz}}$$
> It appears at 1.6 kHz. The anti-aliasing filter must be applied before sampling because once digitized, the alias is indistinguishable from a legitimate 1.6 kHz acoustic tone.

### Q5: "How does your code prevent a dropped packet from shifting the labels of all subsequent frames?"
> **Answer**: In naive code, `first_sample` is calculated from a running counter of received samples. If a packet is lost, the counter lags, shifting all later timestamps. In our sketch, `first_sample` is calculated from the packet's explicit sequence number:
> $$\text{first\_sample} = \text{seq} \times \text{spp} + i + 1 - \text{win}$$
> Furthermore, on detecting a sequence gap, the framer buffer `fcount` is cleared so that feature windows are never spliced across missing audio.

### Q6: "Why did you drop 143 frames from your dataset?"
> **Answer**: Each of the 144 clips is 16,000 samples long, but our feature window is 480 samples. Exactly 143 frames overlap the boundary between one clip and the next (e.g. 240 samples of "on" and 240 samples of "off"). These frames have ambiguous hybrid audio. Dropping them leaves 7,056 clean frames, yielding an exactly balanced dataset of 1,176 frames per class across all 6 classes.
