"""API pública: calcula a previsão no modelo a cada consulta.

A imagem já traz um modelo. Se ARTEFATOS_URL estiver definida, a API busca a versão mais
nova no repositório ao iniciar e a cada 6 horas; se a busca falhar, mantém a que já tem.
"""
import json
import logging
import os
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path

import requests
from fastapi import BackgroundTasks, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from . import config as c
from .previsao import carregar, prever

log = logging.getLogger("uvicorn.error")
ARTEFATOS = os.getenv("ARTEFATOS_URL", "").rstrip("/")
VALIDADE = 6 * 3600


def ler(pasta: Path) -> dict:
    return {"modelo": carregar(pasta), "entrada": json.loads((pasta / "entrada.json").read_text())}


ESTADO = ler(c.MODELOS) | {"verificado": 0.0}


def atualizar() -> None:
    ESTADO["verificado"] = time.monotonic()
    if not ARTEFATOS:
        return
    try:
        with tempfile.TemporaryDirectory() as temporaria:
            pasta = Path(temporaria)

            def baixar(nome):
                resposta = requests.get(f"{ARTEFATOS}/{nome}", timeout=5)
                resposta.raise_for_status()
                (pasta / nome).parent.mkdir(exist_ok=True)
                (pasta / nome).write_bytes(resposta.content)

            baixar("vigente.json")
            versao = json.loads((pasta / "vigente.json").read_text())["versao"]
            for nome in ("entrada.json", f"{versao}/ficha.json", *(f"{versao}/h{h}.txt" for h in c.HORIZONTES)):
                baixar(nome)
            ESTADO.update(ler(pasta))
    except (requests.RequestException, OSError, ValueError, KeyError) as erro:
        log.warning("atualização falhou, mantendo a versão atual: %s", type(erro).__name__)


@asynccontextmanager
async def ciclo(_):
    atualizar()
    yield


app = FastAPI(title="Sentinela Arbovírus BH", redoc_url=None, lifespan=ciclo)
app.add_middleware(CORSMiddleware, allow_methods=["GET"],
                   allow_origins=os.getenv("ORIGENS", "http://localhost:8080").split(","))


@app.middleware("http")
async def hsts(pedido, seguir):
    resposta = await seguir(pedido)
    resposta.headers["Strict-Transport-Security"] = "max-age=31536000"
    return resposta


@app.get("/saude")
def saude():
    return {"ok": True, "versao_modelo": ESTADO["modelo"]["ficha"]["versao"]}


@app.get("/previsao/{unidade}")
def previsao(unidade: str, resposta: Response, tarefas: BackgroundTasks):
    if unidade != "belo-horizonte":
        raise HTTPException(404, "Unidade não coberta. Use belo-horizonte.")
    if time.monotonic() - ESTADO["verificado"] > VALIDADE:
        tarefas.add_task(atualizar)
    resposta.headers["Cache-Control"] = "no-store"
    return prever(ESTADO["modelo"], ESTADO["entrada"]) | {"origem": "modelo"}


@app.get("/metricas")
def metricas():
    return ESTADO["modelo"]["ficha"]
