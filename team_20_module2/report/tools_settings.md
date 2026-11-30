# Tools settings

Board: ESP32S3 Dev Module (ESP32-S3-DevKitC-1 N16R8)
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
