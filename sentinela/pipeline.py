"""Uso: python -m sentinela.pipeline [coletar] [treinar] [publicar]"""
import json
import logging
import sys
from datetime import datetime, timezone

from . import config as c
from .coleta import coletar
from .previsao import carregar, preparar, prever
from .treino import treinar


def publicar():
    entrada, modelo = preparar(), carregar()
    reserva = prever(modelo, entrada) | {
        "origem": "reserva", "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    atraso = json.loads((c.RAIZ / "analises" / "atraso_notificacao.json").read_text())
    c.SITE_DADOS.mkdir(parents=True, exist_ok=True)
    for destino, conteudo in ((c.MODELOS / "entrada.json", entrada),
                              (c.SITE_DADOS / "previsao.json", reserva),
                              (c.SITE_DADOS / "atraso.json", atraso),
                              (c.SITE_DADOS / "metricas.json", modelo["ficha"])):
        destino.write_text(json.dumps(conteudo, indent=1, ensure_ascii=False))


def main(etapas):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    if "coletar" in etapas:
        coletar()
    if "treinar" in etapas:
        ficha = treinar()
        logging.info("modelo %s promovido=%s macro_f1=%s", ficha["versao"], ficha["promovido"], ficha["macro_f1"])
    if "publicar" in etapas:
        publicar()


if __name__ == "__main__":
    main(sys.argv[1:] or ["coletar", "publicar"])
