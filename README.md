# Sentinela Arbovírus BH

Previsão semanal do risco de dengue, chikungunya e zika em Belo Horizonte, em três faixas (Baixo, Médio e Alto). Trabalho de Tópicos em Computação I (PUC Minas, 2026/2), de Lucas Cerqueira Azevedo e Raphael Sena Augusto de Brito. Não substitui a vigilância em saúde nem faz diagnóstico.

```sh
uv sync                                                      # no Mac, antes: brew install libomp
uv run python -m sentinela.pipeline coletar treinar publicar # dados, modelo e previsão salva
uv run playwright install chromium && uv run pytest          # testes
uv run uvicorn sentinela.api:app                             # API em http://localhost:8000/docs
python3 -m http.server 8080 -d site                          # site em http://localhost:8080
```

- `sentinela/`: coleta, variáveis, treino, previsão e API
- `analises/`: efeito do atraso de notificação sobre o modelo
- `site/`: página pública; o endereço da API fica em `site/config.js`
- `.github/workflows/publicar.yml`: testes, coleta semanal, retreino mensal e publicação

Na nuvem, a API usa `ORIGENS` (endereço do site, para CORS) e `ARTEFATOS_URL` (pasta `modelos` no GitHub, de onde busca a versão mais nova).

Fontes: [InfoDengue](https://info.dengue.mat.br/) e [Open-Meteo](https://open-meteo.com/).
