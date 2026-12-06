"""Decisões fixas do projeto. Mudar qualquer valor aqui exige nova versão do modelo."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "data" / "raw"
MODELOS = RAIZ / "modelos"
SITE_DADOS = RAIZ / "site" / "dados"

GEOCODE = 3106200
DOENCAS = ("dengue", "chikungunya", "zika")
FAIXAS = ("Baixo", "Médio", "Alto")

# Equivalente semanal (dividido por 4) das faixas de incidência de 100 e 300 casos
# por 100 mil habitantes usadas pelo Ministério da Saúde.
LIMIAR_MEDIO = 25.0
LIMIAR_ALTO = 75.0

HORIZONTES = (1, 2, 3)  # semanas à frente do último dado publicado
SEMANAS_INSTAVEIS = 6   # notificações recentes ainda sobem; ficam fora do treino

# Protocolo definido antes de treinar: a escolha do modelo só enxerga ANOS_SELECAO.
ANOS_SELECAO = tuple(range(2013, 2023))
ANOS_TESTE = (2023, 2024, 2025)
