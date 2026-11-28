# Implementation Guide: The Doorbell's Ears (Module 2)
**Edge AI · Sensor Data Acquisition on the ESP32-S3**

Welcome to the comprehensive implementation guide for Module 2. This directory contains detailed, reproducible instructions, theoretical derivations, code explanations, benchmarks, and architectural designs required to solve and submit every mission in this assignment.

---

## Guide Structure

| File | Content & Focus |
|---|---|
| [`01_hardware_setup_and_architecture.md`](01_hardware_setup_and_architecture.md) | ESP32-S3-DevKitC-1 N16R8 hardware details, Dual USB ports (UART Bridge vs Native USB CDC), Arduino IDE configuration, Flash & PSRAM settings, custom partition table (`partitions.csv`). |
| [`02_mission1_the_pipe.md`](02_mission1_the_pipe.md) | Theoretical data rates (16k/8k f32/i16/i8), UART 10-bit framing, USB CDC behavior, packet overhead analysis (samples per packet), real-time tables, return feature bandwidth. |
| [`03_mission2_sampling_quantisation_storage.md`](03_mission2_sampling_quantisation_storage.md) | Quantisation & scaling math ($S$), aliasing frequency formulas & spectra, SQNR evaluation on speech vs silence, SRAM vs PSRAM allocation limits, LittleFS `cmdSave()` implementation, power-cycle test. |
| [`04_mission3_features_on_the_board.md`](04_mission3_features_on_the_board.md) | Feature extraction pipeline (Hann window, FFT, Mel filterbanks, Log energy, MFCC), $O(N \cdot win)$ to $O(N \log N)$ radix-2 Cooley-Tukey optimization in C++, keeping numerical delta $< 0.05$ dB, latency benchmarks. |
| [`05_mission4_nothing_lost_and_dataset.md`](05_mission4_nothing_lost_and_dataset.md) | Streaming 144 clips, full loss accounting (CRC vs Seq gaps vs UART errors), sequence-derived `first_sample` to prevent label shift, straddling frame policy, `.npz` dataset export, formal Data Card. |
| [`06_mission5_domain_shift_and_classifier.md`](06_mission5_domain_shift_and_classifier.md) | Domain shift analysis, separating math error from quantization error, error heatmaps across mel bands and classes, nearest-centroid classifier training/testing, shipping setting defense. |
| [`07_submission_checklist_and_live_demo.md`](07_submission_checklist_and_live_demo.md) | Final deliverables checklist, One-Page Commitment Memo, LLM audit log, team role rotations, and preparation guide for the oral live check. |

---

## High-Level System Architecture

```
+-----------------------------------------------------------------------------------------+
|                                     LAPTOP (Python)                                      |
|                                                                                         |
|  team_audio.py / speech_pool.npz  -->  144 One-Second Audio Clips (16 kHz f32, [-1, 1]) |
|                                                    |                                    |
|                                         Quantise (int16, S=1.0)                         |
|                                                    |                                    |
|                                    Frame Pack (A5 5A + Seq + CRC)                       |
|                                                    |                                    |
|                                  board_link.py (Serial Stream)                          |
+--------------------------------------------|--------------------------------------------+
                                             | USB Cable (COM or Native USB)
                                             v
+-----------------------------------------------------------------------------------------+
|                                  ESP32-S3 (DevKitC-1 N16R8)                             |
|                                                                                         |
|  1. Rx Buffer (32 KB)  -->  Decode binary frame, verify CRC-32, check sequence gaps    |
|                                                                                         |
|  2. Audio Storage      -->  PSRAM (8 MB OPI, volatile)  --[SAVE]-->  Flash LittleFS     |
|                                                                      (7.2 MB partition) |
|  3. Feature Compute    -->  Dequantise to float32                                       |
|                             Hann Window (30 ms = 480 samples)                           |
|                             Fast Radix-2 FFT (512-pt, precomputed twiddles)             |
|                             Power Spectrum: |X|^2 / 512                                 |
|                             40 Mel Triangles (HTK scale, 20 Hz to 8 kHz)                |
|                             Log dB: 10 * log10(max(mel, 1e-10))                         |
|                                                    |                                    |
|  4. Back Channel       -->  Send 'F' frames back (first_sample, compute_us, 40 floats)  |
+--------------------------------------------|--------------------------------------------+
                                             | Wire (9,050 B/s)
                                             v
+-----------------------------------------------------------------------------------------+
|                                     LAPTOP (Python)                                      |
|                                                                                         |
|  Receive Features  -->  Loss accounting (0 lost, 0 corrupted)                           |
|                    -->  Drop 143 straddling boundary frames                             |
|                    -->  Export labelled dataset (7056 frames, 1176/class)               |
|                    -->  Validate Domain Shift vs Laptop NumPy pipeline (< 0.05 dB)       |
+-----------------------------------------------------------------------------------------+
```

---

## Quick Reference Commands

- **Find COM Ports:**
  ```powershell
  python board_link.py ports
  ```
- **Inspect Board Memory & Partitions:**
  ```powershell
  python board_link.py --port COM3 info
  ```
- **Generate Preview Audio:**
  ```powershell
  python team_audio.py 20
  ```
- **Run Full Verification Suite:**
  ```powershell
  python mission1.py
  python mission2.py
  python mission3.py
  python mission4.py
  python mission5.py --offline
  python make_report.py
  ```
