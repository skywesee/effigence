#include <WiFi.h>
#include <HTTPClient.h>
#include <ESPmDNS.h>
#include <ArduinoJson.h>

// ==========================================================
// SMART SWITCH MODULE
// ESP32 + Relay + Solenoid
// Receives command from Flask server
// ==========================================================


// ==========================================================
// WIFI
// ==========================================================

const char* ssid = "iQOO Neo7";
const char* password = "abc1234@";


// ==========================================================
// SERVER
// ==========================================================

//==========================
// SERVER (found by name)
//==========================

// Mac's local hostname WITHOUT ".local"
// (check in Terminal: scutil --get LocalHostName)
char serverHost[] = "Users-MacBook-Air";

const int serverPort = 5000;
const char* serverPath = "/switch/command";

// Used only until the name lookup succeeds (last known Mac IP)
IPAddress serverIP(10, 155, 43, 18);

unsigned long lastLookupMillis = 0;
const unsigned long lookupInterval = 15000;   // look up again at most every 15 s

void startMDNS()
{
    MDNS.end();

    if (MDNS.begin("effigence-switch"))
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


// ==========================================================
// PIN DEFINITIONS
// ==========================================================

#define RELAY_PIN 26


// ==========================================================
// RELAY CONFIGURATION
// ==========================================================

// Most relay modules are ACTIVE LOW.
//
// LOW  = Relay ON
// HIGH = Relay OFF
//
// If your relay works opposite,
// swap LOW and HIGH below.

#define RELAY_ON  LOW
#define RELAY_OFF HIGH


// ==========================================================
// VARIABLES
// ==========================================================

bool switchState = false;


// ==========================================================
// TIMING
// ==========================================================

// Check server every 1 second

unsigned long previousServerMillis = 0;

const unsigned long SERVER_INTERVAL = 1000;


// ==========================================================
// CONNECT TO WIFI
// ==========================================================

void connectWiFi()
{
    Serial.println();
    Serial.println("==============================");
    Serial.println("CONNECTING TO WIFI");
    Serial.println("==============================");

    WiFi.begin(ssid, password);

    while (WiFi.status() != WL_CONNECTED)
    {
        delay(500);

        Serial.print(".");
    }

    Serial.println();

    Serial.println("WiFi Connected");

    Serial.print("ESP32 IP Address : ");

    Serial.println(WiFi.localIP());

    startMDNS();

    findServer();
}


// ==========================================================
// CHECK WIFI CONNECTION
// ==========================================================

void checkWiFi()
{
    if (WiFi.status() != WL_CONNECTED)
    {
        Serial.println();
        Serial.println("WiFi Disconnected");

        // Safety:
        // Turn solenoid OFF if communication is lost

        digitalWrite(RELAY_PIN, RELAY_OFF);

        switchState = false;


        WiFi.disconnect();

        WiFi.begin(ssid, password);


        Serial.print("Reconnecting");


        while (WiFi.status() != WL_CONNECTED)
        {
            delay(500);

            Serial.print(".");
        }


        Serial.println();

        Serial.println("WiFi Reconnected");

        Serial.print("ESP32 IP Address : ");

        Serial.println(WiFi.localIP());

        startMDNS();

        findServer();
    }
}


// ==========================================================
// TURN SMART SWITCH ON
// ==========================================================

void switchON()
{
    // Only operate if it is currently OFF

    if (!switchState)
    {
        switchState = true;

        digitalWrite(
            RELAY_PIN,
            RELAY_ON
        );


        Serial.println();
        Serial.println("==============================");

        Serial.println("SMART SWITCH COMMAND : ON");

        Serial.println("Relay                : ON");

        Serial.println("Solenoid             : ON");

        Serial.println("Physical Switch      : PRESSED");

        Serial.println("==============================");
    }
}


// ==========================================================
// TURN SMART SWITCH OFF
// ==========================================================

void switchOFF()
{
    // Only operate if it is currently ON

    if (switchState)
    {
        switchState = false;

        digitalWrite(
            RELAY_PIN,
            RELAY_OFF
        );


        Serial.println();
        Serial.println("==============================");

        Serial.println("SMART SWITCH COMMAND : OFF");

        Serial.println("Relay                : OFF");

        Serial.println("Solenoid             : OFF");

        Serial.println("Physical Switch      : RELEASED");

        Serial.println("==============================");
    }
}


// ==========================================================
// GET COMMAND FROM SERVER
// ==========================================================

void receiveServerCommand()
{
    // ------------------------------------------------------
    // Check WiFi
    // ------------------------------------------------------

    if (WiFi.status() != WL_CONNECTED)
    {
        return;
    }


    HTTPClient http;


    // IMPORTANT:
    //
    // serverURL already contains:
    //
    // /switch/command
    //
    // Therefore DO NOT add it again.

    http.begin(serverURL());


    // ------------------------------------------------------
    // SEND GET REQUEST
    // ------------------------------------------------------

    int httpCode = http.GET();


    Serial.println();

    Serial.print("GET Code : ");

    Serial.println(httpCode);


    // ------------------------------------------------------
    // SUCCESS
    // ------------------------------------------------------

    if (httpCode == HTTP_CODE_OK)
    {
        String payload = http.getString();


        Serial.print("Server Response : ");

        Serial.println(payload);


        // --------------------------------------------------
        // JSON
        // --------------------------------------------------

        DynamicJsonDocument doc(512);


        DeserializationError error =
            deserializeJson(
                doc,
                payload
            );


        if (!error)
        {
            // ----------------------------------------------
            // READ SERVER DATA
            // ----------------------------------------------

            String command =
                doc["switch"] | "OFF";


            int light =
                doc["light"] | 0;


            bool motion =
                doc["motion"] | false;


            int threshold =
                doc["threshold"] | 0;


            String reason =
                doc["reason"] | "";


            command.toUpperCase();


            // ----------------------------------------------
            // PRINT RECEIVED DATA
            // ----------------------------------------------

            Serial.println();

            Serial.println("------ SERVER DATA ------");


            Serial.print("LDR Value   : ");

            Serial.println(light);


            Serial.print("Threshold   : ");

            Serial.println(threshold);


            Serial.print("Motion      : ");

            if (motion)
            {
                Serial.println("YES");
            }
            else
            {
                Serial.println("NO");
            }


            Serial.print("Reason      : ");

            Serial.println(reason);


            Serial.print("Command     : ");

            Serial.println(command);


            Serial.println("-------------------------");


            // ----------------------------------------------
            // EXECUTE COMMAND
            // ----------------------------------------------

            if (command == "ON")
            {
                switchON();
            }

            else if (command == "OFF")
            {
                switchOFF();
            }

            else
            {
                Serial.println(
                    "ERROR: Unknown server command"
                );
            }
        }

        else
        {
            Serial.println();

            Serial.println(
                "ERROR: JSON parsing failed"
            );

            Serial.println(
                error.c_str()
            );
        }
    }


    // ------------------------------------------------------
    // HTTP ERROR
    // ------------------------------------------------------

    else
    {
        Serial.print("HTTP Error : ");

        Serial.println(
            http.errorToString(httpCode)
        );
    }


    http.end();


    // Mac not found at this IP (e.g. hotspot gave it a new one): look it up again

    if (httpCode < 0 || httpCode == 404)
        maybeFindServer();
}


// ==========================================================
// SETUP
// ==========================================================

void setup()
{
    Serial.begin(115200);


    delay(1000);


    Serial.println();
    Serial.println();
    Serial.println("==============================");

    Serial.println("SMART SWITCH MODULE");

    Serial.println("==============================");


    // ------------------------------------------------------
    // RELAY
    // ------------------------------------------------------

    pinMode(
        RELAY_PIN,
        OUTPUT
    );


    // IMPORTANT:
    // Solenoid must remain OFF during startup

    digitalWrite(
        RELAY_PIN,
        RELAY_OFF
    );


    switchState = false;


    // ------------------------------------------------------
    // WIFI
    // ------------------------------------------------------

    connectWiFi();


    Serial.println();

    Serial.println("==============================");

    Serial.println("SMART SWITCH READY");

    Serial.println("==============================");

    Serial.print("Server : ");

    Serial.println(serverURL());

    Serial.println();
}


// ==========================================================
// MAIN LOOP
// ==========================================================

void loop()
{
    // ------------------------------------------------------
    // CHECK WIFI
    // ------------------------------------------------------

    checkWiFi();


    // ------------------------------------------------------
    // CHECK SERVER EVERY 1 SECOND
    // ------------------------------------------------------

    unsigned long currentMillis =
        millis();


    if (
        currentMillis - previousServerMillis
        >= SERVER_INTERVAL
    )
    {
        previousServerMillis =
            currentMillis;


        receiveServerCommand();
    }


    delay(20);
}