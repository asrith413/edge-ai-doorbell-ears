# One-page commitment memo -- team 20 (ontheedge)

**Sampling / format / scale.** 16 kHz with the anti-alias filter on, int16, S = 1.0.
The recordings are normalised to [-1, 1], so S = 1.0 uses the full 16-bit range
without clipping. A real doorbell would first listen to 100 ms before any command,
take the 99.9th percentile of |x|, and choose S = min(0.9, 1.1 * that value) so the
quiet room sets a fine step but a loud knock does not clip.
**Link.** COM3 (CH343 UART bridge) at 2,000,000 baud measured 186 kB/s usable,
so 16 kHz int16 (32 kB/s) had a 5.8x margin. COM6 native USB CDC measured
~440 kB/s regardless of the baud setting and carried every format at speed=1.
Highest zero-loss setting measured: 4.0x on COM6; on COM3 the measured 186 kB/s
implies ~5.8x (the COM3 zero-loss sweep was not repeated after reconnection).
**Storage.** PSRAM holds the 4,608,000-byte recording while streaming; SAVE copies
it to LittleFS `/rec.bin`. PSRAM is 8 MB OPI; LittleFS is 7,208,960 B, used
4,628,480 B after SAVE, leaving 2,580,480 B. Tools settings are in
`report/tools_settings.md`; the two that matter most are Flash Size = 16 MB with
the 6.93 MB SPIFFS partition, and PSRAM = OPI PSRAM (the default 4 MB / PSRAM
disabled would give `ERR no psram` and `ERR flash full`).
**Features.** 30 ms window / 20 ms hop, 512-point FFT, 40 log-mel bands, no MFCC.
Optimised radix-2 FFT: 1,623 us per frame against a 20,000 us budget (8%);
1.86 s per frame before optimisation. 181 bytes per frame = 9,050 B/s back to
the laptop. The 13-byte link header and CRC are included.
**Loss.** 7200 packets sent, 7199/7199 frames received, 0 CRC failures,
0 sequence gaps, 0 UART errors; a deliberate skip of packets 10, 11 and 200 is
caught by seq_gaps and by the absolute first_sample (the sketch derives
first_sample from the sequence number, so labels cannot shift after a gap).
**Laptop vs board.** Same int16 samples: max 0.0001 dB (float32 board maths).
Original float32 vs board: mean 0.00 dB, worst 0.15 dB; nearest-centroid accuracy
is 0.750 with laptop features and 0.750 with board features, so the difference
does not matter for this classifier.
**Most likely failure.** Re-flashing with the Arduino default Tools settings
(4 MB flash, PSRAM disabled) would remove both the filesystem room and PSRAM;
the second most likely is using only the COM port at 115200 baud, which carries
11.35 kB/s and cannot sustain 16 kHz int16 (32 kB/s).
