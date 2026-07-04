#include <Adafruit_Sensor.h>
#include <DHT.h>
#include <DHT_U.h>
#include <MQ135.h>

// =======================
// KONFIGURASI PIN
// =======================
#define DHTPIN 4
#define DHTTYPE DHT22
#define MQ135_PIN 34

// =======================
// INISIALISASI SENSOR
// =======================
DHT_Unified dht(DHTPIN, DHTTYPE);
MQ135 gasSensor = MQ135(MQ135_PIN);

// =======================
// VARIABEL EVENT
// =======================
sensors_event_t tempEvent, humEvent;

void setup() {
  Serial.begin(115200);

  dht.begin();

  Serial.println("===================================");
  Serial.println("SMART POULTRY SENSOR MONITORING");
  Serial.println("DHT22 + MQ135 READY");
  Serial.println("===================================");
}

void loop() {

  // =======================
  // BACA DHT22
  // =======================
  dht.temperature().getEvent(&tempEvent);
  dht.humidity().getEvent(&humEvent);

  float suhu = tempEvent.temperature;
  float humidity = humEvent.relative_humidity;

  // =======================
  // BACA MQ135
  // =======================
  float air_quality = gasSensor.getPPM();

  // =======================
  // VALIDASI SENSOR
  // =======================
  if (isnan(suhu) || isnan(humidity)) {
    Serial.println("DHT22 ERROR!");
  } else {
    Serial.print(suhu);
    Serial.print(",");
    Serial.print(humidity);
    Serial.print(",");
    Serial.println(air_quality);
  }

  delay(1000);
}