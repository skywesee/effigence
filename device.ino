#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <DHT.h>

const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";
const char* BRAIN_URL = "http://192.168.1.50:5000/reading";
const char* DEVICE_ID = "switchboard_01";
const char* ROOM = "living_room";

#define DHT_PIN 4
#define PIR_PIN 5
#define LDR_PIN 34
#define CURRENT_PIN 35
#define RELAY_HEATER 26
#define RELAY_LIGHTS 27

DHT dht(DHT_PIN, DHT22);

bool heaterOn = true;
bool lightsOn = true;

void setup() {
  Serial.begin(115200);
  pinMode(PIR_PIN, INPUT);
  pinMode(RELAY_HEATER, OUTPUT);
  pinMode(RELAY_LIGHTS, OUTPUT);
  digitalWrite(RELAY_HEATER, HIGH);
  digitalWrite(RELAY_LIGHTS, HIGH);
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

void loop() {
  float tempC = dht.readTemperature();
  if (isnan(tempC)) tempC = 18.0;
  bool occupied = digitalRead(PIR_PIN) == HIGH;
  int light = map(analogRead(LDR_PIN), 0, 4095, 0, 100);
  float heaterW = heaterOn ? readPowerW(CURRENT_PIN) : 0;
  float lightsW = lightsOn ? 40 : 0;

  if (!occupied) {
    if (heaterOn) {
      digitalWrite(RELAY_HEATER, LOW);
      heaterOn = false;
      Serial.println("room empty -> heater off");
    }
    if (lightsOn) {
      digitalWrite(RELAY_LIGHTS, LOW);
      lightsOn = false;
      Serial.println("room empty -> lights off");
    }
  }

  StaticJsonDocument<512> doc;
  doc["device_id"] = DEVICE_ID;
  doc["room"] = ROOM;
  doc["temperature_c"] = tempC;
  doc["occupancy"] = occupied;
  doc["ambient_light"] = light;
  JsonArray sw = doc.createNestedArray("switches");
  JsonObject s1 = sw.createNestedObject();
  s1["name"] = "heater";
  s1["power_w"] = heaterW;
  s1["state"] = heaterOn ? "on" : "off";
  JsonObject s2 = sw.createNestedObject();
  s2["name"] = "led_bulb";
  s2["power_w"] = lightsW;
  s2["state"] = lightsOn ? "on" : "off";

  String payload;
  serializeJson(doc, payload);

  if (WiFi.status() == WL_CONNECTED) {
    HTTPClient http;
    http.begin(BRAIN_URL);
    http.addHeader("Content-Type", "application/json");
    int code = http.POST(payload);

    if (code == 200) {
      String reply = http.getString();
      StaticJsonDocument<512> res;
      deserializeJson(res, reply);

      for (JsonObject a : res["actions"].as<JsonArray>()) {
        const char* swName = a["switch"];
        const char* cmd = a["command"];
        if (strcmp(swName, "heater") == 0) {
          if (strcmp(cmd, "off") == 0 || strcmp(cmd, "reduce") == 0) {
            digitalWrite(RELAY_HEATER, LOW);
            heaterOn = false;
          }
        }
        if (strcmp(swName, "led_bulb") == 0 && strcmp(cmd, "off") == 0) {
          digitalWrite(RELAY_LIGHTS, LOW);
          lightsOn = false;
        }
        Serial.printf("%s -> %s\n", swName, cmd);
      }
      Serial.println(String((const char*)res["message"]));
    } else {
      Serial.printf("brain not reachable, code %d\n", code);
    }
    http.end();
  }

  delay(5000);
}
