# LLM log and team reflection

The LLM (opencode / big-pickle) was used for explanations, hints and debugging,
never as a substitute for a measurement. Every quantitative claim below was
tested on the board.

| Mission | Question asked of the LLM | Answer / how we checked it |
|---|---|---|
| 1 | How many bytes per second can an ESP32-S3 carry over USB/UART? | UART = baud/10 bytes/s (start, 8 data, stop); USB CDC ignores baud. Measured COM3: 11.35 / 89.64 / 186.20 kB/s at 115200 / 921600 / 2M. |
| 2 | What does N16R8 mean and why would PSRAM be refused? | 16 MB flash, 8 MB OPI PSRAM. Default Tools has PSRAM disabled; set PSRAM=OPI PSRAM. `INFO` then reported psram_size=8388608. |
| 2 | What is the aliased frequency of a tone sampled without a filter? | f_alias = |f - round(f/fs)*fs|. Whine 6405.8 Hz at fs=8000 -> 1594.2 Hz, exactly as measured. |
| 3 | How long does a 512-point FFT take on an ESP32-S3? | LLM estimate: tens of microseconds with a DSP library; the starter DFT actually took 1,855,934 us/frame on our board. |
| 3 | Hints: twiddle-factor table, radix-2 FFT, ESP-DSP? | We wrote an in-place iterative radix-2 FFT with precomputed twiddles and bit reversal (no external library): 1,623 us/frame, max output error 0.00010 dB vs NumPy. |
| 4 | How can a lost packet shift labels, and how do we stop it? | Use sequence numbers to derive absolute sample indices, and reset the framer on a gap. Verified: after skip=(10,11,200) every first_sample stayed a multiple of 320. |
| 4 | Why did `SAVE` report `ERR flash full` on the second run? | LittleFS had the old `/rec.bin`; the new cmdSave removes it before checking free space. |
| 4 | Why did the full 144-clip skip test fail on native USB? | At speed=0 the CDC receive buffer overflowed; a 10 s speed=1 run with the same skip indices gave seq_gaps=3, samples=159040, 0 bad CRC and all first_sample values multiples of 320. |
| 5 | What is a nearest-centroid classifier and how should dimensions be standardised? | Per-clip mean+std of each band, standardise with training mean/spread, average per class, classify by Euclidean distance. Implemented and run. |
| Report | How to produce a PDF on a Windows laptop with no C: space? | Matplotlib `PdfPages`, writing all outputs to E:. |

**Reflection / roles (team 20: Alapati Asrith, Tejas Kurnool, Adithya P, Mali Harsh Sanjay):**

| Mission | Builder | Measurer | Skeptic | Scribe |
|---|---|---|---|---|
| 1 Pipe | Asrith | Tejas | Adithya | Mali |
| 2 Quantisation & storage | Tejas | Adithya | Mali | Asrith |
| 3 On-board features | Adithya | Mali | Asrith | Tejas |
| 4 Loss & dataset | Mali | Asrith | Tejas | Adithya |
| 5 Domain shift | Asrith | Tejas | Adithya | Mali |

All four members can explain the design: the quantiser, the custom partition table,
the FFT, the sequence-number-based `first_sample`, and the loss accounting.
