# Mission records -- team 20, Module 2

## Mission 1

### Aim
Measure the laptop -> ESP32-S3 byte pipe on both the COM (UART bridge) and native USB CDC ports, quantify header overhead, and decide which audio formats fit in real time.

### Background
A UART spends 10 bits per byte; USB CDC ignores baud. The starter frames carry 13 bytes of magic/type/seq/len/CRC around each payload.

### Prediction
16 kHz audio is 64000/32000/16000 B/s (f32/i16/i8); 8 kHz is 16000/8000 B/s (i16/i8). 115200 baud carries 11520 B/s, 921600 carries 92160, 2M carries 200000. USB CDC should ignore baud and be much faster.

### Method
`mission1.py` streams 5 s of int16 at speed=0 on COM3 at each baud (with a warm-up run), sweeps samples_per_packet at 2M, and streams 1 s of every format at speed=1. `mission1_usb.py` repeats the throughput and real-time table on COM6 after the user reconnected the native USB cable.

### Observations
COM3: 10.87 / 90.10 / 188.56 kB/s. Packet sweep at 2M: sps=8 87.1 kB/s, sps=64 130.6 kB/s, sps=320 187.1 kB/s, sps=1024 189.9 kB/s. At 115200 only 8 kHz i8 fitted (1.01); at 921600 and 2M every format ran at ~1.00. COM6 native USB CDC: 115200 baud 445.3 kB/s, 921600 baud 452.7 kB/s, 2000000 baud 454.5 kB/s (baud ignored), and all five formats ran at ratio 1.00. Feature traffic back = 9050 B/s (40 mel, 50 frames/s) or 7300 B/s (13 MFCC, 100 frames/s).

### Analysis
The COM3 rates are ~93-99% of the theoretical UART limit, so the CH343 bridge is the bottleneck, not Python. Small packets waste the 13-byte header: 8 samples/packet carries only 16 useful bytes in a 29-byte frame. Native USB was ~2.4x faster than the best UART setting and carried even 16 kHz float32 comfortably; the two ports could only be tested one at a time because the user swapped cables.

### What we learnt
Baud is real on the UART bridge and meaningless on native USB. Measure with enough bytes and discard the first run. Packet size matters almost as much as baud. A direct USB cable removes the bridge bottleneck.

### LLM log
Asked for bytes/s over ESP32 USB and for the meaning of baud on CDC; measured COM3 first, then measured COM6 native USB after the user reconnected it. See llm_log.md.

## Mission 2

### Aim
Choose sampling, quantisation and storage; demonstrate aliasing, measure SQNR, and make the recording survive a power cut.

### Background
Sampling below Nyquist without an analogue filter folds high frequencies. Quantisation error depends on step size; PSRAM and flash have different volatility and Tools-menu requirements.

### Prediction
The 6.4 kHz regulator whine should alias to 8000-6400 = ~1600 Hz at 8 kHz. int16 should give ~80 dB SQNR, int8 ~30 dB. A smaller S helps silence but clips the word. PSRAM should hold 4.61 MB; only ~3.4 MB of SPIFFS comes with the default 16 MB scheme, so a larger partition is needed.

### Method
`mission2.py` plots 48 kHz / 8 kHz spectra of a silence clip, computes SQNR for (16,1.0), (8,1.0), (8,0.5), (8,0.25), binary-searches the largest SRAM allocation, probes PSRAM, and runs SAVE/dump/reset on a 96 kB recording.

### Observations
Whine 6405.8 Hz -> unfiltered 8 kHz alias 1594.2 Hz (predicted 1594.2); filtered peak 47.8 dB lower. SQNR word/silence: 79.65/72.29 dB (i16), 31.45/24.02 (i8 S=1), 37.44/30.07 (S=0.5), 14.70/36.07 (S=0.25, 2.77% clipped). Largest SRAM block 122880 B = 3.84 s i16; PSRAM accepted 7.5 MB and refused 9 MB (largest 8,257,524 B). SAVE wrote 96,000 B in 227 ms with matching CRC; after reset flash CRC matched and PSRAM was empty.

### Analysis
The alias is exactly the distance of the whine from 8 kHz, and the filter removes it before sampling, which no digital filter could do afterwards. int16 is comfortably enough; int8 S=0.5 is the best compromise, while S=0.25 ruins the word by clipping. SRAM cannot hold a 144-clip set, PSRAM can. Flash needs a custom partition because the default 16 MB scheme only offers 3.43 MB of SPIFFS.

### What we learnt
Filter before you sample. A quantiser that is optimal for silence is wrong for speech. OPI PSRAM and a large SPIFFS partition are Tools settings, not code. Flash survives reset; PSRAM does not.

### LLM log
Asked about N16R8 letters, PSRAM refusal, and aliasing formula; confirmed each by INFO and by the measured spectrum / allocation result.

## Mission 3

### Aim
Implement the feature recipe on the laptop, make the board's features fast enough, and find the compute/link bottleneck.

### Background
The starter computes a 512-point DFT with 246k sinf/cosf calls per frame, which took 1.86 s on this board. A radix-2 FFT with precomputed twiddles needs O(N log N) operations. Budget: one frame every 20 ms.

### Prediction
FFT should be ~1000x faster with <0.05 dB output change. Compute should be far below the 20 ms budget, so the UART link should be the bottleneck at high speed.

### Method
`mission3.py` plots log-mel for all six classes, streams 10 s at speed=1 on COM at 921600 and 2M, times speed=0 with features on/off, tests win400/hop160/13 MFCC, and compares board features with NumPy on the same int16 samples. The original features.h was compiled separately to measure the 'before' time.

### Observations
Before: 1,855,934 us/frame. After: 1632 us/frame (1137x). Board vs NumPy max 0.00010 dB. speed=1: 499/499 frames at both bauds, lag 22.6 ms (921600) and 17.2 ms (2M). speed=0 at 2M: 5.66x with features off, 5.68x on. 13 MFCC/10 ms: 1649 us, 7300 B/s versus 1624 us and 9050 B/s for 40 mel/20 ms.

### Analysis
1.62 ms is 8% of the 20 ms budget, so the board keeps up easily and the ~5.7x ceiling is set by the 186 kB/s link, not by compute. Returning 13 MFCCs at 100 frames/s actually uses fewer bytes/s (7300) than 40 mel values at 50 frames/s (9050), while compute barely changes.

### What we learnt
Precomputed twiddles and in-place radix-2 are enough; ESP-DSP was not needed. Compare on the same quantised samples. Lag grew on the slower port even with identical compute, proving it was link queueing.

### LLM log
Asked for FFT hints (twiddle table, radix-2), an estimate of 512-point FFT time, and whether ESP-DSP was needed; wrote and tested our own FFT, then measured before/after on the board.

## Mission 4

### Aim
Stream all 144 clips, prove nothing was lost, label the dataset, and make the labels robust to lost packets.

### Background
Sequence numbers reveal missing packets, CRCs reveal damaged ones, and first_sample ties a feature frame to a sample and therefore to a clip.

### Prediction
7200 packets, 2,304,000 samples, 7199 feature frames, 4,608,000 bytes. A skipped packet should reduce the board's sample count but must not shift later labels.

### Method
`mission4.py` streams the concatenated 144 clips at speed=1 on COM3 with PSRAM storage, SAVEs and dumps flash, resets the board, builds the NPZ. `mission4_finish.py` repeats skip=(10,11,200) on COM6 and searches the fastest zero-loss speed there.

### Observations
Full run: 7200 packets, 7199/7199 frames, lost 0, bad CRC 0, seq gaps 0, samples 2304000, UART errors 0, stored 4608000. SAVE n=4,608,000 CRC matched; after reset flash still matched and PSRAM was empty. Dataset: 7056 frames, 143 straddling frames dropped, 1176 per class. Skip test on COM6: 3 gaps, 2303040 samples, 7194 features, 0 misaligned indices. Fastest zero-loss on COM6: 4.0x; 8x and above produced CRC/gap losses on USB CDC.

### Analysis
A zero-loss run is possible at the memo settings. Dropping the 143 boundary-straddling frames gives each clip exactly 49 unambiguous frames. Deriving first_sample from seq * samples_per_packet and clearing the framer on a gap means a missing packet cannot silently relabel everything after it; the board's sample counter was short by exactly 960 samples after three skipped packets, and every remaining first_sample stayed a multiple of 320. At 8x on native USB, CDC buffering overflowed before compute did.

### What we learnt
Count at every layer (laptop, wire, board). A CRC and a sequence number catch different failures. Flash persistence must be checked after a real reset. Sequence-derived indices are worth the small sketch change.

### LLM log
Asked how to stop lost packets shifting labels (answer: sequence-derived absolute sample index and framer reset) and why SAVE reported flash full (answer: remove old file first); both were implemented and verified.

## Mission 5

### Aim
Measure laptop-vs-board feature difference, separate its causes, and see whether it changes classification.

### Background
int16 quantisation, different float maths and aliasing can all move log-mel values. A nearest-centroid classifier on per-clip mean/std is a simple downstream test.

### Prediction
Board maths on the same samples should match NumPy to <0.05 dB. Original float32 vs board should differ mainly in quiet bands; accuracy should be similar because int16 noise is tiny. int8 and 8 kHz no-filter should be worse.

### Method
`mission5.py` computes NumPy features from original float32 and from the same quantised samples, aligns them to the board frames by first_sample/hop, plots per-band-per-class heat maps, and trains/tests a nearest-centroid classifier on 2/3 vs 1/3 of the clips.

### Observations
i16_16k_S1: laptop vs board mean 0.00 dB, worst 0.15 dB; board vs quant mean 0.0000 dB; nearest centroid laptop 0.75 vs board 0.75; i8_16k_S1: laptop vs board mean 1.48 dB, worst 19.13 dB; board vs quant mean 0.0000 dB; nearest centroid laptop 0.75 vs board 0.625; i8_16k_S05: laptop vs board mean 0.77 dB, worst 28.43 dB; board vs quant mean 0.0000 dB; nearest centroid laptop 0.75 vs board 0.7291666666666666; i16_8k_nofilter: laptop vs board mean 0.00 dB, worst 0.10 dB; board vs quant mean 0.0000 dB; nearest centroid laptop 0.6458333333333334 vs board 0.6458333333333334. All four settings streamed 7199 frames with 0 lost on COM6 at 4x (i16 from the saved dataset).

### Analysis
The board's FFT is numerically identical to NumPy on identical quantised samples (0.0000 dB). The remaining laptop-vs-board gap comes from input differences: int8 S=1 shifts features by 1.48 dB mean and drops accuracy from 0.750 to 0.625; S=0.5 reduces the shift to 0.77 dB and accuracy to 0.729; 8 kHz without the anti-alias filter adds strong aliasing and both accuracies fall to 0.646. For int16 the 0.15 dB worst case is quiet-band quantisation noise, not a firmware bug.

### What we learnt
Separate maths error from input-data error before blaming the board. Heat maps show where dB differences hide. A classifier is the honest test of whether a difference matters.

### LLM log
Asked for nearest-centroid and standardisation guidance; implemented it directly and verified with the saved dataset.

