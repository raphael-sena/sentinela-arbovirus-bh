"""Treino, avaliação temporal e promoção do modelo (RF-17, RNF-16, RNF-17).

O modelo prevê o crescimento do log da incidência; a faixa sai dos limiares fixos.
"""
import hashlib
import json
from datetime import datetime, timezone

import lightgbm as lgb
import numpy as np
import pandas as pd

from . import atributos as a
from . import config as c

PARAMETROS = dict(objective="l2", learning_rate=0.05, num_leaves=7, min_child_samples=10,
                  feature_fraction=0.6, bagging_fraction=0.8, bagging_freq=1,
                  seed=7, deterministic=True, force_row_wise=True, num_threads=1, verbose=-1)
ARVORES = 150


def ajustar(x, incidencia_alvo):
    return lgb.train(PARAMETROS, lgb.Dataset(x, np.log1p(incidencia_alvo) - x["inc_0"]), ARVORES)


def conjunto(serie, h):
    estavel = serie.iloc[:-c.SEMANAS_INSTAVEIS]
    x, y = a.montar(estavel, h), a.alvo(estavel, h)
    ok = x["inc_3"].notna() & x["cresc_4"].notna() & y.notna()
    return x[ok], y[ok]


def retroteste(serie, h, anos) -> pd.DataFrame:
    """Para cada ano, treina só com alvos de anos anteriores e prevê o ano inteiro."""
    x, y = conjunto(serie, h)
    ano = (x.index + pd.Timedelta(weeks=h)).year
    partes = []
    for n in anos:
        treino, teste = ano < n, ano == n
        previsto = x["inc_0"][teste] + ajustar(x[treino], y[treino]).predict(x[teste])
        partes.append(pd.DataFrame({
            "ano": n, "log_previsto": previsto, "log_real": np.log1p(y[teste]),
            "real": a.classe(y[teste]), "previsto": a.classe(np.expm1(previsto)),
            "regra": a.classe(np.expm1(x["inc_0"][teste]))}))
    return pd.concat(partes)


def medir(real, previsto) -> dict:
    """Macro-F1 das faixas que ocorreram ou foram previstas; recall None se a faixa não ocorreu.

    Prever uma faixa que não ocorreu no período zera o F1 dela e derruba a média.
    """
    real, previsto = np.asarray(real), np.asarray(previsto)
    f1, recall = [], {}
    for k, nome in enumerate(c.FAIXAS):
        vp = int(((real == k) & (previsto == k)).sum())
        reais, ditos = int((real == k).sum()), int((previsto == k).sum())
        recall[nome] = round(vp / reais, 3) if reais else None
        if reais or ditos:
            f1.append(2 * vp / (reais + ditos))
    return {"semanas": len(real), "macro_f1": round(float(np.mean(f1)), 3),
            "acuracia": round(float((real == previsto).mean()), 3), "recall": recall}


def avaliar(serie) -> dict:
    from .previsao import CONFIANCA_ALTA, probabilidades
    saida = {}
    for h in c.HORIZONTES:
        selecao = retroteste(serie, h, c.ANOS_SELECAO)
        sigma = float((selecao.log_real - selecao.log_previsto).std())
        t = retroteste(serie, h, c.ANOS_TESTE)
        prob = np.array([probabilidades(v, sigma)[k] for v, k in zip(t.log_previsto, t.previsto)])
        certo, alta = (t.real == t.previsto).to_numpy(), prob >= CONFIANCA_ALTA
        saida[str(h)] = {
            "sigma": round(sigma, 4),
            "selecao": {"modelo": medir(selecao.real, selecao.previsto), "regra": medir(selecao.real, selecao.regra)},
            "teste": {"modelo": medir(t.real, t.previsto), "regra": medir(t.real, t.regra)},
            "teste_por_ano": {str(n): {"modelo": medir(g.real, g.previsto), "regra": medir(g.real, g.regra)}
                              for n, g in t.groupby("ano")},
            "matriz_teste": pd.crosstab(t.real, t.previsto).reindex(index=range(3), columns=range(3), fill_value=0).values.tolist(),
            "confianca": {"acerto_alta": round(float(certo[alta].mean()), 3), "n_alta": int(alta.sum()),
                          "acerto_baixa": round(float(certo[~alta].mean()), 3), "n_baixa": int((~alta).sum())},
        }
    return saida


def media_f1(metricas) -> float:
    return round(float(np.mean([m["teste"]["modelo"]["macro_f1"] for m in metricas.values()])), 4)


def treinar(pasta=c.MODELOS, dados=c.DADOS) -> dict:
    """Treina um candidato e só o promove se não for pior que o vigente (TI-05)."""
    serie = a.serie_semanal(dados)
    metricas = avaliar(serie)
    agora = datetime.now(timezone.utc)
    modelos = {h: ajustar(*conjunto(serie, h)) for h in c.HORIZONTES}
    marca = hashlib.sha256("".join(m.model_to_string() for m in modelos.values()).encode()).hexdigest()[:7]
    ficha = {"versao": f"{agora:%Y.%m.%d}-{marca}", "treinado_em": agora.isoformat(timespec="seconds"),
             "treino_ate_se": int(serie["se"].iloc[-c.SEMANAS_INSTAVEIS - 1]),
             "macro_f1": media_f1(metricas), "metricas": metricas}
    ponteiro = pasta / "vigente.json"
    vigente = json.loads(ponteiro.read_text()) if ponteiro.exists() else None
    ficha["promovido"] = vigente is None or ficha["macro_f1"] >= vigente["macro_f1"]
    if ficha["promovido"]:
        destino = pasta / ficha["versao"]
        destino.mkdir(parents=True, exist_ok=True)
        for h, modelo in modelos.items():
            modelo.save_model(destino / f"h{h}.txt")
        (destino / "ficha.json").write_text(json.dumps(ficha, indent=2, ensure_ascii=False))
        ponteiro.write_text(json.dumps({"versao": ficha["versao"], "macro_f1": ficha["macro_f1"]}))
    return ficha
