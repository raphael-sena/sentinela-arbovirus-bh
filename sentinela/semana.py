"""Semana epidemiológica (SE): começa no domingo e pertence ao ano da sua quarta-feira."""
from datetime import date, timedelta


def inicio_semana(dia: date) -> date:
    return dia - timedelta(days=(dia.weekday() + 1) % 7)


def codigo_se(dia: date) -> int:
    quarta = inicio_semana(dia) + timedelta(days=3)
    return quarta.year * 100 + (quarta.timetuple().tm_yday - 1) // 7 + 1


def rotulo_se(dia: date) -> str:
    codigo = codigo_se(dia)
    return f"SE {codigo % 100:02d}/{codigo // 100}"
