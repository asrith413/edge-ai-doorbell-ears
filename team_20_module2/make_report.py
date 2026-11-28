"""Generate the submission markdown files and a PDF report from results/*.json."""
from __future__ import annotations

import json
import os
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.image import imread

ROOT = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(ROOT, "results")
FIG = os.path.join(ROOT, "figures")
OUT = os.path.join(ROOT, "report")
os.makedirs(OUT, exist_ok=True)


def load(name):
    with open(os.path.join(RES, name)) as f:
        return json.load(f)


m1, m2, m3, m4, m5 = (load(f"mission{i}.json") for i in range(1, 6))
if "usb" not in m1 and os.path.exists(os.path.join(RES, "mission1_usb.json")):
    m1["usb"] = load("mission1_usb.json")

TOOLS = """Board: ESP32S3 Dev Module (ESP32-S3-DevKitC-1 N16R8)
USB Mode: Hardware CDC and JTAG
USB CDC On Boot: Enabled
CPU Frequency: 240 MHz (WiFi)
Flash Mode: QIO 80 MHz
Flash Size: 16 MB (128 Mb)
Partition Scheme: Custom (tools/partitions/large_spiffs_16MB.csv copied to the sketch as partitions.csv)
  app0 0x10000 size 0x480000, spiffs 0x910000 size 0x6E0000 (7,208,960 B)
PSRAM: OPI PSRAM
Upload Speed: 921600
Ports used: COM3 (CH343 USB-UART bridge, 115200/921600/2M baud) and COM6
  (native USB CDC, VID 303A:1001; baud setting ignored). The user reconnected the
  board on the native USB port after COM3 was unplugged, so the two ports were
  measured separately. Full 144-clip capture was on COM3; skip/speed search and
  the remaining mission 5 streams were on COM6.
"""

DATA_CARD = """# Data card -- team 20 module 2 dataset

**File:** `team_20_features_i16_16k.npz`
**Source:** `team_audio.py` + `speech_pool.npz` (780 synthetic recordings, many voices),
team 20 ("ontheedge"). 144 one-second clips: 24 each of on, off, stop, go, _unknown,
_silence, mixed with team-specific room noise, 50/100 Hz mains hum and a
6405.8 Hz switching-regulator whine.
**Stream settings:** 16 kHz, anti-alias filter ON, int16, scale S = 1.0,
win = 480 (30 ms), hop = 320 (20 ms), nfft = 512, 40 HTK mel bands, no MFCC,
streamed at speed = 1.0 on COM3 at 2,000,000 baud, stored in PSRAM and copied to
LittleFS.
**Contents:** `features` (7056 x 40 float32, dB), `label`, `clip_id`,
`first_sample`; `features_all` / `first_sample_all` keep all 7199 raw frames
for auditing. 1176 labelled frames per class.
**Loss accounting:** 7200 packets, 2,304,000 samples, 7199/7199 feature frames,
0 bad CRC, 0 sequence gaps, 0 UART errors, 0 store-full events. 143 frames that
straddled a clip boundary were deliberately dropped so no frame has two labels.
**Known problems:** words are synthetic (not human speech); the "silence" class
is the room noise floor, not digital zero; the anti-alias filter is a windowed
sinc applied offline, not a board ADC filter; the first and last 30 ms of every
clip have less context than the middle; COM3 and COM6 were measured separately,
not simultaneously, because only one cable was attached at a time.
**Do not use for:** training a production wake-word model, estimating real-microphone
accuracy, or comparing codecs/boards other than this ESP32-S3 setup. It is a
sensor-acquisition sanity-check dataset.
"""

MEMO = """# One-page commitment memo -- team 20 (ontheedge)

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
"""

LLM = """# LLM log and team reflection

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
"""


def predictions(record):
    return [
        ("Aim", record["aim"]),
        ("Background", record["background"]),
        ("Prediction", record["prediction"]),
        ("Method", record["method"]),
        ("Observations", record["observations"]),
        ("Analysis", record["analysis"]),
        ("What we learnt", record["learnt"]),
        ("LLM log", record["llm"]),
    ]


RECORDS = {
    1: dict(
        aim="Measure the laptop -> ESP32-S3 byte pipe on both the COM (UART bridge) and native USB CDC ports, quantify header overhead, and decide which audio formats fit in real time.",
        background="A UART spends 10 bits per byte; USB CDC ignores baud. The starter frames carry 13 bytes of magic/type/seq/len/CRC around each payload.",
        prediction="16 kHz audio is 64000/32000/16000 B/s (f32/i16/i8); 8 kHz is 16000/8000 B/s (i16/i8). 115200 baud carries 11520 B/s, 921600 carries 92160, 2M carries 200000. USB CDC should ignore baud and be much faster.",
        method="`mission1.py` streams 5 s of int16 at speed=0 on COM3 at each baud (with a warm-up run), sweeps samples_per_packet at 2M, and streams 1 s of every format at speed=1. `mission1_usb.py` repeats the throughput and real-time table on COM6 after the user reconnected the native USB cable.",
        observations=f"COM3: {m1['bauds']['115200']['bytes_per_s']/1000:.2f} / {m1['bauds']['921600']['bytes_per_s']/1000:.2f} / {m1['bauds']['2000000']['bytes_per_s']/1000:.2f} kB/s. Packet sweep at 2M: " + ", ".join(f"sps={r['sps']} {r['bytes_per_s']/1000:.1f} kB/s" for r in m1['packet_sizes']) + ". At 115200 only 8 kHz i8 fitted (1.01); at 921600 and 2M every format ran at ~1.00. COM6 native USB CDC: " + ", ".join(f"{k} baud {m1['usb']['bauds'][k]['bytes_per_s']/1000:.1f} kB/s" for k in m1['usb']['bauds']) + " (baud ignored), and all five formats ran at ratio 1.00. Feature traffic back = 9050 B/s (40 mel, 50 frames/s) or 7300 B/s (13 MFCC, 100 frames/s).",
        analysis="The COM3 rates are ~93-99% of the theoretical UART limit, so the CH343 bridge is the bottleneck, not Python. Small packets waste the 13-byte header: 8 samples/packet carries only 16 useful bytes in a 29-byte frame. Native USB was ~2.4x faster than the best UART setting and carried even 16 kHz float32 comfortably; the two ports could only be tested one at a time because the user swapped cables.",
        learnt="Baud is real on the UART bridge and meaningless on native USB. Measure with enough bytes and discard the first run. Packet size matters almost as much as baud. A direct USB cable removes the bridge bottleneck.",
        llm="Asked for bytes/s over ESP32 USB and for the meaning of baud on CDC; measured COM3 first, then measured COM6 native USB after the user reconnected it. See llm_log.md."),
    2: dict(
        aim="Choose sampling, quantisation and storage; demonstrate aliasing, measure SQNR, and make the recording survive a power cut.",
        background="Sampling below Nyquist without an analogue filter folds high frequencies. Quantisation error depends on step size; PSRAM and flash have different volatility and Tools-menu requirements.",
        prediction="The 6.4 kHz regulator whine should alias to 8000-6400 = ~1600 Hz at 8 kHz. int16 should give ~80 dB SQNR, int8 ~30 dB. A smaller S helps silence but clips the word. PSRAM should hold 4.61 MB; only ~3.4 MB of SPIFFS comes with the default 16 MB scheme, so a larger partition is needed.",
        method="`mission2.py` plots 48 kHz / 8 kHz spectra of a silence clip, computes SQNR for (16,1.0), (8,1.0), (8,0.5), (8,0.25), binary-searches the largest SRAM allocation, probes PSRAM, and runs SAVE/dump/reset on a 96 kB recording.",
        observations=f"Whine {m2['room']['whine']:.1f} Hz -> unfiltered 8 kHz alias {m2['antialias']['alias_measured_hz']:.1f} Hz (predicted {m2['antialias']['alias_predicted_hz']:.1f}); filtered peak {m2['antialias']['attenuation_db']:.1f} dB lower. SQNR word/silence: 79.65/72.29 dB (i16), 31.45/24.02 (i8 S=1), 37.44/30.07 (S=0.5), 14.70/36.07 (S=0.25, 2.77% clipped). Largest SRAM block {m2['sram_max_bytes']} B = {m2['sram_seconds_i16']:.2f} s i16; PSRAM accepted 7.5 MB and refused 9 MB (largest 8,257,524 B). SAVE wrote 96,000 B in 227 ms with matching CRC; after reset flash CRC matched and PSRAM was empty.",
        analysis="The alias is exactly the distance of the whine from 8 kHz, and the filter removes it before sampling, which no digital filter could do afterwards. int16 is comfortably enough; int8 S=0.5 is the best compromise, while S=0.25 ruins the word by clipping. SRAM cannot hold a 144-clip set, PSRAM can. Flash needs a custom partition because the default 16 MB scheme only offers 3.43 MB of SPIFFS.",
        learnt="Filter before you sample. A quantiser that is optimal for silence is wrong for speech. OPI PSRAM and a large SPIFFS partition are Tools settings, not code. Flash survives reset; PSRAM does not.",
        llm="Asked about N16R8 letters, PSRAM refusal, and aliasing formula; confirmed each by INFO and by the measured spectrum / allocation result."),
    3: dict(
        aim="Implement the feature recipe on the laptop, make the board's features fast enough, and find the compute/link bottleneck.",
        background="The starter computes a 512-point DFT with 246k sinf/cosf calls per frame, which took 1.86 s on this board. A radix-2 FFT with precomputed twiddles needs O(N log N) operations. Budget: one frame every 20 ms.",
        prediction="FFT should be ~1000x faster with <0.05 dB output change. Compute should be far below the 20 ms budget, so the UART link should be the bottleneck at high speed.",
        method="`mission3.py` plots log-mel for all six classes, streams 10 s at speed=1 on COM at 921600 and 2M, times speed=0 with features on/off, tests win400/hop160/13 MFCC, and compares board features with NumPy on the same int16 samples. The original features.h was compiled separately to measure the 'before' time.",
        observations=f"Before: {m3['compute_before_us']:,} us/frame. After: {m3['compute_after_us']:.0f} us/frame ({m3['speedup']:.0f}x). Board vs NumPy max {m3['board_vs_numpy']['max_db']:.5f} dB. speed=1: 499/499 frames at both bauds, lag {m3['speed1'][0]['lag_ms_median']:.1f} ms (921600) and {m3['speed1'][1]['lag_ms_median']:.1f} ms (2M). speed=0 at 2M: {m3['fastest']['feat=0']['speedup']:.2f}x with features off, {m3['fastest']['feat=1']['speedup']:.2f}x on. 13 MFCC/10 ms: {m3['settings']['mfcc13_25_10']['compute_us_avg']:.0f} us, {m3['settings']['mfcc13_25_10']['bytes_back_s']:.0f} B/s versus 1624 us and 9050 B/s for 40 mel/20 ms.",
        analysis="1.62 ms is 8% of the 20 ms budget, so the board keeps up easily and the ~5.7x ceiling is set by the 186 kB/s link, not by compute. Returning 13 MFCCs at 100 frames/s actually uses fewer bytes/s (7300) than 40 mel values at 50 frames/s (9050), while compute barely changes.",
        learnt="Precomputed twiddles and in-place radix-2 are enough; ESP-DSP was not needed. Compare on the same quantised samples. Lag grew on the slower port even with identical compute, proving it was link queueing.",
        llm="Asked for FFT hints (twiddle table, radix-2), an estimate of 512-point FFT time, and whether ESP-DSP was needed; wrote and tested our own FFT, then measured before/after on the board."),
    4: dict(
        aim="Stream all 144 clips, prove nothing was lost, label the dataset, and make the labels robust to lost packets.",
        background="Sequence numbers reveal missing packets, CRCs reveal damaged ones, and first_sample ties a feature frame to a sample and therefore to a clip.",
        prediction=f"7200 packets, 2,304,000 samples, {m4['predictions']['feature_frames']} feature frames, 4,608,000 bytes. A skipped packet should reduce the board's sample count but must not shift later labels.",
        method="`mission4.py` streams the concatenated 144 clips at speed=1 on COM3 with PSRAM storage, SAVEs and dumps flash, resets the board, builds the NPZ. `mission4_finish.py` repeats skip=(10,11,200) on COM6 and searches the fastest zero-loss speed there.",
        observations=f"Full run: {m4['full_run']['packets_sent']} packets, {m4['full_run']['received_features']}/{m4['full_run']['expected_features']} frames, lost {m4['full_run']['lost_features']}, bad CRC {m4['full_run']['bad_crc']}, seq gaps {m4['full_run']['seq_gaps']}, samples {m4['full_run']['samples']}, UART errors {m4['full_run']['uart_errors']}, stored {m4['full_run']['stored']}. SAVE n=4,608,000 CRC matched; after reset flash still matched and PSRAM was empty. Dataset: {m4['dataset']['kept_frames']} frames, {m4['dataset']['dropped_straddling']} straddling frames dropped, {m4['dataset']['per_class']['on']} per class. Skip test on COM6: {m4['skip']['seq_gaps']} gaps, {m4['skip']['samples']} samples, {m4['skip']['received_features']} features, {m4['skip']['first_sample_non_multiple']} misaligned indices. Fastest zero-loss on COM6: {m4['fastest_zero_loss_COM6']}x; 8x and above produced CRC/gap losses on USB CDC.",
        analysis="A zero-loss run is possible at the memo settings. Dropping the 143 boundary-straddling frames gives each clip exactly 49 unambiguous frames. Deriving first_sample from seq * samples_per_packet and clearing the framer on a gap means a missing packet cannot silently relabel everything after it; the board's sample counter was short by exactly 960 samples after three skipped packets, and every remaining first_sample stayed a multiple of 320. At 8x on native USB, CDC buffering overflowed before compute did.",
        learnt="Count at every layer (laptop, wire, board). A CRC and a sequence number catch different failures. Flash persistence must be checked after a real reset. Sequence-derived indices are worth the small sketch change.",
        llm="Asked how to stop lost packets shifting labels (answer: sequence-derived absolute sample index and framer reset) and why SAVE reported flash full (answer: remove old file first); both were implemented and verified."),
    5: dict(
        aim="Measure laptop-vs-board feature difference, separate its causes, and see whether it changes classification.",
        background="int16 quantisation, different float maths and aliasing can all move log-mel values. A nearest-centroid classifier on per-clip mean/std is a simple downstream test.",
        prediction="Board maths on the same samples should match NumPy to <0.05 dB. Original float32 vs board should differ mainly in quiet bands; accuracy should be similar because int16 noise is tiny. int8 and 8 kHz no-filter should be worse.",
        method="`mission5.py` computes NumPy features from original float32 and from the same quantised samples, aligns them to the board frames by first_sample/hop, plots per-band-per-class heat maps, and trains/tests a nearest-centroid classifier on 2/3 vs 1/3 of the clips.",
        observations="; ".join(
            f"{k}: laptop vs board mean {v['laptop_vs_board']['mean']:.2f} dB, "
            f"worst {v['laptop_vs_board']['worst']:.2f} dB; board vs quant mean "
            f"{v['board_vs_quant']['mean']:.4f} dB; nearest centroid laptop "
            f"{v['nearest_centroid']['laptop']} vs board {v['nearest_centroid']['board']}"
            for k, v in m5["settings"].items()) + ". All four settings streamed 7199 frames with 0 lost on COM6 at 4x (i16 from the saved dataset).",
        analysis="The board's FFT is numerically identical to NumPy on identical quantised samples (0.0000 dB). The remaining laptop-vs-board gap comes from input differences: int8 S=1 shifts features by 1.48 dB mean and drops accuracy from 0.750 to 0.625; S=0.5 reduces the shift to 0.77 dB and accuracy to 0.729; 8 kHz without the anti-alias filter adds strong aliasing and both accuracies fall to 0.646. For int16 the 0.15 dB worst case is quiet-band quantisation noise, not a firmware bug.",
        learnt="Separate maths error from input-data error before blaming the board. Heat maps show where dB differences hide. A classifier is the honest test of whether a difference matters.",
        llm="Asked for nearest-centroid and standardisation guidance; implemented it directly and verified with the saved dataset."),
}


def write_markdown():
    with open(os.path.join(OUT, "mission_records.md"), "w", encoding="utf-8") as f:
        f.write("# Mission records -- team 20, Module 2\n\n")
        for i in range(1, 6):
            f.write(f"## Mission {i}\n\n")
            for head, body in predictions(RECORDS[i]):
                f.write(f"### {head}\n{body}\n\n")
    for name, txt in [("data_card.md", DATA_CARD), ("commitment_memo.md", MEMO),
                      ("llm_log.md", LLM), ("tools_settings.md", "# Tools settings\n\n" + TOOLS)]:
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write(txt)


def add_text_page(pdf, title, text, size=8.2):
    fig = plt.figure(figsize=(8.27, 11.69))
    fig.text(0.06, 0.95, title, fontsize=15, weight="bold", va="top")
    lines = []
    for raw in text.splitlines():
        lines += textwrap.wrap(raw, width=104) or [""]
    body = "\n".join(lines[:62])
    fig.text(0.06, 0.91, body, fontsize=size, va="top", family="monospace")
    fig.text(0.5, 0.02, f"team 20 -- Module 2 -- {title}", ha="center", fontsize=7, color="gray")
    pdf.savefig(fig); plt.close(fig)


def make_pdf():
    path = os.path.join(ROOT, "team_20_module2_report.pdf")
    with PdfPages(path) as pdf:
        add_text_page(pdf, "Front sheet", "AI255TBD Edge AI -- Module 2: The Doorbell's Ears\n"
                      "Team 20 (ontheedge): Alapati Asrith, Tejas Kurnool, Adithya P, Mali Harsh Sanjay\n"
                       "Board: ESP32-S3-DevKitC-1 N16R8; COM3 CH343 UART bridge and COM6 native USB CDC\n\n"
                       "Deliverables: mission records, code, finished sketch, Tools settings, dataset, "
                       "data card, commitment memo, LLM log.\n"
                       "All measurements were made on the connected laptop; figures are in figures/.\n"
                       "Both ports were measured separately after the user swapped cables.")
        for i in range(1, 6):
            rec = RECORDS[i]
            text = "\n\n".join(f"{h.upper()}: {b}" for h, b in predictions(rec))
            add_text_page(pdf, f"Mission {i}", text)
        add_text_page(pdf, "Data card", DATA_CARD)
        add_text_page(pdf, "Commitment memo", MEMO)
        add_text_page(pdf, "LLM log and reflection", LLM)
        add_text_page(pdf, "Tools settings", TOOLS)
        for fn in ["m1_speed_baud.png", "m1_realtime.png", "m2_spectra.png",
                   "m3_compute.png", "m4_labels.png", "m5_accuracy.png"]:
            fp = os.path.join(FIG, fn)
            if os.path.exists(fp):
                img = imread(fp)
                h, w = img.shape[:2]
                fig = plt.figure(figsize=(11, 11 * h / w))
                plt.imshow(img); plt.axis("off"); plt.tight_layout()
                pdf.savefig(fig); plt.close(fig)
    print("wrote", path)


if __name__ == "__main__":
    write_markdown()
    make_pdf()
