#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <SensirionCore.h>
#include <SensirionI2cScd4x.h>
#include <SensirionUartSps30.h>
#include <SensirionI2cSht4x.h>
#include <ArduinoJson.h>
#include <config.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>


SensirionI2cScd4x scd4x;
SensirionUartSps30 sps30;
SensirionI2cSht4x sht4x;
JsonDocument informacoes;

#define SCL 9
#define SDA 8
#define SCLS 15
#define SDAS 16
#define TX 17
#define RX 18
#define SensorSerial Serial1

TwoWire I2C_CO2 = TwoWire(0);
TwoWire I2C_SHT = TwoWire(1);


float temperatura;
float umidade;
uint16_t co2;
float shtTemperature;
float shtUmidade;

void enviarDados(){
  String leituras;
  serializeJson(informacoes, leituras);

  if(WiFi.status() != WL_CONNECTED){
    Serial.println("Sem conexão");
    return;
  }
  WiFiClientSecure cliente;
  cliente.useBuiltinCACertBundle();
  HTTPClient url;
  url.begin(cliente,urlConectar);
  url.addHeader("apikey", chavePublicaSupabase);
  url.addHeader("Authorization", "Bearer " + String(chavePublicaSupabase));
  url.addHeader("Content-Type","application/json");

  int statusEnvio = url.POST(leituras);
  Serial.println(statusEnvio);
  url.end();
}

void setup() {
  Serial.begin(115200);

  //configurar/acessar o wifi
  WiFi.begin(ssid, senhaWifi);
  while (WiFi.status() != WL_CONNECTED)
  {
    delay(500);
    Serial.println("Aguardando conexão...");
  }
  
  Serial.println("Wifi Conectado!");


  //Para o SPS30
  SensorSerial.begin(115200, SERIAL_8N1, RX, TX);
  delay(1000);
  sps30.begin(SensorSerial);

  uint16_t erro = sps30.startMeasurement(SPS30_OUTPUT_FORMAT_OUTPUT_FORMAT_FLOAT);
  if(erro) {
    Serial.println("Erro ao iniciar a medição do sensor de partículas...");
    Serial.println(erro);
  }
  
  delay(2000);

  //Para o SCD4x
  I2C_CO2.begin(SDA, SCL);
  scd4x.begin(I2C_CO2, 0x62);
  erro = scd4x.startPeriodicMeasurement();
  if(erro) {
    Serial.println("Erro ao iniciar a medição do sensor de CO2 ...");
    Serial.println(erro);
  }

  delay(2000);

  //Para o SHT40
  I2C_SHT.begin(SDAS, SCLS);
  sht4x.begin(I2C_SHT, 0x44);
 

}

void loop() {

uint16_t error = scd4x.readMeasurement(co2, temperatura, umidade);
if(error){
  Serial.println("Erro ao ler os dados do sensor de CO2 ...");
  delay(5000);
  return;
}
Serial.println("-------CO2------");
Serial.print("CO2: ");
Serial.println(co2);
Serial.print("Temperatura: ");
Serial.println(temperatura);
Serial.print("Umidade: ");
Serial.println(umidade);
Serial.println("-----------------------");

delay(3000);
float mc1p0, mc2p5, mc4p0,  mc10p0, nc0p5, nc1p0,  nc2p5,nc4p0, nc10p0, typicalParticleSize;
error = sps30.readMeasurementValuesFloat(mc1p0, mc2p5, mc4p0,  mc10p0, nc0p5, nc1p0,  nc2p5,nc4p0, nc10p0, typicalParticleSize);
if(error){
  Serial.println("Erro ao ler os dados do sensor de partículas...");
  delay(5000);
  return;
}
Serial.println("-----------Material pariculado------------");
Serial.print("MC1.0: ");
Serial.println(mc1p0);
Serial.print("MC2.5: ");
Serial.println(mc2p5);
Serial.print("MC4.0: ");
Serial.println(mc4p0);
Serial.print("MC10.0: ");
Serial.println(mc10p0);
Serial.print("NC0.5: ");
Serial.println(nc0p5);
Serial.print("NC1.0: ");
Serial.println(nc1p0);
Serial.print("NC2.5: ");
Serial.println(nc2p5);
Serial.print("NC4.0: ");
Serial.println(nc4p0);
Serial.print("NC10.0: ");
Serial.println(nc10p0);
Serial.print("Tamanho típico de partícula: ");
Serial.println(typicalParticleSize);
Serial.println("----------------------------------------");

error = sht4x.measureHighPrecision(shtTemperature, shtUmidade);
if(error){
  Serial.println("Erro ao ler os dados do sensor de temperatura e umidade...");
  delay(5000);
  return;
}
Serial.println("-------SHT40------");
Serial.print("Temperatura: ");
Serial.println(shtTemperature);
Serial.print("Umidade: ");
Serial.println(shtUmidade);
Serial.println("-----------------------");

informacoes["Dispositivo"] = 1;
informacoes["CO2"] = co2;
informacoes["temperaturaSCD"] = temperatura;
informacoes["umidadeSCD"]  = umidade;
informacoes ["mc1p0"] = mc1p0;
informacoes ["mc2p5"] = mc2p5;
informacoes ["mc4p0"] = mc4p0;
informacoes ["mc10p0"] = mc10p0;
informacoes ["nc0p5"] = nc0p5;
informacoes ["nc1p0"] = nc1p0;
informacoes ["nc2p5"] = nc2p5;
informacoes ["nc4p0"] = nc4p0;
informacoes ["nc10p0"] = nc10p0;
informacoes ["typicalParticleSize"] = typicalParticleSize;
informacoes["temperaturaSHT"] = shtTemperature;
informacoes["umidadeSHT"] = shtUmidade;
enviarDados();
delay(60000);

}

