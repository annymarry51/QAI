#pragma once
#include <math.h>

// ---------- Avaliação das leituras segundo a ABNT NBR 17037 ----------
// Cada indicador tem uma faixa considerada "dentro do padrão" e guarda as
// últimas leituras para dizer se o valor está subindo, descendo ou estável.

// Concentração de CO2 de referência no ar externo (ppm). A norma admite até
// 700 ppm acima do ar externo; ajuste se medir o ar externo do local.
#define CO2_EXTERNO_REF 400.0f
#define CO2_ELEVACAO_MAX 700.0f

#define TAM_HISTORICO 5   // leituras usadas na média (1 leitura por minuto)

enum Situacao { DENTRO, ACIMA, ABAIXO };
enum Tendencia { SEM_DADOS, SUBINDO, DESCENDO, ESTAVEL };

struct Indicador {
  const char* nome;
  float minimo;        // -INFINITY quando só existe limite máximo
  float maximo;
  float bandaMorta;    // variação mínima para considerar que mudou (ruído)
  float historico[TAM_HISTORICO];
  int n;               // quantas posições do histórico já foram preenchidas
  int pos;             // próxima posição a gravar (buffer circular)
  Situacao situacao;
  Tendencia tendencia;
};

inline Situacao avaliar(const Indicador& ind, float valor){
  if(valor > ind.maximo) return ACIMA;
  if(valor < ind.minimo) return ABAIXO;
  return DENTRO;
}

// Compara a leitura atual com a média das anteriores e só depois a guarda
inline Tendencia calcularTendencia(Indicador& ind, float valor){
  Tendencia t = SEM_DADOS;
  if(ind.n > 0){
    float soma = 0;
    for(int i = 0; i < ind.n; i++) soma += ind.historico[i];
    float diferenca = valor - soma / ind.n;
    if(diferenca > ind.bandaMorta)       t = SUBINDO;
    else if(diferenca < -ind.bandaMorta) t = DESCENDO;
    else                                 t = ESTAVEL;
  }
  ind.historico[ind.pos] = valor;
  ind.pos = (ind.pos + 1) % TAM_HISTORICO;
  if(ind.n < TAM_HISTORICO) ind.n++;
  return t;
}

// Avalia e atualiza a tendência; retorna true se estiver dentro do padrão
inline bool atualizarIndicador(Indicador& ind, float valor){
  ind.situacao = avaliar(ind, valor);
  ind.tendencia = calcularTendencia(ind, valor);
  return ind.situacao == DENTRO;
}

inline const char* textoSituacao(const Indicador& ind){
  switch(ind.situacao){
    case ACIMA:  return "[ACIMA] ";
    case ABAIXO: return "[ABAIXO]";
    default:     return "[OK]    ";
  }
}

inline const char* textoTendencia(const Indicador& ind){
  switch(ind.tendencia){
    case SUBINDO:  return "^ subindo";
    case DESCENDO: return "v descendo";
    case ESTAVEL:  return "= estavel";
    default:       return "--";
  }
}
