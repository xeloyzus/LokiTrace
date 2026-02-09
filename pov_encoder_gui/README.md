# POV Hologram Encoder — UI + Flask Control Panel + ESP32 Receiver

This v2 pack adds:
- **Web control panel** (Flask) at `/` for uploads and job monitoring
- **ESP32 receiver** sketch (`esp32_receiver_upload.ino`) that exposes `/upload` and writes to microSD

## Run the control panel
```bash
python -m venv venv
source venv/bin/activate    # (Windows: venv\Scripts\activate)
pip install -r requirements.txt
python povencode_server.py --host 0.0.0.0 --port 8080 --work ./jobs
# open http://localhost:8080
```

## Use the PyQt6 UI
```
python povencode_ui.py
```
- Save/Load **presets**
- **Send to device** uploads to an URL (defaults to `http://device.local/upload`).

## ESP32 receiver
- Open `esp32_receiver_upload.ino` in Arduino IDE (ESP32 core) or PlatformIO.
- Set your Wi‑Fi SSID/PASSWORD and the **SD SPI pins/CS** for your board.
- After flashing, visit `http://<esp32-ip>/` and upload `.povbin` files, or POST from the GUI.

### Notes
- Files are stored under `/pov/` on the SD card.
- If your board uses SD_MMC (4-bit), swap to `SD_MMC.h` and its init.
- The upload endpoint expects `multipart/form-data` field name `file` — matches the PyQt “Send to device” button.


## High-throughput ESP32 receiver (ESPAsyncWebServer)
Use `esp32_receiver_upload_async.ino` for better upload performance.

**Libraries required:**
- ESPAsyncWebServer (ESP32)
- AsyncTCP (ESP32)

**Upload endpoint:** `POST /upload` with `multipart/form-data` field `file`  
**Storage:** `/pov/<filename>.povbin` on the SD card.

> TIP: For maximum speed, switch from SPI `SD` to `SD_MMC` on boards that support 4‑bit SD (adjust code accordingly).
