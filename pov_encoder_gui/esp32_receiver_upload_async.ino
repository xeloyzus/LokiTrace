/**
 * ESP32-S3 POV Receiver — ESPAsyncWebServer + AsyncTCP (high throughput)
 * - Endpoint: POST /upload  (multipart/form-data with "file")
 * - Writes to /pov/<filename>.povbin on microSD (SPI)
 * - Serves a minimal index page at GET /
 *
 * Required libraries (Arduino IDE / PlatformIO):
 *   - ESPAsyncWebServer (me-no-dev fork or AsyncElegantOTA compatible fork)
 *   - AsyncTCP (for ESP32)
 *
 * Notes:
 *   - For very high throughput, prefer SD_MMC (4-bit) on boards that support it.
 *   - Adjust SPI pins/CS below for your hardware if using SD over SPI.
 */

#include <WiFi.h>
#include <AsyncTCP.h>
#include <ESPAsyncWebServer.h>
#include <SD.h>
#include <SPI.h>

// ==== Wi-Fi ====
const char* WIFI_SSID = "YOUR_SSID";
const char* WIFI_PASS = "YOUR_PASSWORD";

// ==== microSD (SPI) ====
#define SD_CS   5   // change to your board's CS
#define SD_SCK 18
#define SD_MISO 19
#define SD_MOSI 23

AsyncWebServer server(80);

const char* INDEX_HTML = R"HTML(
<!doctype html><html><head><meta charset="utf-8"><title>POV Upload (Async)</title>
<style>body{font-family:sans-serif;margin:40px}input,button{padding:8px}</style></head>
<body>
<h2>POV Upload (Async)</h2>
<form method="POST" action="/upload" enctype="multipart/form-data">
  <input type="file" name="file" required>
  <button type="submit">Upload</button>
</form>
</body></html>
)HTML";

// State for upload
File upFile;
String targetPath;

void setup() {
  Serial.begin(115200); delay(100);

  // SD init
  SPI.begin(SD_SCK, SD_MISO, SD_MOSI);
  if (!SD.begin(SD_CS)) {
    Serial.println("SD init failed!");
  } else {
    Serial.println("SD OK");
    if (!SD.exists("/pov")) SD.mkdir("/pov");
  }

  // WiFi
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("WiFi connecting");
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
  Serial.print("\nIP: "); Serial.println(WiFi.localIP());

  // Routes
  server.on("/", HTTP_GET, [](AsyncWebServerRequest* req){
    req->send(200, "text/html", INDEX_HTML);
  });

  // Upload handler (multipart)
  server.on(
    "/upload", HTTP_POST,
    // onRequest: called after upload completed successfully
    [](AsyncWebServerRequest* req){
      if (upFile) upFile.close();
      if (targetPath.length()) {
        req->send(200, "text/plain", String("OK: ") + targetPath);
      } else {
        req->send(500, "text/plain", "No file received");
      }
      targetPath = "";
    },
    // onUpload: chunked file data here
    [](AsyncWebServerRequest* req, String filename, size_t index, uint8_t *data, size_t len, bool final){
      if(!index){
        // first chunk
        if (!filename.endsWith(".povbin")) filename += ".povbin";
        targetPath = "/pov/" + filename;
        if (!SD.exists("/pov")) SD.mkdir("/pov");
        upFile = SD.open(targetPath, FILE_WRITE);
        if(!upFile){
          req->send(500, "text/plain", "SD open failed");
          return;
        }
        Serial.printf("Upload start: %s\n", filename.c_str());
      }
      // write chunk
      if (upFile) upFile.write(data, len);

      if(final){
        if (upFile) upFile.close();
        Serial.printf("Upload done: %s (%u bytes)\n", filename.c_str(), (unsigned)(index + len));
      }
    }
  );

  // CORS for convenience
  DefaultHeaders::Instance().addHeader("Access-Control-Allow-Origin", "*");

  server.begin();
  Serial.println("Async HTTP server started");
}

void loop() {
  // nothing; all async
}
