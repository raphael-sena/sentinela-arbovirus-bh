"""Testes de interface (TU-01 a TU-05) com a data do navegador controlada."""
import json
import threading
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest
from axe_playwright_python.sync_playwright import Axe

from sentinela import config as c

RESERVA = json.loads((c.SITE_DADOS / "previsao.json").read_text())
API = "https://api.teste"


class Silencioso(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


@pytest.fixture(scope="session")
def site():
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), partial(Silencioso, directory=c.RAIZ / "site"))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_port}/"
    servidor.shutdown()


def abrir(page, site, semana=1, api=None):
    """Abre o site numa quarta-feira, `semana` semanas depois do último dado."""
    inicio = datetime.fromisoformat(RESERVA["dado_mais_recente"]["inicio"] + "T12:00:00-03:00").timestamp()
    page.clock.set_fixed_time(datetime.fromtimestamp(inicio + (semana * 7 + 3) * 86400))
    page.route("**/config.js", lambda r: r.fulfill(content_type="text/javascript", body=f'window.SENTINELA_API="{API if api else ""}"'))
    if api:
        page.route(f"{API}/**", api)
    page.goto(site)
    page.wait_for_selector(".semana")


def test_tu01_tu02_resultado_completo_sem_login(page, site):
    abrir(page, site)
    cartoes = page.locator(".semana")
    for i, titulo in enumerate(["Esta semana", "Próxima semana (previsão)"]):
        texto = cartoes.nth(i).inner_text()
        assert titulo in texto and RESERVA["previsoes"][i]["risco"] in texto and "Confiança" in texto
        assert RESERVA["previsoes"][i]["se"] in texto
    tem_baixo = "Baixo" in [p["risco"] for p in RESERVA["previsoes"][:2]]
    assert ("Risco baixo não é risco zero" in page.locator("#resultado").inner_text()) == tem_baixo
    assert 2 <= page.locator("#fatores li").count() <= 3
    assert page.locator("#orientacoes li").count() >= 3
    assert page.locator("#grafico g[data-i]").count() == 12
    rodape = page.locator("#proveniencia").inner_text()
    for trecho in ("InfoDengue", RESERVA["dado_mais_recente"]["se"], RESERVA["versao_modelo"], RESERVA["versao_base"]):
        assert trecho in rodape
    assert page.locator("#defasagem").is_hidden()


def test_ti03_dado_atrasado_tem_aviso(page, site):
    abrir(page, site, semana=2)
    assert RESERVA["dado_mais_recente"]["se"] in page.locator("#defasagem").inner_text()
    assert RESERVA["previsoes"][1]["se"] in page.locator(".semana").first.inner_text()


@pytest.mark.parametrize("semana", [3, 10])
def test_ti03_previsao_vencida_nao_parece_atual(page, site, semana):
    abrir(page, site, semana)
    assert "última previsão válida" in page.locator("#defasagem").inner_text()
    assert "Esta semana" not in page.locator("#resultado").inner_text()


def test_usa_o_modelo_e_cai_para_a_reserva(page, site):
    abrir(page, site, api=lambda r: r.fulfill(json=RESERVA | {"origem": "modelo"}, headers={"Access-Control-Allow-Origin": "*"}))
    page.wait_for_selector('#origem[data-origem="modelo"]')
    page.unroute(f"{API}/**")
    abrir(page, site, api=lambda r: r.abort())
    page.wait_for_selector('#origem[data-origem="reserva"]')


@pytest.mark.parametrize("largura", [320, 768, 1920])
def test_tu03_tu05_aviso_visivel_e_sem_rolagem_lateral(page, site, largura):
    page.set_viewport_size({"width": largura, "height": 640})
    for pagina in ("", "metodologia.html"):
        abrir(page, site)
        if pagina:
            page.goto(site + pagina)
            page.wait_for_selector("#metricas td")
        caixa = page.locator("#aviso-limite").bounding_box()
        assert caixa["y"] >= 0 and caixa["y"] + caixa["height"] <= 640
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_tu04_metodologia_acessivel_pelo_rodape(page, site):
    abrir(page, site)
    page.locator("footer a").first.click()
    page.wait_for_selector("#metricas td")
    assert page.locator("#metricas tbody tr").count() == 3
    assert page.locator("h2", has_text="Limitações").locator("xpath=..").locator("li").count() >= 3


def test_acessibilidade_axe(page, site):
    abrir(page, site, semana=2)
    violacoes = Axe().run(page).response["violations"]
    page.goto(site + "metodologia.html")
    page.wait_for_selector("#metricas td")
    violacoes += Axe().run(page).response["violations"]
    assert [(v["id"], v["nodes"][0]["html"][:90]) for v in violacoes] == []


@pytest.mark.parametrize("base,origem", [(RESERVA["versao_base"], "modelo"), ("antiga", "reserva")])
def test_api_desatualizada_so_perde_se_a_base_mudou(page, site, base, origem):
    resposta = RESERVA | {"origem": "modelo", "versao_base": base, "atualizado_em": "2020-01-01T00:00:00+00:00"}
    abrir(page, site, api=lambda r: r.fulfill(json=resposta, headers={"Access-Control-Allow-Origin": "*"}))
    page.wait_for_selector(f'#origem[data-origem="{origem}"]')
