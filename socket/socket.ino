/*
=========================================================
 SMART WIFI SOCKET
 ESP32 DEV MODULE
 Relay + Push Button + ACS712 + Raspberry Pi Server
=========================================================

Features:
✔ Relay ON at Startup
✔ Push Button Toggle (Single Press)
✔ WiFi Auto Connect
✔ WiFi Auto Reconnect
✔ Receive Relay Command from Server
✔ Send ACS712 Current to Server
✔ Serial Debugging
=========================================================
*/

#include <WiFi.h>
#include <HTTPClient.h>
#include <ESPmDNS.h>
#include <ArduinoJson.h>

//==========================
// WIFI SETTINGS
//==========================

const char* ssid = "iQOO Neo7";
const char* password = "abc1234@";

//==========================
// SERVER (found by name)
//==========================

// Mac's local hostname WITHOUT ".local"
// (check in Terminal: scutil --get LocalHostName)
char serverHost[] = "Users-MacBook-Air";

const int serverPort = 5000;
const char* serverPath = "/socket";

// Used only until the name lookup succeeds (last known Mac IP)
IPAddress serverIP(10, 155, 43, 18);

unsigned long lastLookupMillis = 0;
const unsigned long lookupInterval = 15000;   // look up again at most every 15 s

void startMDNS()
{
    MDNS.end();

    if (MDNS.begin("effigence-socket"))
        Serial.println("mDNS started");
    else
        Serial.println("mDNS failed to start");
}

// Ask the network where the Mac is right now
bool findServer()
{
    lastLookupMillis = millis();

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

// Called after a failed request: look the Mac up again, but not too often
void maybeFindServer()
{
    if (millis() - lastLookupMillis >= lookupInterval)
        findServer();
}

String serverURL()
{
    return "http://" + serverIP.toString() + ":" + String(serverPort) + serverPath;
}

//==========================
// PIN DEFINITIONS
//==========================
#define LED_PIN      25
#define RELAY_PIN      33
#define BUTTON_PIN     27
#define ACS_PIN        34

//==========================
// GLOBAL VARIABLES
//==========================

bool relayState = true;

bool lastButtonReading = HIGH;
bool buttonState = HIGH;

unsigned long lastDebounceTime = 0;
const unsigned long debounceDelay = 50;

unsigned long previousServerMillis = 0;
const unsigned long serverInterval = 1000;

unsigned long previousCurrentMillis = 0;
const unsigned long currentInterval = 1000;

//==========================
// MANUAL OVERRIDE
//==========================

bool manualOverride = false;
bool lastSwitchState = HIGH;

unsigned long manualOverrideStart = 0;

const unsigned long manualOverrideTime = 30000;   //30 seconds

// ACS712
const float sensitivity = 0.100;  // Change according to ACS712
const float zeroCurrentVoltage = 2.5;

//==================================================
// CONNECT WIFI
//==================================================
void setup()
{
    Serial.begin(115200);

    pinMode(RELAY_PIN, OUTPUT);
    pinMode(LED_PIN, OUTPUT);
    pinMode(BUTTON_PIN, INPUT_PULLUP);

    pinMode(ACS_PIN, INPUT);

delay(5000);

    

    relayState = true;

    updateRelay();

    connectWiFi();

    Serial.println();
    Serial.println("==============================");
    Serial.println("SMART SOCKET STARTED");
    Serial.println("==============================");
}
void connectWiFi()
{
    Serial.println();
    Serial.println("Connecting WiFi...");

    WiFi.begin(ssid, password);

    while (WiFi.status() != WL_CONNECTED)
    {
        delay(500);
        Serial.print(".");
    }

    Serial.println();
    Serial.println("===========================");
    Serial.println("WiFi Connected");
    Serial.print("IP : ");
    Serial.println(WiFi.localIP());
    Serial.println("===========================");

    startMDNS();
    findServer();
}

//==================================================
// WIFI RECONNECT
//==================================================

void checkWiFi()
{
    if (WiFi.status() != WL_CONNECTED)
    {
        Serial.println("WiFi Lost...");
        WiFi.disconnect();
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
}

//==================================================
// RELAY
//==================================================

void updateRelay()
{
    if (relayState)
    {
        digitalWrite(RELAY_PIN, HIGH);
        digitalWrite(LED_PIN, HIGH);
        Serial.println("relay is on");
    }
    else
    {
        digitalWrite(RELAY_PIN, LOW);
        digitalWrite(LED_PIN, LOW);
        Serial.println("relay is off");
    }
}
   

   // Serial.println("---------------------");
    //Serial.print("relayState = ");
    //Serial.println(relayState ? "ON" : "OFF");

    //Serial.print("GPIO26 = ");
    //Serial.println(digitalRead(RELAY_PIN));

    //Serial.println("---------------------");

//==================================================
// BUTTON
//==================================================

void checkButton()
{
    bool switchState = digitalRead(BUTTON_PIN);

    // Detect switch change
    if (switchState != lastSwitchState)
    {
        delay(20);

        if (digitalRead(BUTTON_PIN) == switchState)
        {
            if (switchState == LOW)
            {
                manualOverride = !manualOverride;

               

                Serial.println("====================");

                if (manualOverride)
                {
                    Serial.println("MANUAL MODE ENABLED");
                }
                else
                {
                    Serial.println("AUTO MODE ENABLED");
                }

                Serial.println("====================");
                 relayState =!manualOverride;
                 updateRelay();

        
            }

            lastSwitchState = switchState;
        }
    }
}
    // Manual Mode
   // if (manualOverride)
   // {
   //     relayState = (switchState == LOW);
    //    updateRelay();
   // }
//}

//==================================================
// ACS712 CURRENT
//==================================================

// Current the sensor "sees" with NOTHING plugged in (set from Serial Monitor)
const float NOISE_FLOOR_A = 0.15;

float readCurrent()
{
    const unsigned long WINDOW_MS = 100;   // 5 full cycles of 50 Hz mains
    double sum = 0, sumSq = 0;
    long n = 0;

    unsigned long start = millis();
    while (millis() - start < WINDOW_MS)
    {
        double v = analogReadMilliVolts(ACS_PIN) / 1000.0;   // calibrated volts
        sum += v;
        sumSq += v * v;
        n++;
    }

    double mean = sum / n;                       // sensor's real zero point, measured live
    double variance = sumSq / n - mean * mean;   // only the AC part
    if (variance < 0) variance = 0;

    float rawRms = sqrt(variance) / sensitivity; // RMS current in amps

    Serial.print("ACS zero : ");
    Serial.print(mean, 3);
    Serial.print(" V   raw RMS : ");
    Serial.print(rawRms, 3);
    Serial.println(" A");

    // subtract the no-load noise
    float current = 0;
    if (rawRms > NOISE_FLOOR_A)
        current = sqrt(rawRms * rawRms - NOISE_FLOOR_A * NOISE_FLOOR_A);

    return current;
}

//==================================================
// SETUP
//==================================================


//==================================================
// RECEIVE COMMAND FROM SERVER
//==================================================

void receiveServerCommand()

{
    if (WiFi.status() != WL_CONNECTED)
        return;

    //==============================
// MANUAL OVERRIDE ACTIVE
//==============================

if (manualOverride)
{
    return;
}

    HTTPClient http;

    String url = serverURL() + "/command";

    http.begin(url);
    Serial.println(http.begin(url));

    int httpCode = http.GET();
    Serial.println(httpCode);

    if (httpCode > 0)
    {
        if (httpCode == HTTP_CODE_OK)
        {
            String payload = http.getString();

            Serial.println();
            Serial.println("Server Response:");
            Serial.println(payload);

            DynamicJsonDocument doc(256);

            DeserializationError error = deserializeJson(doc, payload);

            if (!error)
            {
                String serverRelay = doc["relay"];

                Serial.println("==============");
                Serial.print("Server Relay : ");
                Serial.println(serverRelay);

bool newRelayState = (serverRelay == "ON");

Serial.print("Current Relay : ");
Serial.println(relayState ? "ON" : "OFF");

Serial.print("New Relay : ");
Serial.println(newRelayState ? "ON" : "OFF");

if (newRelayState != relayState)
{
    relayState = newRelayState;
    updateRelay();

    Serial.println("Relay Updated From Server");
}
else
{
    Serial.println("Relay Already Same");
}

Serial.println("==============");
            }
        }
    }
    else
    {
        Serial.print("HTTP Error : ");
        Serial.println(http.errorToString(httpCode));
    }

    http.end();

    // Mac not found at this IP (e.g. hotspot gave it a new one): look it up again
    if (httpCode < 0 || httpCode == 404)
        maybeFindServer();
}

//==================================================
// SEND CURRENT TO SERVER
//==================================================

void sendCurrentReading()
{
    if (WiFi.status() != WL_CONNECTED)
        return;

    float current = readCurrent();

    HTTPClient http;

    String url = serverURL() + "/update";

    http.begin(url);

    http.addHeader("Content-Type", "application/json");

    DynamicJsonDocument doc(256);

    doc["relay"] = relayState ? "ON" : "OFF";
    doc["current"] = current;

    String json;

    serializeJson(doc, json);

    int httpCode = http.POST(json);

    Serial.println();
    Serial.println("-------------");

    Serial.print("Current : ");
    Serial.print(current, 3);
    Serial.println(" A");

    Serial.print("Relay : ");

    if (relayState)
        Serial.println("ON");
    else
        Serial.println("OFF");

    Serial.print("POST Code : ");
    Serial.println(httpCode);

    Serial.println("-------------");

    http.end();

    if (httpCode < 0 || httpCode == 404)
        maybeFindServer();
}

//==================================================
// LOOP
//==================================================
void loop()

{
    checkWiFi();

    checkButton();

    unsigned long currentMillis = millis();

    // Send current first
    if (currentMillis - previousCurrentMillis >= currentInterval)
    {
        previousCurrentMillis = currentMillis;
        sendCurrentReading();
    }

    delay(150);

    // Then receive latest AI decision
    if (currentMillis - previousServerMillis >= serverInterval)
    {
        previousServerMillis = currentMillis;
        receiveServerCommand();
    }
}
