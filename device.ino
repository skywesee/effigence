// Effigence sensing + switching unit (ESP32).
//
// This board is a PURE ACTUATOR. It makes no decisions of its own: it reads its
// sensors, reports them to the Raspberry Pi brain, and then does exactly what the
// brain commands - switching each appliance ON or OFF. All the intelligence
// (when to switch a fan on, when to cut the heater, when a room is "empty
// enough") lives on the Pi in brain.py. That keeps the logic in one place and
// lets the brain turn things back ON, not just off.

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <DHT.h>

const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";
const char* BRAIN_URL = "http://192.168.1.50:5000/reading";  // Raspberry Pi 3B+
const char* DEVICE_ID = "switchboard_01";
const char* ROOM = "living_room";

#define DHT_PIN 4
#define PIR_PIN 5
#define LDR_PIN 34
#define CURRENT_PIN 35
#define RELAY_HEATER 26
#define RELAY_LIGHTS 27
#define RELAY_FAN 25

DHT dht(DHT_PIN, DHT22);

// Actual relay states. Start everything OFF; the brain will switch on whatever
// the room actually needs on the first cycle.
bool heaterOn = false;
bool lightsOn = false;
bool fanOn = false;

void applyRelay(int pin, bool &stateVar, bool on) {
  digitalWrite(pin, on ? HIGH : LOW);
  stateVar = on;
}

void setup() {
  Serial.begin(115200);
  pinMode(PIR_PIN, INPUT);
  pinMode(RELAY_HEATER, OUTPUT);
  pinMode(RELAY_LIGHTS, OUTPUT);
  pinMode(RELAY_FAN, OUTPUT);
  applyRelay(RELAY_HEATER, heaterOn, false);
  applyRelay(RELAY_LIGHTS, lightsOn, false);
  applyRelay(RELAY_FAN, fanOn, false);
  dht.begin();

  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("Connecting WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nConnected. IP: " + WiFi.localIP().toString());
}

float readPowerW(int pin) {
  int raw = analogRead(pin);
  return (raw / 4095.0) * 2200.0;
}

// Execute one command from the brain: "on", "off" or "reduce".
void runCommand(const char* swName, const char* cmd) {
  bool turnOn = (strcmp(cmd, "on") == 0);
  // "reduce" is treated as off at the relay (single-relay heater has no dimming).
  bool turnOff = (strcmp(cmd, "off") == 0 || strcmp(cmd, "reduce") == 0);
  if (!turnOn && !turnOff) return;

  if (strcmp(swName, "heater") == 0) {
    applyRelay(RELAY_HEATER, heaterOn, turnOn);
  } else if (strcmp(swName, "led_bulb") == 0 || strcmp(swName, "lights") == 0) {
    applyRelay(RELAY_LIGHTS, lightsOn, turnOn);
  } else if (strcmp(swName, "ceiling_fan") == 0 || strcmp(swName, "fan") == 0) {
    applyRelay(RELAY_FAN, fanOn, turnOn);
  }
  Serial.printf("cmd: %s -> %s\n", swName, cmd);
}

void loop() {
  // 1. SENSE
  float tempC = dht.readTemperature();
  if (isnan(tempC)) tempC = 18.0;
  float humidity = dht.readHumidity();          // the DHT22 already measures this
  if (isnan(humidity)) humidity = 50.0;
  bool occupied = digitalRead(PIR_PIN) == HIGH;
  int light = map(analogRead(LDR_PIN), 0, 4095, 0, 100);

  float heaterW = heaterOn ? readPowerW(CURRENT_PIN) : 0;
  float lightsW = lightsOn ? 40 : 0;
  float fanW = fanOn ? 75 : 0;

  // 2. REPORT current sensor readings + actual switch states to the brain.
  StaticJsonDocument<640> doc;
  doc["device_id"] = DEVICE_ID;
  doc["room"] = ROOM;
  doc["temperature_c"] = tempC;
  doc["humidity"] = humidity;
  doc["occupancy"] = occupied;
  doc["ambient_light"] = light;
  JsonArray sw = doc.createNestedArray("switches");
  JsonObject s1 = sw.createNestedObject();
  s1["name"] = "heater";      s1["power_w"] = heaterW; s1["state"] = heaterOn ? "on" : "off";
  JsonObject s2 = sw.createNestedObject();
  s2["name"] = "led_bulb";    s2["power_w"] = lightsW; s2["state"] = lightsOn ? "on" : "off";
  JsonObject s3 = sw.createNestedObject();
  s3["name"] = "ceiling_fan"; s3["power_w"] = fanW;    s3["state"] = fanOn ? "on" : "off";

  String payload;
  serializeJson(doc, payload);

  // 3. ACT on whatever the brain commands (on / off / reduce).
  if (WiFi.status() == WL_CONNECTED) {
    HTTPClient http;
    http.begin(BRAIN_URL);
    http.addHeader("Content-Type", "application/json");
    int code = http.POST(payload);

    if (code == 200) {
      String reply = http.getString();
      StaticJsonDocument<640> res;
      deserializeJson(res, reply);

      for (JsonObject c : res["commands"].as<JsonArray>()) {
        runCommand(c["switch"], c["command"]);
      }
      Serial.println(String((const char*)res["message"]));
    } else {
      Serial.printf("brain not reachable, code %d\n", code);
    }
    http.end();
  }

  delay(5000);
}
