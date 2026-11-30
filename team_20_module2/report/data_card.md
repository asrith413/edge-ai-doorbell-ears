# Data card -- team 20 module 2 dataset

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
