import { escolher, hojeEmBH, maisNova, somar } from "./logica.js";

const $ = (id) => document.getElementById(id);
const CLASSE = { Baixo: "baixo", Médio: "medio", Alto: "alto" };
const ORIENTACOES = {
  Baixo: ["Reserve 10 minutos por semana para procurar água parada em casa.", "Vire garrafas e baldes, tampe a caixa-d'água e limpe as calhas.", "Ponha areia nos pratos das plantas."],
  Médio: ["Procure água parada duas vezes por semana, inclusive em ralos e atrás da geladeira.", "Use repelente durante o dia, principalmente no começo da manhã e no fim da tarde.", "Combine a limpeza com os vizinhos e avise a Prefeitura, pelo 156, sobre focos em lotes vagos."],
  Alto: ["Elimine hoje qualquer água parada e confira de novo a cada dois dias.", "Use repelente todos os dias, com roupas compridas e telas ou mosquiteiros quando puder.", "Redobre o cuidado com bebês, gestantes, idosos e pessoas com doenças crônicas.", "Ao primeiro sinal de febre, procure uma unidade de saúde."],
};
// Ajuste do TU-06: um participante entendeu risco baixo como "não vou pegar dengue".
const BAIXO = '<p class="baixo-nao-zero"><strong>Risco baixo não é risco zero.</strong> Ainda é possível pegar dengue, chikungunya ou zika. Continue se prevenindo.</p>';
const EFEITO = { base: "Ponto de partida da previsão", aumenta: "Puxou a previsão para cima", reduz: "Puxou a previsão para baixo" };
const dia = (iso, opcoes = { day: "numeric", month: "long" }) => new Date(iso).toLocaleDateString("pt-BR", { timeZone: "UTC", ...opcoes });
const periodo = (inicio) => {
  const fim = somar(inicio, 6);
  return `${inicio.slice(0, 7) === fim.slice(0, 7) ? Number(inicio.slice(8)) : dia(inicio)} a ${dia(fim)}`;
};
const numero = (n) => n.toLocaleString("pt-BR", { maximumFractionDigits: 1 });

function cartao(p, titulo) {
  const n = Object.keys(CLASSE).indexOf(p.risco);
  const barras = ["M6 30v-5", "M18 30V16", "M30 30V6"].map((d, i) => `<path d="${d}"${i > n ? ' class="vazio"' : ""}/>`).join("");
  return `<section class="semana ${CLASSE[p.risco]}"><h2>${titulo}</h2><p class="data">${periodo(p.inicio)} <span class="se">(${p.se})</span></p>
    <p class="risco"><svg class="nivel" viewBox="0 0 36 34" aria-hidden="true">${barras}</svg><span>${p.risco}</span></p>
    <p class="confianca"><strong>Confiança ${p.confianca}.</strong> ${p.confianca === "alta" ? "O modelo vê pouca chance de outra faixa." : "Outra faixa também é possível."}</p></section>`;
}

function grafico(historico) {
  const L = 720, A = 210, base = 178, passo = L / 12, teto = Math.max(...historico.map((h) => h.incidencia)) * 1.1 || 1;
  const maior = historico.reduce((m, h, i) => (h.incidencia > historico[m].incidencia ? i : m), 0);
  const barras = historico.map((h, i) => {
    const alt = Math.max((h.incidencia / teto) * 155, 2), x = i * passo + passo / 2, r = Math.min(4, alt), y = base - alt;
    const texto = `${periodo(h.inicio)}: ${numero(h.incidencia)} por 100 mil, risco ${h.risco}${h.estimado ? ", estimativa" : ""}`;
    return `<g tabindex="0" role="img" aria-label="${texto}" data-i="${i}" data-x="${x / L}" data-y="${y / A}"><rect x="${i * passo}" y="0" width="${passo}" height="${A}" fill="transparent"/>
      <path class="barra${h.estimado ? " estimado" : ""}" d="M${x - 12} ${base}v${-(alt - r)}q0 ${-r} ${r} ${-r}h${24 - 2 * r}q${r} 0 ${r} ${r}v${alt - r}z"/>
      ${i === maior || i === 11 ? `<text class="valor" x="${x}" y="${y - 7}" text-anchor="middle">${numero(h.incidencia)}</text>` : ""}
      ${i % 3 === 2 ? `<text x="${x}" y="${base + 20}" text-anchor="middle">${dia(h.inicio, { day: "2-digit", month: "2-digit" })}</text>` : ""}</g>`;
  }).join("");
  $("grafico").innerHTML = `<svg viewBox="0 0 ${L} ${A}" role="group" aria-label="Casos por 100 mil habitantes, por semana"><path d="M0 ${base}H${L}" stroke="#cfdadd"/>${barras}</svg><div class="dica" hidden></div>`;
  const dica = $("grafico").querySelector(".dica");
  $("grafico").querySelectorAll("g[data-i]").forEach((g) => {
    const h = historico[g.dataset.i];
    const abrir = () => {
      dica.innerHTML = `<strong>${numero(h.incidencia)} por 100 mil</strong><br>${dia(h.inicio, { day: "2-digit", month: "2-digit" })} a ${dia(somar(h.inicio, 6), { day: "2-digit", month: "2-digit" })}, risco ${h.risco}`;
      dica.hidden = false;
      const largura = $("grafico").clientWidth, meia = dica.offsetWidth / 2;
      dica.style.left = `${Math.min(Math.max(g.dataset.x * largura, meia), largura - meia)}px`;
      dica.style.top = `${g.dataset.y * $("grafico").clientHeight - 6}px`;
    };
    ["pointerenter", "focus"].forEach((e) => g.addEventListener(e, abrir));
    ["pointerleave", "blur"].forEach((e) => g.addEventListener(e, () => (dica.hidden = true)));
  });
  $("tabela").innerHTML = `<thead><tr><th>Semana</th><th>Casos</th><th>Por 100 mil</th><th>Risco</th></tr></thead><tbody>${[...historico].reverse().map((h) => `<tr><td>${h.se}</td><td>${numero(h.casos)}${h.estimado ? " (estimativa)" : ""}</td><td>${numero(h.incidencia)}</td><td>${h.risco}</td></tr>`).join("")}</tbody>`;
}

function mostrar(dados) {
  const { atual, proxima, atraso, vencida } = escolher(dados, hojeEmBH());
  const resultado = $("resultado");
  resultado.innerHTML = `<div class="semanas">${cartao(atual, vencida ? "Previsão antiga" : "Esta semana")}${cartao(proxima, vencida ? "Previsão antiga" : "Próxima semana (previsão)")}</div>${!vencida && [atual, proxima].some((p) => p.risco === "Baixo") ? BAIXO : ""}`;
  resultado.setAttribute("aria-busy", "false");
  const recente = `Dado mais recente: ${dados.dado_mais_recente.se} (${periodo(dados.dado_mais_recente.inicio)}).`;
  $("defasagem").hidden = atraso < 2;
  $("defasagem").textContent = vencida
    ? `${recente} Os dados estão atrasados e não há previsão para esta semana. Abaixo está a última previsão válida, com as datas dela.`
    : `${recente} Os dados da semana passada ainda não foram publicados, então a previsão é um pouco menos precisa.`;
  $("fatores").innerHTML = `<ul>${atual.fatores.map((f) => `<li>${f.texto}<span class="efeito">${EFEITO[f.efeito]}</span></li>`).join("")}</ul>`;
  const pior = [atual, proxima].sort((a, b) => Object.keys(CLASSE).indexOf(b.risco) - Object.keys(CLASSE).indexOf(a.risco))[0].risco;
  $("orientacoes").innerHTML = `<ul>${ORIENTACOES[pior].map((t) => `<li>${t}</li>`).join("")}</ul>`;
  grafico(dados.historico);
  $("proveniencia").innerHTML = `<p>SE é a semana epidemiológica, a contagem usada pela vigilância em saúde. Fonte: ${dados.fonte}. Dado mais recente: ${dados.dado_mais_recente.se}. Atualizado em ${new Date(dados.atualizado_em).toLocaleString("pt-BR", { timeZone: "America/Sao_Paulo", dateStyle: "short", timeStyle: "short" })}.</p>
    <p>Modelo ${dados.versao_modelo}, base ${dados.versao_base}. <span id="origem" data-origem="${dados.origem}">${dados.origem === "modelo" ? "Calculado agora pelo modelo na nuvem." : "Previsão salva na última atualização dos dados."}</span></p>`;
  $("detalhes").hidden = false;
}

const json = async (url, opcoes) => {
  const r = await fetch(url, opcoes);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
};
const base = window.SENTINELA_API;
// O modelo pode levar alguns segundos para acordar: depois de 1,5 s aparece a previsão salva,
// que é trocada quando a resposta do modelo chegar.
const api = base ? json(`${base}/previsao/belo-horizonte`, { signal: AbortSignal.timeout(60000) }).catch(() => null) : Promise.resolve(null);
const reserva = json("dados/previsao.json", { cache: "no-cache" }).catch(() => null);
const rapida = await Promise.race([api, new Promise((ok) => setTimeout(ok, 1500, null))]);
const salva = await reserva;
const primeira = maisNova(rapida, salva);
if (primeira) mostrar(primeira);
if (!rapida) {
  const tardia = await api;
  if (tardia && maisNova(tardia, salva) === tardia) mostrar(tardia);
  else if (!primeira) {
    $("resultado").innerHTML = '<p class="nota">Não foi possível carregar a previsão. Verifique sua conexão e recarregue a página.</p>';
    $("resultado").setAttribute("aria-busy", "false");
  }
}
