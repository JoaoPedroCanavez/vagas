// Utilitários usados pelas duas páginas do painel.
const $ = (id) => document.getElementById(id);
const NOMES = { gupy: "Gupy", nerdin: "Nerdin", programathor: "Programathor", catho: "Catho",
  infojobs: "InfoJobs", remotive: "Remotive", linkedin: "LinkedIn", indeed: "Indeed", manual: "Manual" };
const MODAL = { remoto: "Remoto", hibrido: "Híbrido", presencial: "Presencial" };
const NIVEL_NOME = { junior: "Júnior", pleno: "Pleno", senior: "Sênior" };
const fmt = new Intl.NumberFormat("pt-BR");

function el(tag, props = {}, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k === "text") e.textContent = v;
    else if (k === "value") e.value = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const f of filhos) if (f != null) e.append(f);
  return e;
}
const urlSegura = (u) => /^https?:\/\//i.test(u || "") ? u : "#";
const nivelTexto = (s) => (s || "").split(",").filter(Boolean).map(n => NIVEL_NOME[n] || n).join(" / ");

function dataCurta(s) {
  if (!s) return "";
  const d = new Date(s.length === 10 ? s + "T12:00" : s.replace(" ", "T"));
  const hoje = new Date(); hoje.setHours(0, 0, 0, 0);
  const dia = new Date(d); dia.setHours(0, 0, 0, 0);
  const dias = Math.round((hoje - dia) / 86400000);
  if (dias <= 0) return "hoje";
  if (dias === 1) return "ontem";
  if (dias < 30) return `há ${dias} dias`;
  return d.toLocaleDateString("pt-BR");
}
const dataBR = (s) => s ? new Date(s.slice(0, 10) + "T12:00").toLocaleDateString("pt-BR") : "";

async function api(url, opcoes = {}) {
  const init = { ...opcoes };
  if (init.json !== undefined) {
    init.body = JSON.stringify(init.json);
    init.headers = { "Content-Type": "application/json" };
    delete init.json;
  }
  const r = await fetch(url, init);
  let corpo = null;
  try { corpo = await r.json(); } catch { /* sem corpo */ }
  if (!r.ok) throw new Error((corpo && corpo.motivo) || `Erro ${r.status}`);
  return corpo;
}

let tempoAviso;
function avisar(texto, link) {
  const a = $("aviso");
  a.replaceChildren(texto);
  if (link) a.append(el("a", { href: link.href, text: link.texto }));
  a.style.display = "block";
  clearTimeout(tempoAviso);
  tempoAviso = setTimeout(() => a.style.display = "none", 4000);
}

