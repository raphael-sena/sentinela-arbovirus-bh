import json
import shutil
from datetime import date

import numpy as np
import pandas as pd
import pytest
import requests
from fastapi.testclient import TestClient

from sentinela import api, atributos as a, coleta, config as c, treino
from sentinela.previsao import carregar, preparar, prever
from sentinela.semana import codigo_se

BOM = (c.DADOS / "dengue.csv").read_text()


@pytest.fixture(scope="module")
def serie():
    return a.serie_semanal()


@pytest.fixture(scope="module")
def ficha():
    return carregar()["ficha"]


# --- Modelo ---
@pytest.mark.parametrize("h", ["1", "2", "3"])
def test_tm01_tm02_metas_e_regra_simples(ficha, h):
    teste = ficha["metricas"][h]["teste"]
    assert teste["modelo"]["macro_f1"] >= 0.60
    assert teste["modelo"]["macro_f1"] > teste["regra"]["macro_f1"]
    assert teste["modelo"]["recall"]["Alto"] >= 0.75


def test_tm03_faixas_e_fatores():
    for p in prever(carregar(), preparar())["previsoes"]:
        assert p["risco"] in c.FAIXAS
        assert 2 <= len(p["fatores"]) <= 3
        assert sum(p["probabilidades"].values()) == pytest.approx(1, abs=0.01)


@pytest.mark.parametrize("h", ["1", "2", "3"])
def test_tm04_confianca_alta_acerta_mais(ficha, h):
    assert ficha["metricas"][h]["confianca"]["acerto_alta"] > ficha["metricas"][h]["confianca"]["acerto_baixa"]


@pytest.mark.parametrize("h", c.HORIZONTES)
def test_tm05_futuro_nao_altera_variaveis(serie, h):
    corte = 700
    alterada = serie.copy()
    alterada.iloc[corte + 1:, 1:] = 9999.0
    pd.testing.assert_frame_equal(a.montar(serie, h).iloc[:corte + 1], a.montar(alterada, h).iloc[:corte + 1])


# --- Dados e integração ---
def test_semana_epidemiologica_confere_com_a_fonte(serie):
    assert all(codigo_se(d.date()) == se for d, se in serie["se"].items())


def test_rf15_um_registro_por_semana(serie):
    assert serie.index.is_unique and (serie.index.to_series().diff().dropna().dt.days == 7).all()


class Resposta:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass


def fonte(monkeypatch, casos=BOM):
    chuva = (c.DADOS / "chuva.json").read_text()
    monkeypatch.setattr(coleta.requests, "get", lambda url, **k: Resposta(chuva if "meteo" in url else casos))


def test_ti01_coleta_registra_hash(monkeypatch, tmp_path):
    fonte(monkeypatch)
    registro = coleta.coletar(tmp_path, date(2026, 12, 6))
    assert set(registro["arquivos"]) == {"dengue.csv", "chikungunya.csv", "zika.csv", "chuva.json"}
    assert all(len(h) == 64 for h in registro["arquivos"].values())


@pytest.mark.parametrize("ruim", [BOM.replace("municipio_nome", "nm_pacient", 1), BOM.replace("casos_est,", "outra,", 1), ""])
def test_ti02_ti04_arquivo_ruim_nao_substitui_o_anterior(monkeypatch, tmp_path, ruim):
    (tmp_path / "dengue.csv").write_text("anterior")
    fonte(monkeypatch, ruim)
    with pytest.raises(coleta.DadoRecusado):
        coleta.coletar(tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == ["dengue.csv"]
    assert (tmp_path / "dengue.csv").read_text() == "anterior"


def test_ti04_tenta_tres_vezes(monkeypatch):
    chamadas = []

    def falha(*_, **__):
        chamadas.append(1)
        raise requests.ConnectionError
    monkeypatch.setattr(coleta.requests, "get", falha)
    with pytest.raises(requests.ConnectionError):
        coleta.baixar("https://exemplo", {}, espera=0)
    assert len(chamadas) == 3


@pytest.mark.parametrize("vigente,promove", [(0.0, True), (1.0, False)])
def test_ti05_so_promove_se_nao_for_pior(tmp_path, vigente, promove):
    (tmp_path / "vigente.json").write_text(json.dumps({"versao": "antiga", "macro_f1": vigente}))
    assert treino.treinar(tmp_path)["promovido"] is promove
    assert (json.loads((tmp_path / "vigente.json").read_text())["versao"] != "antiga") is promove


def test_ti06_api_igual_ao_json_de_reserva():
    resposta = TestClient(api.app).get("/previsao/belo-horizonte")
    reserva = json.loads((c.SITE_DADOS / "previsao.json").read_text())
    assert resposta.status_code == 200
    del reserva["gerado_em"]
    assert resposta.json() | {"origem": ""} == reserva | {"origem": ""}


def test_api_unidade_desconhecida_e_saude():
    cliente = TestClient(api.app)
    for rota in ("/saude", "/docs", "/previsao/outra"):
        assert "max-age=31536000" in cliente.get(rota).headers["Strict-Transport-Security"]
    assert cliente.get("/previsao/contagem").status_code == 404
    assert cliente.get("/saude").json()["ok"]


def test_clima_ausente_nao_quebra_previsao(tmp_path):
    for arquivo in c.DADOS.iterdir():
        shutil.copy(arquivo, tmp_path)
    tabela = pd.read_csv(tmp_path / "dengue.csv")
    tabela.loc[:6, ["tempmin", "tempmed", "umidmed"]] = np.nan
    tabela.to_csv(tmp_path / "dengue.csv", index=False)
    assert all(len(p["fatores"]) == 3 for p in prever(carregar(), preparar(tmp_path))["previsoes"])


def test_api_mantem_modelo_embutido_se_atualizacao_falha(monkeypatch):
    def falha(*_, **__):
        raise requests.ConnectionError
    monkeypatch.setattr(api, "ARTEFATOS", "https://exemplo")
    monkeypatch.setattr(api.requests, "get", falha)
    antes = api.ESTADO["modelo"]
    api.atualizar()
    assert api.ESTADO["modelo"] is antes


def test_api_carrega_artefatos_do_repositorio(monkeypatch):
    class Local:
        def __init__(self, url, **_):
            self.content = (c.MODELOS / url.removeprefix("https://exemplo/")).read_bytes()

        def raise_for_status(self):
            pass
    monkeypatch.setattr(api, "ARTEFATOS", "https://exemplo")
    monkeypatch.setattr(api.requests, "get", Local)
    antes = api.ESTADO["modelo"]
    api.atualizar()
    assert api.ESTADO["modelo"] is not antes
    assert api.ESTADO["modelo"]["ficha"] == antes["ficha"]
