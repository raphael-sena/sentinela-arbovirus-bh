// Regras de calendário e de defasagem (RF-18), separadas da tela para poder testar.
const DIA = 864e5;
export const somar = (iso, dias) => new Date(Date.parse(iso) + dias * DIA).toISOString().slice(0, 10);

export function hojeEmBH(agora = new Date()) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo", year: "numeric", month: "2-digit", day: "2-digit" }).format(agora);
}

export function inicioDaSemana(iso) {
  return somar(iso, -new Date(iso).getUTCDay());
}

// O modelo prevê de 1 a 3 semanas depois do último dado. Se isso não cobre a semana atual
// e a próxima, mostra a última previsão válida com as datas dela, nunca como se fosse atual.
export function escolher(dados, hoje) {
  const semana = inicioDaSemana(hoje);
  const achar = (inicio) => dados.previsoes.find((p) => p.inicio === inicio);
  const atual = achar(semana), proxima = achar(somar(semana, 7));
  const atraso = (Date.parse(semana) - Date.parse(dados.dado_mais_recente.inicio)) / DIA / 7;
  if (atual && proxima) return { atual, proxima, atraso, vencida: false };
  const [a, b] = dados.previsoes.slice(-2);
  return { atual: a, proxima: b, atraso, vencida: true };
}

// A API vence, a não ser que esteja com dados mais antigos que a previsão salva.
export function maisNova(api, reserva) {
  if (!api || !reserva) return api || reserva;
  if (api.versao_base === reserva.versao_base && api.versao_modelo === reserva.versao_modelo) return api;
  return Date.parse(api.atualizado_em) >= Date.parse(reserva.atualizado_em) ? api : reserva;
}
