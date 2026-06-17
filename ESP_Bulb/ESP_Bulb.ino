#include <WiFi.h>
#include <WebServer.h>

const char* ssid = "Savinu";
const char* password = "Savinu123";

WebServer server(80);
const int relayPin = 2; // Pin connected to relay IN

void setup() {
  pinMode(relayPin, OUTPUT);
  digitalWrite(relayPin, LOW); // Ensure bulb starts OFF
  
  Serial.begin(115200);
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi connected");
  Serial.println(WiFi.localIP());

  server.on("/on", []() {
    digitalWrite(relayPin, HIGH); // Closes the relay, turning on 230V bulb
    server.send(200, "text/plain", "Bulb ON");
  });

  server.on("/off", []() {
    digitalWrite(relayPin, LOW); // Opens the relay, turning off 230V bulb
    server.send(200, "text/plain", "Bulb OFF");
  });

  server.begin();
}

void loop() {
  server.handleClient();
}