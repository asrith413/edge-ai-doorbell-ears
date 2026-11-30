# Mission records -- team 20, Module 2

## Mission 1

### Aim
Measure the laptop -> ESP32-S3 byte pipe on both the COM (UART bridge) and native USB CDC ports, quantify header overhead, and decide which audio formats fit in real time.

### Background
A UART spends 10 bits per byte; USB CDC ignores baud. The starter frames carry 13 bytes of magic/type/seq/len/CRC around each payload.

### Prediction
16 kHz audio is 64000/32000/16000 B/s (f32/i16/i8); 8 kHz is 16000/8000 B/s (i16/i8). 115200 baud carries 11520 B/s, 921600 carries 92160, 2M carries 200000. USB CDC should ignore baud and be much faster.

### Method
Measure UART with mission1.py and native USB with mission1_usb.py. Record board samples, CRCs, sequence gaps and board elapsed time for unlimited bursts, paced input and the real-time format matrix.

### Observations
UART host send rates at 115200, 921600 and 2M: 10.87 / 90.10 / 188.56 kB/s. UART packet sweep: 8 samples: 87.1 kB/s, 64 samples: 130.6 kB/s, 320 samples: 187.1 kB/s, 1024 samples: 189.9 kB/s. Native USB (COM4) accepted 22,720/80,000, 23,360/80,000, 22,720/80,000 samples in the unlimited trials (115200, 921600, 2M nominal baud). 5/5 real-time formats passed. Best passing paced rate: 192.3 kB/s. Return traffic is 9,050 B/s for log-mel and 7,300 B/s for MFCC.

### Analysis
The UART line rate bounds throughput. Small packets share the link with the 13-byte header. Native USB throughput must be measured from the board counters and elapsed time because host writes can finish before all bytes reach the board.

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
Whine 6405.8 Hz folded to 1594.2 Hz at 8 kHz. Int16 word/silence SQNR: 79.65/72.29 dB. Int8 word/silence SQNR: 31.45/24.02 dB at S=1 and 37.44/30.07 dB at S=0.5. SRAM held 122,880 B; PSRAM accepted 7.5 MB and refused 9 MB. SAVE took 230.5 ms for 96,000 B and 29.6 s for the full recording. Flash size and CRC survived the power cycle.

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
Use identical 10 s FFT workloads for UART and native USB. Record feature latency, compute time, counts and the error against NumPy on the same quantised input. Earlier runs also compared features on/off and 13 MFCCs at a 10 ms hop.

### Observations
Original starter DFT: 1,855,934 us/frame. Original FFT: 1632 us/frame (1137x speedup). Matched 10 s FFT checks: UART COM3: 499 frames, 1.624 ms compute, 17.10 ms median lag; USB COM4: 499 frames, 1.617 ms compute, 16.02 ms median lag. The starter DFT timing comes from the original run. A matched two-port DFT retest was not performed. In the full saved capture the same-input error peaks at 0.000134 dB. MFCC at a 10 ms hop cost 1649 us and 7,300 B/s.

### Analysis
1.62 ms is 8% of the 20 ms budget, so the board keeps up easily and the ~5.7x ceiling is set by the 186 kB/s link, not by compute. Returning 13 MFCCs at 100 frames/s actually uses fewer bytes/s (7300) than 40 mel values at 50 frames/s (9050), while compute barely changes.

### What we learnt
Precomputed twiddles and an in-place radix-2 FFT fit the frame budget. Compare identical quantised samples and report compute separately from transport and buffering delay.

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
Stream all clips at speed=1. Check PSRAM CRC, SAVE, physically disconnect power, reconnect and verify a byte-for-byte dump. Rebuild the NPZ, inject three known omissions and compare surviving timestamps and feature values. Sweep achieved rates on each physical link.

### Observations
Full capture: 7,200 audio packets, 2,304,000 samples, 7,199/7,199 frames, zero CRC errors, gaps and UART errors. The full SAVE took 29.6 s. After power cycle PSRAM was empty and flash matched. Dataset: 7,056 retained and 143 straddling frames omitted. The 10 s repeat on COM3 detected three missing packets and 5 windows. Every surviving timestamp matched the baseline and the maximum feature delta was 0.00000 dB. UART 20 ms: 5.83x best observed board rate (6x requested; no loss boundary observed). UART 10 ms stress: 3.79x best observed board rate (4x requested; some faster trials lost data). Native USB 20 ms: 4.26x best observed board rate (5x requested; some faster trials lost data).

### Analysis
Sequence numbers preserve absolute sample positions. The framer clears its window after a gap. A passing rate trial must match board counters and all expected timestamps. Compare achieved rates at a 20 ms hop and report the separate 10 ms stress results with their settings.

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
Align by absolute sample index. Compare filtered float32 laptop input with the board output. Isolate quantisation and board math using the exact board input before and after quantisation. Train on 96 laptop clips and evaluate on the same 48 held-out clips for both feature sources.

### Observations
i16_16k_S1: mean/worst 0.005/0.15 dB; same-input max 0.000134 dB; accuracy laptop 75.00%, board 75.00%; i8_16k_S1: mean/worst 1.478/19.13 dB; same-input max 0.000103 dB; accuracy laptop 75.00%, board 62.50%; i8_16k_S05: mean/worst 0.770/28.43 dB; same-input max 0.000092 dB; accuracy laptop 75.00%, board 72.92%; i16_8k_nofilter: mean/worst 7.773/48.24 dB; same-input max 0.000072 dB; accuracy laptop 56.25%, board 10.42%.

### Analysis
The 16 kHz int16 baseline gives 75% accuracy on both feature sources. Smaller int8 scale improves average resolution but can clip peaks. At 8 kHz, the required filtered laptop reference gives 7.77 dB mean difference against the unfiltered board. The isolated aliasing error is 7.77 dB. Same-input error stays below 0.05 dB in every setting.

### What we learnt
Separate maths error from input-data error before blaming the board. Heat maps show where dB differences hide. A classifier is the honest test of whether a difference matters.

### LLM log
Asked for nearest-centroid and standardisation guidance; implemented it directly and verified with the saved dataset.

