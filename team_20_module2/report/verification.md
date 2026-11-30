# Team 20 verification and efficiency

## ESP32-S3 measurements

| Check | Result |
|---|---|
| FFT at real time, 20 ms hop | UART 1.624 ms average and 499/499 frames. Native USB 1.617 ms and 499/499 frames. |
| Same-input NumPy comparison | 0.000134 dB maximum on the saved full int16 dataset. The assignment tolerance is 0.05 dB. |
| Sustained zero loss, 20 ms hop | 5.83x on the UART bridge and 4.26x over native USB, measured using board counters. |
| UART stress, 10 ms hop | 3.79x was the best passing board rate. Loss appeared at 5x requested pacing. |
| Native USB input with features off | All five formats passed at real time. A 6x paced int16 run delivered 192.3 kB/s. |

Feature calculation used about 8% of the 20 ms hop budget. That is a per-frame
timing ratio. The link sweeps show where losses begin for the tested workloads.

The [full native USB capture](../results/mission4_native_usb_capture.json)
received 7,199 of 7,199 frames, reproduced the saved features exactly and
wrote 4,608,000 bytes to flash with CRC `03d8b1c1`. An earlier physical power
cut confirmed that PSRAM cleared and the flash dump still matched byte for
byte. That run hit a serial write timeout when it reused the dump connection
for the loss test. Mission 4 now reopens the connection and saves each
completed checkpoint before proceeding. The separate-session sequence passed
simulation. The board disconnected before the final hardware retry.

The original starter DFT timing is in the [mission records](mission_records.md).
A matched two-port starter DFT trial would require reflashing the original sketch.
The revised sketch compiled with the Espressif Arduino 3.3.12 core using the
16 MB flash, OPI PSRAM, custom partitions and hardware CDC settings. Hardware
captures use the optimized firmware already installed on the board.
The revised streaming logic also passed a desktop C++ simulation of an omitted
first packet and a later gap with 300 samples per packet and a 320-sample hop.

## Python efficiency

Measurements use the median of five iterations on the same Windows machine,
with `tracemalloc` enabled. Peaks are traced allocation peaks.

| Workload | Before | After |
|---|---:|---:|
| 144-clip log-mel extraction | 88.0 ms and 108.26 MiB | 74.2 ms and 81.90 MiB |
| Audio preparation for a five-clip sweep | 1,031 ms and 17.61 MiB | 36 ms and 2.29 MiB |

A sliding window view removes the full-size sample index array. Short
experiments generate only the clips they stream. The before-and-after feature
arrays are identical for the standard log-mel and 13-MFCC recipes tested.

## Regression checks

Run `python -m unittest discover -s tests -v` in the submission folder. The
tests cover failed writes, reader cancellation, malformed and duplicate
feature replies, skip validation, labels and survivor alignment. The offline
Mission 4 and Mission 5 commands verify the saved dataset and reproduce the
classifier comparison without hardware.
