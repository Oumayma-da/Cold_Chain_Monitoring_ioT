/*
  ESP8266 + DHT11 : lit la température et l'humidité, puis les envoie par MQTT.

  Bibliothèques (Arduino IDE > Gestionnaire de bibliothèques) :
    - PubSubClient (Nick O'Leary)
    - DHT sensor library (Adafruit) + Adafruit Unified Sensor

  Avant de téléverser : copie secrets.example.h en secrets.h et remplis-le.
*/
#include <ESP8266WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>
#include "secrets.h"

// ---------- Réglages ----------
#define DHT_PIN D1                               // broche DATA du DHT11
const char* TOPIC = "sensors/esp8266-001/dht11"; // le même que MQTT_TOPIC dans settings.py
const char* CLIENT_ID = "esp8266-001";
const unsigned long INTERVALLE = 20UL * 60 * 1000;  // 20 minutes (pour tester : 60UL * 1000 = 1 minute)

DHT dht(DHT_PIN, DHT11);
WiFiClient wifi;
PubSubClient mqtt(wifi);
unsigned long derniereMesure = 0;
bool premiereMesure = true;

void connecterWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.print("Connexion au Wi-Fi");
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println(" OK, IP : " + WiFi.localIP().toString());
}

void connecterMqtt() {
  while (!mqtt.connected()) {
    connecterWifi();
    Serial.print("Connexion MQTT... ");
    if (mqtt.connect(CLIENT_ID, MQTT_USER, MQTT_PASSWORD)) {
      Serial.println("OK");
    } else {
      Serial.printf("échec (code %d), nouvel essai dans 5 s\n", mqtt.state());
      delay(5000);
    }
  }
}

// Renvoie true si la mesure est bien partie
bool envoyerMesure() {
  float t = dht.readTemperature();
  float h = dht.readHumidity();
  if (isnan(t) || isnan(h)) {
    Serial.println("Lecture du DHT11 impossible : vérifie le câblage");
    return false;
  }
  String message = "{\"temperature\":" + String(t, 1) + ",\"humidity\":" + String(h, 1) + "}";
  bool envoye = mqtt.publish(TOPIC, message.c_str());
  Serial.println((envoye ? "Envoyé : " : "Échec : ") + message);
  return envoye;
}

void setup() {
  Serial.begin(115200);
  dht.begin();
  connecterWifi();
  mqtt.setServer(MQTT_SERVEUR, 1883);
  delay(2000);   // le DHT11 a besoin d'un peu de temps au démarrage
}

void loop() {
  connecterWifi();
  connecterMqtt();
  mqtt.loop();

  if (premiereMesure || millis() - derniereMesure >= INTERVALLE) {
    premiereMesure = false;
    derniereMesure = millis();
    envoyerMesure();
  }
}
