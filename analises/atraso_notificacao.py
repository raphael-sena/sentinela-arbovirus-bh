"""Quanto o modelo piora quando as semanas recentes são estimativas, como em produção?

Perturba as 6 semanas mais recentes de cada previsão do teste (2023-2025) com erro
proporcional ao intervalo que o InfoDengue publica hoje para cada atraso.
Uso: uv run python -m analises.atraso_notificacao
"""
import json

import numpy as np
import pandas as pd

from sentinela import atributos as a, config as c
from sentinela.treino import ajustar, conjunto, medir

REPETICOES = 30
bruto = pd.read_csv(c.DADOS / "dengue.csv").sort_values("data_iniSE").tail(c.SEMANAS_INSTAVEIS)
desvios = ((np.log1p(bruto.casos_est_max) - np.log1p(bruto.casos_est_min)) / 3.92).to_numpy()
serie, rng, saida = a.serie_semanal(), np.random.default_rng(7), {}
for h in c.HORIZONTES:
    x, y = conjunto(serie, h)
    ano = (x.index + pd.Timedelta(weeks=h)).year
    modelos = {n: ajustar(x[ano < n], y[ano < n]) for n in c.ANOS_TESTE}
    reais, modelo, regra = [], [], []
    for data, n in zip(x.index, ano):
        if n not in modelos:
            continue
        trecho = serie.loc[:data].tail(12)
        linhas = []
        for _ in range(REPETICOES):
            ruidoso = trecho.copy()
            ruidoso.iloc[-len(desvios):, ruidoso.columns.get_loc("incidencia")] *= np.exp(rng.normal(0, desvios))
            linhas.append(a.montar(ruidoso, h).iloc[-1])
        linhas = pd.DataFrame(linhas)
        modelo += list(a.classe(np.expm1(linhas["inc_0"] + modelos[n].predict(linhas))))
        regra += list(a.classe(np.expm1(linhas["inc_0"])))
        reais += [int(a.classe(y[data]))] * REPETICOES
    saida[str(h)] = {"modelo": medir(reais, modelo), "regra": medir(reais, regra)}
    print(h, saida[str(h)])
resultado = {"desvios_log": desvios.round(3).tolist(), "repeticoes": REPETICOES, "horizontes": saida}
(c.RAIZ / "analises" / "atraso_notificacao.json").write_text(json.dumps(resultado, indent=1, ensure_ascii=False))
