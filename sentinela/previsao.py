"""Cálculo da previsão. A API e o JSON de reserva usam exatamente esta função (TI-06)."""
import json
import math
from datetime import timedelta

import lightgbm as lgb
import numpy as np
import pandas as pd

from . import atributos as a
from . import config as c
from .semana import rotulo_se

CONFIANCA_ALTA = 0.80


def probabilidades(log_previsto: float, sigma: float) -> list[float]:
    """Chance de cada faixa, supondo erro normal no log da incidência."""
    def acumulada(limiar):
        return 0.5 * (1 + math.erf((math.log1p(limiar) - log_previsto) / (sigma * math.sqrt(2))))
    medio, alto = acumulada(c.LIMIAR_MEDIO), acumulada(c.LIMIAR_ALTO)
    return [medio, alto - medio, 1 - alto]


def carregar(pasta=c.MODELOS) -> dict:
    versao = json.loads((pasta / "vigente.json").read_text())["versao"]
    return {"ficha": json.loads((pasta / versao / "ficha.json").read_text()),
            "modelos": {h: lgb.Booster(model_file=str(pasta / versao / f"h{h}.txt")) for h in c.HORIZONTES}}


def preparar(dados=c.DADOS) -> dict:
    """Variáveis da última semana publicada: tudo o que o modelo precisa para prever."""
    serie = a.serie_semanal(dados)
    ultima = pd.read_csv(dados / "dengue.csv").sort_values("data_iniSE").iloc[-1]
    registro = json.loads((dados / "registro.json").read_text())
    # Erro da própria estimativa de casos da última semana (intervalo de 95% no log).
    sigma_dado = (math.log1p(ultima.casos_est_max) - math.log1p(ultima.casos_est_min)) / 3.92
    historico = [{"inicio": d.date().isoformat(), "se": rotulo_se(d.date()), "casos": round(r.casos),
                  "incidencia": round(r.incidencia, 1), "risco": c.FAIXAS[int(a.classe(r.incidencia))],
                  "estimado": i >= 12 - c.SEMANAS_INSTAVEIS}
                 for i, (d, r) in enumerate(serie.tail(12).iterrows())]
    return {"ultima_semana": serie.index[-1].date().isoformat(), "sigma_dado": round(sigma_dado, 4),
            "coletado_em": registro["coletado_em"],
            "versao_base": registro["arquivos"]["dengue.csv"][:7],
            "linhas": {str(h): [None if pd.isna(v) else float(v) for v in a.montar(serie, h).iloc[-1]]
                       for h in c.HORIZONTES},
            "historico": historico}


def _texto(grupo: str, v: dict) -> str:
    if grupo == "casos":
        return f"Cerca de {math.expm1(v['inc_0']):.0f} casos por 100 mil habitantes na última semana com dados"
    if grupo == "tendencia":
        variacao = math.expm1(v["cresc_4"]) * 100
        if abs(variacao) < 10:
            return "Casos estáveis nas últimas quatro semanas"
        return f"Casos em {'alta' if variacao > 0 else 'queda'} nas últimas quatro semanas"
    if grupo == "epoca":
        return "Época do ano"
    if grupo == "temperatura":
        return f"Temperatura média de {v['tmed_4']:.0f} °C nas últimas quatro semanas"
    if grupo == "umidade":
        return f"Umidade média de {v['umid_4']:.0f}% nas últimas quatro semanas"
    return f"{v['chuva_4']:.0f} mm de chuva nas últimas quatro semanas"


def explicar(contribuicoes, valores: dict) -> list[dict]:
    """Nível atual de casos (ponto de partida) e os dois grupos com maior valor SHAP."""
    shap = dict(zip(a.COLUNAS, contribuicoes))
    soma = {g: sum(shap[x] for x in cols) for g, cols in a.GRUPOS.items()}
    disponiveis = [g for g, cols in a.GRUPOS.items()
                   if g != "casos" and not any(math.isnan(valores[x]) for x in cols)]
    principais = sorted(disponiveis, key=lambda g: -abs(soma[g]))[:2]
    return [{"grupo": "casos", "texto": _texto("casos", valores), "efeito": "base"}] + [
        {"grupo": g, "texto": _texto(g, valores), "efeito": "aumenta" if soma[g] > 0 else "reduz",
         "shap": round(float(soma[g]), 4)} for g in principais]


def prever(modelo: dict, entrada: dict) -> dict:
    ultima = pd.Timestamp(entrada["ultima_semana"]).date()
    previsoes = []
    for h in c.HORIZONTES:
        linha = np.array([[np.nan if v is None else v for v in entrada["linhas"][str(h)]]], dtype=float)
        valores = dict(zip(a.COLUNAS, linha[0]))
        shap = modelo["modelos"][h].predict(linha, pred_contrib=True)[0]
        log_previsto = valores["inc_0"] + shap.sum()
        sigma = math.hypot(modelo["ficha"]["metricas"][str(h)]["sigma"], entrada["sigma_dado"])
        k = int(a.classe(math.expm1(log_previsto)))
        prob = probabilidades(log_previsto, sigma)
        inicio = ultima + timedelta(weeks=h)
        previsoes.append({
            "horizonte": h, "inicio": inicio.isoformat(), "se": rotulo_se(inicio), "risco": c.FAIXAS[k],
            "incidencia": round(max(math.expm1(log_previsto), 0), 1),
            "probabilidades": {f: round(p, 3) for f, p in zip(c.FAIXAS, prob)},
            "confianca": "alta" if prob[k] >= CONFIANCA_ALTA else "baixa",
            "fatores": explicar(shap[:-1], valores)})
    return {"unidade": "belo-horizonte", "nome": "Belo Horizonte",
            "fonte": "InfoDengue (casos e clima) e Open-Meteo (chuva)",
            "dado_mais_recente": {"inicio": ultima.isoformat(), "se": rotulo_se(ultima)},
            "atualizado_em": entrada["coletado_em"], "versao_modelo": modelo["ficha"]["versao"],
            "versao_base": entrada["versao_base"], "previsoes": previsoes, "historico": entrada["historico"]}
