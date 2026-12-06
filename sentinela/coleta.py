"""Coleta das fontes abertas, com validação antes de gravar (RF-12 a RF-14, RNF-09)."""
import csv
import hashlib
import io
import json
import logging
import os
import time
from datetime import date, datetime, timedelta, timezone

import requests

from . import config as c

log = logging.getLogger("sentinela.coleta")

OBRIGATORIAS = {"data_iniSE", "SE", "casos", "casos_est", "casos_est_min", "casos_est_max",
                "pop", "tempmin", "tempmed", "umidmed"}
INDIVIDUAIS = {"nome", "nm_pacient", "paciente", "cpf", "cns", "rg", "dt_nasc", "data_nascimento",
               "nascimento", "nome_mae", "nm_mae_pac", "endereco", "logradouro", "nm_logrado",
               "telefone", "nu_notific"}


class DadoRecusado(ValueError):
    """Arquivo com dado individual ou fora do formato esperado."""


def validar_casos(texto: str) -> None:
    linhas = list(csv.DictReader(io.StringIO(texto)))
    colunas = set(linhas[0]) if linhas else set()
    individuais = {x for x in colunas if x and x.strip().lower() in INDIVIDUAIS}
    if individuais:
        raise DadoRecusado(f"dado individual na entrada: {sorted(individuais)}")
    if faltam := OBRIGATORIAS - colunas:
        raise DadoRecusado(f"colunas ausentes: {sorted(faltam)}")
    semanas = [x["SE"] for x in linhas]
    if len(semanas) != len(set(semanas)):
        raise DadoRecusado("mais de um registro para a mesma semana")


def validar_chuva(texto: str) -> None:
    try:
        diario = json.loads(texto)["daily"]
        ok = len(diario["time"]) == len(diario["precipitation_sum"]) > 0
    except (ValueError, KeyError, TypeError) as erro:
        raise DadoRecusado("formato inesperado na chuva") from erro
    if not ok:
        raise DadoRecusado("série de chuva vazia ou incompleta")


def baixar(url: str, params: dict, tentativas: int = 3, espera: float | None = None) -> str:
    espera = float(os.getenv("ESPERA_TENTATIVA", "600")) if espera is None else espera
    for n in range(1, tentativas + 1):
        try:
            resposta = requests.get(url, params=params, timeout=90)
            resposta.raise_for_status()
            return resposta.text
        except requests.RequestException as erro:
            log.warning("tentativa %d de %d falhou: %s", n, tentativas, type(erro).__name__)
            if n == tentativas:
                raise
            time.sleep(espera)


def coletar(pasta=c.DADOS, hoje: date | None = None) -> dict:
    """Baixa tudo, valida tudo e só então grava: uma falha mantém os dados anteriores."""
    hoje = hoje or date.today()
    textos = {}
    for doenca in c.DOENCAS:
        textos[f"{doenca}.csv"] = baixar("https://info.dengue.mat.br/api/alertcity", {
            "geocode": c.GEOCODE, "disease": doenca, "format": "csv",
            "ew_start": 1, "ew_end": 53, "ey_start": 2010, "ey_end": hoje.year})
        validar_casos(textos[f"{doenca}.csv"])
    textos["chuva.json"] = baixar("https://archive-api.open-meteo.com/v1/archive", {
        "latitude": -19.92, "longitude": -43.94, "start_date": "2009-11-01",
        "end_date": (hoje - timedelta(days=1)).isoformat(),
        "daily": "precipitation_sum", "timezone": "America/Sao_Paulo"})
    validar_chuva(textos["chuva.json"])

    pasta.mkdir(parents=True, exist_ok=True)
    registro = {"coletado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"), "arquivos": {}}
    for nome, texto in textos.items():
        (pasta / nome).write_text(texto)
        registro["arquivos"][nome] = hashlib.sha256(texto.encode()).hexdigest()
    (pasta / "registro.json").write_text(json.dumps(registro, indent=2))
    log.info("coleta concluída: %s", registro["arquivos"])
    return registro
