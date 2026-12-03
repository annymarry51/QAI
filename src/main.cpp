#include <Arduino.h>
#include <Wire.h>
#include <SensirionCore.h>
#include <SensirionI2cScd4x.h>

SensirionI2cScd4x scd4x;
#define SCL 9
#define SDA 8
float temperatura;
float umidade;
uint16_t co2;

void setup() {
  Wire.begin(SDA, SCL);
  scd4x.begin(Wire, 0x62);
  scd4x.startPeriodicMeasurement();
  Serial.begin(115200);
  delay(2000);
}

void loop() {

uint16_t erro = scd4x.readMeasurement(co2, temperatura, umidade);
if(!erro){
  Serial.println("Erro ao ler os dados do sensor...");
  return;
}
Serial.println("-----------------------");
Serial.print("CO2: ");
Serial.println(co2);
Serial.print("Temperatura: ");
Serial.println(temperatura);
Serial.print("Umidade: ");
Serial.println(umidade);
Serial.println("-----------------------");
delay(2000);
}


