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
    with open(os.path.join(RES, name), encoding="utf-8") as f:
        return json.load(f)


def optional(name):
    return load(name) if os.path.isfile(os.path.join(RES, name)) else None


m1, m2, m3, m4, m5 = (load(f"mission{i}.json") for i in range(1, 6))
if "usb" not in m1 and os.path.exists(os.path.join(RES, "mission1_usb.json")):
    m1["usb"] = load("mission1_usb.json")
usb_delivery = optional("mission1_usb_delivery.json")
uart_sweep = optional("mission4_uart_sweep.json")
uart_stress = optional("mission4_uart_sweep_hop160.json")
usb_sweep = optional("mission4_usb_sweep.json")
skip_check = optional("mission4_skip_check.json")
comparison_8k = m5["settings"]["i16_8k_nofilter"]
baseline_16k = m5["settings"]["i16_16k_S1"]
full_save_s = m4["save"]["reply"]["us"] / 1e6


def usb_observation():
    if usb_delivery is None:
        return "The original native USB figures are host send rates. Board-delivery verification is pending."
    burst = list(usb_delivery["bauds"].values())
    delivered = ", ".join(f"{row['received_samples']:,}/{row['expected_samples']:,}" for row in burst)
    real_time = sum(row["carries"] for row in usb_delivery["realtime"])
    passing = [row for row in usb_delivery.get("paced", []) if row["zero_loss"] and row["board_seconds"]]
    fastest = max(passing, key=lambda row: row["received_bytes_per_s"], default=None)
    paced = (f" Best passing paced rate: {fastest['received_bytes_per_s']/1000:.1f} kB/s."
             if fastest else "")
    return (f"Native USB ({usb_delivery['port']}) accepted {delivered} samples in the unlimited trials "
            f"(115200, 921600, 2M nominal baud). {real_time}/5 real-time formats passed.{paced}")


def feature_link_observation():
    rows = []
    for transport in ("uart", "usb"):
        log = optional(f"mission3_fft_{transport}.json")
        if log and log["stream"]["zero_loss"]:
            rows.append(f"{transport.upper()} {log['port']}: {log['stream']['received_features']} frames, "
                        f"{log['compute_us_avg']/1000:.3f} ms compute, {log['lag_ms_median']:.2f} ms median lag")
    prefix = "Matched 10 s FFT checks: " + "; ".join(rows) + ". " if rows else ""
    return prefix + "The starter DFT timing comes from the original run. A matched two-port DFT retest was not performed."


def sweep_observation(log, label):
    if log is None:
        return f"{label}: fresh sweep pending."
    speed = log["fastest_measured_zero_loss_speed"]
    if speed is None:
        return f"{label}: no zero-loss trial in the measured sweep."
    limit = "some faster trials lost data" if log["loss_observed"] else "no loss boundary observed"
    requested = log["best_requested_speed"]
    setting = f"{requested}x requested" if requested else "unlimited requested"
    return f"{label}: {speed:.2f}x best observed board rate ({setting}; {limit})."


def injected_observation():
    if skip_check is None:
        return f"Original injection recorded {m4['skip']['seq_gaps']} sequence gaps."
    check = skip_check["skip"]
    return (f"The {check['audio_seconds']:.0f} s repeat on {skip_check['port']} detected three missing packets "
            f"and {check['observed_missing_features']} windows. Every surviving timestamp matched the baseline "
            f"and the maximum feature delta was {check['max_difference_db']:.5f} dB.")


link_rates = " ".join((sweep_observation(uart_sweep, "UART 20 ms"),
                       sweep_observation(uart_stress, "UART 10 ms stress"),
                       sweep_observation(usb_sweep, "Native USB 20 ms")))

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
  measured separately. The full 144-clip capture was on COM3. Use the port and
  transport recorded in each JSON result for the later verification runs.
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
for auditing. The `class_summary` entry shows 1176 labelled frames per class.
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

MEMO = f"""# One-page commitment memo -- team 20 (ontheedge)

**Sampling / format / scale.** 16 kHz with the anti-alias filter on, int16, S = 1.0.
The recordings are normalised to [-1, 1], so S = 1.0 uses the full 16-bit range
without clipping. A real doorbell would first listen to 100 ms before any command,
take the 99.9th percentile of |x|, and choose S = min(0.9, 1.1 * that value) so the
quiet room sets a fine step but a loud knock does not clip.
**Link.** Use the CH343 UART bridge at 2,000,000 baud and speed=1.
The 16 kHz int16 input requires 32 kB/s before framing.
{sweep_observation(uart_sweep, "UART sweep")}
**Storage.** PSRAM holds the 4,608,000-byte recording while streaming; SAVE copies
it to LittleFS `/rec.bin`. The recorded full SAVE took {full_save_s:.1f} s.
PSRAM is 8 MB OPI; LittleFS is 7,208,960 B, used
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
**Laptop vs board.** Same int16 samples: max {baseline_16k['board_vs_quant']['worst']:.6f} dB.
Original float32 vs board: mean 0.0047 dB, worst 0.15 dB; nearest-centroid accuracy
is 0.750 with laptop features and 0.750 with board features, so the difference
does not matter for this classifier.
**Most likely failure.** Re-flashing with the Arduino default Tools settings
(4 MB flash, PSRAM disabled) would remove both the filesystem room and PSRAM;
the second most likely is using only the COM port at 115200 baud, which carries
11.35 kB/s and cannot sustain 16 kHz int16 (32 kB/s).
"""

LLM = """# LLM log and team reflection

The team used an LLM for explanations, hints and debugging. The later
verification pass used Codex to audit the saved artifacts and update the
experiment scripts. Hardware results come from saved board counters. The
filtered 8 kHz comparison was recomputed from saved board feature rows.

| Mission | Question asked of the LLM | Answer / how we checked it |
|---|---|---|
| 1 | How many bytes per second can an ESP32-S3 carry over USB/UART? | UART = baud/10 bytes/s (start, 8 data, stop); USB CDC ignores baud. Measured COM3: 11.35 / 89.64 / 186.20 kB/s at 115200 / 921600 / 2M. |
| 2 | What does N16R8 mean and why would PSRAM be refused? | 16 MB flash, 8 MB OPI PSRAM. Default Tools has PSRAM disabled; set PSRAM=OPI PSRAM. `INFO` then reported psram_size=8388608. |
| 2 | What is the aliased frequency of a tone sampled without a filter? | f_alias = |f - round(f/fs)*fs|. Whine 6405.8 Hz at fs=8000 -> 1594.2 Hz, exactly as measured. |
| 3 | How long does a 512-point FFT take on an ESP32-S3? | LLM estimate: tens of microseconds with a DSP library; the starter DFT actually took 1,855,934 us/frame on our board. |
| 3 | Hints: twiddle-factor table, radix-2 FFT, ESP-DSP? | We wrote an in-place iterative radix-2 FFT with precomputed twiddles and bit reversal (no external library): 1,623 us/frame, max output error 0.00010 dB vs NumPy. |
| 4 | How can a lost packet shift labels, and how do we stop it? | Use sequence numbers to derive absolute sample indices, and reset the framer on a gap. Verified: after skip=(10,11,200) every first_sample stayed a multiple of 320. |
| 4 | Why did `SAVE` report `ERR flash full` on the second run? | LittleFS had the old `/rec.bin`; the new cmdSave removes it before checking free space. |
| 4 | Why did the unlimited USB burst lose data? | The new paced and unlimited sweeps log accepted samples, sequence gaps and the true board rate. The UART injection repeat compared exact surviving timestamps and features to the baseline. |
| 5 | What is a nearest-centroid classifier and how should dimensions be standardised? | Per-clip mean+std of each band, standardise with training mean/spread, average per class, classify by Euclidean distance. Implemented and run. |
| Review | Which measurements did the original scripts obscure? | Fixed the Mission 4 indentation, separated requested rate from delivered rate, and recomputed the 8 kHz comparison with filtered laptop audio. |
| Review | Why did long flash retrieval lose bytes? | Used bounded reads and a Windows receive buffer. Verified complete flash readback; Part 3 retries at 921600 baud and resumes when PSRAM is empty. |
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
        method="Measure UART with mission1.py and native USB with mission1_usb.py. Record board samples, CRCs, sequence gaps and board elapsed time for unlimited bursts, paced input and the real-time format matrix.",
        observations="UART host send rates at 115200, 921600 and 2M: " + " / ".join(
            f"{m1['bauds'][rate]['bytes_per_s']/1000:.2f}" for rate in ("115200", "921600", "2000000")
        ) + " kB/s. UART packet sweep: " + ", ".join(
            f"{r['sps']} samples: {r['bytes_per_s']/1000:.1f} kB/s" for r in m1["packet_sizes"]
        ) + ". " + usb_observation() + " Return traffic is 9,050 B/s for log-mel and 7,300 B/s for MFCC.",
        analysis="The UART line rate bounds throughput. Small packets share the link with the 13-byte header. Native USB throughput must be measured from the board counters and elapsed time because host writes can finish before all bytes reach the board.",
        learnt="Baud is real on the UART bridge and meaningless on native USB. Measure with enough bytes and discard the first run. Packet size matters almost as much as baud. A direct USB cable removes the bridge bottleneck.",
        llm="Asked for bytes/s over ESP32 USB and for the meaning of baud on CDC; measured COM3 first, then measured COM6 native USB after the user reconnected it. See llm_log.md."),
    2: dict(
        aim="Choose sampling, quantisation and storage; demonstrate aliasing, measure SQNR, and make the recording survive a power cut.",
        background="Sampling below Nyquist without an analogue filter folds high frequencies. Quantisation error depends on step size; PSRAM and flash have different volatility and Tools-menu requirements.",
        prediction="The 6.4 kHz regulator whine should alias to 8000-6400 = ~1600 Hz at 8 kHz. int16 should give ~80 dB SQNR, int8 ~30 dB. A smaller S helps silence but clips the word. PSRAM should hold 4.61 MB; only ~3.4 MB of SPIFFS comes with the default 16 MB scheme, so a larger partition is needed.",
        method="`mission2.py` plots 48 kHz / 8 kHz spectra of a silence clip, computes SQNR for (16,1.0), (8,1.0), (8,0.5), (8,0.25), binary-searches the largest SRAM allocation, probes PSRAM, and runs SAVE/dump/reset on a 96 kB recording.",
        observations=f"Whine {m2['room']['whine']:.1f} Hz folded to {m2['antialias']['alias_measured_hz']:.1f} Hz at 8 kHz. Int16 word/silence SQNR: 79.65/72.29 dB. Int8 word/silence SQNR: 31.45/24.02 dB at S=1 and 37.44/30.07 dB at S=0.5. SRAM held {m2['sram_max_bytes']:,} B; PSRAM accepted 7.5 MB and refused 9 MB. SAVE took {m2['save']['save']['us']/1000:.1f} ms for 96,000 B and {full_save_s:.1f} s for the full recording. Flash size and CRC survived the power cycle.",
        analysis="The alias is exactly the distance of the whine from 8 kHz, and the filter removes it before sampling, which no digital filter could do afterwards. int16 is comfortably enough; int8 S=0.5 is the best compromise, while S=0.25 ruins the word by clipping. SRAM cannot hold a 144-clip set, PSRAM can. Flash needs a custom partition because the default 16 MB scheme only offers 3.43 MB of SPIFFS.",
        learnt="Filter before you sample. A quantiser that is optimal for silence is wrong for speech. OPI PSRAM and a large SPIFFS partition are Tools settings, not code. Flash survives reset; PSRAM does not.",
        llm="Asked about N16R8 letters, PSRAM refusal, and aliasing formula; confirmed each by INFO and by the measured spectrum / allocation result."),
    3: dict(
        aim="Implement the feature recipe on the laptop, make the board's features fast enough, and find the compute/link bottleneck.",
        background="The starter computes a 512-point DFT with 246k sinf/cosf calls per frame, which took 1.86 s on this board. A radix-2 FFT with precomputed twiddles needs O(N log N) operations. Budget: one frame every 20 ms.",
        prediction="FFT should be ~1000x faster with <0.05 dB output change. Compute should be far below the 20 ms budget, so the UART link should be the bottleneck at high speed.",
        method="Use identical 10 s FFT workloads for UART and native USB. Record feature latency, compute time, counts and the error against NumPy on the same quantised input. Earlier runs also compared features on/off and 13 MFCCs at a 10 ms hop.",
        observations=f"Original starter DFT: {m3['compute_before_us']:,} us/frame. Original FFT: {m3['compute_after_us']:.0f} us/frame ({m3['speedup']:.0f}x speedup). " + feature_link_observation() + f" In the full saved capture the same-input error peaks at {baseline_16k['board_vs_quant']['worst']:.6f} dB. MFCC at a 10 ms hop cost {m3['settings']['mfcc13_25_10']['compute_us_avg']:.0f} us and 7,300 B/s.",
        analysis="1.62 ms is 8% of the 20 ms budget, so the board keeps up easily and the ~5.7x ceiling is set by the 186 kB/s link, not by compute. Returning 13 MFCCs at 100 frames/s actually uses fewer bytes/s (7300) than 40 mel values at 50 frames/s (9050), while compute barely changes.",
        learnt="Precomputed twiddles and an in-place radix-2 FFT fit the frame budget. Compare identical quantised samples and report compute separately from transport and buffering delay.",
        llm="Asked for FFT hints (twiddle table, radix-2), an estimate of 512-point FFT time, and whether ESP-DSP was needed; wrote and tested our own FFT, then measured before/after on the board."),
    4: dict(
        aim="Stream all 144 clips, prove nothing was lost, label the dataset, and make the labels robust to lost packets.",
        background="Sequence numbers reveal missing packets, CRCs reveal damaged ones, and first_sample ties a feature frame to a sample and therefore to a clip.",
        prediction=f"7200 packets, 2,304,000 samples, {m4['predictions']['feature_frames']} feature frames, 4,608,000 bytes. A skipped packet should reduce the board's sample count but must not shift later labels.",
        method="Stream all clips at speed=1. Check PSRAM CRC, SAVE, physically disconnect power, reconnect and verify a byte-for-byte dump. Rebuild the NPZ, inject three known omissions and compare surviving timestamps and feature values. Sweep achieved rates on each physical link.",
        observations=f"Full capture: {m4['full_run']['packets_sent']:,} audio packets, {m4['full_run']['samples']:,} samples, {m4['full_run']['received_features']:,}/{m4['full_run']['expected_features']:,} frames, zero CRC errors, gaps and UART errors. The full SAVE took {full_save_s:.1f} s. After power cycle PSRAM was empty and flash matched. Dataset: {m4['dataset']['kept_frames']:,} retained and {m4['dataset']['dropped_straddling']} straddling frames omitted. " + injected_observation() + " " + link_rates,
        analysis="Sequence numbers preserve absolute sample positions. The framer clears its window after a gap. A passing rate trial must match board counters and all expected timestamps. Compare achieved rates at a 20 ms hop and report the separate 10 ms stress results with their settings.",
        learnt="Count at every layer (laptop, wire, board). A CRC and a sequence number catch different failures. Flash persistence must be checked after a real reset. Sequence-derived indices are worth the small sketch change.",
        llm="Asked how to stop lost packets shifting labels (answer: sequence-derived absolute sample index and framer reset) and why SAVE reported flash full (answer: remove old file first); both were implemented and verified."),
    5: dict(
        aim="Measure laptop-vs-board feature difference, separate its causes, and see whether it changes classification.",
        background="int16 quantisation, different float maths and aliasing can all move log-mel values. A nearest-centroid classifier on per-clip mean/std is a simple downstream test.",
        prediction="Board maths on the same samples should match NumPy to <0.05 dB. Original float32 vs board should differ mainly in quiet bands; accuracy should be similar because int16 noise is tiny. int8 and 8 kHz no-filter should be worse.",
        method="Align by absolute sample index. Compare filtered float32 laptop input with the board output. Isolate quantisation and board math using the exact board input before and after quantisation. Train on 96 laptop clips and evaluate on the same 48 held-out clips for both feature sources.",
        observations="; ".join(
            f"{k}: mean/worst {v['laptop_vs_board']['mean']:.3f}/{v['laptop_vs_board']['worst']:.2f} dB; "
            f"same-input max {v['board_vs_quant']['worst']:.6f} dB; accuracy laptop "
            f"{v['nearest_centroid']['laptop']:.2%}, board {v['nearest_centroid']['board']:.2%}"
            for k, v in m5["settings"].items()) + ".",
        analysis=f"The 16 kHz int16 baseline gives 75% accuracy on both feature sources. Smaller int8 scale improves average resolution but can clip peaks. At 8 kHz, the required filtered laptop reference gives {comparison_8k['laptop_vs_board']['mean']:.2f} dB mean difference against the unfiltered board. The isolated aliasing error is {comparison_8k['aliasing_only']['mean']:.2f} dB. Same-input error stays below 0.05 dB in every setting.",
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


def report_page(pdf, title):
    fig = plt.figure(figsize=(8.27, 11.69), facecolor="white")
    fig.text(0.07, 0.96, "EDGE AI  /  MODULE 2  /  TEAM 20",
             fontsize=9, color="#176b73", weight="bold", va="top")
    fig.text(0.07, 0.925, title, fontsize=19, weight="bold", color="#142a40", va="top")
    fig.add_artist(plt.Line2D([0.07, 0.93], [0.883, 0.883], transform=fig.transFigure,
                             color="#cad8df", linewidth=0.8))
    fig.text(0.07, 0.038, "The Doorbell's Ears", fontsize=8, color="#526675")
    fig.text(0.93, 0.038, str(pdf.get_pagecount() + 1), ha="right", fontsize=8, color="#526675")
    return fig


def add_text_page(pdf, title, text):
    rows = []
    for raw in text.splitlines():
        stripped = raw.replace("**", "").replace("`", "")
        label, separator, body = stripped.partition(": ")
        if separator and label in {"AIM", "BACKGROUND", "PREDICTION", "METHOD", "OBSERVATIONS",
                                    "ANALYSIS", "WHAT WE LEARNT", "LLM LOG"}:
            rows.append((label.title() if label != "LLM LOG" else "LLM log", True))
            stripped = body
        elif stripped.startswith("# "):
            continue
        rows.extend((line, False) for line in (textwrap.wrap(stripped, width=92) or [""]))
    for start in range(0, len(rows), 45):
        page_title = title if start == 0 else f"{title} (continued)"
        fig = report_page(pdf, page_title)
        y = 0.852
        for line, heading in rows[start:start + 45]:
            if line:
                fig.text(0.07, y, line, fontsize=10 if heading else 9.6, va="top",
                         weight="bold" if heading else "normal", color="#176b73" if heading else "#243c4b")
            y -= 0.017 if line else 0.010
        pdf.savefig(fig)
        plt.close(fig)


def add_figure_page(pdf, title, files):
    fig = report_page(pdf, title)
    height = 0.75 / len(files)
    for i, filename in enumerate(files):
        ax = fig.add_axes([0.07, 0.08 + height * (len(files) - i - 1), 0.86, height])
        ax.imshow(imread(os.path.join(FIG, filename)))
        ax.axis("off")
    pdf.savefig(fig)
    plt.close(fig)


def add_sweep_page(pdf):
    measurements = [(name, data, color) for name, data, color in (
        ("UART, 20 ms", uart_sweep, "#176b73"),
        ("Native USB, 20 ms", usb_sweep, "#4b64a2"),
        ("UART stress, 10 ms", uart_stress, "#be713d"),
    ) if data is not None]
    if not measurements:
        return
    fig = report_page(pdf, "Mission 4 | Board-verified speed")
    ax = fig.add_axes([0.12, 0.44, 0.78, 0.36])
    for name, log, color in measurements:
        rates = [row["received_bytes_per_s"] / 32000 if row["received_bytes_per_s"] is not None
                 else float("nan") for row in log["trials"]]
        ax.plot(range(len(rates)), rates, color=color, marker="o", label=name)
        failed = [i for i, row in enumerate(log["trials"]) if not row["zero_loss"]]
        ax.scatter(failed, [rates[i] for i in failed], marker="x", s=100, color="#a8283c", zorder=3)
    ax.set_xticks(range(8), ["1x", "2x", "3x", "4x", "5x", "6x", "8x", "Unlimited"])
    ax.set_xlabel("Requested pacing")
    ax.set_ylabel("Accepted audio / board elapsed time (x real time)")
    ax.grid(axis="y", alpha=0.25)
    ax.legend()
    fig.text(0.12, 0.36, "Red marks show failed loss or alignment checks.", fontsize=10, color="#243c4b")
    fig.text(0.12, 0.33, "The two 20 ms runs use the same five-second workload.", fontsize=10, color="#243c4b")
    pdf.savefig(fig)
    plt.close(fig)


def make_pdf():
    path = os.path.join(ROOT, "team_20_module2_report.pdf")
    with PdfPages(path) as pdf:
        add_text_page(pdf, "Front sheet", "AI255TBD Edge AI -- Module 2: The Doorbell's Ears\n"
                      "Team 20 (ontheedge): Alapati Asrith, Tejas Kurnool, Adithya P, Mali Harsh Sanjay\n"
                       "Board: ESP32-S3-DevKitC-1 N16R8; COM3 CH343 UART bridge and COM6 native USB CDC\n\n"
                       "Deliverables: mission records, code, finished sketch, Tools settings, dataset, "
                       "data card, commitment memo, LLM log.\n"
                       "Board and host counters are saved as JSON under results/. "
                       "The feature dataset and Mission 5 comparisons can be reproduced offline.\n"
                       "Recorded port identifiers are listed alongside each experiment.")
        for i in range(1, 6):
            rec = RECORDS[i]
            text = "\n\n".join(f"{h.upper()}: {b}" for h, b in predictions(rec))
            add_text_page(pdf, f"Mission {i}", text)
        add_text_page(pdf, "Data card", DATA_CARD)
        add_text_page(pdf, "Commitment memo", MEMO)
        add_text_page(pdf, "LLM log and reflection", LLM)
        add_text_page(pdf, "Tools settings", TOOLS)
        figures = [
            ("Mission 1 | Historical host timings", ["m1_speed_baud.png", "m1_realtime.png"]),
            ("Mission 2 | Sampling and aliasing", ["m2_spectra.png"]),
            ("Mission 3 | Feature compute time", ["m3_compute.png"]),
            ("Mission 4 | Labelled feature frames", ["m4_labels.png"]),
            ("Mission 5 | Held-out clip accuracy", ["m5_accuracy.png"]),
            ("Mission 5 | 8 kHz error sources",
             ["m5_heat_i16_8k_nofilter_laptop.png", "m5_heat_i16_8k_nofilter_aliasing.png",
              "m5_heat_i16_8k_nofilter_quant.png"]),
        ]
        for title, files in figures:
            add_figure_page(pdf, title, files)
        add_sweep_page(pdf)
    print("wrote", path)


if __name__ == "__main__":
    write_markdown()
    make_pdf()
