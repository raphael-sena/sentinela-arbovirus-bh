"""Agregação semanal e criação das variáveis do modelo.

Regra contra vazamento: a linha da semana t só usa informação até t. A única coisa
que vem do alvo é a época do ano da semana prevista, conhecida pelo calendário.
"""
import json

import numpy as np
import pandas as pd

from . import config as c

GRUPOS = {
    "casos": ["inc_0", "inc_1", "inc_2", "inc_3", "media_4"],
    "tendencia": ["cresc_1", "cresc_2", "cresc_4"],
    "epoca": ["seno", "cosseno"],
    "temperatura": ["tmin_4", "tmed_4"],
    "umidade": ["umid_4"],
    "chuva": ["chuva_4", "chuva_8"],
}
COLUNAS = [coluna for grupo in GRUPOS.values() for coluna in grupo]


def classe(incidencia):
    """0 = Baixo, 1 = Médio, 2 = Alto."""
    return np.digitize(incidencia, [c.LIMIAR_MEDIO, c.LIMIAR_ALTO])


def serie_semanal(pasta=c.DADOS) -> pd.DataFrame:
    """Uma linha por semana, com os casos das três doenças somados (RF-15)."""
    tabelas = {
        d: pd.read_csv(pasta / f"{d}.csv", parse_dates=["data_iniSE"]).set_index("data_iniSE").sort_index()
        for d in c.DOENCAS
    }
    base = tabelas["dengue"]
    if base.index.has_duplicates:
        raise ValueError("há mais de um registro para a mesma semana")
    # casos_est é igual a casos nas semanas consolidadas e corrige o atraso nas recentes.
    # Zika deixa de ser publicada no início de 2024; a ausência conta como zero.
    casos = sum(t["casos_est"].reindex(base.index).fillna(0) for t in tabelas.values())
    serie = pd.DataFrame({
        "se": base["SE"],
        "casos": casos,
        "incidencia": casos / base["pop"] * 1e5,
        "tmin": base["tempmin"], "tmed": base["tempmed"], "umid": base["umidmed"],
    }).asfreq("7D")

    diario = json.loads((pasta / "chuva.json").read_text())["daily"]
    chuva = pd.Series(diario["precipitation_sum"], index=pd.to_datetime(diario["time"]), dtype=float)
    # Chuva acumulada até o sábado que encerra a semana.
    fim = serie.index + pd.Timedelta(days=6)
    for semanas in (4, 8):
        acumulada = chuva.rolling(7 * semanas, min_periods=7 * semanas - 3).sum()
        serie[f"chuva_{semanas}"] = acumulada.reindex(fim).to_numpy()
    return serie


def montar(serie: pd.DataFrame, horizonte: int) -> pd.DataFrame:
    log = np.log1p(serie["incidencia"])
    x = pd.DataFrame(index=serie.index)
    for k in range(4):
        x[f"inc_{k}"] = log.shift(k)
    x["media_4"] = np.log1p(serie["incidencia"].rolling(4).mean())
    for k in (1, 2, 4):
        x[f"cresc_{k}"] = log - log.shift(k)
    angulo = 2 * np.pi * (x.index + pd.Timedelta(weeks=horizonte)).dayofyear / 365.25
    x["seno"], x["cosseno"] = np.sin(angulo), np.cos(angulo)
    x["tmin_4"] = serie["tmin"].rolling(4, min_periods=2).mean()
    x["tmed_4"] = serie["tmed"].rolling(4, min_periods=2).mean()
    x["umid_4"] = serie["umid"].rolling(4, min_periods=2).mean()
    x["chuva_4"], x["chuva_8"] = serie["chuva_4"], serie["chuva_8"]
    return x[COLUNAS]


def alvo(serie: pd.DataFrame, horizonte: int) -> pd.Series:
    """Incidência observada na semana t + horizonte."""
    return serie["incidencia"].shift(-horizonte)
