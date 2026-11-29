# Beginner's Comprehensive Glossary & Terminology Guide
## AI255TBD Edge AI · Module 2: The Doorbell's Ears (Team 20)

This guide explains **every single term, acronym, concept, and number** from your live terminal test in plain, beginner-friendly language with analogies and full forms.

---

# Table of Contents
1. [General Hardware & Platform Terms](#1-general-hardware--platform-terms)
2. [Part 1: Board Connection & Memory (info())](#2-part-1-board-connection--memory-info)
3. [Part 2: Audio Streaming & Digital Signal Processing](#3-part-2-audio-streaming--digital-signal-processing)
4. [Part 2 Checkpoint 3: Board Execution Summary Metrics](#4-part-2-checkpoint-3-board-execution-summary-metrics)
5. [Part 3: Flash Storage, CRC, & Power-Cycle Testing](#5-part-3-flash-storage-crc--power-cycle-testing)
6. [Part 4: Loss Accounting & Machine Learning Dataset](#6-part-4-loss-accounting--machine-learning-dataset)

---

# 1. General Hardware & Platform Terms

### `ESP32-S3`
- **Full Form:** Espressif Systems 32-bit Microcontroller, S3 Series.
- **What it is:** The small computer chip (microcontroller) powering the smart doorbell. It contains two processor cores running at 240 MHz, Wi-Fi, Bluetooth, and special vector instructions designed to accelerate AI and audio math.

### `DevKitC-1`
- **Full Form:** Development Kit C, Revision 1.
- **What it is:** The physical circuit board (PCB) that holds the ESP32-S3 chip, USB-C ports, buttons (BOOT and RESET), status LEDs, and pin headers so you can connect wires and test software easily on your desk.

### `N16R8`
- **Full Form:** 
  - **N16:** 16 Megabytes of NOR Flash Memory.
  - **R8:** 8 Megabytes of Octal (OPI) PSRAM.
- **What it is:** The hardware code describing the memory chips bundled inside the metal shield of your ESP32-S3 module:
  - 16 MB permanent storage (like your laptop's SSD/hard drive).
  - 8 MB fast volatile memory (like your laptop's RAM).

### `COM3`
- **Full Form:** Communication Port 3.
- **What it is:** The identifier assigned by the Windows operating system to the USB cable connected to your board. It acts like a two-way digital pipe between your Python script on the laptop and the microcontroller.

### `UART`
- **Full Form:** Universal Asynchronous Receiver-Transmitter.
- **What it is:** A classic hardware serial communication protocol. "Asynchronous" means there is no shared clock wire between laptop and board; instead, both sides agree beforehand on a speed (baud rate) and package each byte with a "start bit" and a "stop bit".

### `Baud Rate (2,000,000 baud)`
- **What it is:** The transmission speed across the serial cable in **signal symbols (bits) per second**.
- **In plain terms:** At 2,000,000 baud, the link pulses 2 million bits per second. Since UART requires 10 physical bits to send 1 byte (1 start bit + 8 data bits + 1 stop bit), 2,000,000 baud delivers approximately $200,000$ bytes per second ($200\text{ kB/s}$) of raw data capacity.

---

# 2. Part 1: Board Connection & Memory (info())

```
CPU Clock Frequency:     240 MHz
Internal Heap Free:      291,724 bytes (largest block: 237,556 bytes)
Octal PSRAM Total Size:  8,388,608 bytes (8.0 MB OPI)
Octal PSRAM Free Heap:   3,632,092 bytes (largest block: 3,538,932 bytes)
SPI Flash Chip Size:     16,777,216 bytes (16.0 MB)
LittleFS Partition Size: 7,208,960 bytes (6.88 MB)
LittleFS Space Used:     4,628,480 bytes
Current RAM Storage:     4,608,000 bytes (where: psram)
```

### `info()`
- **What it is:** A text command sent over the serial port. The board responds with a single line of memory and hardware statistics so Python can verify what resources are available.

### `CPU Clock Frequency (240 MHz)`
- **Full Form:** Central Processing Unit Clock Frequency (240 MegaHertz).
- **What it is:** The heartbeat of the microcontroller. "240 MHz" means the chip's internal clock ticks **240 million times every second**. Higher clock speed allows the board to compute complex math (like the Fast Fourier Transform) in mere milliseconds.

### `Internal Heap Free (291,724 bytes)`
- **What it is:** The remaining unused dynamic memory inside the ESP32-S3 chip's built-in Static RAM (SRAM).
- **Analogy:** Think of this as your desk space for immediate calculations. The chip has ~512 KB total, and ~291 KB is currently available for short-term program variables.

### `Largest Block (237,556 bytes)`
- **What it is:** The largest single, continuous (unfragmented) piece of memory available in the internal heap.
- **Why it matters:** Even if you have 291 KB of total free memory, if it is broken up into tiny chunks (fragmentation), you cannot allocate a single 250 KB audio buffer. The largest contiguous piece is 237 KB, which can only hold ~7 seconds of 16-bit audio. This proves SRAM is too small to hold all 144 clips!

### `Octal PSRAM (8,388,608 bytes / 8.0 MB OPI)`
- **Full Form:** Octal Peripheral Interface Pseudo-Static Random Access Memory.
- **What it is:** A large external RAM chip sitting right next to the processor.
  - **"Octal" (OPI):** It uses 8 parallel data wires to communicate, transferring data twice as fast as older quad-SPI chips.
  - **"Pseudo-Static":** It is physically dynamic RAM (DRAM), but includes internal refresh circuitry so it behaves like static RAM (SRAM).
  - **Size:** Exactly $8 \times 1024 \times 1024 = \mathbf{8,388,608\text{ bytes}}$ (8 MB).
- **Why it matters:** This is where the board temporarily buffers the 4.61 MB audio recording as sound arrives.

### `SPI Flash Chip Size (16,777,216 bytes / 16.0 MB)`
- **Full Form:** Serial Peripheral Interface Flash Memory.
- **What it is:** The permanent non-volatile storage chip (like the SSD of the microcontroller). It stores the compiled program firmware and filesystem data. Unlike RAM, data in flash **does not disappear** when power is turned off.
- **Size:** Exactly $16 \times 1024 \times 1024 = \mathbf{16,777,216\text{ bytes}}$ (16 MB).

### `LittleFS Partition Size (7,208,960 bytes / 6.88 MB ~ 7.2 MB)`
- **Full Form:** Little File System.
- **What it is:** A lightweight filesystem specifically designed for microcontrollers and NOR flash memory. It provides features like wear leveling (spreading writes across the chip so it doesn't wear out) and resilience against sudden power loss.
- **Partition:** A boundary drawn inside the 16 MB flash chip. We configured our custom `partitions.csv` to give LittleFS **7.2 MB** so that our 4.61 MB audio file (`/rec.bin`) fits comfortably with 2.58 MB of spare room.

### `LittleFS Space Used (4,628,480 bytes)`
- **What it is:** The space currently occupied on the flash filesystem. This represents the saved audio recording (`4,608,000 bytes`) plus a small amount of filesystem metadata block allocation (`20,480 bytes`).

### `Current RAM Storage (4,608,000 bytes, where: psram)`
- **What it is:** Confirms that the audio stream currently in memory occupies 4,608,000 bytes and is physically residing in external PSRAM.

---

# 3. Part 2: Audio Streaming & Digital Signal Processing

```
Audio Duration:        144.0 seconds (144 clips)
Format & Scale:        16 kHz, int16, Scale S = 1.0, Anti-alias Filter ON
Payload Size:          4,608,000 bytes (7,200 packets @ 320 spp)
Feature Spec:          30 ms window (480), 20 ms hop (320), 512-pt FFT, 40 Mel bands
Storage Target:        8 MB Octal PSRAM (store='psram')
Transmission Speed:    4.0x (36.0 seconds transmission time)
UART Link Speed:       2,000,000 baud
```

### `Audio Duration (144.0 seconds, 144 clips)`
- **What it is:** The full test recording consisting of 144 individual 1-second audio recordings concatenated end-to-end (24 clips each of "on", "off", "stop", "go", other words, and silence).

### `16 kHz (Sampling Rate)`
- **Full Form:** 16 KiloHertz = 16,000 samples per second.
- **What it is:** How often the audio signal is measured. To record sound, a microphone measures acoustic air pressure at discrete moments in time. 16 kHz means taking **16,000 measurements every second**. According to the Nyquist theorem, 16 kHz sampling can represent audio frequencies up to $8\text{ kHz}$ ($16 / 2$), which covers all fundamental frequencies and formants of human speech.

### `int16 (Audio Format)`
- **Full Form:** Signed 16-bit Integer.
- **What it is:** The precision of each audio measurement:
  - 16 bits = 2 bytes per measurement.
  - Values range from **$-32,768$ to $+32,767$**.
  - Compared to 8-bit audio (which sounds like an old walkie-talkie with loud hiss), 16-bit audio provides CD-quality signal clarity with 79 dB of signal-to-noise ratio.

### `Scale Factor (S = 1.0)`
- **What it is:** The scaling multiplier used to convert normalized floating-point numbers (between $-1.0$ and $+1.0$) into 16-bit integer values:
  $$q = \text{round}\left( \frac{x}{S} \times 32767 \right)$$
  When $S = 1.0$, an audio sample of $+1.0$ maps to $+32767$, using the entire dynamic range of the 16-bit integer without any clipping.

### `Anti-alias Filter ON`
- **What it is:** A digital low-pass filter (windowed-sinc) applied *before* downsampling the audio.
- **Why it matters:** If you sample audio at 8 kHz or 16 kHz without filtering, high-frequency electrical noises (like Team 20's 6,405.8 Hz switching regulator whine) fold across the half-sampling boundary into low frequencies (1,594.2 Hz) and sound like loud, fake tones. The anti-alias filter removes these high frequencies before sampling occurs.

### `Payload Size (4,608,000 bytes)`
- **The Math:**
  $$\text{Payload} = 144\text{ seconds} \times 16,000\text{ samples/sec} \times 2\text{ bytes/sample} = \mathbf{4,608,000\text{ bytes}} \approx 4.40\text{ MB}$$
- **In plain terms:** The exact number of uncompressed binary audio bytes sent across the cable.

### `Packets (7,200 @ 320 spp)`
- **Full Form:** `spp` = Samples Per Packet.
- **What it is:** Data is not sent as one giant 4.6 MB blob; it is broken into 7,200 small envelopes (packets):
  $$\text{Packets} = \frac{2,304,000\text{ total samples}}{320\text{ samples/packet}} = \mathbf{7,200\text{ packets}}$$
  Each packet carries 320 samples ($640\text{ bytes}$, or 20 milliseconds of audio).

### `Feature Spec (30 ms window, 20 ms hop, 512-pt FFT, 40 Mel bands)`
This is the **recipe** used by the smart doorbell to turn raw sound into a fingerprint that a machine learning model can understand:
1. **Window (30 ms = 480 samples):** We examine sound in chunks of 30 milliseconds (480 audio measurements).
2. **Hann Window:** Multiplies the 480 samples by a smooth bell-shaped curve so the edges taper to zero, preventing false high-frequency artifacts.
3. **512-pt FFT (Fast Fourier Transform):** We zero-pad the 480 samples to 512 and run a Cooley-Tukey Radix-2 FFT. This converts the sound from the **time domain** (amplitude over time) into the **frequency domain** (energy at each pitch).
4. **40 Mel Bands:** The human ear does not perceive pitch linearly; we hear differences between 100 Hz and 200 Hz much better than 7,000 Hz and 7,100 Hz. The Mel scale stretches low frequencies and compresses high frequencies using 40 overlapping triangular filters to mimic human hearing.
5. **Log Energy (dB):** Converts the energy in each band to a logarithmic decibel (dB) scale ($10 \log_{10}(\text{energy})$), matching how humans perceive volume.

### `Transmission Speed (4.0x)`
- **What it is:** Streaming 4 times faster than real-time playback.
- **In plain terms:** 144 seconds of audio is sent and processed across the cable in only **36.09 seconds** ($144 / 4 = 36$).

---

# 4. Part 2 Checkpoint 3: Board Execution Summary Metrics

```
Packets Received (OK):   7201 / 7,200
Damaged Packets (bad_crc): 0
Missing Packets (seq_gaps):0
Audio Samples Processed: 2,304,000 / 2,304,000
Bytes Buffered in PSRAM: 4,608,000 / 4,608,000
Storage Full Flag:       0
Feature Frames Sent:     7,199 / 7,199
Average Compute Latency: 1,629 us per frame (Budget: 20,000 us -> 8.1% CPU)
Peak Compute Latency:    1,813 us per frame
Hardware UART Errors:    0
Stream Exit Reason:      'end'
```

### `Packets Received (OK: 7201 / 7,200)`
- **What it is:** The board successfully unpacked 7,200 audio data packets (`'D'`) plus 1 end-of-stream control packet (`'E'`) = **7,201 total frames**.

### `Damaged Packets (bad_crc: 0)`
- **What it is:** A counter of packets whose data got corrupted or scrambled by electrical noise on the wire.
- **Result (0):** Exactly zero bytes were corrupted.

### `Missing Packets (seq_gaps: 0)`
- **What it is:** Every packet has a sequence number ($0, 1, 2, \dots, 7199$). If packet 10 arrives right after packet 8, `seq_gaps` increments because packet 9 was dropped.
- **Result (0):** Exactly zero packets were dropped.

### `Audio Samples Processed (2,304,000)`
- **What it is:** The board ingested all $144 \times 16,000 = \mathbf{2,304,000}$ individual sound measurements without skipping a single one.

### `Bytes Buffered in PSRAM (4,608,000)`
- **What it is:** Confirms that all 4.61 MB of raw audio were saved into the 8 MB Octal PSRAM chip during streaming.

### `Storage Full Flag (0)`
- **What it is:** A safety indicator. If the audio exceeded the allocated buffer size in RAM, this flag would increment.
- **Result (0):** No buffer overflow occurred.

### `Feature Frames Sent (7,199)`
- **The Math:**
  $$\text{Frames} = 1 + \left\lfloor \frac{2,304,000\text{ samples} - 480\text{ window}}{320\text{ hop}} \right\rfloor = 1 + \frac{2,303,520}{320} = \mathbf{7,199\text{ frames}}$$
- **What it is:** The board calculated exactly 7,199 log-mel feature snapshots (one every 20 milliseconds) and sent them back to the laptop over serial.

### `Average Compute Latency (1,629 us per frame)`
- **Full Form:** $\mu$s = Microseconds ($1\text{ us} = \frac{1}{1,000,000}\text{ second}$).
- **What it is:** The time the ESP32-S3 CPU spent calculating the Hann window, Radix-2 FFT, and 40 Mel bands for a single frame:
  $$1,629\text{ }\mu\text{s} = \mathbf{1.629\text{ milliseconds}}$$
- **Why this is a breakthrough:**
  - The starter code took **$1,855,934\text{ }\mu\text{s}$ (1.86 seconds per frame)**!
  - Our optimized C++ Radix-2 FFT takes only **$1.63\text{ ms}$** ($1,137\times$ faster).

### `Budget: 20,000 us -> 8.1% CPU`
- **What it is:** Because the hop size is 20 milliseconds (20,000 $\mu$s), a new audio frame arrives every 20,000 $\mu$s. To keep up in real time, feature calculation *must* take less than 20,000 $\mu$s.
- **CPU Load:**
  $$\text{CPU Utilization} = \frac{1,629\text{ }\mu\text{s}}{20,000\text{ }\mu\text{s}} = \mathbf{8.14\%}$$
  The CPU spends only 8.1% of its time calculating features, leaving **91.9% of the CPU free** to run wake-word neural networks or handle Wi-Fi!

### `Peak Compute Latency (1,813 us)`
- **What it is:** The slowest single frame among all 7,199 frames calculated. Even at its peak ($1.81\text{ ms}$), it is still well under the 20 ms budget.

### `Hardware UART Errors (0)`
- **What it is:** Low-level hardware interrupt errors triggered by the serial hardware (such as FIFO buffer overflows or framing bit errors).
- **Result (0):** Clean serial communication with zero hardware faults.

### `Stream Exit Reason ('end')`
- **What it is:** The stream terminated cleanly because Python sent the `'E'` (End-of-stream) packet, rather than terminating due to a timeout or buffer overflow.

---

# 5. Part 3: Flash Storage, CRC, & Power-Cycle Testing

```
Bytes Written to Flash:  4,608,000 bytes
Write Duration:          35,246,981 us (35.25 s)
Flash File CRC:          0x03d8b1c1
Transmitted Audio CRC:   0x03d8b1c1
CRC Match Status:        MATCHES IDENTICALLY [OK]
LittleFS Free Space:     2,580,480 bytes remaining

PSRAM Buffer (Volatile):   0 bytes (CRC: 0x00000000) -> WIPED [EXPECTED]
Flash LittleFS (Non-Vol):  4,608,000 bytes (CRC: 0x03d8b1c1) -> 100% PRESERVED!
Byte-for-byte Match:     IDENTICAL (0 bytes corrupted) [OK]
```

### `SAVE Command`
- **What it is:** A text command that instructs the ESP32-S3 firmware to read the 4,608,000 bytes buffered in PSRAM and write them into a permanent file named `/rec.bin` inside LittleFS on the physical NOR flash chip.

### `Write Duration (35.25 s)`
- **What it is:** The time taken by the flash memory hardware to write 4.61 megabytes. NOR flash writes data page-by-page in 4 KB blocks, averaging $\sim 130\text{ kB/s}$.

### `CRC (Cyclic Redundancy Check) — 0x03d8b1c1`
- **Full Form:** Cyclic Redundancy Check 32-bit (CRC-32, polynomial `0xEDB88320`).
- **What it is:** A mathematical hash fingerprint calculated over all 4,608,000 bytes.
- **Why it matters:** If even a single bit out of 36,864,000 bits flipped from a 0 to a 1, the CRC would change completely.
  - Python Transmitted CRC: `0x03d8b1c1`
  - Flash LittleFS CRC: `0x03d8b1c1`
  - **Verdict:** Mathematical proof that the file stored in flash matches what Python transmitted with 100% precision.

### `Volatile vs Non-Volatile Memory`
- **Volatile Memory (PSRAM / SRAM):** Super fast memory that requires continuous electrical power to maintain its state. When you unplug the USB cable, **all data stored in PSRAM is instantly wiped to 0**.
- **Non-Volatile Memory (Flash LittleFS):** Traps electrons in floating-gate transistors. It retains data indefinitely **with zero electrical power**.

### `Physical Power-Cycle Test`
- **What it proves:** You physically unplugged the USB cable (cutting all power), waited 2 seconds, and plugged it back in:
  - `PSRAM` returned **0 bytes** (proving volatile RAM was wiped).
  - `Flash LittleFS` returned **4,608,000 bytes with matching CRC `0x03d8b1c1`** (proving permanent non-volatile survival).

### `dump("flash")`
- **What it is:** The laptop asks the board to read the file `/rec.bin` off flash memory and send every byte back over serial. Python compared all 4.61 million bytes and confirmed: **`Byte-for-byte Match: IDENTICAL`**.

---

# 6. Part 4: Loss Accounting & Machine Learning Dataset

```
Packets Transmitted          7,200             7,200
Damaged Packets (bad_crc)    0                 0
Missing Packets (seq_gaps)   0                 0
Audio Samples Ingested       2,304,000         2,304,000
Feature Frames Returned      7,199             7,199
Lost Feature Frames          0                 0

Total Raw Stream Frames:            7,199 frames
Clip Boundary Straddling Dropped:   143 frames
Clean Retained Feature Frames:      7,056 frames
Feature Dimensions per Frame:       40 (40 log-mel bands in dB)
Total Distinct Audio Clips:         144 clips (1.00 s each)

Breakdown of Clean Frames per Class:
on             24 clips       49 frames       1176 frames
off            24 clips       49 frames       1176 frames
stop           24 clips       49 frames       1176 frames
go             24 clips       49 frames       1176 frames
_unknown       24 clips       49 frames       1176 frames
_silence       24 clips       49 frames       1176 frames
Total Balanced Dataset:                       7,056 frames
```

### `Loss Accounting`
- **What it is:** An end-to-end audit comparing what was sent by the laptop against what was received, stored, and calculated by the microcontroller. It proves that no sound went missing anywhere in the pipeline.

### `Sequence-Derived Alignment (Preventing Label Shift)`
- **The Problem:** In naive microcontroller firmware, the timestamp of a feature frame (`first_sample`) is calculated from a running counter of received samples. If a packet gets dropped on the wire, the counter falls behind by 320 samples. **Every subsequent frame for the rest of the stream would have its timestamp shifted by -320 samples, misaligning all audio labels!**
- **The Firmware Fix:** In [`doorbell_board_starter.ino`](../doorbell_board_starter/doorbell_board_starter.ino), we calculate timestamps directly from the packet's explicit sequence number:
  $$\text{first\_sample} = \text{seq} \times \text{spp} + i + 1 - \text{win}$$
  Even if packet 10 is dropped, packet 11 still knows its exact absolute position ($11 \times 320 = 3520$). **Zero label drift can ever occur.**

### `team_20_features_i16_16k.npz`
- **Full Form:** NumPy Zipped Archive (.npz).
- **What it is:** A compressed binary file containing the final dataset ready for training a wake-word neural network:
  - `features`: The $(7056, 40)$ matrix of 40 log-mel features.
  - `label`: Array of class names (`on`, `off`, `stop`, `go`, etc.).
  - `clip_id`: Which of the 144 clips each frame belongs to ($0 \dots 143$).
  - `first_sample`: The exact sample index where each analysis window started.

### `Clip Boundary Straddling Frames (143 Dropped)`
- **What it is:** Each clip is exactly 16,000 samples (1.00 second) long, but our analysis window is 480 samples (30 ms) wide:
  - The window slides in steps of 320 samples (20 ms hop).
  - When the window reaches the end of Clip 0 and transitions into Clip 1, it captures **240 samples of "on" and 240 samples of "off"** simultaneously!
  - Across 144 clips, there are **143 transitions** between clips $\to$ exactly **143 straddling frames**.
- **Why we drop them:** Giving a frame with half "on" and half "off" a single label would inject label noise into the dataset. Dropping all 143 straddling frames guarantees that every retained frame belongs purely to a single word.

### `Balanced Dataset (7,056 frames, 1,176 frames per class)`
- **The Math:**
  $$7,199\text{ raw frames} - 143\text{ straddling frames} = \mathbf{7,056\text{ clean frames}}$$
- **Per Class:**
  $$\frac{7,056\text{ frames}}{6\text{ classes}} = \mathbf{1,176\text{ frames per class}}$$
- **Per Clip:**
  $$24\text{ clips per class} \times 49\text{ frames per clip} = \mathbf{1,176\text{ frames per class}}$$
- **Why this matters:** The dataset is **perfectly balanced**. An AI model trained on this dataset will not have bias toward any single word because every class has the exact same number of training examples (1,176 frames).

---

# Summary Cheat Sheet

| Metric / Term | Plain English Meaning | Why It Matters for Your Grade |
|---|---|---|
| **`240 MHz`** | Processor clock speed (240 million ticks/sec). | Allows fast feature calculation on the board. |
| **`8 MB PSRAM`** | Large volatile RAM chip. | Holds the 4.61 MB recording during streaming. |
| **`7.2 MB LittleFS`** | Custom permanent flash partition. | Ensures the recording survives power outages. |
| **`16 kHz int16`** | 16,000 samples/sec, 16 bits per sample. | Captures full speech clarity with 79.6 dB SQNR. |
| **`1,629 us` (1.63 ms)** | Time taken to compute features per frame. | Takes only 8.1% of the 20 ms budget ($1,137\times$ faster). |
| **`CRC 0x03d8b1c1`** | 32-bit mathematical hash of the audio. | Matches identically before and after power cut. |
| **`143 Straddling Frames`** | Windows that overlap two different clips. | Dropped so no training frame has two contradictory labels. |
| **`1,176 frames/class`** | Final clean frames per category. | Proves the dataset is 100% complete and balanced. |
