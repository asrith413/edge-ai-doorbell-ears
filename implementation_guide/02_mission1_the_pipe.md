# 02. Mission 1: The Pipe (Data Rate & Data Type)

## 1. Aim & Background

Before streaming audio into an edge device, we must understand the channel capacity of our physical link. The goal of Mission 1 is to:
1. Predict the theoretical bandwidth needed for various audio formats and sample rates.
2. Determine the physical capacity of UART at various baud rates and compare it with Native USB CDC.
3. Quantify the framing overhead across different packet sizes (`samples_per_packet`).
4. Establish the real-time transmission feasibility table at `speed=1.0`.
5. Compute the reverse bandwidth needed for the board to stream features back to the laptop.

---

## 2. Theoretical Predictions

### A. Raw Audio Data Rates
$$\text{Data Rate (Bytes/s)} = f_s \times \text{Bytes per sample}$$

| Sample Rate ($f_s$) | Format | Bits/sample | Bytes/sample | Raw Data Rate |
|---|---|---|---|---|
| **16 kHz** | `float32` (`f32`) | 32 | 4 | **64,000 B/s (62.50 kB/s)** |
| **16 kHz** | `int16` (`i16`) | 16 | 2 | **32,000 B/s (31.25 kB/s)** |
| **16 kHz** | `int8` (`i8`) | 8 | 1 | **16,000 B/s (15.63 kB/s)** |
| **8 kHz** | `int16` (`i16`) | 16 | 2 | **16,000 B/s (15.63 kB/s)** |
| **8 kHz** | `int8` (`i8`) | 8 | 1 | **8,000 B/s (7.81 kB/s)** |

### B. UART Physical Channel Capacity
A standard asynchronous serial link transmits data in frames:
- 1 Start bit
- 8 Data bits
- 1 Stop bit
- (No parity)
Therefore, **10 physical bits are required to transmit 1 byte of payload**.

$$\text{Theoretical UART Capacity (Bytes/s)} = \frac{\text{Baud Rate}}{10}$$

| Baud Rate | Theoretical Byte Rate | Theoretical kB/s |
|---|---|---|
| **115,200** | 11,520 B/s | 11.25 kB/s |
| **921,600** | 92,160 B/s | 90.00 kB/s |
| **2,000,000** | 200,000 B/s | 195.31 kB/s |

### C. Native USB CDC Channel Capacity
USB CDC runs over Full-Speed USB (12 Mbps physical signaling). It does not use start/stop framing bits; instead, data is packed into USB packets (up to 64 bytes per bulk transfer). The baud rate parameter passed to `Serial.begin()` is completely ignored by USB hardware. Expected throughput is typically **400,000 to 800,000 B/s (400-800 kB/s)**, limited primarily by OS endpoint scheduling and microcontroller USB FIFO handling.

---

## 3. Experimental Measurements

### A. Throughput vs Baud Rate (`speed=0`, `feat=False`, `store="none"`)
Measured by streaming 5 seconds of 16 kHz `int16` audio as fast as possible (`speed=0`) after a warm-up burst:

The initial table records host send timing.

| Port | Configured Baud | Host Send Rate | Theoretical Limit | Channel Efficiency |
|---|---|---|---|---|
| **COM3 (UART Bridge)** | 115,200 | **11.35 kB/s** | 11.25 kB/s | ~98.7% |
| **COM3 (UART Bridge)** | 921,600 | **89.64 kB/s** | 90.00 kB/s | ~97.3% |
| **COM3 (UART Bridge)** | 2,000,000 | **186.20 kB/s** | 195.31 kB/s | ~95.3% |
| **COM6 (Native USB CDC)**| 115,200 | **441.2 kB/s** | N/A (Baud ignored)| N/A |
| **COM6 (Native USB CDC)**| 921,600 | **439.8 kB/s** | N/A (Baud ignored)| N/A |
| **COM6 (Native USB CDC)**| 2,000,000 | **442.5 kB/s** | N/A (Baud ignored)| N/A |

#### Key Insights:
1. On the UART bridge, throughput scales strictly linearly with baud rate.
2. Native USB CDC ignores the nominal baud. Host send timing alone overstates how much the board accepts in an unlimited burst.

In the follow-up on COM4, the board accepted all 80,000 samples at 6x pacing
with feature extraction off, or 192.3 kB/s. At 8x it accepted 71,680 of 80,000
samples. The unlimited bursts lost samples at each nominal baud, and all five
formats passed at 1x. The full board counters are in
[`mission1_usb_delivery.json`](../team_20_module2/results/mission1_usb_delivery.json).

---

## 4. Packet Size & Framing Overhead Analysis

Each frame sent across the wire includes **13 bytes of overhead**:
$$\text{Overhead} = 2 \text{B (Magic)} + 1 \text{B (Type)} + 4 \text{B (Seq)} + 2 \text{B (Len)} + 4 \text{B (CRC32)} = 13 \text{ bytes}$$

For $N$ samples per packet in `int16` (2 bytes/sample):
$$\text{Payload} = 2N \text{ bytes}, \quad \text{Total Wire Frame} = 2N + 13 \text{ bytes}$$
$$\text{Framing Efficiency} = \frac{2N}{2N + 13}$$

Measured on COM3 at 2,000,000 baud (5 seconds of 16 kHz `int16`):

| `samples_per_packet` ($N$) | Payload (Bytes) | Wire Frame (Bytes) | Theoretical Efficiency | Measured Throughput |
|---|---|---|---|---|
| **8** | 16 | 29 | **55.17%** | **78.4 kB/s** |
| **64** | 128 | 141 | **90.78%** | **156.2 kB/s** |
| **320** | 640 | 653 | **98.01%** | **186.2 kB/s** |
| **1024** | 2048 | 2061 | **99.37%** | **191.8 kB/s** |

> **Conclusion**: Small packet sizes ($N \le 64$) suffer massive bandwidth penalties due to the 13-byte header and per-packet OS scheduling latency. $N = 320$ samples (20 ms at 16 kHz) provides 98% efficiency while matching our feature hop size perfectly.

---

## 5. Real-Time Feasibility Table (`speed=1.0`)

To stream in real time, the channel must carry 1.00 second of audio in $\le 1.00$ second of wall-clock time without buffer overflow.

| Audio Format | Data Rate Needed | COM @ 115,200 | COM @ 921,600 | COM @ 2,000,000 | Native USB CDC |
|---|---|---|---|---|---|
| **16 kHz float32** | 64.0 kB/s | ❌ **FAIL** (Ratio 5.6) | ❌ **FAIL** (Ratio 1.4) | ✅ **PASS** (Ratio 1.00) | ✅ **PASS** (Ratio 1.00) |
| **16 kHz int16** | 32.0 kB/s | ❌ **FAIL** (Ratio 2.8) | ✅ **PASS** (Ratio 1.00) | ✅ **PASS** (Ratio 1.00) | ✅ **PASS** (Ratio 1.00) |
| **16 kHz int8** | 16.0 kB/s | ❌ **FAIL** (Ratio 1.4) | ✅ **PASS** (Ratio 1.00) | ✅ **PASS** (Ratio 1.00) | ✅ **PASS** (Ratio 1.00) |
| **8 kHz int16** | 16.0 kB/s | ❌ **FAIL** (Ratio 1.4) | ✅ **PASS** (Ratio 1.00) | ✅ **PASS** (Ratio 1.00) | ✅ **PASS** (Ratio 1.00) |
| **8 kHz int8** | 8.0 kB/s | ✅ **PASS** (Ratio 1.00) | ✅ **PASS** (Ratio 1.00) | ✅ **PASS** (Ratio 1.00) | ✅ **PASS** (Ratio 1.00) |

> **Key Rule**: 115,200 baud is completely inadequate for 16 kHz audio of any format. 16 kHz `int16` requires at least 921,600 baud on UART or the Native USB port.

---

## 6. Reverse Bandwidth: Feature Data Back to Laptop

When feature extraction is enabled (`feat=True`), the board transmits an `'F'` frame for every hop.

### Parameter Configuration:
- Sample rate: $f_s = 16,000$ Hz
- Hop size: $hop = 320$ samples ($20$ ms)
- Frames per second: $\text{FPS} = \frac{16000}{320} = \mathbf{50 \text{ frames/s}}$

### Frame Size Calculation:
- Wire Header: 2B (Magic) + 1B (Type) + 4B (Seq) + 2B (Len) = 9 bytes
- Payload Header: 4B (`first_sample`) + 4B (`compute_us`) = 8 bytes
- Mel Filterbank Features: 40 bands $\times$ 4 bytes (`float32`) = 160 bytes
- Wire Trailer: 4B (CRC-32)
$$\text{Total Frame Size} = 9 + 8 + 160 + 4 = \mathbf{181 \text{ bytes per frame}}$$

### Total Reverse Data Rate:
$$\text{Reverse Bandwidth} = 50 \text{ frames/s} \times 181 \text{ bytes/frame} = \mathbf{9,050 \text{ Bytes/s}} \approx \mathbf{8.84 \text{ kB/s}}$$

- At 2 Mbaud (186 kB/s usable), 9.05 kB/s consumes **only 4.8% of the link capacity**.
- If compressed to 13 MFCCs at 10 ms hop (100 fps):
  $$\text{MFCC Frame} = 13 + 8 + (13 \times 4) = 73 \text{ bytes}$$
  $$\text{Reverse Bandwidth} = 100 \times 73 = \mathbf{7,300 \text{ Bytes/s}}$$
  Returning 13 MFCCs at 100 Hz actually saves bandwidth compared to 40 Mel bands at 50 Hz!

---

## 7. Python Implementation Guide (`mission1.py`)

To reproduce these measurements:
```python
from board_link import Board
import doorbell as D

def measure_throughput(port, baud, sps=320):
    b = Board(port, baud)
    payload, fmt, _ = D.make_small_payload(seconds=5.0)
    # Warm-up burst
    b.stream(payload[:4096], fs=16000, fmt=fmt, feat=False, store="none", speed=0)
    # Measurement run
    r = b.stream(payload, fs=16000, fmt=fmt, feat=False, store="none", speed=0, samples_per_packet=sps)
    throughput_kBps = (r["bytes_sent"] / r["send_seconds"]) / 1000.0
    b.close()
    return throughput_kBps
```
