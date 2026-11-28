# 01. Hardware Setup, Partitions, and Architecture

## 1. Hardware Specifications: ESP32-S3-DevKitC-1 N16R8

The board assigned is the **ESP32-S3-DevKitC-1 N16R8**. Understanding the part number suffix is essential:
- **N16**: **16 Megabytes** of external SPI Flash memory.
- **R8**: **8 Megabytes** of Octal SPI (OPI) Pseudo-Static RAM (PSRAM).
- **Core**: Dual-core Xtensa 32-bit LX7 CPU running at up to 240 MHz, with vector instructions (useful for DSP).
- **Internal SRAM**: 512 KB total, of which ~320-380 KB is available as dynamic heap to application code.

---

## 2. The Two USB-C Ports: COM vs USB

The DevKitC-1 board features two USB-C receptacles side-by-side:

| Port Label | Hardware Path | Characteristics & Behavior |
|---|---|---|
| **COM** (or UART) | USB-to-UART bridge IC (e.g. WCH CH343 or Silicon Labs CP2102) $\to$ ESP32-S3 GPIO43 (U0TXD) / GPIO44 (U0RXD) | Standard serial protocol. Hardware flow control is typically not wired on basic dev kits. Maximum baud rate is determined by the bridge IC and driver (up to 2,000,000 baud). Each byte requires 10 physical bits (start + 8 data + stop). |
| **USB** (Native) | Directly wired to ESP32-S3 internal USB PHY (GPIO19 D-, GPIO20 D+) | Operates as Full-Speed USB CDC (Communications Device Class) at 12 Mbps. **Baud rate setting is completely ignored by the hardware protocol**; data is transferred in 64-byte USB packets. Carries up to 400-800 kB/s in practice. |

### How the Starter Sketch Handles Both Ports
In `doorbell_board_starter.ino`:
```cpp
void setup() {
  Serial.setRxBufferSize(32768);
  Serial.begin(921600);
#if ARDUINO_USB_CDC_ON_BOOT
  Serial0.setRxBufferSize(32768);
  Serial0.begin(921600);
  Serial0.onReceiveError([](hardwareSerial_error_t) { uartErrors++; });
#endif
  fsOk = LittleFS.begin(true);
}
```
When **USB CDC On Boot** is enabled:
- `Serial` maps to the **Native USB CDC** port.
- `Serial0` maps to the **Hardware UART0** (the COM port bridge).
Both have their RX ring buffers expanded from the 256-byte default to **32,768 bytes (32 KB)**. This prevents buffer overflows during burst transmissions from Python.

---

## 3. Arduino IDE & Tools Settings

To ensure the hardware peripherals function correctly, open Arduino IDE and configure **Tools**:

| Tools Menu Setting | Value | Why It Matters |
|---|---|---|
| **Board** | `ESP32S3 Dev Module` | Standard definition for ESP32-S3 chips. |
| **USB CDC On Boot** | `Enabled` | Enables the internal USB peripheral so `Serial` routes to native USB. |
| **CPU Frequency** | `240MHz (WiFi)` | Maximum clock speed. Needed to compute features within the 20 ms frame budget. |
| **Flash Mode** | `QIO 80MHz` | Quad I/O at 80 MHz ensures fast read/write speeds for program execution and filesystem. |
| **Flash Size** | `16MB (128Mb)` | **Critical**: The default assumes 4 MB. Selecting 16 MB exposes the full physical flash chip. |
| **Partition Scheme** | `Custom` (or 16M with Large SPIFFS) | **Critical**: Default partition schemes only allocate 1.5 MB to 3.4 MB for SPIFFS/LittleFS, which fails because the 144 audio clips require **4.61 MB**. |
| **PSRAM** | `OPI PSRAM` | **Critical**: Enables the 8 MB Octal PSRAM. If disabled or set to Quad PSRAM, `psramFound()` returns `false` and streaming with `store="psram"` fails with `ERR no psram`. |
| **Upload Speed** | `921600` | Fast flashing speed. |

---

## 4. Custom Partition Table (`partitions.csv`)

To store 144 one-second clips in uncompressed 16-bit 16 kHz PCM format:
$$\text{Storage Needed} = 144 \text{ clips} \times 16,000 \text{ samples/clip} \times 2 \text{ bytes/sample} = 4,608,000 \text{ bytes} \approx 4.40 \text{ MB}$$

The default Arduino 16 MB partition schemes allocate 3.43 MB or 6.5 MB to APP partitions, leaving insufficient contiguous space for LittleFS. By placing a `partitions.csv` in the sketch folder, Arduino IDE will use the custom layout:

```csv
# Name,   Type, SubType, Offset,   Size,     Flags
nvs,      data, nvs,     0x9000,   0x5000,
otadata,  data, ota,     0xe000,   0x2000,
app0,     app,  ota_0,   0x10000,  0x480000,
app1,     app,  ota_1,   0x490000, 0x480000,
spiffs,   data, spiffs,  0x910000, 0x6E0000,
coredump, data, coredump,0xFF0000, 0x10000,
```

### Partition Sizing Breakdown:
- `app0` & `app1`: 0x480000 (4,718,592 bytes = 4.5 MB each for dual-OTA firmware).
- `spiffs` (LittleFS): `0x6E0000` = **7,208,960 bytes (~6.87 MB)**.
- **Margin**: 7,208,960 B - 4,608,000 B = **2,600,960 bytes of headroom**, comfortably accommodating filesystem metadata and wear-levelling blocks.

---

## 5. Wire Protocol & Binary Framing

Communication between `board_link.py` and the ESP32-S3 uses a framed binary protocol over serial.

### Frame Formats (Little-Endian)

#### 1. Laptop $\to$ Board (Audio Streaming)
```
+---------------+---------------+---------------+---------------+----------------+---------------+
| Magic (2B)    | Type (1B)     | Seq (4B)      | Len (2B)      | Payload (Len B)| CRC32 (4B)    |
| 0xA5 0x5A     | 'D' or 'E'    | uint32_t      | uint16_t      | Raw PCM bytes  | uint32_t      |
+---------------+---------------+---------------+---------------+----------------+---------------+
```
- **Magic**: `0xA5 0x5A` synchronisation syncword.
- **Type**: `'D'` (Data samples) or `'E'` (End of stream).
- **Seq**: Monotonically increasing packet sequence number ($0, 1, 2, \dots$).
- **Len**: Payload length in bytes (up to 4096 bytes).
- **CRC-32**: Standard IEEE 802.3 CRC-32 (identical to Python's `zlib.crc32`) computed over `Type + Seq + Len + Payload`.
- **Wire Overhead**: Exactly **13 bytes** per packet ($2 + 1 + 4 + 2 + 4$).

#### 2. Board $\to$ Laptop (Feature Return)
```
+---------------+---------------+---------------+---------------+----------------+---------------+
| Magic (2B)    | Type (1B)     | Seq (4B)      | Len (2B)      | Payload (Len B)| CRC32 (4B)    |
| 0xB5 0x5B     | 'F' or 'S'    | uint32_t      | uint16_t      | Feature data   | uint32_t      |
+---------------+---------------+---------------+---------------+----------------+---------------+
```
- **Type `'F'` Payload**:
  - `first_sample` (`uint32_t`, 4 bytes): Absolute sample index of the first sample in this window.
  - `compute_us` (`uint32_t`, 4 bytes): Board execution time in microseconds for computing this frame.
  - `features` (`float32[MELS]`, $4 \times 40 = 160$ bytes): The 40 log-mel band energies.
  - Total `'F'` Payload = $4 + 4 + 160 = 168$ bytes (total wire frame = $168 + 13 = 181$ bytes).
- **Type `'S'` Payload**:
  - ASCII text summary containing performance metrics (`frames_ok`, `bad_crc`, `seq_gaps`, `avg_us`, etc.).
