#include <WiFi.h>
#include <HTTPClient.h>
#include <ESPmDNS.h>
#include <ArduinoJson.h>

#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#include <DHT.h>

//====================== WIFI ======================

const char* ssid = "iQOO Neo7";
const char* password = "abc1234@";

//====================== SERVER (found by name) ======================

// Mac's local hostname WITHOUT ".local"
// (check in Terminal: scutil --get LocalHostName)
char serverHost[] = "Users-MacBook-Air";

const int serverPort = 5000;
const char* serverPath = "/reading";

// Used only until the name lookup succeeds (last known Mac IP)
IPAddress serverIP(10, 155, 43, 18);

void startMDNS()
{
  MDNS.end();

  if (MDNS.begin("effigence-room"))
    Serial.println("mDNS started");
  else
    Serial.println("mDNS failed to start");
}

// Ask the network where the Mac is right now
bool findServer()
{
  Serial.print("Looking for ");
  Serial.print(serverHost);
  Serial.println(".local ...");

  IPAddress ip = MDNS.queryHost(serverHost, 3000);

  if (ip.toString() != "0.0.0.0")
  {
    serverIP = ip;
    Serial.print("Server found at : ");
    Serial.println(serverIP);
    return true;
  }

  Serial.print("Name lookup failed, using last IP : ");
  Serial.println(serverIP);
  return false;
}

String serverURL()
{
  return "http://" + serverIP.toString() + ":" + String(serverPort) + serverPath;
}

//====================== DHT ======================

#define DHTPIN 4
#define DHTTYPE DHT22

DHT dht(DHTPIN, DHTTYPE);

//====================== GPIO ======================

#define PIR_PIN       27
#define MQ135_PIN     34
#define LDR_PIN       35
#define BUZZER_PIN    26

//====================== OLED ======================

#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64

Adafruit_SSD1306 display(
SCREEN_WIDTH,
SCREEN_HEIGHT,
&Wire,
-1);

//====================== Variables ======================

float temperature;
float humidity;

int gasValue;

int lightValue;

bool motionDetected;

int gasThreshold = 6000;

//====================== Setup ======================

void setup()
{

Serial.begin(115200);

dht.begin();

pinMode(PIR_PIN, INPUT);

pinMode(BUZZER_PIN, OUTPUT);

digitalWrite(BUZZER_PIN, LOW);

Wire.begin(21,22);

if(!display.begin(SSD1306_SWITCHCAPVCC,0x3C))
{
Serial.println("OLED NOT FOUND");

while(1);
}

display.clearDisplay();

display.setTextSize(1);

display.setTextColor(SSD1306_WHITE);

display.setCursor(0,0);

display.println("Room Sensing");

display.display();

delay(2000);

//================ WIFI ===================

Serial.print("Connecting WiFi");

WiFi.begin(ssid,password);

while(WiFi.status()!=WL_CONNECTED)
{
delay(500);

Serial.print(".");
}

Serial.println();

Serial.println("WiFi Connected");

Serial.print("IP Address : ");

Serial.println(WiFi.localIP());

startMDNS();

findServer();

}
void loop()
{

//================ Read Sensors ===================

temperature = dht.readTemperature();

humidity = dht.readHumidity();

gasValue = analogRead(MQ135_PIN);

lightValue = analogRead(LDR_PIN);

//================ TEST MOTION ==================

//================ PIR MOTION DETECTION ==================

int pirValue = digitalRead(PIR_PIN);

if (pirValue == HIGH)
{
    motionDetected = true;
}
else
{
    motionDetected = false;
}

//========================================================

//===============================================
// -------------------------------

//================ DHT Error ===================

if(isnan(temperature) || isnan(humidity))
{
Serial.println("DHT22 ERROR");

temperature = 0;

humidity = 0;
}

//================== Buzzer ======================

if(gasValue > gasThreshold)
{
digitalWrite(BUZZER_PIN,HIGH);
}
else
{
digitalWrite(BUZZER_PIN,LOW);
}

//================ Serial Monitor ===================

Serial.println("--------------------------------");

Serial.print("Temperature : ");

Serial.print(temperature);

Serial.println(" C");

Serial.print("Humidity : ");

Serial.print(humidity);

Serial.println(" %");

Serial.print("Gas Value : ");

Serial.println(gasValue);

Serial.print("Light Value : ");

Serial.println(lightValue);

Serial.print("Motion : ");

if(motionDetected)
Serial.println("YES");

else
Serial.println("NO");

//================ OLED ===================

//================ OLED ===================

display.clearDisplay();

display.setTextSize(1);
display.setTextColor(SSD1306_WHITE);

display.setCursor(0,0);
display.print("Temp : ");
display.print(temperature,1);
display.println(" C");

display.print("Hum  : ");
display.print(humidity,1);
display.println(" %");

display.print("Gas  : ");
display.println(gasValue);

display.print("Light: ");
display.println(lightValue);

display.print("Move : ");

if(motionDetected)
  display.println("YES");
else
  display.println("NO");

display.display();
//================ OLED ===================

display.clearDisplay();

display.setTextSize(1);
display.setTextColor(SSD1306_WHITE);
display.setCursor(0,0);

display.print("Temp : ");
display.print(temperature, 1);
display.println(" C");

display.print("Hum  : ");
display.print(humidity, 1);
display.println(" %");

display.print("Gas  : ");
display.println(gasValue);

display.print("Light: ");
display.println(lightValue);

display.print("Move : ");
if (motionDetected)
{
    display.println("YES");
}
else
{
    display.println("NO");
}

display.display();

//================ Create JSON ===================

StaticJsonDocument<256> doc;

doc["temperature"] = temperature;
doc["humidity"] = humidity;
doc["light"] = lightValue;
doc["motion"] = motionDetected;

String payload;

serializeJson(doc, payload);

//================ Send to SERVER ===================

if (WiFi.status() == WL_CONNECTED)
{
  HTTPClient http;

  http.begin(serverURL());

  http.addHeader("Content-Type", "application/json");

  int httpResponseCode = http.POST(payload);

  Serial.print("Server : ");

  Serial.println(serverURL());

  Serial.print("HTTP Response Code : ");

  Serial.println(httpResponseCode);

  if (httpResponseCode > 0)
  {
    String response = http.getString();

    Serial.println("Server Response:");

    Serial.println(response);
  }
  else
  {
    Serial.println("Unable to reach server");
  }

  http.end();

  // Mac not found at this IP (e.g. hotspot gave it a new one): look it up again
  if (httpResponseCode < 0 || httpResponseCode == 404)
  {
    findServer();
  }
}
else
{
  Serial.println("WiFi Disconnected");

  WiFi.begin(ssid, password);

  while (WiFi.status() != WL_CONNECTED)
  {
    delay(500);
    Serial.print(".");
  }

  Serial.println();

  Serial.println("WiFi Reconnected");

  startMDNS();

  findServer();
}

delay(5000);

}