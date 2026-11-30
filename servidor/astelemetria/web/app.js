// Astelemetria: página do celular. Sem bibliotecas: só busca os dados no servidor do PC e desenha.
"use strict";

const estado = {
  analise: null,
  sessaoId: null,        // null = a sessão atual (ao vivo)
  aba: "pre",
  stint: null,
  curva: null,
  historico: null,
  historicoChave: null,
  timer: null,
};

const token = new URLSearchParams(location.search).get("t");

function url(caminho, params) {
  const u = new URL(caminho, location.origin);
  for (const [k, v] of Object.entries(params || {})) if (v !== null && v !== undefined && v !== "") u.searchParams.set(k, v);
  if (token) u.searchParams.set("t", token);
  return u.toString();
}

async function pedir(caminho, params, opcoes) {
  const r = await fetch(url(caminho, params), Object.assign({ cache: "no-store", credentials: "same-origin" }, opcoes || {}));
  const dados = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(dados.erro || ("erro " + r.status));
  return dados;
}

const esc = (s) => String(s === null || s === undefined ? "" : s)
  .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const num = (v, casas = 0) => (v === null || v === undefined || isNaN(v)) ? "–" : Number(v).toFixed(casas).replace(".", ",");
const $ = (id) => document.getElementById(id);

// ------------------------------------------------------------------ carregar
async function carregar() {
  clearTimeout(estado.timer);
  try {
    const a = await pedir("/api/sessao", { id: estado.sessaoId });
    estado.analise = a;
    if (estado.stint === null || !a.stints.some((s) => s.numero === estado.stint)) {
      estado.stint = a.preanalise ? a.preanalise.stint : (a.stints.length ? a.stints[a.stints.length - 1].numero : null);
    }
    desenharTudo();
  } catch (e) {
    estado.analise = null;
    $("titulo").textContent = "Nenhuma sessão ainda";
    $("subtitulo").textContent = String(e.message || e);
    for (const aba of ["pre", "mapa", "voltas", "setup"]) {
      $("aba-" + aba).innerHTML = `<div class="vazio">Entre na pista com o Assetto Corsa e o app Astelemetria aberto.<br>As voltas aparecem aqui sozinhas.</div>`;
    }
    if (estado.aba === "sessoes") desenharSessoes();
  }
  const ao_vivo = estado.analise && estado.analise.ao_vivo;
  estado.timer = setTimeout(carregar, (estado.sessaoId === null || ao_vivo) ? 5000 : 30000);
}

function desenharTudo() {
  desenharTopo();
  desenharPre();
  desenharMapa();
  desenharVoltas();
  desenharSetup();
  if (estado.aba === "sessoes") desenharSessoes();
}

// ------------------------------------------------------------------ topo
function desenharTopo() {
  const a = estado.analise;
  $("titulo").textContent = a.sessao.pista || "Pista";
  const data = (a.sessao.criado_em || "").slice(0, 16);
  $("subtitulo").textContent = `${a.sessao.carro || ""} · ${data}${a.salva ? " · ★ " + a.salva : ""}`;
  const v = a.ao_vivo, el = $("vivo");
  el.className = "vivo";
  if (!v) { el.textContent = a.sessao.encerrada ? "encerrada" : "sem jogo"; el.classList.add("off"); return; }
  const contador = (v.contadas !== null && v.meta !== null) ? ` ${v.contadas}/${v.meta}` : "";
  if (v.box) { el.textContent = "NO BOX" + contador; el.classList.add("box"); }
  else if (v.contadas !== null && v.meta !== null && v.contadas >= v.meta) { el.textContent = "BOX BOX" + contador; el.classList.add("alerta"); }
  else if (v.gravando) { el.textContent = "GRAVANDO" + contador; el.classList.add("gravando"); }
  else { el.textContent = "AO VIVO"; }
}

function stintSel() {
  const a = estado.analise;
  return a.stints.find((s) => s.numero === estado.stint) || a.stints[a.stints.length - 1];
}

function chipsStint(destino) {
  const a = estado.analise;
  if (a.stints.length < 2) return "";
  return `<div class="chips">${a.stints.map((s) =>
    `<button class="chip ${s.numero === estado.stint ? "ativo" : ""}" data-stint="${s.numero}">Stint ${s.numero}</button>`).join("")}</div>`;
}

function ligarChips(raiz) {
  raiz.querySelectorAll("[data-stint]").forEach((b) => b.addEventListener("click", () => {
    estado.stint = Number(b.dataset.stint);
    desenharTudo();
  }));
}

const TIPO_TXT = { frente: "saindo de frente", traseira: "traseira escapando", trava: "roda travando", patina: "roda patinando" };

// ------------------------------------------------------------------ pré-análise
function desenharPre() {
  const a = estado.analise, raiz = $("aba-pre");
  const s = stintSel();
  if (!s) { raiz.innerHTML = `<div class="vazio">Nenhum stint gravado ainda.</div>`; return; }
  const pa = s.preanalise;
  let html = chipsStint();
  html += `<div class="cartao"><h3>MELHOR VOLTA DA SESSÃO</h3>
    <div class="grande tempo roxo">${esc(a.melhor_tempo || "--:--.---")}</div>
    <div class="fraco">${a.melhor_volta ? "volta " + a.melhor_volta : "nenhuma volta válida ainda"}</div></div>`;
  html += `<div class="cartao"><h3>PRÉ-ANÁLISE · STINT ${s.numero}</h3><div class="radio">${pa.linhas.map((l) => `<p>${esc(l)}</p>`).join("")}</div></div>`;
  if (pa.problemas.length) {
    html += `<div class="cartao"><h3>PROBLEMAS QUE SE REPETEM</h3>${pa.problemas.map(problemaHtml).join("")}</div>`;
  }
  if (pa.isolados.length) {
    html += `<div class="cartao"><h3>SINAIS ISOLADOS (MENOS DE ${a.config.PROBLEMA_MIN_VOLTAS || 3} VOLTAS)</h3>${pa.isolados.map(problemaHtml).join("")}</div>`;
  }
  raiz.innerHTML = html;
  ligarChips(raiz);
  raiz.querySelectorAll("[data-curva]").forEach((el) => el.addEventListener("click", () => abrirCurva(Number(el.dataset.curva))));
}

function problemaHtml(p) {
  const onde = p.tipo === "trava" || p.tipo === "patina" ? `${p.quem} ${p.onde}` : p.onde;
  return `<div class="problema" data-curva="${p.curva}">
    <div class="selo ${p.tipo}">${esc(p.nome)}</div>
    <div><div class="txt">${esc(TIPO_TXT[p.tipo] || p.tipo)} ${esc(onde)}</div>
    <div class="conta">${p.n} de ${p.de} voltas (V${p.voltas.join(", V")})</div></div></div>`;
}

// ------------------------------------------------------------------ mapa
function desenharMapa() {
  const a = estado.analise, raiz = $("aba-mapa");
  const xs = a.mapa.tracado.x || [], zs = a.mapa.tracado.z || [];
  const pts = xs.map((x, i) => [x, zs[i]]).filter((p) => p[0] !== null && p[1] !== null);
  if (pts.length < 10) {
    raiz.innerHTML = `<div class="vazio">O mapa aparece depois da primeira volta completa.</div>`;
    return;
  }
  let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity;
  for (const [x, z] of pts) { minX = Math.min(minX, x); maxX = Math.max(maxX, x); minZ = Math.min(minZ, z); maxZ = Math.max(maxZ, z); }
  const tam = Math.max(maxX - minX, maxZ - minZ), pad = tam * 0.08;
  const vb = [minX - pad, minZ - pad, maxX - minX + 2 * pad, maxZ - minZ + 2 * pad];
  const caminho = "M" + pts.map((p) => p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" L");
  const r = tam * 0.032;
  const s = stintSel();
  const comProblema = new Set((s ? s.preanalise.problemas : []).map((p) => p.curva));

  // linha de chegada: perpendicular ao primeiro trecho
  const [x0, z0] = pts[0], [x1, z1] = pts[Math.min(3, pts.length - 1)];
  const dx = x1 - x0, dz = z1 - z0, n = Math.hypot(dx, dz) || 1, l = tam * 0.03;
  const largada = `<line class="largada" vector-effect="non-scaling-stroke" x1="${x0 - dz / n * l}" y1="${z0 + dx / n * l}" x2="${x0 + dz / n * l}" y2="${z0 - dx / n * l}"/>`;

  let marcas = "";
  for (const c of a.mapa.curvas) {
    if (c.x === null || c.z === null) continue;
    const cls = ["curva", comProblema.has(c.numero) ? "problema" : "", estado.curva === c.numero ? "sel" : ""].join(" ");
    marcas += `<g class="${cls}" data-curva="${c.numero}"><circle vector-effect="non-scaling-stroke" cx="${c.x}" cy="${c.z}" r="${r}"/>
      <text x="${c.x}" y="${c.z}" font-size="${r * 1.15}">${c.numero}</text></g>`;
  }
  let freada = "";
  if (estado.curva !== null) {
    const m = a.melhor_por_curva[String(estado.curva)];
    if (m && m.freada_x !== null && m.freada_z !== null) {
      freada = `<circle class="freada" vector-effect="non-scaling-stroke" cx="${m.freada_x}" cy="${m.freada_z}" r="${r * 0.45}"/>`;
    }
  }

  let html = `<div class="mapa-caixa"><svg class="mapa" viewBox="${vb.join(" ")}" xmlns="http://www.w3.org/2000/svg">
    <path class="pista-borda" vector-effect="non-scaling-stroke" d="${caminho}"/>
    <path class="pista" vector-effect="non-scaling-stroke" d="${caminho}"/>
    ${largada}${freada}${marcas}</svg>
    <div class="legenda"><span><i style="background:var(--ciano)"></i>curva</span>
    <span><i style="background:var(--vermelho)"></i>com problema (stint ${s ? s.numero : "-"})</span>
    <span><i style="background:var(--ambar)"></i>sua melhor freada</span></div></div>`;
  html += `<p class="aviso">Toque numa curva para ver onde você mandou melhor.</p>`;
  if (a.mapa.provisorio) {
    html += `<div class="cartao ambar">Mapa provisório: com ${a.config.MAPA_VOLTAS_MIN || 2} voltas válidas a numeração das curvas fica fixa para esta pista.</div>`;
  } else {
    html += `<p class="aviso">Numeração fixa desta pista desde ${esc((a.mapa.criado_em || "").slice(0, 10))}.</p>
      <button class="botao sec" id="refazer">Refazer numeração das curvas com esta sessão</button>`;
  }
  raiz.innerHTML = html;
  raiz.querySelectorAll("[data-curva]").forEach((g) => g.addEventListener("click", () => abrirCurva(Number(g.dataset.curva))));
  const refazer = $("refazer");
  if (refazer) refazer.addEventListener("click", async () => {
    if (!confirm("Refazer a numeração das curvas desta pista usando esta sessão? As outras sessões passam a usar a nova numeração.")) return;
    try { await pedir("/api/pista/refazer", {}, { method: "POST", body: JSON.stringify({ id: a.sessao.id }) }); carregar(); }
    catch (e) { alert("Não deu: " + e.message); }
  });
}

function abrirCurva(numero) {
  const a = estado.analise;
  estado.curva = numero;
  const c = a.mapa.curvas.find((x) => x.numero === numero);
  const m = a.melhor_por_curva[String(numero)];
  const s = stintSel();
  const probs = (s ? s.preanalise.problemas.concat(s.preanalise.isolados) : []).filter((p) => p.curva === numero);
  let html = `<div class="medio">C${numero}</div>`;
  if (m) {
    const freada = m.ponto_freada_m === null ? "sem freada" : `${num(m.ponto_freada_m)} m`;
    html += `<p class="fraco">Melhor na <b class="roxo">volta ${m.volta}</b> (stint ${m.stint}) · ${num(m.diferenca_media_s, 3)} s melhor que a média de ${m.voltas_comparadas} voltas</p>
      <div class="dados">
        <div class="dado"><div class="rot">PONTO DE FREADA</div><div class="val num">${freada}</div><div class="uni">antes da curva</div></div>
        <div class="dado"><div class="rot">VELOCIDADE MÍNIMA</div><div class="val num">${num(m.vel_min_kmh)}</div><div class="uni">km/h</div></div>
        <div class="dado"><div class="rot">MARCHA</div><div class="val num">${m.marcha === null ? "–" : m.marcha}</div><div class="uni">no ponto mais lento</div></div>
        <div class="dado"><div class="rot">VELOCIDADE DE SAÍDA</div><div class="val num">${num(m.vel_saida_kmh)}</div><div class="uni">km/h</div></div>
        <div class="dado"><div class="rot">TEMPO DO TRECHO</div><div class="val num">${num(m.tempo_s, 3)}</div><div class="uni">s, antes da freada até a saída</div></div>
        <div class="dado"><div class="rot">VEL. NA FREADA</div><div class="val num">${num(m.vel_freada_kmh)}</div><div class="uni">km/h</div></div>
      </div>`;
  } else {
    html += `<p class="fraco">Ainda sem volta comparável nesta curva.</p>`;
  }
  if (probs.length) html += `<h3 class="fraco" style="margin-top:16px">NESTE STINT</h3>${probs.map(problemaHtml).join("")}`;
  const linhas = [];
  for (const v of a.voltas) {
    const med = (a.medidas[String(v.numero)] || {})[String(numero)];
    if (med && med.tempo_s) linhas.push([v, med]);
  }
  if (linhas.length) {
    const melhor = Math.min(...linhas.map(([, med]) => med.tempo_s));
    html += `<h3 class="fraco" style="margin-top:16px">VOLTA A VOLTA</h3>` + linhas.map(([v, med]) =>
      `<div class="volta ${med.tempo_s === melhor ? "melhor" : (v.conta ? "ok" : "nao")}"><span class="n">V${v.numero}</span>
       <span class="tempo">${num(med.tempo_s, 3)}</span>
       <span class="por">freada ${med.ponto_freada_m === null ? "–" : num(med.ponto_freada_m) + " m"} · mín ${num(med.vel_min_kmh)} · saída ${num(med.vel_saida_kmh)}${v.conta ? "" : " · não contou"}</span></div>`).join("");
  }
  $("painel-conteudo").innerHTML = html;
  $("painel").classList.remove("escondido");
  desenharMapa();
}

// ------------------------------------------------------------------ voltas
function desenharVoltas() {
  const a = estado.analise, raiz = $("aba-voltas");
  if (!a.voltas.length) { raiz.innerHTML = `<div class="vazio">Nenhuma volta ainda.</div>`; return; }
  let html = "";
  for (const s of a.stints.slice().reverse()) {
    const voltas = a.voltas.filter((v) => v.stint === s.numero).reverse();
    html += `<div class="cartao"><h3>STINT ${s.numero} · ${s.contadas || 0}/${s.meta || "-"} VÁLIDAS${s.melhor ? " · MELHOR " + esc(s.melhor) : ""}</h3>`;
    html += voltas.map((v) => `<div class="volta ${v.melhor ? "melhor" : (v.conta ? "ok" : "nao")}">
      <span class="n">V${v.numero}</span><span class="tempo">${esc(v.tempo)}</span>
      <span class="por">${v.conta ? '<span class="marca-ok">✓ contou</span>' : '<span class="marca-nao">✗</span> ' + esc(v.motivos.join(", "))}</span></div>`).join("");
    html += `</div>`;
  }
  raiz.innerHTML = html;
}

// ------------------------------------------------------------------ setup
function desenharSetup() {
  const a = estado.analise, raiz = $("aba-setup");
  let html = "";
  for (const s of a.stints) {
    html += `<div class="cartao"><h3>STINT ${s.numero}${s.melhor ? " · MELHOR " + esc(s.melhor) : ""}</h3>
      <div>${esc(nomeArquivo(s.setup_arquivo) || "setup sem nome")}</div>
      <div class="fraco" style="font-size:15px">${s.validas} voltas válidas · ar ${num(s.ar_c)}°C · pista ${num(s.pista_c)}°C</div>`;
    if (s.mudancas.length) {
      html += `<div style="margin-top:8px">${s.mudancas.map((m) =>
        `<div class="mud">${esc(m.rotulo)}: <b>${esc(m.antes)}</b> <span class="seta">→</span> <b class="ciano">${esc(m.depois)}</b></div>`).join("")}</div>`;
    } else if (s.numero > 1) {
      html += `<div class="fraco" style="margin-top:6px">sem mudança em relação ao stint anterior</div>`;
    }
    html += `</div>`;
  }
  html += `<div class="cartao"><h3>HISTÓRICO · MESMO CARRO E PISTA</h3><div id="historico" class="fraco">carregando…</div></div>`;
  raiz.innerHTML = html;
  carregarHistorico();
}

function nomeArquivo(caminho) {
  if (!caminho) return "";
  return String(caminho).split(/[\\/]/).pop();
}

async function carregarHistorico() {
  const a = estado.analise;
  const chave = a.sessao.carro_id + "|" + a.sessao.pista_id;
  if (estado.historicoChave !== chave) {
    try { estado.historico = await pedir("/api/setups", { carro: a.sessao.carro_id, pista: a.sessao.pista_id }); }
    catch (e) { estado.historico = []; }
    estado.historicoChave = chave;
  }
  const el = $("historico");
  if (!el) return;
  if (!estado.historico.length) { el.textContent = "Ainda não tem outras sessões com este carro nesta pista."; return; }
  el.classList.remove("fraco");
  el.innerHTML = estado.historico.map((h) => `<div class="volta ${h.sessao === a.sessao.id ? "ok" : "nao"}">
    <span class="n">S${h.stint}</span><span class="tempo">${esc(h.melhor || "--:--.---")}</span>
    <span class="por">${esc((h.criado_em || "").slice(0, 16))} · ${esc(nomeArquivo(h.setup_arquivo))}${h.mudancas.length ? " · " + h.mudancas.length + " mudança(s)" : ""}</span></div>`).join("");
}

// ------------------------------------------------------------------ sessões
async function desenharSessoes() {
  const raiz = $("aba-sessoes");
  let lista = [];
  try { lista = await pedir("/api/sessoes"); } catch (e) { raiz.innerHTML = `<div class="vazio">${esc(e.message)}</div>`; return; }
  const a = estado.analise;
  let html = "";
  if (a) {
    html += `<button class="botao" id="salvar">${a.salva ? "★ Salva como “" + esc(a.salva) + "” (renomear)" : "Salvar esta sessão"}</button>`;
  }
  if (estado.sessaoId !== null) html += `<button class="botao sec" id="atual">Voltar para a sessão atual</button>`;
  html += lista.map((s) => `<button class="sessao-item ${a && s.id === a.sessao.id ? "atual" : ""}" data-id="${esc(s.id)}">
      <div class="l1">${s.salva ? "★ " + esc(s.salva) : esc(s.pista || "")}${s.ao_vivo ? ' <span class="verde">● ao vivo</span>' : ""}</div>
      <div class="l2">${esc(s.carro || "")} · ${esc((s.criado_em || "").slice(0, 16))} · ${s.validas}/${s.voltas} válidas · melhor ${esc(s.melhor)}</div></button>`).join("");
  if (!lista.length) html += `<div class="vazio">Nenhuma sessão gravada ainda.</div>`;
  raiz.innerHTML = html;
  raiz.querySelectorAll("[data-id]").forEach((b) => b.addEventListener("click", () => {
    estado.sessaoId = b.dataset.id; estado.stint = null; estado.curva = null;
    trocarAba("pre"); carregar();
  }));
  const atual = $("atual");
  if (atual) atual.addEventListener("click", () => { estado.sessaoId = null; estado.stint = null; trocarAba("pre"); carregar(); });
  const salvar = $("salvar");
  if (salvar) salvar.addEventListener("click", async () => {
    const nome = prompt("Nome para esta sessão:", a.salva || `${a.sessao.pista} ${(a.sessao.criado_em || "").slice(0, 10)}`);
    if (nome === null) return;
    try { await pedir("/api/salvar", {}, { method: "POST", body: JSON.stringify({ id: a.sessao.id, nome }) }); await carregar(); trocarAba("sessoes"); }
    catch (e) { alert("Não deu para salvar: " + e.message); }
  });
}

// ------------------------------------------------------------------ abas
function trocarAba(aba) {
  estado.aba = aba;
  document.querySelectorAll("#abas button").forEach((b) => b.classList.toggle("ativa", b.dataset.aba === aba));
  document.querySelectorAll(".aba").forEach((s) => s.classList.toggle("ativa", s.id === "aba-" + aba));
  if (aba === "sessoes") desenharSessoes();
  window.scrollTo(0, 0);
}

document.querySelectorAll("#abas button").forEach((b) => b.addEventListener("click", () => trocarAba(b.dataset.aba)));
$("painel-fechar").addEventListener("click", () => { $("painel").classList.add("escondido"); });
$("painel").addEventListener("click", (e) => { if (e.target.id === "painel") $("painel").classList.add("escondido"); });

carregar();
