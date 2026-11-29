    # Team 20 Demo Video Script & 4-Command Live Protocol

**Assignment:** AI255TBD Edge AI · Module 2: The Doorbell's Ears  
**Team 20 ("ontheedge"):**
- **Member 1:** Alapati Asrith (`python part1_info.py`)
- **Member 2:** Tejas Kurnool (`python part2_stream.py`)
- **Member 3:** Adithya P (`python part3_flash.py`)
- **Member 4:** Mali Harsh Sanjay (`python part4_dataset.py`)
**Hardware:** ESP32-S3-DevKitC-1 N16R8 on COM3

---

## 1. Quick Command Summary for Recording

Each teammate runs **their own individual command** when their turn comes up on camera:

| Teammate | Individual Command | What It Shows & Does |
|---|---|---|
| **Member 1 (Alapati Asrith)** | `python part1_info.py` | Connects, runs `info()`, shows **8 MB Octal PSRAM** and **7.2 MB LittleFS** |
| **Member 2 (Tejas Kurnool)** | `python part2_stream.py` | Streams all 144 clips at 4x speed, shows **7,200/7,200 packets**, **1,623 $\mu$s compute** |
| **Member 3 (Adithya P)** | `python part3_flash.py` | Runs `SAVE`, pauses for physical unplug/replug on camera, verifies flash CRC and dump match |
| **Member 4 (Mali Harsh Sanjay)** | `python part4_dataset.py` | Shows 0 loss table, explains sequence alignment, opens dataset with **1,176 frames/class** |

---

## 2. Word-for-Word Spoken Script

---

### [Part 1: 00:00 – 00:45] Member 1: Alapati Asrith
**Command to Run:**
```powershell
python part1_info.py
```

#### What Asrith Says on Camera:
> *"Hello everyone and Professor. We are Team 20, 'ontheedge', representing Alapati Asrith, Tejas Kurnool, Adithya P, and Mali Harsh Sanjay. Today we are demonstrating our complete sensor data acquisition pipeline on the ESP32-S3 for Module 2: The Doorbell's Ears.*
>
> *Here on camera is our ESP32-S3-DevKitC-1 N16R8 connected via USB-C on COM3. I am now executing `python part1_info.py` to inspect the board's memory via `info()`.*
>
> *(Runs command)*
>
> *Looking at the output on screen:*
> 1. *Our **Octal PSRAM size is 8,388,608 bytes (8 MB)**. This provides ample volatile RAM to buffer our complete 144-clip audio recording.*
> 2. *Our **LittleFS Flash filesystem size is 7,208,960 bytes (7.2 MB)**, configured via our custom partition table `partitions.csv` to ensure that our 4.61 MB recording comfortably fits in flash.*
>
> *Now I'll hand over to Tejas to stream the audio and demonstrate on-board feature extraction."*

---

### [Part 2: 00:45 – 02:00] Member 2: Tejas Kurnool
**Command to Run:**
```powershell
python part2_stream.py
```

#### What Tejas Says on Camera:
> *"Thanks Asrith. Moving to Part 2, I am running `python part2_stream.py` to stream all 144 one-second audio clips for Team 20.*
>
> *(Runs command)*
>
> *While the audio streams, here are our memo settings:*
> - *16 kHz sampling with windowed-sinc anti-aliasing filter enabled.*
> - *16-bit signed integer format (`int16`), with scale $S = 1.0$ to utilize the full dynamic range with zero clipping.*
> - *A 2,000,000 baud UART link on COM3, providing a 5.8x real-time throughput margin.*
> - *We are streaming at **4.0x speed**, completing all 144 seconds of audio in approximately 36 seconds while buffering all samples into PSRAM.*
>
> *(Streaming completes)*
>
> *Streaming is complete! Looking at the board's hardware execution summary on screen:*
> - *`frames_ok`: **7,200 out of 7,200 packets** were successfully received.*
> - *`bad_crc`: **0** damaged packets.*
> - *`seq_gaps`: **0** dropped packets.*
> - *`samples`: **2,304,000 audio samples** ingested.*
> - *`features`: Exactly **7,199 feature frames** were computed on the board and streamed back.*
>
> *Crucially, look at `avg_us`: the board computed each frame in **1,623 microseconds (1.62 ms)**. Our budget is 20,000 microseconds (20 ms hop), meaning our optimized Radix-2 Cooley-Tukey FFT consumes only **8.1% of the CPU budget**, running 1,143 times faster than the starter code!*
>
> *Now Adithya will demonstrate flash storage and the physical power-cut survival test."*

---

### [Part 3: 02:00 – 03:15] Member 3: Adithya P
**Command to Run:**
```powershell
python part3_flash.py
```

#### What Adithya Says and Does on Camera:
> *"Thank you Tejas. In Part 3, we persist the recording to flash so it survives a power cut. I am running `python part3_flash.py`.*
>
> *(Runs command)*
>
> *Under Checkpoint 4, our script executes the `SAVE` command. In 29 seconds, 4,608,000 bytes are copied from PSRAM into LittleFS `/rec.bin`. Notice that the flash CRC matches the Python transmitted CRC identically, leaving 2.58 MB of flash headroom.*
>
> *Now, the terminal prompts for the physical power-cut test. Watch the camera:*
>
> *(Adithya physically unplugs the USB cable)*
> *The USB cable is physically unplugged. The ESP32-S3 is completely unpowered, and the red LED is off. Because PSRAM is volatile memory, its internal contents are now completely wiped.*
>
> *(Adithya plugs the cable back in)*
> *We reconnect the cable. The red LED is back on, and the board reboots.*
>
> *(Adithya presses Enter in the terminal)*
>
> *Under Checkpoint 6, we query the board's memory:*
> - *`post_psram`: Returns **0 bytes** — proving PSRAM was indeed cleared on power loss.*
> - *`post_flash`: Returns **4,608,000 bytes** with the exact matching CRC `0x64532929`!*
> - *Our script dumped all 4.61 megabytes back from LittleFS flash, and it is **100% byte-for-byte identical** to the original audio payload.*
>
> *Now Harsh will explain our loss accounting and verify the final labelled dataset."*

---

### [Part 4: 03:15 – 04:15] Member 4: Mali Harsh Sanjay
**Command to Run:**
```powershell
python part4_dataset.py
```

#### What Harsh Says on Camera:
> *"Thanks Adithya. To conclude our presentation, I am running `python part4_dataset.py` to verify our loss accounting and dataset integrity.*
>
> *(Runs command)*
>
> *Looking at our loss accounting table:*
> - *Packets sent: **7,200**, packets received: **7,200**.*
> - *Damaged packets (`bad_crc`): **0**.*
> - *Sequence gaps (`seq_gaps`): **0**.*
> - *Lost feature frames: **0**.*
>
> *In our firmware, we modified `first_sample` to derive strictly from the packet's sequence number ($seq \times 320$). Even if packets were dropped over an unstable link, this ensures zero label shifting for subsequent audio clips.*
>
> *Finally, looking at our generated dataset `team_20_features_i16_16k.npz`:*
> - *The raw stream produced 7,199 frames.*
> - *Exactly **143 frames** crossed the boundary between adjacent clips. We deliberately dropped these straddling frames to eliminate hybrid label noise.*
> - *This leaves **7,056 clean frames**, perfectly balanced at **1,176 frames for each of our 6 classes**: on, off, stop, go, unknown, and silence.*
>
> *This concludes Team 20's live demonstration. Thank you!"*
