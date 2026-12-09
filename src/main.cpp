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
#include <indicadores.h>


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
float mc1p0, mc2p5, mc4p0, mc10p0, nc0p5, nc1p0, nc2p5, nc4p0, nc10p0, typicalParticleSize;

// Indicadores avaliados e suas faixas de referência (ABNT NBR 17037).
// Temperatura e umidade vêm do SHT40, mais exato que o SCD4x.
enum { I_CO2, I_MP25, I_MP10, I_TEMP, I_UMID, NUM_INDICADORES };
Indicador indicadores[NUM_INDICADORES] = {
  // nome     mínimo     máximo                             banda morta
  {"CO2",    -INFINITY, CO2_EXTERNO_REF + CO2_ELEVACAO_MAX, 20.0f},
  {"MP2.5",  -INFINITY, 25.0f,                              1.0f},
  {"MP10",   -INFINITY, 50.0f,                              2.0f},
  {"Temp.",  21.0f,     26.0f,                              0.2f},
  {"Umid.",  35.0f,     65.0f,                              1.0f},
};
int indicadoresDentro = 0;
int indicadoresFora = 0;
bool avaliacaoFeita = false;

void avaliarLeituras(){
  float valores[NUM_INDICADORES] = {(float)co2, mc2p5, mc10p0, shtTemperature, shtUmidade};
  indicadoresDentro = 0;
  for(int i = 0; i < NUM_INDICADORES; i++){
    if(atualizarIndicador(indicadores[i], valores[i])) indicadoresDentro++;
  }
  indicadoresFora = NUM_INDICADORES - indicadoresDentro;
  avaliacaoFeita = true;
}

// Retorna o código HTTP do envio (201 = gravou) ou -1 se estiver sem WiFi
int enviarDados(){
  String leituras;
  serializeJson(informacoes, leituras);

  if(WiFi.status() != WL_CONNECTED){
    return -1;
  }
  WiFiClientSecure cliente;
  cliente.useBuiltinCACertBundle();
  HTTPClient url;
  url.begin(cliente,urlConectar);
  url.addHeader("apikey", chavePublicaSupabase);
  url.addHeader("Authorization", "Bearer " + String(chavePublicaSupabase));
  url.addHeader("Content-Type","application/json");

  int statusEnvio = url.POST(leituras);
  url.end();
  return statusEnvio;
}

// ---------- Painel fixo no monitor serial (códigos ANSI) ----------
// \033[H  = cursor para o topo   \033[K = apaga o resto da linha
// \033[J  = apaga da linha atual até o fim da tela
bool primeiroDesenho = true;
int ultimoStatusEnvio = 0;
String mensagemStatus = "Iniciando...";

void linha(const char* formato, ...){
  char buffer[96];
  va_list args;
  va_start(args, formato);
  vsnprintf(buffer, sizeof(buffer), formato, args);
  va_end(args);
  Serial.print(buffer);
  Serial.print("\033[K\r\n");
}

// Situação e tendência de um indicador, para pôr ao lado do valor
String avaliacao(int i){
  if(!avaliacaoFeita) return "";
  return String("  ") + textoSituacao(indicadores[i]) + " " + textoTendencia(indicadores[i]);
}

void mostrarPainel(int segundosParaProxima){
  if(primeiroDesenho){
    Serial.print("\033[2J");   // limpa a tela inteira só na primeira vez
    primeiroDesenho = false;
  }
  Serial.print("\033[H");

  linha("=========== QUALIDADE DO AR ===========");
  linha("");
  linha("--- SCD4x (CO2) ------------------------");
  linha("  CO2 ..................... %6u ppm%s", co2, avaliacao(I_CO2).c_str());
  linha("  Temperatura ............. %6.2f C", temperatura);
  linha("  Umidade ................. %6.2f %%", umidade);
  linha("");
  linha("--- SPS30 (material particulado) -------");
  linha("  MC1.0 ................... %6.2f ug/m3", mc1p0);
  linha("  MC2.5 ................... %6.2f ug/m3%s", mc2p5, avaliacao(I_MP25).c_str());
  linha("  MC4.0 ................... %6.2f ug/m3", mc4p0);
  linha("  MC10.0 .................. %6.2f ug/m3%s", mc10p0, avaliacao(I_MP10).c_str());
  linha("  NC0.5 ................... %6.2f #/cm3", nc0p5);
  linha("  NC1.0 ................... %6.2f #/cm3", nc1p0);
  linha("  NC2.5 ................... %6.2f #/cm3", nc2p5);
  linha("  NC4.0 ................... %6.2f #/cm3", nc4p0);
  linha("  NC10.0 .................. %6.2f #/cm3", nc10p0);
  linha("  Tamanho tipico .......... %6.2f um", typicalParticleSize);
  linha("");
  linha("--- SHT40 ------------------------------");
  linha("  Temperatura ............. %6.2f C%s", shtTemperature, avaliacao(I_TEMP).c_str());
  linha("  Umidade ................. %6.2f %%%s", shtUmidade, avaliacao(I_UMID).c_str());
  linha("");
  linha("--- AVALIACAO (ABNT NBR 17037) ---------");
  if(avaliacaoFeita){
    String foraDoPadrao;
    for(int i = 0; i < NUM_INDICADORES; i++){
      if(indicadores[i].situacao != DENTRO){
        if(foraDoPadrao.length() > 0) foraDoPadrao += ", ";
        foraDoPadrao += indicadores[i].nome;
      }
    }
    linha("  Dentro do padrao: %d de %d", indicadoresDentro, NUM_INDICADORES);
    if(indicadoresFora > 0) linha("  Fora do padrao:   %d (%s)", indicadoresFora, foraDoPadrao.c_str());
    else                    linha("  Fora do padrao:   0");
  } else {
    linha("  Aguardando a primeira leitura completa");
    linha("");
  }
  linha("  MP: leitura instantanea (norma: media 24 h)");
  linha("  Velocidade do ar: nao monitorada");
  linha("");
  linha("----------------------------------------");
  linha("  WiFi: %s", WiFi.status() == WL_CONNECTED ? "conectado" : "DESCONECTADO");
  if(ultimoStatusEnvio == 0)       linha("  Ultimo envio: -");
  else if(ultimoStatusEnvio == -1) linha("  Ultimo envio: sem WiFi");
  else linha("  Ultimo envio: HTTP %d %s", ultimoStatusEnvio,
             ultimoStatusEnvio == 201 ? "(ok)" : "(FALHOU)");
  linha("  Status: %s", mensagemStatus.c_str());
  if(segundosParaProxima > 0) linha("  Proxima leitura em %2d s", segundosParaProxima);
  else                        linha("");
  Serial.print("\033[J");
}

// Espera mantendo o painel atualizado com a contagem regressiva
void esperarAtualizando(int segundos){
  for(int s = segundos; s > 0; s--){
    mostrarPainel(s);
    delay(1000);
  }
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
  // Coloca o sensor num estado conhecido: após um reset só do ESP32
  // o SCD4x continua em medição periódica e recusa um novo start (erro 270)
  delay(30);
  scd4x.wakeUp();                  // garante que o sensor não está dormindo
  scd4x.stopPeriodicMeasurement(); // para a medição que ficou de antes do reset
  delay(500);                      // o sensor exige 500 ms após parar
  scd4x.reinit();                  // recarrega as configurações
  delay(30);
  erro = scd4x.startPeriodicMeasurement();
  if(erro) {
    char mensagem[64];
    errorToString(erro, mensagem, sizeof(mensagem));
    Serial.print("Erro ao iniciar a medição do sensor de CO2: ");
    Serial.println(mensagem);      // mostra o erro em texto, não só o número
  }

  delay(2000);

  //Para o SHT40
  I2C_SHT.begin(SDAS, SCLS);
  sht4x.begin(I2C_SHT, 0x44);
 

}

void loop() {

  mensagemStatus = "Lendo SCD4x...";
  mostrarPainel(0);
  uint16_t error = scd4x.readMeasurement(co2, temperatura, umidade);
  if(error){
    mensagemStatus = "Erro ao ler o sensor de CO2 (" + String(error) + ")";
    esperarAtualizando(5);
    return;
  }

  delay(3000);
  mensagemStatus = "Lendo SPS30...";
  mostrarPainel(0);
  error = sps30.readMeasurementValuesFloat(mc1p0, mc2p5, mc4p0, mc10p0, nc0p5, nc1p0, nc2p5, nc4p0, nc10p0, typicalParticleSize);
  if(error){
    mensagemStatus = "Erro ao ler o sensor de particulas (" + String(error) + ")";
    esperarAtualizando(5);
    return;
  }

  mensagemStatus = "Lendo SHT40...";
  mostrarPainel(0);
  error = sht4x.measureHighPrecision(shtTemperature, shtUmidade);
  if(error){
    mensagemStatus = "Erro ao ler o sensor de temperatura/umidade (" + String(error) + ")";
    esperarAtualizando(5);
    return;
  }

  avaliarLeituras();

  informacoes["Dispositivo"] = 1;
  informacoes["CO2"] = co2;
  informacoes["temperaturaSCD"] = temperatura;
  informacoes["umidadeSCD"]  = umidade;
  informacoes["mc1p0"] = mc1p0;
  informacoes["mc2p5"] = mc2p5;
  informacoes["mc4p0"] = mc4p0;
  informacoes["mc10p0"] = mc10p0;
  informacoes["nc0p5"] = nc0p5;
  informacoes["nc1p0"] = nc1p0;
  informacoes["nc2p5"] = nc2p5;
  informacoes["nc4p0"] = nc4p0;
  informacoes["nc10p0"] = nc10p0;
  informacoes["typicalParticleSize"] = typicalParticleSize;
  informacoes["temperaturaSHT"] = shtTemperature;
  informacoes["umidadeSHT"] = shtUmidade;

  mensagemStatus = "Enviando para o banco...";
  mostrarPainel(0);
  ultimoStatusEnvio = enviarDados();

  mensagemStatus = "Aguardando proxima leitura";
  esperarAtualizando(60);
}
