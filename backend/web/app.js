// ProvNOC: interface web em JavaScript puro, sem etapa de build.
// Regra de segurança: todo texto vindo da API entra na página como nó de texto,
// nunca como HTML, para que dados do banco não executem código no navegador.

const ATIVOS = ["open", "in_progress", "waiting"];
const PERFIL = { noc: "NOC", tecnico: "Técnico de campo", gestor: "Gestor" };
const STATUS = { open: "Aberto", in_progress: "Em atendimento", waiting: "Aguardando",
                 resolved: "Resolvido", closed: "Fechado", merged: "Unido" };
const COR_STATUS = { open: "bad", in_progress: "warn", waiting: "warn",
                     resolved: "ok", closed: "mute", merged: "mute" };
const TRANSICOES = { open: ["in_progress"], in_progress: ["waiting", "resolved"],
                     waiting: ["in_progress", "resolved"], resolved: ["closed", "in_progress"] };
const ROTULO_ACAO = { in_progress: "Assumir / em atendimento", waiting: "Marcar como aguardando",
                      resolved: "Resolver", closed: "Fechar" };
const TIPOS = { router: "Roteador", pop: "POP", olt: "OLT", pon: "Porta PON", cto: "CTO", switch: "Switch", radio: "Rádio" };
const ESTADO_EQ = { up: "online", down: "fora do ar", unknown: "desconhecido" };

const raiz = document.getElementById("app");
// A sessão fica num cookie HttpOnly: o JavaScript não lê o token, então um script injetado
// não consegue roubá-lo. state.user só diz se há alguém logado.
const state = { user: null,
                filtro: "todos", alvo: "OLT-02", csv: "", previa: null,
                origem: "csv", ignorados: null };

// ---------- utilitários ----------
function h(tag, props = {}, ...filhos) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  for (const f of filhos.flat()) {
    if (f == null || f === false) continue;
    el.append(f instanceof Node ? f : document.createTextNode(String(f)));
  }
  return el;
}

async function api(caminho, { method = "GET", json, body } = {}) {
  // X-ProvNOC: outro site não consegue enviar este cabeçalho (proteção contra CSRF)
  const headers = { "X-ProvNOC": "1" };
  if (json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
  const r = await fetch(caminho, { method, headers, body, credentials: "same-origin" });
  if (r.status === 401 && state.user) {
    state.user = null;
    setTimeout(desenhar);
    throw Object.assign(new Error("Sessão expirada. Entre novamente."), { status: 401 });
  }
  const dados = await r.json().catch(() => null);
  if (!r.ok) {
    const d = dados && dados.detail;
    throw Object.assign(new Error(typeof d === "string" ? d
      : Array.isArray(d) ? d.map(x => x.msg).join("; ") : "Erro " + r.status), { status: r.status });
  }
  return dados;
}

const SVG_NS = "http://www.w3.org/2000/svg";

function svg(tag, attrs = {}, ...filhos) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, String(v));
  }
  for (const f of filhos.flat()) {
    if (f == null || f === false) continue;
    el.append(f instanceof Node ? f : document.createTextNode(String(f)));
  }
  return el;
}

// Ícones de traço (24 × 24) desenhados aqui: sem biblioteca nem arquivo externo,
// o que a política de segurança da página exige.
const ICONES = {
  painel: ["M3 3h7v9H3z", "M14 3h7v5h-7z", "M14 12h7v9h-7z", "M3 16h7v5H3z"],
  rede: ["M9 2h6v5H9z", "M12 7v4", "M5 11h14", "M5 11v4", "M19 11v4", "M2 15h6v5H2z", "M16 15h6v5h-6z"],
  alerta: ["M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z", "M12 9v4", "M12 17h.01"],
  importar: ["M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4", "M17 8l-5-5-5 5", "M12 3v12"],
  pessoas: ["M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2", "M9 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8z",
            "M23 21v-2a4 4 0 0 0-3-3.87", "M16 3.13a4 4 0 0 1 0 7.75"],
  sair: ["M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4", "M16 17l5-5-5-5", "M21 12H9"],
  menu: ["M3 6h18", "M3 12h18", "M3 18h18"],
  fechar: ["M18 6 6 18", "M6 6l12 12"],
  sol: ["M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z", "M12 2v2", "M12 20v2", "M4.9 4.9l1.4 1.4", "M17.7 17.7l1.4 1.4",
        "M2 12h2", "M20 12h2", "M4.9 19.1l1.4-1.4", "M17.7 6.3l1.4-1.4"],
  lua: ["M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"],
  servidor: ["M3 4h18v6H3z", "M3 14h18v6H3z", "M7 7h.01", "M7 17h.01"],
  camadas: ["M12 2 2 7l10 5 10-5-10-5z", "M2 17l10 5 10-5", "M2 12l10 5 10-5"],
  ok: ["M22 11.1V12a10 10 0 1 1-5.9-9.1", "M22 4 12 14l-3-3"],
  erro: ["M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z", "M15 9l-6 6", "M9 9l6 6"],
  info: ["M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z", "M12 16v-4", "M12 8h.01"],
  voltar: ["M19 12H5", "M12 19l-7-7 7-7"],
  seta: ["M5 12h14", "M12 5l7 7-7 7"],
  raio: ["M13 2 3 14h9l-1 8 10-12h-9l1-8z"],
  avancar: ["M5 4l10 8-10 8z", "M19 5v14"],
  reparar: ["M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8a6 6 0 0 1-7.9 7.9l-6.9 6.9a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 7.9-7.9l-3.8 3.8z"],
  restaurar: ["M1 4v6h6", "M3.5 15a9 9 0 1 0 2.1-9.4L1 10"],
  buscar: ["M11 3a8 8 0 1 0 0 16 8 8 0 0 0 0-16z", "M21 21l-4.4-4.4"],
  banco: ["M3 5c0-1.7 4-3 9-3s9 1.3 9 3-4 3-9 3-9-1.3-9-3z", "M3 5v14c0 1.7 4 3 9 3s9-1.3 9-3V5", "M3 12c0 1.7 4 3 9 3s9-1.3 9-3"],
  escudo: ["M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"],
  mais: ["M12 5v14", "M5 12h14"],
  desfazer: ["M3 7v6h6", "M21 17a9 9 0 0 0-9-9 9 9 0 0 0-6 2.3L3 13"],
  pulso: ["M22 12h-4l-3 9L9 3l-3 9H2"],
  arquivo: ["M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z", "M14 2v6h6", "M8 13h8", "M8 17h5"],
  relogio: ["M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z", "M12 6v6l4 2"],
  check: ["M20 6 9 17l-5-5"],
  chave: ["M7.5 12a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z", "M10 13l9-9", "M15 8l3 3", "M17.5 5.5l2 2"],
  sino: ["M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9", "M13.7 21a2 2 0 0 1-3.4 0"],
  enviar: ["M22 2 11 13", "M22 2l-7 20-4-9-9-4 20-7z"],
  mapa: ["M1 6v16l7-4 8 4 7-4V2l-7 4-8-4-7 4z", "M8 2v16", "M16 6v16"],
  casa: ["M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"],
  fone: ["M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.7a2 2 0 0 1-.5 2.1L8 9.8a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.7.7a2 2 0 0 1 1.7 2z"],
};

function icone(nome, classe = "ic") {
  return svg("svg", { viewBox: "0 0 24 24", class: classe, "aria-hidden": "true", fill: "none", stroke: "currentColor",
                      "stroke-width": "2", "stroke-linecap": "round", "stroke-linejoin": "round", focusable: "false" },
    (ICONES[nome] || []).map(d => svg("path", { d })));
}

const quando = iso => (iso ? new Date(iso).toLocaleString("pt-BR") : "—");

// "há 3 min": tempo decorrido desde uma data da API
function atras(iso) {
  if (!iso) return "—";
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 10) return "agora";
  if (s < 60) return "há " + s + " s";
  if (s < 3600) return "há " + Math.floor(s / 60) + " min";
  if (s < 86400) return "há " + Math.floor(s / 3600) + " h";
  return "há " + Math.floor(s / 86400) + " d";
}
const chip = (texto, cor) => h("span", { class: "chip " + cor }, texto);
const prioridadeChip = p => chip(p, p === "Crítica" ? "bad" : p === "Alta" ? "warn" : "info");
const statusChip = s => chip(STATUS[s] || s, COR_STATUS[s] || "mute");

// Botão com ícone opcional. Se a ação devolve uma promessa, o botão fica desativado e
// mostra que está processando até ela terminar (evita clique duplo).
function botao(texto, aoClicar, classe = "primary", ic = null) {
  const b = h("button", { class: "btn " + classe, type: "button" }, ic ? icone(ic) : null, h("span", {}, texto));
  b.addEventListener("click", async ev => {
    const r = aoClicar(ev);
    if (!r || typeof r.then !== "function") return;
    b.disabled = true;
    b.classList.add("ocupado");
    try { await r; } finally { b.disabled = false; b.classList.remove("ocupado"); }
  });
  return b;
}

// estado vazio: ícone, título e explicação do que fazer
const vazio = (ic, titulo, texto, cor = "") => h("div", { class: "vazio " + cor },
  h("span", { class: "vazio-ic" }, icone(ic)), h("strong", {}, titulo), texto ? h("p", {}, texto) : null);

// célula com o nome da coluna, que aparece no celular quando a tabela vira cartões
const celula = (rotulo, ...conteudo) => h("td", { "data-label": rotulo }, ...conteudo);

function toast(msg, tipo = "bad") {
  let pilha = document.getElementById("toasts");
  if (!pilha) {
    pilha = h("div", { id: "toasts", class: "toasts", "aria-live": "polite" });
    document.body.append(pilha);
  }
  const t = h("div", { class: "toast " + tipo, role: tipo === "bad" ? "alert" : "status" },
    icone(tipo === "ok" ? "ok" : "erro"), h("span", {}, msg),
    h("button", { class: "fechar", type: "button", "aria-label": "Fechar aviso", onclick: () => t.remove() }, icone("fechar")));
  pilha.append(t);
  while (pilha.children.length > 3) pilha.firstElementChild.remove();
  setTimeout(() => t.remove(), 6000);
}

// ---------- tema claro / escuro ----------
// Sem escolha salva, a página segue o sistema; a escolha manual fica só neste navegador.
const CHAVE_TEMA = "provnoc-tema";
try {
  const salvo = localStorage.getItem(CHAVE_TEMA);
  if (salvo === "dark" || salvo === "light") document.documentElement.dataset.theme = salvo;
} catch (e) { /* armazenamento bloqueado: segue o sistema */ }
const temaEscuro = () => (document.documentElement.dataset.theme
  || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";

function trocarTema() {
  const novo = temaEscuro() ? "light" : "dark";
  document.documentElement.dataset.theme = novo;
  try { localStorage.setItem(CHAVE_TEMA, novo); } catch (e) { /* vale só nesta aba */ }
  desenhar(true);
}

const iniciais = nome => nome.split(/\s+/).filter(Boolean).slice(0, 2).map(p => p[0].toUpperCase()).join("") || "?";
const logo = () => h("span", { class: "logo" }, icone("rede"));

async function sair() {
  // logout no servidor: o token deixa de valer, mesmo se alguém tiver copiado o cookie
  try { await api("/auth/logout", { method: "POST" }); } catch (e) { /* já estava fora */ }
  state.user = null;
  location.hash = "#/";
  desenhar();
}

// telas que se atualizam sozinhas a cada 10 s (ver o setInterval no fim do arquivo)
const SEM_ATUALIZACAO = ["usuarios", "importar", "conta", "manutencoes", "clientes", "atendimento"];

// backup e Zabbix do .env são da plataforma inteira: só o provedor que a hospeda vê
const daPlataforma = () => Boolean(state.user && state.user.provedor && state.user.provedor.plataforma);

function shell(titulo, subtitulo, acoes, conteudo, ativo) {
  const operacao = [["dashboard", "Dashboard", "painel"], ["topologia", "Topologia", "rede"], ["mapa", "Mapa da rede", "mapa"],
                    ["incidentes", "Incidentes", "alerta"], ["clientes", "Clientes", "casa"],
                    ["atendimentos", state.user.role === "tecnico" ? "Fila de campo" : "Atendimentos", "fone"],
                    ["manutencoes", "Manutenções", "relogio"]];
  const admin = [];
  if (["noc", "gestor"].includes(state.user.role)) {
    admin.push(["importar", "Importar topologia", "importar"], ["coletores", "Coleta e coletores", "pulso"],
               ["notificacoes", "Notificações", "sino"], ["piloto", "Relatório do piloto", "check"]);
    if (daPlataforma()) admin.push(["backup", "Backup", "banco"]);
  }
  if (state.user.role === "gestor") admin.push(["usuarios", "Usuários e perfis", "pessoas"]);
  const link = ([id, nome, ic]) => h("a", { href: "#/" + id, class: "nav" + (id === ativo ? " on" : ""),
    "aria-current": id === ativo ? "page" : false }, icone(ic), nome);
  // o provedor de quem está logado: cada provedor só vê a própria rede
  const marca = () => h("a", { class: "marca", href: "#/dashboard" }, logo(),
    h("span", {}, h("span", { class: "brand" }, "ProvNOC"),
      h("span", { class: "brand-sub", title: "Provedor" }, state.user.provedor ? state.user.provedor.nome : "Gestão de rede para provedores")));
  const layout = h("div", { class: "layout" });
  const gaveta = aberta => {
    layout.classList.toggle("aberto", aberta);
    menuBtn.setAttribute("aria-expanded", String(aberta));
  };
  const menuBtn = h("button", { class: "btn icone", type: "button", "aria-label": "Abrir menu", "aria-expanded": "false",
    "aria-controls": "menu-lateral", onclick: () => gaveta(!layout.classList.contains("aberto")) }, icone("menu"));
  const escuro = temaEscuro();
  layout.append(
    h("div", { class: "barra-movel" }, menuBtn, marca()),
    h("div", { class: "fundo-gaveta", onclick: () => gaveta(false) }),
    h("aside", { class: "side", id: "menu-lateral", onkeydown: ev => { if (ev.key === "Escape") gaveta(false); } },
      marca(),
      h("nav", { "aria-label": "Menu principal" },
        h("span", { class: "nav-titulo" }, "Operação"), operacao.map(link),
        admin.length ? [h("span", { class: "nav-titulo" }, "Administração"), ...admin.map(link)] : null),
      h("div", { class: "me" },
        h("a", { class: "me-id" + (ativo === "conta" ? " on" : ""), href: "#/conta", title: "Minha conta: dados e troca de senha",
                 "aria-current": ativo === "conta" ? "page" : false },
          h("span", { class: "avatar", "aria-hidden": "true" }, iniciais(state.user.name)),
          h("div", { class: "me-txt" }, h("strong", {}, state.user.name), h("span", {}, "Perfil: " + PERFIL[state.user.role])),
          icone("chave", "ic me-chave")),
        h("div", { class: "me-acoes" },
          h("button", { class: "btn ghost icone", type: "button", onclick: trocarTema,
            "aria-label": escuro ? "Usar tema claro" : "Usar tema escuro", title: escuro ? "Tema claro" : "Tema escuro" },
            icone(escuro ? "sol" : "lua")),
          botao("Sair", sair, "ghost", "sair")))),
    h("main", { class: "main", id: "conteudo" },
      h("header", { class: "top" },
        h("div", { class: "top-texto" }, h("h1", {}, titulo), subtitulo ? h("p", { class: "muted" }, subtitulo) : null,
          SEM_ATUALIZACAO.includes(ativo) ? null
            : h("span", { class: "ao-vivo" }, "Atualizado às " + new Date().toLocaleTimeString("pt-BR") + " · a cada 10 s")),
        h("div", { class: "actions" }, acoes)),
      conteudo));
  return layout;
}

// ---------- telas ----------
// segunda etapa do login, para quem ativou a verificação em duas etapas
function etapaCodigo(desafio, nome) {
  const msgTexto = h("span", {});
  const msg = h("div", { class: "notice bad", role: "alert", hidden: true }, icone("erro"), msgTexto);
  const campo = h("input", { id: "codigo", name: "codigo", required: "", inputmode: "numeric", autocomplete: "one-time-code",
                             maxlength: "20", spellcheck: "false", autocapitalize: "none", placeholder: "000000",
                             class: "campo-codigo" });
  const confirmar = h("button", { class: "btn primary", type: "submit" }, "Confirmar");
  const form = h("form", { class: "card login-card", onsubmit: async ev => {
      ev.preventDefault();
      confirmar.disabled = true;
      confirmar.classList.add("ocupado");
      msg.hidden = true;
      try {
        await api("/auth/2fa", { method: "POST", json: { desafio, codigo: campo.value.trim() } });
        state.user = null;
        location.hash = "#/dashboard";
        desenhar();
      } catch (e) {
        msgTexto.textContent = e.message;
        msg.hidden = false;
        campo.value = "";
        campo.focus();
        if (/expirou/.test(e.message)) setTimeout(() => raiz.replaceChildren(telaLogin(e.message)), 1500);
      } finally { confirmar.disabled = false; confirmar.classList.remove("ocupado"); }
    } },
    h("div", { class: "marca-movel" }, logo(), h("span", { class: "brand" }, "ProvNOC")),
    h("div", {}, h("h1", {}, "Verificação em duas etapas"),
      h("p", { class: "muted" }, "Olá, " + nome + ". Digite o código de 6 dígitos que aparece agora no seu app autenticador.")),
    msg,
    h("label", { for: "codigo" }, "Código", campo),
    confirmar,
    botao("Voltar e entrar com outro usuário", () => raiz.replaceChildren(telaLogin()), "ghost"),
    h("p", { class: "dica-login" }, "Perdeu o celular? Use um dos códigos de recuperação (formato abcd-efgh) "
      + "ou peça ao gestor para remover a verificação da sua conta."));
  setTimeout(() => campo.focus());
  return form;
}

function telaLogin(erro = "") {
  const msgTexto = h("span", {}, erro);
  const msg = h("div", { class: "notice bad", role: "alert", hidden: !erro }, icone("erro"), msgTexto);
  const usuario = h("input", { id: "usuario", name: "username", autocomplete: "username", required: "",
                               autocapitalize: "none", spellcheck: "false" });
  const senha = h("input", { id: "senha", name: "password", type: "password", autocomplete: "current-password", required: "" });
  const entrar = h("button", { class: "btn primary", type: "submit" }, "Entrar");
  const mostrar = h("button", { class: "btn ghost", type: "button", "aria-controls": "senha", "aria-pressed": "false",
    onclick: () => {
      const ver = senha.type === "password";
      senha.type = ver ? "text" : "password";
      mostrar.textContent = ver ? "Ocultar" : "Mostrar";
      mostrar.setAttribute("aria-pressed", String(ver));
    } }, "Mostrar");
  const form = h("form", { class: "card login-card", onsubmit: async ev => {
      ev.preventDefault();
      entrar.disabled = true;
      msg.hidden = true;
      try {
        const r = await api("/auth/login", { method: "POST",
          body: new URLSearchParams({ username: usuario.value.trim(), password: senha.value }) });
        if (r.precisa_2fa) {   // senha certa; a sessão só abre com o código do app
          form.replaceWith(etapaCodigo(r.desafio, r.name));
          return;
        }
        state.user = null;   // o cookie de sessão já veio na resposta; /me confirma quem entrou
        location.hash = "#/dashboard";
        desenhar();
      } catch (e) {
        msgTexto.textContent = e.message;
        msg.hidden = false;
        senha.value = "";
        senha.focus();
      } finally { entrar.disabled = false; entrar.classList.remove("ocupado"); }
    } },
    h("div", { class: "marca-movel" }, logo(), h("span", { class: "brand" }, "ProvNOC")),
    h("div", {}, h("h1", {}, "Entrar"),
      h("p", { class: "muted" }, "Use o usuário e a senha cadastrados pelo gestor.")),
    msg,
    h("label", { for: "usuario" }, "Usuário", usuario),
    h("label", { for: "senha" }, "Senha", h("span", { class: "senha-campo" }, senha, mostrar)),
    entrar,
    h("p", { class: "dica-login" }, "Esqueceu a senha ou a conta foi bloqueada? Peça ao gestor para redefinir a senha."));
  form.addEventListener("submit", () => entrar.classList.add("ocupado"));
  const ponto = (ic, titulo, texto) => h("li", {}, icone(ic), h("div", {}, h("strong", {}, titulo), h("span", {}, texto)));
  return h("div", { class: "entrada" },
    h("section", { class: "entrada-marca", "aria-label": "Sobre o ProvNOC" },
      h("a", { class: "marca", href: "#/" }, logo(),
        h("span", {}, h("span", { class: "brand" }, "ProvNOC"), h("span", { class: "brand-sub" }, "Gestão de rede para provedores"))),
      h("div", {},
        h("h2", {}, "Da falha ao chamado em um único fluxo."),
        h("p", {}, "Monitoramento, topologia e chamados no mesmo lugar, para o NOC, o técnico de campo e o gestor."),
        h("ul", { class: "entrada-lista" },
          ponto("rede", "Causa raiz pela topologia", "Uma queda vira um chamado, não uma enxurrada de alertas dos equipamentos abaixo."),
          ponto("pessoas", "Impacto em clientes", "Clientes afetados e prioridade calculados pelo ramo que caiu."),
          ponto("pulso", "Coleta por ICMP e SNMP", "Na própria plataforma ou por um coletor dentro da rede do provedor."))),
      h("p", { class: "entrada-rodape" }, "Acesso restrito. Tentativas de login são registradas.")),
    h("div", { class: "entrada-form" }, form));
}

function telaErro(msg) {
  return h("div", { class: "center" }, h("div", { class: "card login-card" },
    vazio("erro", "Não foi possível carregar", msg),
    botao("Tentar de novo", desenhar, "primary", "restaurar"), botao("Sair", sair, "ghost", "sair")));
}

function barra(rotulo, pct, cor) {
  const preench = h("i", { class: "preench " + cor });
  preench.style.width = pct + "%";   // por CSSOM: a política de segurança bloqueia style inline
  return h("div", { class: "barra" }, h("span", {}, rotulo),
    h("div", { class: "trilho" }, preench));
}

async function telaDashboard() {
  const pode = ["noc", "gestor"].includes(state.user.role);
  const [topo, incs, met, cols, acessoRes] = await Promise.all([api("/topology"), api("/incidents"),
    pode ? api("/metrics/correlation") : Promise.resolve(null),
    pode ? api("/collectors").catch(() => []) : Promise.resolve([]),
    api("/acesso/resumo").catch(() => null)]);
  const semSinal = cols.filter(c => c.situacao === "sem_sinal");
  const avisoColeta = semSinal.length ? h("div", { class: "notice warn", role: "status" }, icone("alerta"),
    h("span", {}, h("strong", {}, semSinal.length === 1 ? "Coletor sem sinal: " : semSinal.length + " coletores sem sinal: "),
      semSinal.map(c => c.nome + " (último lote " + atras(c.ultimo_sinal) + ")").join(", ")
      + ". É falha na coleta, e não na rede: os equipamentos medidos por ele podem estar desatualizados. ",
      h("a", { href: "#/coletores" }, "Ver coletores"))) : null;
  const orfaos = topo.filter(n => n.orfao);
  const avisoOrfaos = pode && orfaos.length ? h("div", { class: "notice warn", role: "status" }, icone("alerta"),
    h("span", {}, h("strong", {}, orfaos.length === 1 ? "Equipamento sem pai cadastrado: " : orfaos.length + " equipamentos sem pai cadastrado: "),
      orfaos.slice(0, 10).map(n => n.name).join(", ") + (orfaos.length > 10 ? "…" : "")
      + (orfaos.length === 1 ? ". Uma queda nele abre chamado como se ele fosse a raiz da rede"
        : ". Uma queda neles abre chamado como se fossem a raiz da rede") + ", e o impacto pode estar errado. ",
      h("a", { href: "#/importar" }, "Corrigir em Importar topologia"))) : null;
  const ativos = incs.filter(i => ATIVOS.includes(i.status));
  const total = topo.length;
  const online = topo.filter(n => n.status === "up").length;
  const suprimidos = topo.filter(n => n.role === "suprimido").length;
  const base = (topo.find(n => n.parent === null) || {}).clients_total || 0;
  const afetados = ativos.reduce((s, i) => s + i.clients, 0);
  const pct = base ? Math.round(afetados * 100 / base) : 0;
  const kpi = (rotulo, valor, cor, ic, detalhe) => h("div", { class: "card kpi " + cor },
    h("span", {}, rotulo), h("span", { class: "kpi-ic" }, icone(ic)), h("strong", {}, valor),
    detalhe ? h("small", {}, detalhe) : null);
  const recentes = incs.slice().sort((a, b) => b.id - a.id).slice(0, 8);
  const lista = recentes.length
    ? h("div", { class: "tabela-caixa" }, tabelaIncidentes(recentes))
    : vazio("ok", "Nenhum incidente registrado", "A rede está operando normalmente.", "ok");
  const comparativo = met && met.alertas_em_incidentes > 0 ? h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("camadas"), "Com e sem correlação")),
    h("p", { class: "muted" }, "Alertas que o NOC teria de tratar, contados como mudanças de estado para “fora do ar”."),
    barra("Sem correlação: " + met.alertas_em_incidentes + " alertas", 100, "bad"),
    barra("Com correlação: " + met.incidentes + " incidente(s)",
      Math.max(2, 100 * met.incidentes / met.alertas_em_incidentes), "ok"),
    h("p", { class: "destaque-num" }, h("strong", {}, met.reducao_percentual.toLocaleString("pt-BR") + "%"),
      "a menos no volume a tratar")) : null;
  return shell("Visão geral da rede", total + " equipamentos monitorados", [], [
    avisoColeta,
    avisoOrfaos,
    h("div", { class: "grid kpis" },
      kpi("Equipamentos online", online + " / " + total, online === total ? "ok" : "warn", "servidor",
        online === total ? "Todos respondendo" : (total - online) + " sem resposta"),
      kpi("Incidentes ativos", ativos.length, ativos.length ? "bad" : "ok", "alerta",
        ativos.length ? "Um por causa raiz" : "Nenhum chamado aberto"),
      kpi("Clientes afetados", afetados + " de " + base, afetados ? "bad" : "ok", "pessoas", pct + "% da base"),
      kpi("Dependentes suprimidos", suprimidos, suprimidos ? "warn" : "ok", "camadas",
        suprimidos ? "Alertas evitados pela correlação" : "Nenhum alerta suprimido")),
    comparativo,
    cardAcesso(acessoRes),
    h("div", { class: "card" },
      h("div", { class: "card-cab" }, h("h3", {}, "Incidentes recentes"),
        recentes.length ? h("a", { href: "#/incidentes" }, "Ver todos", icone("seta")) : null),
      lista),
  ], "dashboard");
}

const IF_ROTULO = { 2: "interface caída", 3: "interface em teste", 5: "interface dormente",
                    6: "interface ausente", 7: "camada inferior caída" };

// ---------- diagrama da topologia ----------
// Árvore da esquerda para a direita: cada nível é uma coluna, as folhas ficam em linhas e o
// pai fica na altura média dos filhos. Zoom e arrastar mexem no viewBox (fica em state.topoVista).
const NO_L = 172, NO_A = 48, COLUNA = 236, LINHA = 60, MARGEM = 24;

function corDoNo(n) {
  if (n.role === "causa_raiz") return "bad";
  if (n.role === "suprimido") return "warn";
  if (n.status === "up" && n.fail_streak > 0) return "susp";
  if (n.status === "unknown") return "mute";
  return "ok";
}

function layoutTopologia(topo, recolhidos) {
  const filhos = {};
  topo.forEach(n => { (filhos[n.parent ?? ""] ||= []).push(n); });
  Object.values(filhos).forEach(l => l.sort((a, b) => a.name.localeCompare(b.name, "pt-BR", { numeric: true })));
  const pos = {};
  let linha = 0, profMax = 0;
  const colocar = (n, prof) => {
    profMax = Math.max(profMax, prof);
    const kids = recolhidos.has(n.name) ? [] : (filhos[n.name] || []);
    if (!kids.length) { pos[n.name] = { x: prof * COLUNA, y: linha++ * LINHA, n }; return; }
    kids.forEach(k => colocar(k, prof + 1));
    const ys = kids.map(k => pos[k.name].y);
    pos[n.name] = { x: prof * COLUNA, y: (Math.min(...ys) + Math.max(...ys)) / 2, n };
  };
  (filhos[""] || []).forEach(r => { colocar(r, 0); linha += 0.4; });   // árvores soltas (órfãos) ficam abaixo
  const contar = nome => (filhos[nome] || []).reduce((s, k) => s + 1 + contar(k.name), 0);
  return { pos, filhos, contar, largura: profMax * COLUNA + NO_L + MARGEM * 2 + 24,
           altura: Math.max(1, linha) * LINHA - (LINHA - NO_A) + MARGEM * 2 };
}

function noDoDiagrama(p, info) {
  const n = p.n, cor = corDoNo(n);
  const onus = info.onus[n.name];
  const marcas = [];
  if (n.role === "causa_raiz") marcas.push(["causa raiz", "bad"]);
  else if (n.role === "suprimido") marcas.push(["suprimido", "warn"]);
  else if (n.status === "up" && n.fail_streak > 0) marcas.push(["falha " + n.fail_streak + "/" + n.down_after, "susp"]);
  if (n.if_status != null && n.if_status !== 1) marcas.push([IF_ROTULO[n.if_status] || "interface " + n.if_status, "warn"]);
  if (n.manutencao) marcas.push(["manutenção", "info"]);
  if (n.orfao) marcas.push(["sem pai", "warn"]);
  if (onus && onus.offline && n.status !== "down") marcas.push([onus.offline + " ONU fora", "bad"]);
  const nome = n.name.length > 20 ? n.name.slice(0, 19) + "…" : n.name;
  const sub = (TIPOS[n.type] || n.type) + " · " + n.clients_total + " cl."
    + (n.rtt_ms != null ? " · " + n.rtt_ms.toFixed(0) + " ms" : "");
  const dica = [n.name + " (" + (TIPOS[n.type] || n.type) + ")", "Estado: " + (ESTADO_EQ[n.status] || n.status),
    n.clients_total + " clientes no ramo", onus ? onus.online + " ONUs online, " + onus.offline + " offline" : null,
    n.reserva ? "Pai reserva: " + n.reserva : null, ...marcas.map(m => m[0])].filter(Boolean).join("\n");
  const g = svg("a", { href: ligacao(n.name), class: "no-topo " + cor + (info.destaque === n.name ? " destaque" : ""),
                       "aria-label": dica.replace(/\n/g, ". "), transform: "translate(" + (p.x + MARGEM) + " " + (p.y + MARGEM) + ")" },
    svg("title", {}, dica),
    svg("rect", { width: NO_L, height: NO_A, rx: 9, class: "nd" }),
    svg("rect", { width: 5, height: NO_A - 12, x: 0, y: 6, rx: 2, class: "faixa-estado" }),
    svg("text", { x: 14, y: 20, class: "nd-nome" }, nome),
    svg("text", { x: 14, y: 37, class: "nd-sub" }, sub));
  if (marcas.length) {
    const [texto, c] = marcas[0];
    const larg = texto.length * 6.1 + 12;
    g.append(svg("rect", { x: NO_L - larg - 6, y: -9, width: larg, height: 17, rx: 8.5, class: "nd-marca " + c }),
      svg("text", { x: NO_L - larg / 2 - 6, y: 3.5, "text-anchor": "middle", class: "nd-marca-tx " + c }, texto));
  }
  return g;
}

function diagramaTopologia(topo, info) {
  const recolhidos = state.recolhidos ||= new Set();
  const L = layoutTopologia(topo, recolhidos);
  const linhas = [], nos = [], botoes = [];
  const meio = p => [p.x + MARGEM, p.y + MARGEM + NO_A / 2];
  for (const p of Object.values(L.pos)) {
    const pai = p.n.parent && L.pos[p.n.parent];
    if (pai) {
      const [x1, y1] = [pai.x + MARGEM + NO_L, pai.y + MARGEM + NO_A / 2], [x2, y2] = meio(p);
      const c = (x1 + x2) / 2;
      linhas.push(svg("path", { d: `M${x1} ${y1} C${c} ${y1} ${c} ${y2} ${x2} ${y2}`,
        class: "lig " + (p.n.status === "down" ? "fora" : "") }));
    }
    const reserva = p.n.reserva && L.pos[p.n.reserva];
    if (reserva) {
      const [x1, y1] = [reserva.x + MARGEM + NO_L, reserva.y + MARGEM + NO_A / 2], [x2, y2] = meio(p);
      linhas.push(svg("path", { d: `M${x1} ${y1} C${x1 + 60} ${y1} ${x2 - 60} ${y2} ${x2} ${y2 + 8}`, class: "lig reserva" },
        svg("title", {}, "Pai reserva de " + p.n.name + ": " + p.n.reserva)));
    }
    nos.push(noDoDiagrama(p, info));
    const total = L.contar(p.n.name);
    if (total) {
      const fechado = recolhidos.has(p.n.name);
      const [bx, by] = [p.x + MARGEM + NO_L, p.y + MARGEM + NO_A / 2];
      botoes.push(svg("g", { class: "recolher", role: "button", tabindex: "0",
          "aria-label": (fechado ? "Mostrar os " + total + " equipamentos abaixo de " : "Recolher o ramo de ") + p.n.name,
          onclick: () => alternarRamo(p.n.name), onkeydown: ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); alternarRamo(p.n.name); } } },
        svg("title", {}, fechado ? "Mostrar " + total + " abaixo" : "Recolher o ramo"),
        svg("circle", { cx: bx, cy: by, r: fechado ? 12 : 8 }),
        svg("text", { x: bx, y: by + 4, "text-anchor": "middle" }, fechado ? "+" + total : "−")));
    }
  }
  const largura = L.largura, altura = L.altura;
  const v = state.topoVista && state.topoVista.chave === largura + "x" + altura ? state.topoVista
    : (state.topoVista = { chave: largura + "x" + altura, x: 0, y: 0, w: largura, h: altura });
  const tela = svg("svg", { class: "topo-svg", viewBox: [v.x, v.y, v.w, v.h].join(" "), preserveAspectRatio: "xMidYMin meet",
                            role: "group", "aria-label": "Diagrama da topologia: " + topo.length + " equipamentos" },
    svg("g", {}, linhas), svg("g", {}, nos), svg("g", {}, botoes));
  ligarZoom(tela, { largura, altura });
  const zoom = f => () => { const t = tela, vv = state.topoVista;
    const cx = vv.x + vv.w / 2, cy = vv.y + vv.h / 2;
    vv.w = Math.min(largura * 1.5, Math.max(200, vv.w * f)); vv.h = Math.min(altura * 1.5, Math.max(120, vv.h * f));
    vv.x = cx - vv.w / 2; vv.y = cy - vv.h / 2; t.setAttribute("viewBox", [vv.x, vv.y, vv.w, vv.h].join(" ")); };
  const ajustar = () => { Object.assign(state.topoVista, { x: 0, y: 0, w: largura, h: altura });
    tela.setAttribute("viewBox", [0, 0, largura, altura].join(" ")); };
  return h("div", { class: "topo-tela" }, tela,
    h("div", { class: "topo-zoom", role: "group", "aria-label": "Zoom do diagrama" },
      h("button", { type: "button", class: "btn icone", "aria-label": "Aproximar", title: "Aproximar", onclick: zoom(0.8) }, icone("mais")),
      h("button", { type: "button", class: "btn icone", "aria-label": "Afastar", title: "Afastar", onclick: zoom(1.25) }, h("span", { "aria-hidden": "true" }, "−")),
      h("button", { type: "button", class: "btn icone", "aria-label": "Ajustar à tela", title: "Ajustar à tela", onclick: ajustar }, icone("restaurar"))),
    h("p", { class: "topo-dica" }, "Arraste para mover · Ctrl + roda do mouse para zoom · clique no nome para os detalhes"));
}

function alternarRamo(nome) {
  const r = state.recolhidos ||= new Set();
  r.has(nome) ? r.delete(nome) : r.add(nome);
  state.topoVista = null;
  desenhar(true);
}

// arrastar para mover; Ctrl + roda para zoom em volta do ponteiro
function ligarZoom(tela, limites) {
  let inicio = null, moveu = false;
  const escala = () => { const v = state.topoVista, r = tela.getBoundingClientRect();
    return Math.max(v.w / Math.max(1, r.width), v.h / Math.max(1, r.height)); };
  const aplicar = () => { const v = state.topoVista; tela.setAttribute("viewBox", [v.x, v.y, v.w, v.h].join(" ")); };
  tela.addEventListener("pointerdown", ev => {
    if (ev.button !== 0 || ev.target.closest(".recolher")) return;
    inicio = { x: ev.clientX, y: ev.clientY, vx: state.topoVista.x, vy: state.topoVista.y, k: escala() };
    moveu = false;
  });
  tela.addEventListener("pointermove", ev => {
    if (!inicio) return;
    const dx = ev.clientX - inicio.x, dy = ev.clientY - inicio.y;
    if (!moveu && Math.hypot(dx, dy) < 4) return;
    if (!moveu) { moveu = true; state.arrastando = true; tela.setPointerCapture(ev.pointerId); tela.classList.add("arrastando"); }
    state.topoVista.x = inicio.vx - dx * inicio.k;
    state.topoVista.y = inicio.vy - dy * inicio.k;
    aplicar();
  });
  const soltar = () => { inicio = null; state.arrastando = false; tela.classList.remove("arrastando"); };
  tela.addEventListener("pointerup", soltar);
  tela.addEventListener("pointercancel", soltar);
  // depois de arrastar, o clique que vem junto não abre o equipamento
  tela.addEventListener("click", ev => { if (moveu) { ev.preventDefault(); ev.stopPropagation(); moveu = false; } }, true);
  tela.addEventListener("wheel", ev => {
    if (!ev.ctrlKey) return;
    ev.preventDefault();
    const v = state.topoVista, r = tela.getBoundingClientRect(), k = escala();
    const px = v.x + (ev.clientX - r.left) * k, py = v.y + (ev.clientY - r.top) * k;
    const f = ev.deltaY > 0 ? 1.15 : 1 / 1.15;
    const w = Math.min(limites.largura * 1.5, Math.max(200, v.w * f)), hh = Math.min(limites.altura * 1.5, Math.max(120, v.h * f));
    v.x = px - (px - v.x) * (w / v.w); v.y = py - (py - v.y) * (hh / v.h); v.w = w; v.h = hh;
    aplicar();
  }, { passive: false });
}

async function simular(caminho, descricao) {
  try {
    await api(caminho, { method: "POST" });
    toast(descricao, "ok");
  } catch (e) {
    toast(e.message === "Not Found" ? "Simulação desativada neste ambiente" : e.message);
  }
  desenhar();
}

async function telaTopologia() {
  const [topo, acessoRes] = await Promise.all([api("/topology"), api("/acesso/resumo").catch(() => null)]);
  const nomes = topo.map(n => n.name).sort((a, b) => a.localeCompare(b, "pt-BR", { numeric: true }));
  if (!nomes.includes(state.alvo)) state.alvo = nomes[0];
  const onus = {};
  if (acessoRes) for (const p of [...acessoRes.portas, ...acessoRes.ctos]) onus[p.ponto] = p;
  const acoes = [];
  if (state.user.role === "noc") {
    const alvo = () => encodeURIComponent(state.alvo);
    acoes.push(h("div", { class: "simulacao", role: "group", "aria-label": "Simulação de falhas" },
      h("span", { class: "rotulo" }, "Simulação"),
      h("select", { "aria-label": "Equipamento", onchange: ev => { state.alvo = ev.target.value; } },
        nomes.map(nm => h("option", { value: nm, selected: nm === state.alvo }, nm))),
      botao("Injetar falha", () => simular("/simulate/falha/" + alvo(),
        "Falha injetada em " + state.alvo + ". Avance os ciclos."), "danger", "raio"),
      botao("Avançar ciclo", () => simular("/simulate/ciclo", "Ciclo avançado"), "primary", "avancar"),
      botao("Reparar falha", () => simular("/simulate/reparar/" + alvo(),
        "Falha reparada em " + state.alvo + ". Avance os ciclos."), "ghost", "reparar"),
      botao("Restaurar tudo", () => simular("/simulate/restaurar", "Todos os equipamentos restaurados"), "ghost", "restaurar")));
  }
  const algum = topo.some(n => n.status === "down");
  const confirmando = topo.some(n => n.status === "up" && n.fail_streak > 0);
  const subtitulo = algum ? "Há equipamentos fora do ar"
    : confirmando ? "Falha em confirmação: avance os ciclos de coleta"
    : "Operação normal: todos os equipamentos online";
  const pais = new Set(topo.map(n => n.parent).filter(Boolean));
  const folhasDe = nome => topo.filter(n => n.parent === nome).every(k => !pais.has(k.name));
  const localizar = h("form", { class: "topo-busca", role: "search", onsubmit: ev => {
      ev.preventDefault();
      const nome = ev.target.querySelector("#topo-busca").value.trim();
      const achado = topo.find(n => n.name.toLowerCase() === nome.toLowerCase())
        || topo.find(n => n.name.toLowerCase().includes(nome.toLowerCase()));
      if (!nome || !achado) { toast("Nenhum equipamento com esse nome."); return; }
      // abre os ramos acima dele e centraliza
      const porNome = Object.fromEntries(topo.map(n => [n.name, n]));
      for (let p = achado.parent; p; p = porNome[p] && porNome[p].parent) (state.recolhidos ||= new Set()).delete(p);
      state.destaque = achado.name;
      state.topoVista = null;
      state.centralizar = achado.name;
      desenhar(true);
    } },
    h("input", { id: "topo-busca", list: "topo-nomes", placeholder: "Localizar equipamento", "aria-label": "Localizar equipamento",
                 value: state.destaque || "" }),
    h("datalist", { id: "topo-nomes" }, nomes.map(n => h("option", { value: n }))),
    h("button", { class: "btn", type: "submit" }, icone("buscar"), "Localizar"));
  const ramos = h("div", { class: "chips" },
    botao("Recolher as CTOs", () => {
      state.recolhidos = new Set(topo.filter(n => pais.has(n.name) && folhasDe(n.name)).map(n => n.name));
      state.topoVista = null; desenhar(true);
    }, "ghost", "camadas"),
    botao("Expandir tudo", () => { state.recolhidos = new Set(); state.topoVista = null; desenhar(true); }, "ghost", "rede"));
  const diagrama = topo.length ? diagramaTopologia(topo, { onus, destaque: state.destaque }) : null;
  if (diagrama && state.centralizar) {
    const alvoNo = state.centralizar;
    state.centralizar = null;
    requestAnimationFrame(() => {
      const el = [...diagrama.querySelectorAll(".no-topo")].find(a => a.getAttribute("href") === ligacao(alvoNo));
      if (!el) return;
      const m = /translate\(([-\d.]+) ([-\d.]+)\)/.exec(el.getAttribute("transform"));
      const v = state.topoVista, w = Math.min(v.w, 900), hh = v.h * (w / v.w);
      Object.assign(v, { x: Number(m[1]) + NO_L / 2 - w / 2, y: Number(m[2]) + NO_A / 2 - hh / 2, w, h: hh });
      diagrama.querySelector("svg").setAttribute("viewBox", [v.x, v.y, v.w, v.h].join(" "));
      el.focus();
    });
  }
  return shell("Topologia da rede", subtitulo, acoes, [
      h("div", { class: "card topo-card" },
        h("div", { class: "card-cab" },
          h("div", { class: "legenda" },
            h("span", {}, h("i", { class: "ponto ok" }), "Online"),
            h("span", {}, h("i", { class: "ponto susp" }), "Falha em confirmação (n/3)"),
            h("span", {}, h("i", { class: "ponto bad" }), "Fora do ar (causa raiz)"),
            h("span", {}, h("i", { class: "ponto warn" }), "Suprimido (pai fora do ar)"),
            h("span", {}, h("i", { class: "traco-reserva" }), "Pai reserva")),
          h("span", { class: "muted" }, topo.length + " equipamentos")),
        h("div", { class: "topo-barra" }, localizar, ramos),
        diagrama || vazio("rede", "Nenhum equipamento cadastrado",
          "Cadastre a rede em Importar topologia (CSV ou Zabbix) para vê-la aqui.")),
    ], "topologia");
}

// chamado que voltou a cair logo depois de resolvido; "oscilando" vem da API
const oscilacaoChip = (n, oscilando) => !n ? null : oscilando ? chip("Oscilando (" + n + " reaberturas)", "warn")
  : chip(n + " reabertura(s)", "mute");

function tabelaIncidentes(lista) {
  return h("table", { class: "tabela cartoes" },
    h("thead", {}, h("tr", {}, ["Código", "Causa raiz", "Prioridade", "Clientes", "Suprimidos", "Status", "Atribuído a"]
      .map(t => h("th", { class: ["Clientes", "Suprimidos"].includes(t) ? "num" : false }, t)))),
    h("tbody", {}, lista.map(i => h("tr", { class: "clicavel", onclick: () => { location.hash = "#/incidente/" + i.id; } },
      celula("Código", h("a", { href: "#/incidente/" + i.id }, i.code)),
      celula("Causa raiz", h("span", { class: "chips" }, h("strong", {}, i.root),
        i.tipo === "interface" ? chip("Interface caída", "warn") : null, oscilacaoChip(i.reaberturas, i.oscilando))),
      celula("Prioridade", prioridadeChip(i.priority)),
      Object.assign(celula("Clientes", i.clients), { className: "num" }),
      Object.assign(celula("Suprimidos", i.suppressed_count), { className: "num" }),
      celula("Status", statusChip(i.status)), celula("Atribuído a", i.assigned_to)))));
}

async function telaIncidentes() {
  const todos = await api("/incidents");
  const f = state.filtro;
  const lista = todos
    .filter(i => f === "ativos" ? ATIVOS.includes(i.status)
      : f === "resolvidos" ? ["resolved", "closed", "merged"].includes(i.status) : true)
    .sort((a, b) => b.id - a.id);
  const seletor = h("select", { "aria-label": "Filtro", onchange: ev => { state.filtro = ev.target.value; desenhar(); } },
    [["todos", "Todos"], ["ativos", "Ativos"], ["resolvidos", "Resolvidos"]]
      .map(([v, t]) => h("option", { value: v, selected: v === f }, t)));
  const conta = s => todos.filter(i => (s === "ativos" ? ATIVOS.includes(i.status)
    : ["resolved", "closed", "merged"].includes(i.status))).length;
  return shell("Incidentes", "Um incidente por causa raiz; prioridade calculada pelo impacto", [seletor],
    h("div", { class: "card" },
      h("div", { class: "card-cab" }, h("h3", {}, lista.length + " incidente(s)"),
        h("div", { class: "chips" }, chip(conta("ativos") + " ativos", conta("ativos") ? "bad" : "ok"),
          chip(conta("resolvidos") + " resolvidos", "mute"))),
      lista.length ? h("div", { class: "tabela-caixa" }, tabelaIncidentes(lista))
        : vazio(f === "ativos" ? "ok" : "alerta", "Nenhum incidente neste filtro",
          f === "ativos" ? "Não há chamados abertos agora." : "Troque o filtro para ver outros incidentes.",
          f === "ativos" ? "ok" : "")),
    "incidentes");
}

async function alterarChamado(id, corpo) {
  try {
    await api("/incidents/" + id, { method: "PATCH", json: corpo });
    toast("Chamado atualizado.", "ok");
  } catch (e) { toast(e.message); }
  desenhar();
}

function painelAcoes(d) {
  const papel = state.user.role;
  const botoes = [];
  if (["noc", "tecnico"].includes(papel)) {
    for (const s of TRANSICOES[d.status] || []) {
      botoes.push(botao(ROTULO_ACAO[s], () => alterarChamado(d.id, { status: s }), "primary",
        s === "resolved" ? "check" : s === "closed" ? "arquivo" : s === "waiting" ? "relogio" : "seta"));
    }
  }
  if (["noc", "gestor"].includes(papel) && ATIVOS.includes(d.status)) {
    for (const a of ["NOC", "Técnico de campo"]) {
      if (a !== d.assigned_to) botoes.push(botao("Atribuir a " + a, () => alterarChamado(d.id, { assigned_to: a }), "ghost", "pessoas"));
    }
  }
  return h("div", { class: "card" }, h("h3", {}, "Ações"),
    botoes.length ? h("div", { class: "chips" }, botoes)
      : h("p", { class: "muted" }, "Sem ações disponíveis para o seu perfil neste estado."));
}

async function telaIncidente(id) {
  try {
    if (!/^\d+$/.test(id || "")) throw new Error("Incidente inválido");
    const d = await api("/incidents/" + id);
    const afetadas = d.affected.length;
    const vinculados = await cardAtendimentosDoIncidente(d);
    return shell(d.code + " · " + d.root.name,
      d.merged_into ? "Unido ao " + d.merged_into : "Aberto em " + quando(d.opened_at),
      [h("a", { class: "btn", href: "#/incidentes" }, icone("voltar"), "Incidentes")], [
        h("div", { class: "chips" }, statusChip(d.status), prioridadeChip(d.priority),
          chip(d.clients + " clientes afetados", d.clients && ATIVOS.includes(d.status) ? "bad" : "mute"),
          chip("Atribuído a " + d.assigned_to, "info"), oscilacaoChip(d.reaberturas, d.oscilando),
          d.tipo === "interface" ? chip("Interface caída, equipamento no ar", "warn") : null),
        d.tipo === "interface" && ATIVOS.includes(d.status) ? h("div", { class: "notice warn" }, icone("alerta"), h("span", {},
          d.root.name + " responde ao ICMP ou ao SNMP, mas a interface monitorada está fora do ar. Os clientes atrás dela "
          + "estão sem serviço; confira a porta, o módulo óptico ou o enlace.")) : null,
        d.causa_provavel ? h("div", { class: "notice " + (/energia/.test(d.causa_provavel) ? "warn" : "info") }, icone("pulso"),
          h("span", {}, h("strong", {}, "O que as ONUs contam: "), d.causa_provavel + ".")) : null,
        d.oscilando ? h("div", { class: "notice warn" }, icone("alerta"), h("span", {},
          "Equipamento oscilando: caiu de novo " + d.reaberturas + " vezes logo depois de voltar. O mesmo chamado é "
          + "reaberto a cada queda, sem novos avisos por Telegram ou e-mail. Confira o enlace, a energia ou a porta.")) : null,
        h("div", { class: "grid cols" },
          h("div", { class: "card" }, h("h3", {}, "Causa raiz"),
            h("dl", { class: "info" },
              h("dt", {}, "Equipamento"), h("dd", {}, h("a", { href: ligacao(d.root.name) }, d.root.name)),
              h("dt", {}, "Tipo"), h("dd", {}, TIPOS[d.root.type] || d.root.type),
              h("dt", {}, "Pai"), h("dd", {}, d.root.parent
                ? d.root.parent + " (" + (ESTADO_EQ[d.root.parent_status] || "—") + ")"
                : d.root.orfao ? chip("Sem pai cadastrado (órfão): confira a topologia", "warn") : "sem pai (raiz da rede)"))),
          h("div", { class: "card" }, h("h3", {}, "Impacto"),
            h("dl", { class: "info" },
              h("dt", {}, "Status"), h("dd", {}, statusChip(d.status)),
              h("dt", {}, "Prioridade"), h("dd", {}, prioridadeChip(d.priority)),
              h("dt", {}, "Clientes"), h("dd", {}, d.clients),
              h("dt", {}, "Equipamentos"), h("dd", {}, afetadas ? afetadas + " afetados" : "—"),
              h("dt", {}, "Atribuído a"), h("dd", {}, d.assigned_to),
              h("dt", {}, "Resolvido em"), h("dd", {}, quando(d.resolved_at))))),
        h("div", { class: "card" }, h("h3", {}, "Alertas suprimidos (" + d.suppressed.length + ")"),
          h("div", { class: "chips" }, d.suppressed.length ? d.suppressed.map(s => chip(s, "warn"))
            : h("p", { class: "muted" }, "Nenhum dependente suprimido."))),
        painelAcoes(d),
        cardAvaliacao(d),
        vinculados,
        h("div", { class: "card" }, h("h3", {}, "Linha do tempo"),
          h("ol", { class: "linha" }, d.timeline.map(e => h("li", {},
            h("time", {}, quando(e.at) + " · " + e.author), h("span", {}, e.description))))),
      ], "incidentes");
  } catch (e) {
    if (!state.user) throw e;
    return shell("Incidente", "", [], h("div", { class: "card" },
      vazio("erro", "Não foi possível abrir o incidente", e.message),
      h("div", { class: "chips" }, h("a", { class: "btn", href: "#/incidentes" }, icone("voltar"), "Voltar para a lista"))),
      "incidentes");
  }
}

async function editarUsuario(id, corpo) {
  try { await api("/users/" + id, { method: "PATCH", json: corpo }); toast("Usuário atualizado.", "ok"); }
  catch (e) { toast(e.message); }
  desenhar();
}

// campo de senha com botão Mostrar/Ocultar
function campoSenha(id, autocomplete) {
  const entrada = h("input", { id, type: "password", required: "", maxlength: "128", autocomplete });
  const mostrar = h("button", { class: "btn ghost", type: "button", "aria-controls": id, "aria-pressed": "false",
    onclick: () => {
      const ver = entrada.type === "password";
      entrada.type = ver ? "text" : "password";
      mostrar.textContent = ver ? "Ocultar" : "Mostrar";
      mostrar.setAttribute("aria-pressed", String(ver));
    } }, "Mostrar");
  return { entrada, caixa: h("span", { class: "senha-campo" }, entrada, mostrar) };
}

// recuperação de acesso: o gestor define uma senha nova para outra pessoa
function painelRedefinir(alvo) {
  const nova = campoSenha("r-senha", "new-password");
  nova.entrada.minLength = 12;
  const form = h("form", { class: "card form destaque-card", onsubmit: async ev => {
      ev.preventDefault();
      const enviar = ev.target.querySelector("[type=submit]");
      enviar.disabled = true;
      enviar.classList.add("ocupado");
      try {
        await api("/users/" + alvo.id + "/senha", { method: "POST", json: { senha_nova: nova.entrada.value } });
        state.redefinir = null;
        toast("Senha de " + alvo.username + " redefinida. As sessões abertas dessa pessoa foram encerradas.", "ok");
        await desenhar();
      } catch (e) {
        toast(e.message);
        enviar.disabled = false;
        enviar.classList.remove("ocupado");
      }
    } },
    h("div", { class: "form-cab" }, h("h3", {}, icone("chave"), "Redefinir a senha de " + alvo.name + " (" + alvo.username + ")"),
      h("p", { class: "muted" }, "Use quando a pessoa esqueceu a senha ou a conta foi bloqueada. A conta é desbloqueada, "
        + "as sessões abertas dela são encerradas e a ação fica no log de auditoria. Passe a senha à pessoa por um canal seguro "
        + "e peça que ela troque em Minha conta.")),
    h("label", { for: "r-senha" }, "Nova senha", nova.caixa,
      h("span", { class: "dica" }, "Mínimo de 12 caracteres, sem o nome de usuário")),
    h("div", { class: "form-fim" },
      botao("Cancelar", () => { state.redefinir = null; desenhar(true); }, "ghost"),
      h("button", { class: "btn primary", type: "submit" }, icone("chave"), "Redefinir senha")));
  setTimeout(() => nova.entrada.focus());
  return form;
}

async function telaConta() {
  const u = state.user;
  const atual = campoSenha("s-atual", "current-password");
  const nova = campoSenha("s-nova", "new-password");
  const repete = campoSenha("s-repete", "new-password");
  nova.entrada.minLength = 12;
  repete.entrada.minLength = 12;
  const erro = h("div", { class: "notice bad form-cab", role: "alert", hidden: true });
  const conferir = () => repete.entrada.setCustomValidity(
    repete.entrada.value && repete.entrada.value !== nova.entrada.value ? "As duas senhas novas não são iguais" : "");
  nova.entrada.addEventListener("input", conferir);
  repete.entrada.addEventListener("input", conferir);
  const form = h("form", { class: "card form", onsubmit: async ev => {
      ev.preventDefault();
      conferir();
      if (!ev.target.reportValidity()) return;
      const enviar = ev.target.querySelector("[type=submit]");
      enviar.disabled = true;
      enviar.classList.add("ocupado");
      erro.hidden = true;
      try {
        await api("/me/senha", { method: "POST", json: { senha_atual: atual.entrada.value, senha_nova: nova.entrada.value } });
        ev.target.reset();
        toast("Senha alterada. As outras sessões abertas com a sua conta foram encerradas.", "ok");
      } catch (e) {
        erro.replaceChildren(icone("erro"), h("span", {}, e.message));
        erro.hidden = false;
        if (e.status === 400) { atual.entrada.value = ""; atual.entrada.focus(); }
      } finally { enviar.disabled = false; enviar.classList.remove("ocupado"); }
    } },
    h("div", { class: "form-cab" }, h("h3", {}, icone("chave"), "Trocar senha"),
      h("p", { class: "muted" }, "Pedimos a senha atual para que ninguém troque a sua senha usando um navegador que ficou aberto. "
        + "Ao trocar, as outras sessões abertas com a sua conta são encerradas; esta continua.")),
    erro,
    h("label", { for: "s-atual" }, "Senha atual", atual.caixa),
    h("label", { for: "s-nova" }, "Nova senha", nova.caixa, h("span", { class: "dica" }, "Mínimo de 12 caracteres, sem o seu nome de usuário")),
    h("label", { for: "s-repete" }, "Repita a nova senha", repete.caixa),
    h("div", { class: "form-fim" }, h("button", { class: "btn primary", type: "submit" }, icone("check"), "Trocar senha")));
  const info = linhas => h("dl", { class: "info" }, linhas.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
  return shell("Minha conta", "Seus dados de acesso", [], [
    h("div", { class: "card" }, h("h3", {}, icone("pessoas"), "Seus dados"),
      info([["Nome", u.name], ["Usuário", h("span", { class: "mono" }, u.username)], ["Perfil", PERFIL[u.role]]]),
      h("p", { class: "muted secao" }, "Nome e perfil são alterados pelo gestor.")),
    form,
    painel2FA(),
  ], "conta");
}

// ---------- verificação em duas etapas (Minha conta) ----------
const blocos = s => s.match(/.{1,4}/g).join(" ");

function painel2FA() {
  const ativo = !!state.user.totp_ativo;
  const cab = h("div", { class: "card-cab" }, h("h3", {}, icone("escudo"), "Verificação em duas etapas"),
    chip(ativo ? "Ativa" : "Desativada", ativo ? "ok" : "mute"));
  const explica = h("p", { class: "muted" }, "Além da senha, o login pede um código de 6 dígitos que muda a cada 30 segundos, "
    + "gerado por um app no seu celular (Google Authenticator, Microsoft Authenticator, Authy ou outro). "
    + "Quem descobrir a sua senha não entra sem o celular.");

  // 1) códigos de recuperação: mostrados uma única vez, logo depois de ativar
  if (state.codigosRec) {
    const lista = h("pre", { class: "codigo codigos-rec" }, state.codigosRec.join("\n"));
    return h("div", { class: "card destaque-card" }, cab,
      h("div", { class: "notices" }, h("div", { class: "notice warn" }, icone("alerta"), h("span", {},
        h("strong", {}, "Guarde estes códigos de recuperação agora. "),
        "Cada um entra uma vez só, no lugar do código do app, se você perder o celular. Eles não são mostrados de novo."))),
      h("div", { class: "copiavel" }, lista, botao("Copiar", () => copiar(state.codigosRec.join("\n"), lista), "", "arquivo")),
      h("div", { class: "chips" }, botao("Já guardei os códigos", () => { state.codigosRec = null; desenhar(true); }, "primary", "check")));
  }

  // 2) ativação em andamento: chave para o app e confirmação com um código
  if (state.config2fa) {
    const chave = h("code", { class: "segredo" }, blocos(state.config2fa.segredo));
    const campo = h("input", { id: "t-codigo", required: "", inputmode: "numeric", autocomplete: "one-time-code",
                               maxlength: "6", pattern: "[0-9]{6}", placeholder: "000000", class: "campo-codigo",
                               title: "Os 6 dígitos que o app mostra agora" });
    const form = h("form", { class: "form", onsubmit: async ev => {
        ev.preventDefault();
        const enviar = ev.target.querySelector("[type=submit]");
        enviar.disabled = true;
        enviar.classList.add("ocupado");
        try {
          const r = await api("/me/2fa/ativar", { method: "POST", json: { codigo: campo.value.trim() } });
          state.config2fa = null;
          state.codigosRec = r.codigos_recuperacao;
          state.user.totp_ativo = true;
          toast("Verificação em duas etapas ativada. As outras sessões foram encerradas.", "ok");
          await desenhar(true);
        } catch (e) {
          toast(e.message);
          enviar.disabled = false;
          enviar.classList.remove("ocupado");
          campo.value = "";
          campo.focus();
        }
      } },
      h("label", { for: "t-codigo" }, "Código que o app mostra agora", campo),
      h("div", { class: "form-acao" }, h("button", { class: "btn primary", type: "submit" }, icone("check"), "Ativar")));
    return h("div", { class: "card destaque-card" }, cab,
      h("ol", { class: "passos" },
        h("li", {}, "Instale um app autenticador no celular, se ainda não tiver (Google Authenticator, Microsoft Authenticator, Authy…)."),
        state.config2fa.qr
          ? h("li", {}, "No app, escolha adicionar conta e ", h("strong", {}, "ler o QR code"), ":",
              h("div", { class: "qr-caixa" },
                h("img", { class: "qr", src: state.config2fa.qr, width: "200", height: "200",
                           alt: "QR code para configurar o ProvNOC no app autenticador" }),
                h("div", { class: "qr-alt" },
                  h("p", { class: "muted" }, "Não consegue ler? Escolha ", h("strong", {}, "inserir uma chave"),
                    " (conta: " + contaNoApp() + "; tipo: baseada em tempo) e digite:"),
                  h("div", { class: "copiavel" }, chave,
                    botao("Copiar", () => copiar(state.config2fa.segredo, chave), "", "arquivo")),
                  h("p", { class: "muted" }, "Se estiver no celular, ", h("a", { href: state.config2fa.uri }, "abra direto no app"), "."))))
          : h("li", {}, "No app, escolha adicionar conta e ", h("strong", {}, "inserir uma chave"),
              " (conta: " + contaNoApp() + "; tipo: baseada em tempo). Se você estiver no celular, ",
              h("a", { href: state.config2fa.uri }, "abra direto no app"), ".",
              h("div", { class: "copiavel" }, chave,
                botao("Copiar", () => copiar(state.config2fa.segredo, chave), "", "arquivo"))),
        h("li", {}, "Digite abaixo o código de 6 dígitos que o app passar a mostrar.")),
      h("div", { class: "secao" }, form),
      h("div", { class: "chips" }, botao("Cancelar", () => { state.config2fa = null; desenhar(true); }, "ghost")));
  }

  // 3) estado normal: ativar (com a senha) ou desativar (com a senha e um código)
  const senha = campoSenha("t-senha", "current-password");
  if (!ativo) {
    const form = h("form", { class: "form", onsubmit: async ev => {
        ev.preventDefault();
        const enviar = ev.target.querySelector("[type=submit]");
        enviar.disabled = true;
        enviar.classList.add("ocupado");
        try {
          state.config2fa = await api("/me/2fa/iniciar", { method: "POST", json: { senha_atual: senha.entrada.value } });
          await desenhar(true);
        } catch (e) {
          toast(e.message);
          enviar.disabled = false;
          enviar.classList.remove("ocupado");
        }
      } },
      h("label", { for: "t-senha" }, "Confirme a sua senha para começar", senha.caixa),
      h("div", { class: "form-acao" }, h("button", { class: "btn primary", type: "submit" }, icone("escudo"), "Ativar verificação")));
    return h("div", { class: "card" }, cab, explica, h("div", { class: "secao" }, form));
  }
  const campo = h("input", { id: "t-codigo", required: "", maxlength: "20", autocomplete: "one-time-code",
                             placeholder: "000000 ou abcd-efgh", spellcheck: "false" });
  const form = h("form", { class: "form", onsubmit: async ev => {
      ev.preventDefault();
      const enviar = ev.target.querySelector("[type=submit]");
      enviar.disabled = true;
      enviar.classList.add("ocupado");
      try {
        await api("/me/2fa/desativar", { method: "POST", json: { senha_atual: senha.entrada.value, codigo: campo.value.trim() } });
        state.user.totp_ativo = false;
        toast("Verificação em duas etapas desativada.", "ok");
        await desenhar(true);
      } catch (e) {
        toast(e.message);
        enviar.disabled = false;
        enviar.classList.remove("ocupado");
      }
    } },
    h("label", { for: "t-senha" }, "Senha atual", senha.caixa),
    h("label", { for: "t-codigo" }, "Código do app ou de recuperação", campo),
    h("div", { class: "form-acao" }, h("button", { class: "btn danger", type: "submit" }, "Desativar verificação")));
  return h("div", { class: "card" }, cab, explica,
    h("p", { class: "muted secao" }, "Para desativar, confirme a senha e um código. Perdeu o celular e os códigos de "
      + "recuperação? Peça ao gestor para remover a verificação da sua conta."),
    form);
}

const contaNoApp = () => "ProvNOC (" + state.user.username + ")";

function acoesUsuario(u) {
  const proprio = u.id === state.user.id;
  if (state.remover2fa === u.id) {
    // confirmação na própria página: o segundo clique é que remove
    return h("div", { class: "actions" },
      botao("Confirmar: remover 2FA de " + u.username, async () => {
        state.remover2fa = null;
        try {
          await api("/users/" + u.id + "/2fa/desativar", { method: "POST" });
          toast("Verificação em duas etapas removida de " + u.username + ". As sessões dessa pessoa foram encerradas.", "ok");
        } catch (e) { toast(e.message); }
        await desenhar(true);
      }, "danger"),
      botao("Cancelar", () => { state.remover2fa = null; desenhar(true); }, "ghost"));
  }
  return h("div", { class: "actions" },
    !proprio ? botao("Redefinir senha", () => {
      state.redefinir = { id: u.id, username: u.username, name: u.name };
      desenhar(true);
    }, "ghost", "chave") : null,
    !proprio && u.totp_ativo ? botao("Remover 2FA", () => { state.remover2fa = u.id; desenhar(true); }, "ghost", "escudo") : null,
    botao(u.active ? "Desativar" : "Ativar", () => editarUsuario(u.id, { active: !u.active }), "ghost"));
}

async function telaUsuarios() {
  const [usuarios, log] = await Promise.all([api("/users"), api("/audit?limit=50")]);
  const campo = {
    u: h("input", { id: "n-usuario", required: "", pattern: "[a-z0-9._\\-]{3,30}", autocomplete: "off", title: "3 a 30 caracteres: a-z, 0-9, ponto, _ e -" }),
    n: h("input", { id: "n-nome", required: "", minlength: "2", maxlength: "100", autocomplete: "off" }),
    s: h("input", { id: "n-senha", type: "password", required: "", minlength: "12", maxlength: "128", autocomplete: "new-password" }),
    p: h("select", { id: "n-perfil" }, Object.entries(PERFIL).map(([v, t]) => h("option", { value: v }, t))),
  };
  const form = h("form", { class: "card form", onsubmit: async ev => {
      ev.preventDefault();
      const enviar = ev.target.querySelector("[type=submit]");
      enviar.disabled = true;
      enviar.classList.add("ocupado");
      try {
        await api("/users", { method: "POST", json: { username: campo.u.value.trim(),
          name: campo.n.value.trim(), password: campo.s.value, role: campo.p.value } });
        toast("Usuário " + campo.u.value.trim() + " criado.", "ok");
        desenhar();
      } catch (e) { toast(e.message); }
      finally { enviar.disabled = false; enviar.classList.remove("ocupado"); }
    } },
    h("div", { class: "form-cab" }, h("h3", {}, "Novo usuário"),
      h("p", { class: "muted" }, "O perfil define o que a pessoa vê e pode alterar. A senha não é mostrada depois.")),
    h("label", { for: "n-usuario" }, "Usuário", campo.u, h("span", { class: "dica" }, "3 a 30 caracteres: a-z, 0-9, ponto, _ e -")),
    h("label", { for: "n-nome" }, "Nome", campo.n, h("span", { class: "dica" }, "Como aparece nos chamados")),
    h("label", { for: "n-senha" }, "Senha", campo.s, h("span", { class: "dica" }, "Mínimo de 12 caracteres")),
    h("label", { for: "n-perfil" }, "Perfil", campo.p, h("span", { class: "dica" }, "NOC, técnico de campo ou gestor")),
    h("div", { class: "form-fim" }, h("button", { class: "btn primary", type: "submit" }, icone("mais"), "Criar usuário")));
  const tUsuarios = h("table", { class: "tabela cartoes" },
    h("thead", {}, h("tr", {}, ["Usuário", "Nome", "Perfil", "Ativo", "2FA", "Último acesso", ""].map(t => h("th", {}, t)))),
    h("tbody", {}, usuarios.map(u => h("tr", {},
      celula("Usuário", h("span", { class: "mono" }, u.username)), celula("Nome", h("strong", {}, u.name)),
      celula("Perfil", h("select", { "aria-label": "Perfil de " + u.username, onchange: ev => editarUsuario(u.id, { role: ev.target.value }) },
        Object.entries(PERFIL).map(([v, t]) => h("option", { value: v, selected: v === u.role }, t)))),
      celula("Ativo", chip(u.active ? "Ativo" : "Inativo", u.active ? "ok" : "mute")),
      celula("2FA", u.totp_ativo ? chip("Ativa", "ok") : h("span", { class: "muted" }, "—")),
      celula("Último acesso", quando(u.last_login_at)),
      celula("", acoesUsuario(u))))));
  const tLog = h("table", { class: "tabela cartoes" },
    h("thead", {}, h("tr", {}, ["Data", "Usuário", "Ação", "Objeto", "Detalhe", "IP"].map(t => h("th", {}, t)))),
    h("tbody", {}, log.map(a => h("tr", {}, celula("Data", quando(a.at)), celula("Usuário", a.username ?? "—"),
      celula("Ação", h("span", { class: "mono" }, a.action)), celula("Objeto", a.object ?? "—"),
      celula("Detalhe", a.detail ?? "—"), celula("IP", h("span", { class: "mono" }, a.ip ?? "—"))))));
  return shell("Usuários e perfis", "Controle de acesso por perfil (RBAC) com trilha de auditoria", [], [
    state.redefinir ? painelRedefinir(state.redefinir) : null,
    form,
    h("div", { class: "card" }, h("div", { class: "card-cab" }, h("h3", {}, icone("pessoas"), "Usuários"),
      h("span", { class: "muted" }, usuarios.filter(u => u.active).length + " ativo(s) de " + usuarios.length)),
      h("div", { class: "tabela-caixa" }, tUsuarios)),
    h("div", { class: "card" }, h("div", { class: "card-cab" }, h("h3", {}, icone("escudo"), "Log de auditoria"),
      h("span", { class: "muted" }, "Últimos 50 registros")),
      log.length ? h("div", { class: "tabela-caixa" }, tLog) : vazio("escudo", "Nenhum registro ainda", "")),
  ], "usuarios");
}

const EXEMPLO = "nome;tipo;pai;ip;clientes\nOLT-04;olt;POP-B;127.0.0.14;\nCTO-13;cto;OLT-04;;80\nCTO-14;cto;OLT-04;;75\n";
const ACAO = { criar: ["Criar", "ok"], atualizar: ["Atualizar", "info"],
               igual: ["Sem mudança", "mute"], erro: ["Erro", "bad"] };

// lê um arquivo de texto em UTF-8 e, se vier do Excel em ANSI, de novo em windows-1252
function lerTexto(arquivo, feito) {
  const leitor = new FileReader();
  leitor.onload = () => {
    if (String(leitor.result).includes("\uFFFD")) {
      const l2 = new FileReader();
      l2.onload = () => feito(String(l2.result));
      l2.readAsText(arquivo, "windows-1252");
      return;
    }
    feito(String(leitor.result));
  };
  leitor.readAsText(arquivo, "utf-8");
}

// relatório de clientes do ERP: fica só na memória da tela; o que vai para a caixa de texto é o CSV
// com as contagens (sem nomes, CPF ou endereços)
async function analisarErp() {
  try {
    const r = await api("/topology/import/erp/preview", { method: "POST", json: {
      conteudo: state.erpTexto, coluna_cto: state.erpCto || null, coluna_situacao: state.erpSituacao || null } });
    state.csv = r.conteudo;
    state.previa = r.previa;
    state.origem = "erp";
    state.ignorados = null;
    state.erp = r;
    toast(r.clientes + " cliente(s) em " + r.casadas + " CTO(s) do relatório.", "ok");
  } catch (e) { state.erp = null; toast(e.message); }
  await desenhar();
}

function painelErp() {
  const ler = ev => {
    const arq = ev.target.files[0];
    if (!arq) return;
    if (arq.size > 5 * 1024 * 1024) { toast("O relatório passa de 5 MB."); return; }
    lerTexto(arq, txt => {
      state.erpTexto = txt;
      const primeira = txt.replace(/^\uFEFF/, "").split(/\r?\n/)[0] || "";
      const sep = [";", ",", "\t"].reduce((a, b) => (primeira.split(b).length > primeira.split(a).length ? b : a));
      state.erpColunas = primeira.split(sep).map(c => c.replace(/^"|"$/g, "").trim()).filter(Boolean);
      state.erpCto = "";
      state.erpSituacao = "";
      analisarErp();
    });
  };
  const opcoes = (atual, extra) => [...extra, ...(state.erpColunas || []).map(c => [c, c])]
    .map(([v, t]) => h("option", { value: v, selected: v === atual ? "" : false }, t));
  const escolher = (chave, rotulo, id, extra) => h("label", { for: id }, rotulo,
    h("select", { id, onchange: ev => { state[chave] = ev.target.value; analisarErp(); } }, opcoes(state[chave] || "", extra)));
  return h("div", { class: "erp" },
    h("strong", {}, "Clientes por CTO, do relatório do ERP"),
    h("p", { class: "muted" }, "Escolha o relatório de clientes que o seu ERP exporta em CSV (IXC, MK-Auth, SGP ou planilha), com a caixa (CTO) de cada cliente. O ProvNOC soma os clientes ativos por CTO e só atualiza a coluna clientes. Nomes, CPF e endereços do relatório não são enviados para o banco nem guardados."),
    h("div", { class: "actions" },
      h("input", { type: "file", accept: ".csv,.txt,text/csv,text/plain", "aria-label": "Relatório de clientes do ERP", onchange: ler }),
      state.erpTexto ? h("span", { class: "muted" }, "Relatório carregado na tela" + (state.erp ? ": " + state.erp.linhas + " linha(s)" : "")) : null),
    state.erpTexto ? h("div", { class: "form" },
      escolher("erpCto", "Coluna da CTO", "erp-cto", [["", "Automático"]]),
      escolher("erpSituacao", "Coluna da situação", "erp-situacao", [["", "Automático"], ["-", "Não filtrar (contar todos)"]])) : null);
}

function avisosErp(r, aviso) {
  return [
    aviso("info", "info", "Relatório: " + r.linhas + " linha(s); " + r.clientes + " cliente(s) em " + r.casadas
      + " CTO(s) do sistema. Coluna da CTO: " + r.coluna_cto + (r.coluna_situacao ? "; situação: " + r.coluna_situacao
      + " (" + r.inativos + " não ativo(s) não contaram)" : "; sem coluna de situação (todos contaram)")
      + (r.sem_cto ? "; " + r.sem_cto + " sem CTO" : "") + "."),
    r.desconhecidas.length ? h("div", { class: "notice warn" }, icone("alerta"), h("div", {},
      h("strong", {}, r.desconhecidas.length + " CTO(s) do relatório não existem no sistema (ficam de fora):"),
      h("div", {}, r.desconhecidas.slice(0, 30).map(d => d.cto + " (" + d.clientes + ")").join(", ")))) : null,
    r.ambiguas.length ? aviso("warn", "alerta", "Nome ambíguo, não importado: " + r.ambiguas.map(a => a.cto + " → " + a.equipamentos.join(" ou ")).join("; ") + ".") : null,
    r.ctos_fora_do_relatorio.length ? aviso("warn", "alerta", r.ctos_fora_do_relatorio.length + " CTO(s) do sistema não aparecem no relatório e não mudam: "
      + r.ctos_fora_do_relatorio.slice(0, 20).join(", ") + (r.ctos_fora_do_relatorio.length > 20 ? "…" : "") + ".") : null,
  ];
}

function lerArquivo(arquivo) {
  if (arquivo.size > 262144) { toast("O arquivo passa de 256 KB."); return; }
  const aplicar = txt => { state.csv = txt; state.previa = null; state.origem = "csv"; state.ignorados = null; desenhar(); };
  const leitor = new FileReader();
  leitor.onload = () => {
    if (String(leitor.result).includes("\uFFFD")) {   // CSV salvo em ANSI pelo Excel: tenta de novo
      const l2 = new FileReader();
      l2.onload = () => aplicar(String(l2.result));
      l2.readAsText(arquivo, "windows-1252");
      return;
    }
    aplicar(String(leitor.result));
  };
  leitor.readAsText(arquivo, "utf-8");
}

function tabelaPrevia(p) {
  return h("table", { class: "tabela cartoes" },
    h("thead", {}, h("tr", {}, ["Linha", "Equipamento", "Ação", "Detalhes"].map(t => h("th", {}, t)))),
    h("tbody", {}, p.linhas.map(l => h("tr", {},
      celula("Linha", l.linha), celula("Equipamento", h("strong", {}, l.nome || "—")),
      celula("Ação", chip(ACAO[l.acao][0], ACAO[l.acao][1])),
      celula("Detalhes", h("div", {},
        l.mudancas.map(m => h("div", {}, m)),
        l.erros.map(e => h("div", { class: "bad" }, e)),
        l.avisos.map(a => h("div", { class: "warn" }, a))))))));
}

function tabelaHistorico(lista) {
  const acao = imp => {
    if (imp.desfeita_em) return chip("Desfeita por " + (imp.desfeita_por || "—"), "mute");
    if (!imp.desfazivel) return chip("Ativa", "info");
    if (state.desfazer !== imp.id) {
      return botao("Desfazer", () => { state.desfazer = imp.id; desenhar(); }, "ghost", "desfazer");
    }
    // confirmação na própria página: o segundo clique é que desfaz
    return h("div", { class: "actions" },
      botao("Confirmar: desfazer #" + imp.id, async () => {
        state.desfazer = null;
        try {
          const r = await api("/topology/imports/" + imp.id + "/desfazer", { method: "POST" });
          toast("Importação desfeita: " + r.removidos + " removido(s), " + r.restaurados + " restaurado(s).", "ok");
        } catch (e) { toast(e.message); }
        desenhar();
      }, "danger"),
      botao("Cancelar", () => { state.desfazer = null; desenhar(); }, "ghost"));
  };
  return h("table", { class: "tabela cartoes" },
    h("thead", {}, h("tr", {}, ["#", "Quando", "Por", "Mudanças", "Equipamentos", ""].map(t => h("th", {}, t)))),
    h("tbody", {}, lista.map(imp => h("tr", {},
      celula("#", imp.id), celula("Quando", quando(imp.em)), celula("Por", imp.usuario || "—"),
      celula("Mudanças", imp.criados + " criado(s), " + imp.atualizados + " atualizado(s)"),
      celula("Equipamentos", imp.equipamentos.join(", ")),
      celula("", acao(imp))))));
}

// o que acompanha a sugestão por LLDP: confiança das ligações, caminhos redundantes e vizinhos sem cadastro
function avisosLldp(r, aviso) {
  const medias = r.ligacoes.filter(l => l.confianca !== "alta");
  return [
    aviso(medias.length ? "warn" : "ok", medias.length ? "alerta" : "ok",
      r.ligacoes.length + " ligação(ões) LLDP a partir de " + r.raiz + ": " + (r.ligacoes.length - medias.length)
      + " confirmada(s) pelos dois lados" + (medias.length ? "; " + medias.length + " vista(s) por um lado só (confiança média): "
      + medias.map(l => l.a + " – " + l.b).join(", ") : "") + "."),
    r.alternativas.length ? h("div", { class: "notice warn" }, icone("alerta"), h("div", {},
      h("strong", {}, "Caminho redundante: confira o pai escolhido."),
      r.alternativas.map(a => h("div", {}, a.equipamento + ": pai " + a.escolhido + " (também ligado a " + a.outros.join(", ") + ")")))) : null,
    r.desconhecidos.length ? h("div", { class: "notice warn" }, icone("alerta"), h("div", {},
      h("strong", {}, r.desconhecidos.length + " vizinho(s) sem cadastro (ficam de fora; cadastre por CSV):"),
      r.desconhecidos.slice(0, 20).map(d => h("div", {}, d.vizinho + " (visto por " + d.visto_por + ", porta " + d.porta_local + ")")))) : null,
    r.fora_do_alcance.length ? aviso("warn", "alerta", "Sem ligação LLDP até a raiz (não mudam): " + r.fora_do_alcance.join(", ") + ".") : null,
  ];
}

async function telaImportar() {
  const p = state.previa;
  let historico = null;
  try { historico = await api("/topology/imports"); } catch (e) { historico = null; }
  let zbx = { configurado: false };
  try { zbx = await api("/topology/import/zabbix"); } catch (e) { /* sem Zabbix: o botão não aparece */ }
  let lldpInfo = null;
  try { lldpInfo = await api("/topology/import/lldp"); } catch (e) { lldpInfo = null; }
  const area = h("textarea", { class: "csv", rows: "9", spellcheck: "false",
    "aria-label": "Conteúdo do CSV", placeholder: "Cole o CSV aqui ou escolha um arquivo",
    oninput: ev => {
      state.csv = ev.target.value;
      state.previa = null;
      state.origem = "csv";   // editado à mão: deixa de ser o que veio do Zabbix
      const b = document.getElementById("confirmar");
      if (b) b.disabled = true;
    } }, state.csv);
  const arquivo = h("input", { type: "file", accept: ".csv,text/csv,text/plain", "aria-label": "Arquivo CSV",
    onchange: ev => { if (ev.target.files[0]) lerArquivo(ev.target.files[0]); } });
  const analisar = botao("Analisar", async () => {
    if (!state.csv.trim()) { toast("Cole ou escolha um CSV primeiro."); return; }
    try { state.previa = await api("/topology/import/preview", { method: "POST", json: { conteudo: state.csv } }); }
    catch (e) { toast(e.message); }
    await desenhar();
  }, "primary", "buscar");
  const buscarZabbix = zbx.configurado ? botao("Buscar do Zabbix", async () => {
    try {
      const r = await api("/topology/import/zabbix/preview", { method: "POST" });
      state.csv = r.conteudo;
      state.previa = r.previa;
      state.origem = "zabbix";
      state.ignorados = r.ignorados;
      toast(r.hosts + " host(s) lidos do Zabbix" + (zbx.grupo ? " (grupo " + zbx.grupo + ")" : "") + ".", "ok");
    } catch (e) { toast(e.message); }
    await desenhar();
  }, "", "banco") : null;
  const raizLldp = h("input", { id: "lldp-raiz", class: "campo-curto", maxlength: "100", autocomplete: "off",
    spellcheck: "false", placeholder: "raiz (opcional)", value: state.lldpRaiz || "",
    "aria-label": "Equipamento raiz para a sugestão por LLDP",
    oninput: ev => { state.lldpRaiz = ev.target.value; } });
  const sugerirLldp = lldpInfo && lldpInfo.equipamentos ? botao("Sugerir pelo LLDP", async () => {
    try {
      const r = await api("/topology/import/lldp/preview", { method: "POST", json: { raiz: (state.lldpRaiz || "").trim() || null } });
      state.csv = r.conteudo;
      state.previa = r.previa;
      state.origem = "lldp";
      state.ignorados = null;
      state.lldp = r;
      toast("Sugestão a partir de " + r.raiz + ": " + r.ligacoes.length + " ligação(ões) LLDP.", "ok");
    } catch (e) { toast(e.message); }
    await desenhar();
  }, "", "rede") : null;
  const confirmar = h("button", { id: "confirmar", class: "btn primary", type: "button",
    disabled: p && p.valido ? false : "",
    onclick: async () => {
      confirmar.disabled = true;
      confirmar.classList.add("ocupado");
      try {
        const r = await api("/topology/import", { method: "POST", json: { conteudo: state.csv, origem: state.origem } });
        toast(r.criados + " criado(s), " + r.atualizados + " atualizado(s).", "ok");
        state.csv = "";
        state.previa = null;
        state.origem = "csv";
        state.ignorados = null;
        state.lldp = null;
        state.erp = state.erpTexto = state.erpColunas = null;
        location.hash = "#/topologia";
      } catch (e) { toast(e.message); state.previa = null; desenhar(); }
    } }, icone("check"), "Confirmar importação");
  const aviso = (cor, ic, texto) => h("div", { class: "notice " + cor, role: cor === "bad" ? "alert" : false }, icone(ic), h("span", {}, texto));
  const passo = (n, titulo) => h("h3", {}, h("span", { class: "passo", "aria-hidden": "true" }, n), titulo);
  const analise = p ? h("div", { class: "card" },
    h("div", { class: "card-cab" }, passo("2", "Análise"),
      h("div", { class: "chips" },
        chip(p.resumo.criar + " a criar", "ok"), chip(p.resumo.atualizar + " a atualizar", "info"),
        chip(p.resumo.igual + " sem mudança", "mute"),
        p.resumo.erro ? chip(p.resumo.erro + " com erro", "bad") : null)),
    h("div", { class: "notices" },
      p.valido ? aviso("ok", "ok", "Tudo certo: confirme para gravar.")
        : aviso("bad", "erro", "Corrija os erros e analise de novo. Nada foi gravado."),
      p.erros_globais.map(e => aviso("bad", "erro", e)),
      state.origem === "zabbix" && state.ignorados && state.ignorados.length
        ? h("div", { class: "notice warn" }, icone("alerta"), h("div", {},
            h("strong", {}, state.ignorados.length + " host(s) do Zabbix ficaram de fora:"),
            state.ignorados.map(i => h("div", {}, i.host + ": " + i.motivo)))) : null,
      state.origem === "lldp" && state.lldp ? avisosLldp(state.lldp, aviso) : null,
      state.origem === "erp" && state.erp ? avisosErp(state.erp, aviso) : null),
    p.linhas.length ? h("div", { class: "tabela-caixa" }, tabelaPrevia(p)) : null) : null;
  return shell("Importar topologia", "Cadastre equipamentos por CSV, com análise antes de gravar", [], [
    h("div", { class: "card" }, passo("1", "Arquivo"),
      h("p", { class: "muted" }, "Colunas: nome, tipo, pai (obrigatórias); ip, clientes e pai_reserva (opcionais; o pai reserva é o segundo caminho, como num anel). Separador vírgula ou ponto e vírgula. Tipos: router, pop, olt, cto, switch, radio. Clientes só em equipamentos sem filhos. Equipamentos que não estão no arquivo não são alterados."),
      zbx.configurado ? h("p", { class: "muted" }, "Do Zabbix: hosts com as tags provnoc:tipo e provnoc:pai (e provnoc:clientes, nas folhas). O IP vem da interface principal do host.") : null,
      h("p", { class: "muted" }, lldpInfo && lldpInfo.equipamentos
        ? "Do LLDP: " + lldpInfo.equipamentos + " equipamento(s) lido(s) pelos coletores, " + atras(lldpInfo.coletado_em)
          + ". A sugestão define o pai de cada equipamento pelo vizinho mais perto da raiz; CTOs não mudam."
        : "LLDP: nenhuma leitura ainda. Os coletores leem os vizinhos a cada 6 horas (ou na hora, com python -m app.agente --lldp)."),
      h("div", { class: "actions secao" }, arquivo,
        botao("Usar exemplo", () => { state.csv = EXEMPLO; state.previa = null; state.origem = "csv"; state.ignorados = null; desenhar(); }, "ghost", "arquivo"),
        buscarZabbix, sugerirLldp ? raizLldp : null, sugerirLldp),
      painelErp(),
      area,
      h("div", { class: "actions" }, analisar, confirmar)),
    analise,
    h("div", { class: "card" }, passo("3", "Importações recentes"),
      h("p", { class: "muted" }, "Só a importação mais recente pode ser desfeita. Desfazer apaga os equipamentos que ela criou e devolve os valores anteriores dos que ela alterou."),
      historico === null ? h("div", { class: "notices" }, aviso("bad", "erro", "Não foi possível carregar o histórico."))
        : historico.length ? h("div", { class: "tabela-caixa" }, tabelaHistorico(historico))
        : vazio("arquivo", "Nenhuma importação registrada", "As importações confirmadas aparecem aqui e a mais recente pode ser desfeita.")),
  ], "importar");
}

// ---------- coleta automática e coletores remotos ----------
const SITUACAO = { ok: ["Recebendo", "ok"], sem_sinal: ["Sem sinal", "bad"], nunca_enviou: ["Nunca enviou", "warn"],
                   revogado: ["Revogado", "mute"] };

async function copiar(texto, alvo) {
  try {
    await navigator.clipboard.writeText(texto);
    toast("Copiado para a área de transferência.", "ok");
  } catch (e) {
    // sem permissão de área de transferência (ex.: HTTP fora do localhost): seleciona o texto
    const faixa = document.createRange();
    faixa.selectNodeContents(alvo);
    const sel = getSelection();
    sel.removeAllRanges();
    sel.addRange(faixa);
    toast("O navegador não deixou copiar sozinho: o texto está selecionado, aperte Ctrl+C.", "ok");
  }
}

function painelToken(novo) {
  const env = "PROVNOC_URL=" + location.origin + "\nPROVNOC_COLLECTOR_TOKEN=" + novo.token;
  const codToken = h("code", { class: "segredo" }, novo.token);
  const codEnv = h("pre", { class: "codigo" }, env);
  return h("div", { class: "card destaque-card", role: "region", "aria-label": "Token do novo coletor" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("ok"), "Coletor " + novo.nome + " registrado")),
    h("div", { class: "notices" }, h("div", { class: "notice warn" }, icone("alerta"),
      h("span", {}, h("strong", {}, "Guarde o token agora. "),
        "Ele não é mostrado de novo: o banco guarda só o hash. Se perder, revogue este coletor e registre outro."))),
    h("p", { class: "rotulo-campo" }, "Token"),
    h("div", { class: "copiavel" }, codToken, botao("Copiar", () => copiar(novo.token, codToken), "", "arquivo")),
    h("p", { class: "rotulo-campo" }, "No agente.env do coletor"),
    h("div", { class: "copiavel" }, codEnv, botao("Copiar", () => copiar(env, codEnv), "", "arquivo")),
    h("p", { class: "muted" }, "Na máquina do coletor, dentro da rede do provedor: copie agente.env.example para agente.env, "
      + "cole as linhas acima e rode python -m app.agente --env agente.env. Fora do localhost, o endereço precisa ser https://."),
    h("div", { class: "chips" }, botao("Já guardei o token", () => { state.tokenNovo = null; desenhar(); }, "primary", "check")));
}

function tabelaColetores(lista, gestor) {
  const acao = c => {
    if (!gestor || c.situacao === "revogado") return c.revogado_em ? h("span", { class: "muted" }, "Revogado em " + quando(c.revogado_em)) : "";
    if (state.revogar !== c.id) return botao("Revogar", () => { state.revogar = c.id; desenhar(true); }, "ghost", "fechar");
    // confirmação na própria página: o segundo clique é que revoga
    return h("div", { class: "actions" },
      botao("Confirmar: revogar " + c.nome, async () => {
        state.revogar = null;
        try {
          await api("/collectors/" + c.id + "/revogar", { method: "POST" });
          toast("Coletor " + c.nome + " revogado: o token deixou de valer.", "ok");
        } catch (e) { toast(e.message); }
        await desenhar();
      }, "danger"),
      botao("Cancelar", () => { state.revogar = null; desenhar(true); }, "ghost"));
  };
  return h("table", { class: "tabela cartoes" },
    h("thead", {}, h("tr", {}, ["Coletor", "Situação", "Último sinal", "Último IP", "Registrado em", ""].map(t => h("th", {}, t)))),
    h("tbody", {}, lista.map(c => h("tr", {},
      celula("Coletor", h("strong", { class: "mono" }, c.nome)),
      celula("Situação", chip(...(SITUACAO[c.situacao] || [c.situacao, "mute"]))),
      celula("Último sinal", h("span", { title: quando(c.ultimo_sinal) }, atras(c.ultimo_sinal))),
      celula("Último IP", h("span", { class: "mono" }, c.ultimo_ip || "—")),
      celula("Registrado em", quando(c.criado_em)),
      celula("", acao(c))))));
}

async function telaColetores() {
  const gestor = state.user.role === "gestor";
  const [ag, lista] = await Promise.all([api("/scheduler"), api("/collectors")]);
  const ativos = lista.filter(c => c.situacao !== "revogado");
  const conta = s => lista.filter(c => c.situacao === s).length;
  const info = linhas => h("dl", { class: "info" }, linhas.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
  const agendador = h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("relogio"), "Coleta automática"),
      ag.ativo ? chip("Ligada", "ok") : chip("Desligada", "mute")),
    ag.ativo ? [
      info([
        ["Modo", ag.modo === "simulacao" ? "Simulação (laboratório)" : "Coleta na rede (ICMP e SNMP)"],
        ["Intervalo", "a cada " + ag.intervalo + " s"],
        ["Ciclos", ag.ciclos + " feitos · " + ag.pulados + " pulados · " + ag.falhas + " com falha"],
        ["Último ciclo", h("span", { title: quando(ag.ultimo_ciclo) }, atras(ag.ultimo_ciclo))],
        ["Retenção", ag.retencao_dias ? "medições com mais de " + ag.retencao_dias + " dias são apagadas" : "desligada"],
        ["Última limpeza", ag.ultima_limpeza ? quando(ag.ultima_limpeza) : "ainda não rodou"],
      ]),
      ag.ultimo_erro ? h("div", { class: "notices" }, h("div", { class: "notice bad" }, icone("erro"),
        h("span", {}, "Erro no último ciclo: " + ag.ultimo_erro))) : null]
      : h("p", { class: "muted" }, "Os ciclos não rodam sozinhos. Para ligar, use SCHEDULER_ENABLED=true no .env da plataforma "
        + "e reinicie a API. Sem isso, a coleta roda pelo comando python -m app.cli coletar ou pelos coletores remotos."));
  const form = gestor ? h("form", { class: "form", onsubmit: async ev => {
      ev.preventDefault();
      const enviar = ev.target.querySelector("[type=submit]");
      const campo = ev.target.querySelector("#c-nome");
      enviar.disabled = true;
      enviar.classList.add("ocupado");
      try {
        const r = await api("/collectors/register", { method: "POST", json: { nome: campo.value.trim() } });
        state.tokenNovo = { nome: r.nome, token: r.token };
        toast("Coletor " + r.nome + " registrado.", "ok");
        await desenhar();
      } catch (e) { toast(e.message); }
      finally { enviar.disabled = false; enviar.classList.remove("ocupado"); }
    } },
    h("label", { for: "c-nome" }, "Nome do novo coletor",
      h("input", { id: "c-nome", required: "", pattern: "[a-z0-9][a-z0-9._\\-]{2,29}", maxlength: "30",
                   autocomplete: "off", spellcheck: "false", placeholder: "ex.: pop-centro",
                   title: "3 a 30 caracteres: a-z, 0-9, ponto, _ e -; começa com letra ou número" }),
      h("span", { class: "dica" }, "3 a 30 caracteres: a-z, 0-9, ponto, _ e -. Ex.: o nome do POP onde ele fica.")),
    h("div", { class: "form-acao" }, h("button", { class: "btn primary", type: "submit" }, icone("mais"), "Registrar coletor")))
    : null;
  const coletores = h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("servidor"), "Coletores remotos"),
      lista.length ? h("div", { class: "chips" },
        chip(conta("ok") + " recebendo", conta("ok") ? "ok" : "mute"),
        conta("sem_sinal") ? chip(conta("sem_sinal") + " sem sinal", "bad") : null,
        conta("nunca_enviou") ? chip(conta("nunca_enviou") + " nunca enviou", "warn") : null) : null),
    h("p", { class: "muted" }, "O agente roda dentro da rede do provedor, mede por ICMP e SNMP e envia lotes por HTTPS. "
      + "“Sem sinal” significa 3 minutos sem lote: falha na coleta, e não na rede."),
    form ? h("div", { class: "secao" }, form) : null,
    lista.length ? h("div", { class: "tabela-caixa" }, tabelaColetores(lista, gestor))
      : vazio("servidor", "Nenhum coletor registrado",
        gestor ? "Registre um coletor acima para receber medições de dentro da rede do provedor."
          : "O gestor registra os coletores. Enquanto isso, a coleta roda na própria plataforma."));
  return shell("Coleta e coletores", ativos.length
      ? ativos.length + " coletor(es) remoto(s) ativo(s)" : "Ciclos de coleta e coletores remotos", [],
    [state.tokenNovo && gestor ? painelToken(state.tokenNovo) : null, agendador, coletores], "coletores");
}

// ---------- notificações ----------
const TIPO_AVISO = { chamado_aberto: ["Chamado aberto", "bad"], chamado_resolvido: ["Chamado resolvido", "ok"],
                     chamado_reaberto: ["Chamado reaberto", "bad"], equipamento_oscilando: ["Oscilando", "warn"],
                     coletor_sem_sinal: ["Coletor sem sinal", "bad"], coletor_voltou: ["Coletor voltou", "ok"],
                     backup_falhou: ["Backup falhou", "bad"], teste: ["Teste", "info"],
                     atendimento_escalado: ["Atendimento escalado", "warn"] };
const ESTADO_AVISO = { enviada: ["Enviado", "ok"], pendente: ["Na fila", "warn"], falhou: ["Falhou", "bad"],
                       sem_canal: ["Sem canal", "mute"] };

async function telaNotificacoes() {
  const gestor = state.user.role === "gestor";
  const n = await api("/notificacoes");
  const algum = n.canais.telegram || n.canais.email;
  const info = linhas => h("dl", { class: "info" }, linhas.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
  // sem o bot ou o servidor de e-mail da plataforma, o destino do provedor não basta
  const sim = (ok, canal) => chip(ok ? "Configurado" : !n.plataforma[canal] ? "Indisponível na plataforma" : "Não configurado",
                                  ok ? "ok" : "mute");
  const canais = h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("sino"), "Canais"),
      chip(algum ? "Avisos ligados" : "Avisos desligados", algum ? "ok" : "mute")),
    h("p", { class: "muted" }, "Avisos de chamado aberto e resolvido, coletor sem sinal e de volta, e backup que falhou."),
    info([
      ["Telegram", h("span", { class: "chips" }, sim(n.canais.telegram, "telegram"),
        n.destino.telegram_chat_id ? h("code", {}, n.destino.telegram_chat_id) : null)],
      ["E-mail", h("span", { class: "chips" }, sim(n.canais.email, "email"),
        n.destino.email_para ? h("span", {}, n.destino.email_para) : null)],
      ["Envio", n.envio_automatico ? "automático, pelo agendador, a cada ciclo"
        : "o agendador está desligado: os avisos esperam na fila (python -m app.cli avisos envia na hora)"],
      ["Na fila agora", String(n.pendentes)],
    ]),
    gestor ? h("div", { class: "chips secao" },
      botao("Enviar teste", async () => {
        try {
          const r = await api("/notificacoes/teste", { method: "POST" });
          for (const [canal, res] of Object.entries(r.resultado)) {
            const nome = canal === "email" ? "E-mail" : "Telegram";
            toast(res === "ok" ? nome + ": mensagem de teste enviada." : nome + ": " + res, res === "ok" ? "ok" : "bad");
          }
        } catch (e) { toast(e.message); }
        await desenhar(true);
      }, algum ? "primary" : "", "enviar"),
      algum ? null : h("span", { class: "muted" }, "Informe o destino dos avisos primeiro (abaixo).")) : null);
  const destino = gestor ? painelDestino(n) : null;
  const linhasTabela = n.recentes.map(a => h("tr", {},
    celula("Quando", h("span", { title: quando(a.criada_em) }, atras(a.criada_em))),
    celula("Tipo", chip(...(TIPO_AVISO[a.tipo] || [a.tipo, "mute"]))),
    celula("Aviso", h("strong", {}, a.titulo)),
    celula("Envio", chip(...(ESTADO_AVISO[a.estado] || [a.estado, "mute"]))),
    celula("Detalhe", a.ultimo_erro ? h("span", { class: "bad" }, a.ultimo_erro)
      : a.canais ? Object.keys(a.canais).map(c => c === "email" ? "e-mail" : c).join(", ") : "—")));
  const historico = h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("relogio"), "Avisos recentes"),
      h("span", { class: "muted" }, "Últimos 30")),
    n.recentes.length ? h("div", { class: "tabela-caixa" }, h("table", { class: "tabela cartoes" },
      h("thead", {}, h("tr", {}, ["Quando", "Tipo", "Aviso", "Envio", "Detalhe"].map(t => h("th", {}, t)))),
      h("tbody", {}, linhasTabela)))
      : vazio("sino", "Nenhum aviso ainda", "Os avisos aparecem aqui quando um chamado abre ou resolve, um coletor fica sem sinal ou um backup falha."));
  const como = h("div", { class: "card" }, h("h3", {}, icone("info"), "Como configurar"),
    h("ol", { class: "passos" },
      h("li", {}, h("strong", {}, "Telegram: "), "ponha o bot do ProvNOC no grupo do NOC (ou mande uma mensagem a ele) e "
        + "descubra o número do chat (por exemplo, pelo @userinfobot ou pelo getUpdates do bot). Informe esse número acima."),
      h("li", {}, h("strong", {}, "E-mail: "), "informe até 5 endereços, separados por vírgula."),
      h("li", {}, "Use Enviar teste para conferir. Cada provedor recebe só os avisos da própria rede."),
      daPlataforma()
        ? h("li", {}, h("strong", {}, "Plataforma (.env): "), "o bot (TELEGRAM_BOT_TOKEN) e o servidor de e-mail (SMTP_HOST, SMTP_PORT, "
          + "SMTP_USER, SMTP_PASSWORD, SMTP_FROM) servem a todos os provedores. Sem destino próprio, este provedor usa "
          + "TELEGRAM_CHAT_ID e NOTIFY_EMAIL_TO. APP_URL põe o link da tela em cada aviso. O token e a senha nunca aparecem aqui nem no log.")
        : h("li", {}, "O bot do Telegram e o servidor de e-mail são mantidos pela plataforma."
          + (n.plataforma.telegram || n.plataforma.email ? "" : " No momento ela não oferece nenhum dos dois: fale com quem administra o ProvNOC."))));
  return shell("Notificações", "Avisos ao NOC por Telegram e e-mail", [], [canais, destino, historico, como], "notificacoes");
}

// destino dos avisos deste provedor (gestor)
function painelDestino(n) {
  const d = n.destino;
  const usaEnv = d.usa_env ? " Vazio: usa o do .env da plataforma." : " Vazio: sem aviso por este canal.";
  if (!state.destino) {
    return h("div", { class: "card" },
      h("div", { class: "card-cab" }, h("h3", {}, icone("enviar"), "Destino dos avisos"),
        botao("Alterar destino", () => { state.destino = true; desenhar(true); }, "", "chave")),
      h("p", { class: "muted" }, "Para onde vão os avisos da sua rede: o chat do Telegram e os e-mails da equipe."),
      h("dl", { class: "info" },
        h("dt", {}, "Chat do Telegram"), h("dd", {}, d.telegram_chat_id ? h("code", {}, d.telegram_chat_id) : (d.usa_env ? "o do .env" : "—")),
        h("dt", {}, "E-mails"), h("dd", {}, d.email_para || (d.usa_env ? "os do .env" : "—"))));
  }
  const chat = h("input", { id: "d-chat", name: "telegram_chat_id", maxlength: "64", autocomplete: "off", spellcheck: "false",
                            value: d.telegram_chat_id || "", placeholder: "ex.: -1001234567890 ou @canal_do_noc",
                            pattern: "-?[0-9]{1,20}|@[A-Za-z][A-Za-z0-9_]{4,31}",
                            title: "O número do chat (pode começar com -) ou o @nome do canal" });
  const emails = h("input", { id: "d-emails", name: "email_para", maxlength: "400", autocomplete: "off", spellcheck: "false",
                              value: d.email_para || "", placeholder: "ex.: noc@seuprovedor.net.br, gestor@seuprovedor.net.br" });
  const fechar = () => { state.destino = null; desenhar(true); };
  return h("form", { class: "card form", onsubmit: async ev => {
      ev.preventDefault();
      const enviar = ev.target.querySelector("[type=submit]");
      enviar.disabled = true;
      enviar.classList.add("ocupado");
      try {
        await api("/notificacoes/destino", { method: "PUT", json: { telegram_chat_id: chat.value.trim(), email_para: emails.value.trim() } });
        toast("Destino dos avisos salvo.", "ok");
        fechar();
      } catch (e) { toast(e.message); }
      finally { enviar.disabled = false; enviar.classList.remove("ocupado"); }
    } },
    h("div", { class: "card-cab form-cab" }, h("h3", {}, icone("enviar"), "Destino dos avisos")),
    h("label", { for: "d-chat" }, "Chat do Telegram", chat, h("span", { class: "dica" }, "O número do chat do grupo do NOC." + usaEnv)),
    h("label", { for: "d-emails" }, "E-mails", emails, h("span", { class: "dica" }, "Até 5 endereços, separados por vírgula." + usaEnv)),
    h("div", { class: "form-fim" },
      botao("Cancelar", fechar, "ghost"),
      h("button", { class: "btn primary", type: "submit" }, icone("ok"), "Salvar destino")));
}

// ---------- backup do banco ----------
function tamanho(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1048576) return (bytes / 1024).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " KB";
  return (bytes / 1048576).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " MB";
}

async function telaBackup() {
  const gestor = state.user.role === "gestor";
  const b = await api("/backups");
  const info = linhas => h("dl", { class: "info" }, linhas.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
  const u = b.ultimo_registro;
  const ultimo = h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("banco"), "Último backup"),
      u ? chip(u.ok ? "Concluído" : "Falhou", u.ok ? "ok" : "bad") : chip("Nenhum ainda", "warn")),
    u ? [
      info([
        ["Quando", h("span", { title: quando(u.em) }, quando(u.em) + " (" + atras(u.em) + ")")],
        ["Feito por", u.por === "agendador" ? "agendador (automático)" : u.por === "cli" ? "linha de comando" : u.por],
        ...(u.ok ? [["Arquivo", h("span", { class: "mono" }, u.arquivo)], ["Conteúdo", u.detalhe]] : []),
      ]),
      u.ok ? null : h("div", { class: "notices" }, h("div", { class: "notice bad" }, icone("erro"),
        h("span", {}, "Erro: " + (u.detalhe || "sem detalhe")))),
    ] : vazio("banco", "Nenhum backup registrado",
      gestor ? "Faça o primeiro agora pelo botão abaixo ou ligue o backup automático." : "O gestor pode fazer o primeiro backup."),
    gestor ? h("div", { class: "chips secao" },
      botao("Fazer backup agora", async () => {
        try {
          const r = await api("/backups", { method: "POST" });
          toast("Backup feito: " + r.linhas + " linhas, " + tamanho(r.tamanho)
            + (r.restauracao === "ok" ? ", restauração conferida." : "."), "ok");
        } catch (e) { toast(e.message); }
        await desenhar(true);
      }, "primary", "banco"),
      h("span", { class: "muted" }, b.testa_restauracao ? "Leva alguns segundos: o backup é restaurado num banco temporário e conferido." : "")) : null);
  const config = h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("relogio"), "Backup automático"),
      chip(b.automatico ? "Ligado" : "Desligado", b.automatico ? "ok" : "mute")),
    info([
      ["Frequência", "a cada " + b.intervalo_horas + " h" + (b.automatico ? "" : " (quando ligado)")],
      ["Guardados", b.guardados + " de " + b.manter + " (os mais antigos são apagados)"],
      ["Teste de restauração", b.testa_restauracao ? "a cada backup, num banco temporário" : "desligado"],
    ]),
    b.automatico ? null : h("p", { class: "muted secao" }, "Para ligar, use BACKUP_ENABLED=true e SCHEDULER_ENABLED=true no .env "
      + "da plataforma e reinicie a API. Sem o agendador, rode python -m app.cli backup (por exemplo, pelo agendador de tarefas do sistema)."));
  const como = h("div", { class: "card" },
    h("h3", {}, icone("info"), "Como funciona"),
    h("ul", { class: "passos lista" },
      h("li", {}, "O backup é uma cópia de todas as tabelas no mesmo instante, num arquivo .zip com a versão do banco e o SHA-256 de cada tabela. Não depende do pg_dump."),
      h("li", {}, "O teste de restauração cria um banco temporário, restaura o backup, confere o conteúdo tabela por tabela e apaga o banco."),
      h("li", {}, "Os arquivos ficam na pasta BACKUP_DIR do servidor. Eles contêm usuários e auditoria: guarde uma cópia fora do servidor, com acesso restrito."),
      h("li", {}, "Restaurar é feito pelo terminal, num banco novo e vazio: python -m app.cli backup-restaurar ARQUIVO --destino URL. "
        + "Pela interface não há restauração, para ninguém sobrescrever o banco em uso com um clique.")));
  return shell("Backup", "Cópias do banco de dados, com teste de restauração", [], [ultimo, config, como], "backup");
}

const IF_TEXTO = { 1: "no ar", 2: "caída", 3: "em teste", 4: "desconhecida", 5: "dormente",
                   6: "ausente", 7: "camada inferior caída" };
const ESTADO_TEXTO = { up: "No ar", down: "Fora do ar", unknown: "Desconhecido" };
const ESTADO_COR = { up: "ok", down: "bad", unknown: "mute" };

const hora = iso => new Date(iso).toLocaleTimeString("pt-BR");
const ligacao = nome => "#/equipamento/" + encodeURIComponent(nome);

function duracao(seg) {
  const d = Math.floor(seg / 86400), hh = Math.floor((seg % 86400) / 3600), mm = Math.floor((seg % 3600) / 60);
  return d + " d " + hh + " h " + mm + " min";
}

function graficoLatencia(med) {
  const L = 560, A = 150, n = Math.max(med.length, 1), larg = L / n;
  const valores = med.map(m => m.rtt_ms).filter(v => v != null);
  const maximo = Math.max(10, ...valores) * 1.15;
  const barras = med.map((m, i) => {
    const x = i * larg + 1, w = Math.max(1, larg - 2);
    if (!m.ok) {
      return svg("rect", { x, y: A - 12, width: w, height: 12, class: "b-bad" },
        svg("title", {}, hora(m.at) + ": sem resposta"));
    }
    if (m.rtt_ms == null) {
      return svg("rect", { x, y: A - 6, width: w, height: 6, class: "b-mu" },
        svg("title", {}, hora(m.at) + ": respondeu ao ping, sem leitura SNMP"));
    }
    const alt = Math.max(2, (m.rtt_ms / maximo) * (A - 14));
    return svg("rect", { x, y: A - alt, width: w, height: alt, class: "b-ok" },
      svg("title", {}, hora(m.at) + ": " + m.rtt_ms.toFixed(1) + " ms"));
  });
  return svg("svg", { viewBox: "0 0 " + L + " " + A, class: "grafico", role: "img",
                      "aria-label": "Tempo de resposta do SNMP nas últimas medições" }, barras);
}

function faixaInterface(med) {
  return h("div", { class: "faixa", role: "img", "aria-label": "Estado da interface monitorada nas últimas medições" },
    med.map(m => h("i", { class: "q " + (m.if_status == null ? "mu" : m.if_status === 1 ? "ok" : "bad"),
      title: hora(m.at) + ": " + (m.if_status == null ? "sem leitura" : (IF_TEXTO[m.if_status] || m.if_status)) })));
}

// ---------- manutenção programada ----------
const SITUACAO_MANUT = { ativa: ["Em andamento", "info"], agendada: ["Agendada", "warn"],
                         encerrada: ["Encerrada", "mute"], cancelada: ["Cancelada", "mute"] };
const DURACOES = [[30, "30 minutos"], [60, "1 hora"], [120, "2 horas"], [240, "4 horas"], [480, "8 horas"],
                  [720, "12 horas"], [1440, "24 horas"], [2880, "48 horas"], [4320, "72 horas"]];
const periodo = m => quando(m.inicio) + " até " + quando(m.fim);

async function telaManutencoes() {
  const pode = ["noc", "gestor"].includes(state.user.role);
  const [lista, topo] = await Promise.all([api("/manutencoes"), pode ? api("/topology") : Promise.resolve([])]);
  const form = pode ? h("form", { class: "card form", onsubmit: async ev => {
      ev.preventDefault();
      const f = ev.target;
      const enviar = f.querySelector("[type=submit]");
      const valor = f.querySelector("#m-inicio").value;
      const inicio = valor ? new Date(valor) : new Date();
      const fim = new Date(inicio.getTime() + Number(f.querySelector("#m-duracao").value) * 60000);
      enviar.disabled = true;
      enviar.classList.add("ocupado");
      try {
        await api("/manutencoes", { method: "POST", json: { equipamento: f.querySelector("#m-equip").value,
          inicio: valor ? inicio.toISOString() : null, fim: fim.toISOString(), motivo: f.querySelector("#m-motivo").value.trim() } });
        toast("Janela de manutenção agendada.", "ok");
        await desenhar();
      } catch (e) { toast(e.message); }
      finally { enviar.disabled = false; enviar.classList.remove("ocupado"); }
    } },
    h("div", { class: "card-cab form-cab" }, h("h3", {}, icone("relogio"), "Agendar manutenção")),
    h("label", { for: "m-equip" }, "Equipamento",
      h("select", { id: "m-equip", required: "" }, topo.filter(n => n.type !== "cto").concat(topo.filter(n => n.type === "cto"))
        .map(n => h("option", { value: n.name }, n.name + " (" + (TIPOS[n.type] || n.type) + ")"))),
      h("span", { class: "dica" }, "Vale para ele e para tudo o que está abaixo")),
    h("label", { for: "m-inicio" }, "Início",
      h("input", { id: "m-inicio", type: "datetime-local" }), h("span", { class: "dica" }, "Vazio: agora")),
    h("label", { for: "m-duracao" }, "Duração",
      h("select", { id: "m-duracao" }, DURACOES.map(([v, t]) => h("option", { value: v, selected: v === 120 ? "" : false }, t)))),
    h("label", { for: "m-motivo" }, "Motivo",
      h("input", { id: "m-motivo", required: "", minlength: "3", maxlength: "200", placeholder: "ex.: troca da placa PON" })),
    h("div", { class: "form-fim" }, h("button", { class: "btn primary", type: "submit" }, icone("mais"), "Agendar")))
    : null;
  const acao = m => !pode || !["ativa", "agendada"].includes(m.situacao) ? null
    : botao(m.situacao === "ativa" ? "Encerrar agora" : "Cancelar", async () => {
        try {
          const r = await api("/manutencoes/" + m.id + "/encerrar", { method: "POST" });
          toast("Janela " + r.acao + ": " + r.equipamento + ".", "ok");
        } catch (e) { toast(e.message); }
        await desenhar();
      }, "ghost", m.situacao === "ativa" ? "check" : "desfazer");
  const tabela = h("table", { class: "tabela cartoes" },
    h("thead", {}, h("tr", {}, ["Equipamento", "Período", "Motivo", "Situação", "Por", ""].map(t => h("th", {}, t)))),
    h("tbody", {}, lista.map(m => h("tr", {},
      celula("Equipamento", h("a", { href: ligacao(m.equipamento) }, h("strong", {}, m.equipamento))),
      celula("Período", periodo(m)), celula("Motivo", m.motivo),
      celula("Situação", chip(...(SITUACAO_MANUT[m.situacao] || [m.situacao, "mute"]))),
      celula("Por", m.criada_por + (m.cancelada_por ? " · encerrada por " + m.cancelada_por : "")),
      celula("", acao(m))))));
  const ativas = lista.filter(m => m.situacao === "ativa").length;
  return shell("Manutenções", "Durante a janela, o equipamento e tudo abaixo dele não abrem chamado nem mandam aviso", [], [
    form,
    h("div", { class: "card" },
      h("div", { class: "card-cab" }, h("h3", {}, icone("relogio"), "Janelas"),
        h("div", { class: "chips" }, chip(ativas + " em andamento", ativas ? "info" : "mute"),
          chip(lista.filter(m => m.situacao === "agendada").length + " agendada(s)", "mute"))),
      h("p", { class: "muted" }, "A coleta continua: o estado, as medições e os alertas são registrados. Se a falha continuar quando a janela acabar, o chamado abre no ciclo seguinte. Um chamado que já estava aberto segue normalmente."),
      lista.length ? h("div", { class: "tabela-caixa" }, tabela)
        : vazio("relogio", "Nenhuma janela de manutenção", pode ? "Agende acima a próxima troca de equipamento ou de fibra." : "O NOC e o gestor agendam as janelas.")),
  ], "manutencoes");
}

async function telaEquipamento(arg) {
  let nome = "";
  try { nome = decodeURIComponent(arg || ""); } catch { nome = ""; }
  if (!nome) return telaDashboard();
  const voltar = h("a", { class: "btn", href: "#/topologia" }, icone("voltar"), "Topologia");
  let d, med;
  try {
    [d, med] = await Promise.all([
      api("/devices/" + encodeURIComponent(nome)),
      api("/devices/" + encodeURIComponent(nome) + "/measurements?limit=60")]);
  } catch (e) {
    if (!state.user) throw e;
    return shell("Equipamento", "", [voltar], h("div", { class: "card" },
      vazio("erro", "Não foi possível abrir o equipamento", e.message)), "topologia");
  }
  const ult = d.last || {};
  const rtts = med.map(m => m.rtt_ms).filter(v => v != null);
  const resumo = rtts.length
    ? "Última: " + rtts[rtts.length - 1].toFixed(1) + " ms · média: "
      + (rtts.reduce((a, b) => a + b, 0) / rtts.length).toFixed(1) + " ms · máxima: "
      + Math.max(...rtts).toFixed(1) + " ms"
    : "Sem leituras SNMP nas medições recentes.";
  const semResposta = med.filter(m => !m.ok).length;
  let anterior = null, reinicioEm = null;          // última leitura de uptime já vista
  for (const m of med) {
    if (m.uptime_s == null) continue;
    if (anterior != null && m.uptime_s < anterior) reinicioEm = m.at;
    anterior = m.uptime_s;
  }
  const info = linhas => h("dl", { class: "info" }, linhas.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
  const textoIp = d.ip ? d.ip : (state.user.role === "tecnico" ? "restrito ao NOC e ao gestor" : "sem endereço (passivo)");
  const ident = h("div", { class: "card" }, h("h3", {}, "Identificação"), info([
    ["Tipo", TIPOS[d.type] || d.type],
    ["Estado", [chip(ESTADO_TEXTO[d.status] || d.status, ESTADO_COR[d.status] || "mute"),
                " desde " + quando(d.status_since)]],
    ["Endereço IP", textoIp],
    ["Clientes", d.clients + " próprios · " + d.clients_total + " no ramo"],
    ["Uptime", ult.uptime_s != null ? duracao(ult.uptime_s) : "sem leitura SNMP"],
    ["Interface lida", d.snmp_if_index
      ? "ifIndex " + d.snmp_if_index + (ult.if_status != null ? ": " + (IF_TEXTO[ult.if_status] || ult.if_status) : "")
      : "não configurada"],
    d.status === "up" && d.fail_streak > 0 ? ["Falhas em confirmação", d.fail_streak + " de " + d.down_after] : null,
    d.manutencao ? ["Manutenção", h("span", { class: "chips" }, chip("Em manutenção programada", "info"),
      h("a", { href: "#/manutencoes" }, "ver janelas"))] : null,
  ].filter(Boolean)));
  const filhos = d.children.length
    ? d.children.map(c => h("a", { class: "chip " + (ESTADO_COR[c.status] || "mute"), href: ligacao(c.name) },
        c.name + (c.clients ? " · " + c.clients + " cl." : "")))
    : [h("span", { class: "muted" }, "Nenhum (equipamento folha)")];
  const hier = h("div", { class: "card" }, h("h3", {}, "Hierarquia"),
    info([["Pai", d.parent ? h("a", { href: ligacao(d.parent) }, d.parent) : "— (raiz da rede)"],
          d.reserva ? ["Pai reserva", h("span", {}, h("a", { href: ligacao(d.reserva) }, d.reserva),
            h("span", { class: "muted" }, " · só fica isolado se os dois pais caírem"))] : null].filter(Boolean)),
    h("p", { class: "muted secao" }, "Filhos diretos (" + d.children.length + ")"),
    h("div", { class: "chips" }, filhos),
    d.incident ? h("div", { class: "notices" }, h("div", { class: "notice bad" }, icone("alerta"),
      h("span", {}, "Incidente ativo: ", h("a", { href: "#/incidente/" + d.incident.id },
        d.incident.code + " · " + d.incident.priority)))) : null);
  const corpo = [];
  if (med.length) {
    corpo.push(graficoLatencia(med),
      h("div", { class: "legenda-g" },
        h("span", {}, h("i", { class: "ponto ok" }), "tempo de resposta"),
        h("span", {}, h("i", { class: "ponto mu" }), "respondeu só ao ping"),
        h("span", {}, h("i", { class: "ponto bad" }), "sem resposta (" + semResposta + ")")),
      h("p", { class: "muted" }, resumo));
    if (d.snmp_if_index) corpo.push(h("h3", { class: "secao" }, "Interface " + d.snmp_if_index), faixaInterface(med));
    if (reinicioEm) corpo.push(h("div", { class: "notices" }, h("div", { class: "notice warn" }, icone("alerta"),
      h("span", {}, "O uptime diminuiu às " + hora(reinicioEm) + ": o equipamento reiniciou (ou o contador deu a volta)."))));
  } else {
    corpo.push(vazio("pulso", "Ainda não há medições",
      "Rode o coletor (python -m app.cli coletar), ligue o agendador ou avance os ciclos."));
  }
  const acessoPonto = await cardPontoAcesso(d);
  const metricas = h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("pulso"), "Tempo de resposta do SNMP"),
      h("span", { class: "muted" }, med.length + " medições mais recentes")), corpo);
  return shell(d.name, (TIPOS[d.type] || d.type) + " · " + (ESTADO_TEXTO[d.status] || d.status),
    [voltar, d.incident ? h("a", { class: "btn primary", href: "#/incidente/" + d.incident.id }, icone("alerta"), "Ver " + d.incident.code) : null],
    [h("div", { class: "grid cols" }, ident, hier), acessoPonto, metricas], "topologia");
}

// ---------- rede de acesso: clientes, ONUs e atendimento ----------
const COR_CLIENTE = { verde: ["Verde", "ok"], amarelo: ["Amarelo", "warn"], vermelho: ["Vermelho", "bad"],
                      cinza: ["Sem leitura", "mute"] };
const SITUACAO_CLIENTE = { ativo: "Ativo", suspenso: "Suspenso", cancelado: "Cancelado" };
const STATUS_ONU = { online: "Online", offline: "Offline", sem_leitura: "Sem leitura" };
const MOTIVO_CURTO = { los: "LOS: possível fibra ou conector", dying_gasp: "dying gasp: sem energia",
                       desconhecido: "motivo não informado" };
const ENCAMINHAMENTO = { vincular: "Vincular à falha de rede", remoto: "Tentativa remota", orientar: "Orientar o cliente",
                         visita: "Visita da equipe de campo", verificar_olt: "Verificar a OLT" };
const ESTADO_ATD = { remoto: ["Tentativa remota", "info"], orientacao: ["Cliente orientado", "info"],
                     visita: ["Visita", "warn"], vinculado: ["Vinculado à rede", "bad"],
                     escalado: ["Escalado para a rede", "bad"], resolvido: ["Resolvido", "ok"], cancelado: ["Cancelado", "mute"] };
const DIAGNOSTICO = { rede: "Falha de rede (CTO, splitter, fibra, OLT)", drop_conector: "Cabo drop ou conector",
                      onu: "ONU com defeito", roteador_wifi: "Roteador ou Wi-Fi do cliente",
                      energia_cliente: "Energia na casa do cliente", sem_defeito: "Sem defeito encontrado", outro: "Outro" };
const CANAL = { telefone: "Telefone", whatsapp: "WhatsApp", balcao: "Balcão", outro: "Outro" };
const TURNO = { manha: "Manhã", tarde: "Tarde" };
const AVISO_PESSOAL = "Não escreva nome, CPF, telefone ou endereço: esses dados ficam no ERP.";

const dbm = v => (v == null ? "—" : v.toFixed(1).replace(".", ",").replace("-", "−") + " dBm");
const corChip = c => chip(...(COR_CLIENTE[c] || [c, "mute"]));
const estadoAtdChip = e => chip(...(ESTADO_ATD[e] || [e, "mute"]));
const ligacaoCliente = id => "#/cliente/" + id;
const podeEditarClientes = () => ["noc", "gestor"].includes(state.user.role);
const diaMes = d => (d ? new Date(d + "T12:00:00").toLocaleDateString("pt-BR") : "");
const amanha = () => { const d = new Date(Date.now() + 86400000); return d.toISOString().slice(0, 10); };

// a conexão em uma linha, como o atendente fala com o cliente
function textoConexao(c) {
  if (!c.onu) return "Sem ONU cadastrada";
  if (c.status === "online") return "Online · sinal " + dbm(c.rx_dbm);
  if (c.status === "offline") return "Offline desde " + hora(c.status_desde) + (c.motivo ? " (" + MOTIVO_CURTO[c.motivo] + ")" : "");
  return "Sem leitura da OLT";
}

function campo(rotulo, id, controle, dica) {
  return h("label", { for: id }, rotulo, controle, dica ? h("span", { class: "dica" }, dica) : null);
}

const opcoes = (mapa, atual, vazioTexto) => [
  vazioTexto !== undefined ? h("option", { value: "" }, vazioTexto) : null,
  ...Object.entries(mapa).map(([v, t]) => h("option", { value: v, selected: v === atual }, t))];

async function enviar(form, fn) {
  const b = form.querySelector("[type=submit]");
  if (b) { b.disabled = true; b.classList.add("ocupado"); }
  try { await fn(); } catch (e) { toast(e.message); }
  finally { if (b) { b.disabled = false; b.classList.remove("ocupado"); } }
}

// ---------- lista de clientes ----------
function filtroClientes() {
  state.cf ||= { q: "", cor: "", situacao: "", ponto: "" };
  return state.cf;
}

function formularioCliente(pontos, atual, aoSalvar) {
  const v = atual || { codigo: "", onu: "", ponto: "", plano: "", situacao: "ativo", modelo: "" };
  const sufixo = atual ? "-e" : "-n";
  return h("form", { class: "form", onsubmit: ev => {
      ev.preventDefault();
      const f = ev.target, val = id => f.querySelector("#" + id + sufixo).value.trim();
      enviar(f, async () => {
        const corpo = { codigo: val("c-codigo"), onu: val("c-onu") || null, ponto: val("c-ponto") || null,
                        plano: val("c-plano") || null, situacao: val("c-situacao"), modelo: val("c-modelo") || null };
        const r = await api(atual ? "/clientes/" + atual.id : "/clientes", { method: atual ? "PUT" : "POST", json: corpo });
        aoSalvar(r);
      });
    } },
    campo("Código no ERP", "c-codigo" + sufixo, h("input", { id: "c-codigo" + sufixo, required: "", maxlength: "40", value: v.codigo,
      placeholder: "ex.: 100245" }), "A chave para achar o cliente no ERP"),
    campo("Nº de série da ONU", "c-onu" + sufixo, h("input", { id: "c-onu" + sufixo, maxlength: "40", value: v.onu || "",
      placeholder: "ex.: HWTC1A2B3C4D", autocomplete: "off" })),
    campo("Ligada na (CTO ou porta PON)", "c-ponto" + sufixo, h("select", { id: "c-ponto" + sufixo },
      h("option", { value: "" }, "—"), pontos.map(p => h("option", { value: p.nome, selected: p.nome === v.ponto },
        p.nome + " (" + (TIPOS[p.tipo] || p.tipo) + ")")))),
    campo("Plano", "c-plano" + sufixo, h("input", { id: "c-plano" + sufixo, maxlength: "60", value: v.plano || "",
      placeholder: "ex.: 500 Mega" }), "Só o nome ou a velocidade"),
    campo("Modelo da ONU", "c-modelo" + sufixo, h("input", { id: "c-modelo" + sufixo, maxlength: "40", value: v.modelo || "" })),
    campo("Situação", "c-situacao" + sufixo, h("select", { id: "c-situacao" + sufixo }, opcoes(SITUACAO_CLIENTE, v.situacao))),
    h("p", { class: "dica form-cab" }, "Cadastro pseudonimizado: nome, CPF, telefone e endereço ficam só no ERP do provedor (LGPD)."),
    h("div", { class: "form-fim" }, h("button", { class: "btn primary", type: "submit" }, icone(atual ? "check" : "mais"),
      atual ? "Salvar" : "Cadastrar")));
}

function painelImportarClientes() {
  const saida = h("div", {});
  const area = h("textarea", { id: "ci-csv", rows: "6", class: "mono", spellcheck: "false",
    placeholder: "codigo;onu;cto;plano;situacao\n100245;HWTC1A2B3C4D;CTO-05;500 Mega;ativo" });
  if (state.ciTexto) area.value = state.ciTexto;
  area.addEventListener("input", () => { state.ciTexto = area.value; });
  const arquivo = h("input", { type: "file", accept: ".csv,.txt,text/csv", "aria-label": "Arquivo CSV",
    onchange: ev => lerTexto(ev.target.files[0], t => { area.value = t; state.ciTexto = t; }) });
  const rodar = aplicar => async () => {
    try {
      const r = await api("/clientes/importar", { method: "POST", json: { csv: area.value, aplicar } });
      if (aplicar) { toast(r.criar + " criado(s) e " + r.atualizar + " atualizado(s).", "ok"); state.ciTexto = ""; desenhar(); return; }
      saida.replaceChildren(
        h("div", { class: "chips" }, chip(r.criar + " a criar", "ok"), chip(r.atualizar + " a atualizar", "info"),
          chip(r.iguais + " iguais", "mute"), chip(r.total_erros + " com erro", r.total_erros ? "bad" : "mute")),
        r.colunas_ignoradas.length ? h("div", { class: "notice info" }, icone("escudo"), h("span", {},
          "Colunas ignoradas, que não saem da memória: " + r.colunas_ignoradas.join(", ") + ".")) : null,
        r.erros.length ? h("div", { class: "notice bad" }, icone("erro"), h("span", {},
          r.erros.slice(0, 8).map(e => "Linha " + e.linha + ": " + e.erros.join(" ")).join(" · "))) : null,
        h("div", { class: "chips" }, botao("Importar", rodar(true), "primary", "importar")));
    } catch (e) { toast(e.message); }
  };
  return h("details", { class: "card dobra", open: state.ciAberto ? "" : false,
      ontoggle: ev => { state.ciAberto = ev.target.open; } },
    h("summary", {}, icone("importar"), "Importar do ERP (CSV)"),
    h("p", { class: "muted" }, "Colunas reconhecidas: código, ONU (serial), CTO ou porta PON, plano, situação e modelo. "
      + "As outras colunas do relatório (nome, CPF, endereço) são ignoradas. Primeiro a análise; nada é gravado até você importar, e é tudo ou nada."),
    h("div", { class: "chips" }, arquivo), area,
    h("div", { class: "chips" }, botao("Analisar", rodar(false), "ghost", "buscar")), saida);
}

function painelConfigAcesso(cfg) {
  const l = cfg.limites;
  const num = (id, v, rotulo, dica) => campo(rotulo, id, h("input", { id, type: "number", step: "0.5", value: v, required: "" }), dica);
  return h("details", { class: "card dobra", open: state.cfgAberto ? "" : false,
      ontoggle: ev => { state.cfgAberto = ev.target.open; } },
    h("summary", {}, icone("chave"), "Limites de sinal, OLTs e roteadores"),
    h("form", { class: "form", onsubmit: ev => {
        ev.preventDefault();
        const f = ev.target, n = id => Number(f.querySelector("#" + id).value);
        enviar(f, async () => {
          await api("/acesso/limites", { method: "PUT", json: { bom: n("l-bom"), minimo: n("l-min"), maximo: n("l-max"),
            quedas_amarelo: n("l-quedas") } });
          toast("Limites salvos.", "ok");
          desenhar();
        });
      } },
      num("l-bom", l.bom, "Sinal bom a partir de (dBm)", "Abaixo disso: amarelo"),
      num("l-min", l.minimo, "Sinal mínimo (dBm)", "Abaixo disso: vermelho"),
      num("l-max", l.maximo, "Sinal máximo (dBm)", "Acima disso: saturado (vermelho)"),
      num("l-quedas", l.quedas_amarelo, "Quedas em 24 h para amarelo", null),
      h("p", { class: "dica form-cab" }, "Padrão: GPON classe B+ (−8 a −25 verde, −25 a −27 amarelo). Óptica classe C+ tolera sinais mais fracos."),
      h("div", { class: "form-fim" }, h("button", { class: "btn primary", type: "submit" }, icone("check"), "Salvar limites"))),
    h("h3", { class: "secao" }, "Roteadores dos clientes (TR-069)"),
    h("div", { class: "chips" },
      h("select", { "aria-label": "Gerência dos roteadores", onchange: async ev => {
          try {
            await api("/acesso/acs", { method: "PUT", json: { acs: ev.target.value || null } });
            toast("Gerência dos roteadores salva.", "ok");
            desenhar(true);
          } catch (e) { toast(e.message); }
        } }, opcoes(cfg.acs_modos, cfg.acs || "", "Sem gerência TR-069")),
      cfg.acs === "genieacs" ? chip(cfg.acs_onde === "coletor" ? "Lido pelo coletor remoto (ACS_URL do coletor)"
        : "Lido pela plataforma (ACS_URL do .env)", "info") : null),
    h("p", { class: "dica" }, "O endereço do GenieACS fica no .env da plataforma ou no coletor remoto, nunca nesta tela."),
    h("h3", { class: "secao" }, "Como cada OLT é lida"),
    h("table", { class: "tabela cartoes" }, h("thead", {}, h("tr", {}, h("th", {}, "OLT"), h("th", {}, "Adaptador"))),
      h("tbody", {}, cfg.olts.map(o => h("tr", {}, celula("OLT", h("a", { href: ligacao(o.nome) }, o.nome)),
        celula("Adaptador", h("select", { "aria-label": "Adaptador de " + o.nome, onchange: async ev => {
            try {
              await api("/acesso/olts/" + encodeURIComponent(o.nome), { method: "PUT", json: { adaptador: ev.target.value || null } });
              toast("Adaptador de " + o.nome + " salvo.", "ok");
            } catch (e) { toast(e.message); }
          } }, opcoes(cfg.adaptadores, o.adaptador || "", "Não ler as ONUs"))))))),
    h("p", { class: "dica" }, "Cada fabricante de OLT usa OIDs próprios. O adaptador isola essa diferença; o do laboratório é o simulador."));
}

async function telaClientes() {
  const f = filtroClientes();
  const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString();
  const pode = podeEditarClientes();
  const [lista, pontos, cfg] = await Promise.all([api("/clientes" + (qs ? "?" + qs : "")),
    pode ? api("/clientes/pontos") : Promise.resolve([]),
    state.user.role === "gestor" ? api("/acesso/config") : Promise.resolve(null)]);
  const filtrar = (k, v) => { f[k] = v; desenhar(); };
  const busca = h("form", { class: "filtros", role: "search", onsubmit: ev => {
      ev.preventDefault(); filtrar("q", ev.target.querySelector("#cq").value.trim()); } },
    h("input", { id: "cq", type: "search", value: f.q, placeholder: "Código, nº de série ou CTO", "aria-label": "Buscar cliente" }),
    h("select", { "aria-label": "Cor", onchange: ev => filtrar("cor", ev.target.value) },
      opcoes(Object.fromEntries(Object.entries(COR_CLIENTE).map(([k, v]) => [k, v[0]])), f.cor, "Todas as cores")),
    h("select", { "aria-label": "Situação", onchange: ev => filtrar("situacao", ev.target.value) },
      opcoes(SITUACAO_CLIENTE, f.situacao, "Todas as situações")),
    h("button", { class: "btn", type: "submit" }, icone("buscar"), "Buscar"),
    f.ponto ? h("button", { class: "btn ghost", type: "button", onclick: () => filtrar("ponto", "") }, icone("fechar"),
      "Ponto: " + f.ponto) : null);
  const resumo = h("div", { class: "chips" }, Object.entries(COR_CLIENTE).map(([k, [t, c]]) =>
    h("button", { type: "button", class: "chip " + c + (f.cor === k ? " on" : ""), "aria-pressed": String(f.cor === k),
      onclick: () => filtrar("cor", f.cor === k ? "" : k) }, t + ": " + lista.por_cor[k])));
  const tabela = h("table", { class: "tabela cartoes" },
    h("thead", {}, h("tr", {}, ["Cliente", "Cor", "Conexão", "ONU", "Ligada na", "Plano", "Situação"].map(t => h("th", {}, t)))),
    h("tbody", {}, lista.itens.map(c => h("tr", { class: "clicavel", onclick: () => { location.hash = ligacaoCliente(c.id); } },
      celula("Cliente", h("a", { href: ligacaoCliente(c.id) }, h("strong", {}, c.codigo))),
      celula("Cor", corChip(c.cor)),
      celula("Conexão", textoConexao(c)),
      celula("ONU", h("span", { class: "mono" }, c.onu || "—")),
      celula("Ligada na", c.ponto ? c.ponto + (c.olt ? " · " + c.olt : "") : "—"),
      celula("Plano", c.plano || "—"),
      celula("Situação", SITUACAO_CLIENTE[c.situacao] || c.situacao)))));
  const novo = pode ? h("details", { class: "card dobra", open: state.cnAberto ? "" : false,
      ontoggle: ev => { state.cnAberto = ev.target.open; } },
    h("summary", {}, icone("mais"), "Novo cliente"),
    formularioCliente(pontos, null, r => { toast("Cliente " + r.codigo + " cadastrado.", "ok"); state.cnAberto = false;
      location.hash = ligacaoCliente(r.id); })) : null;
  const recontar = pode ? botao("Contar clientes por CTO", async () => {
    try {
      const r = await api("/clientes/recontar", { method: "POST" });
      toast(r.alterados.length ? r.alterados.length + " ponto(s) com a contagem atualizada pelo cadastro."
        : "As contagens já batem com o cadastro.", "ok");
    } catch (e) { toast(e.message); }
  }, "ghost", "camadas") : null;
  return shell("Clientes", "Cadastro técnico e estado da conexão de cada cliente (ONU)",
    [botao("Atualizar", () => desenhar(), "ghost", "restaurar"), recontar], [
      novo,
      h("div", { class: "card" },
        h("div", { class: "card-cab" }, h("h3", {}, icone("casa"), lista.total + " cliente(s)"), resumo),
        busca,
        lista.itens.length ? h("div", { class: "tabela-caixa" }, tabela)
          : vazio("casa", "Nenhum cliente neste filtro", pode ? "Cadastre um cliente ou importe a lista do ERP." : null),
        lista.total > lista.itens.length ? h("p", { class: "muted" }, "Mostrando " + lista.itens.length + " de " + lista.total
          + ". Use a busca para refinar.") : null),
      pode ? painelImportarClientes() : null,
      cfg ? painelConfigAcesso(cfg) : null,
    ], "clientes");
}

// ---------- ficha do cliente ----------
function graficoSinal(amostras, lim) {
  const L = 560, A = 180, esq = 46, dir = 10, cima = 10, baixo = 24;
  const ymin = -32, ymax = -6;
  const y = v => cima + (ymax - Math.max(ymin, Math.min(ymax, v))) / (ymax - ymin) * (A - cima - baixo);
  const tempos = amostras.map(a => new Date(a.at).getTime());
  const t1 = Math.max(Date.now(), ...tempos), t0 = Math.min(t1 - 3600000, ...tempos);
  const x = t => esq + (t - t0) / Math.max(1, t1 - t0) * (L - esq - dir);
  const partes = [
    svg("rect", { x: esq, y: y(lim.bom), width: L - esq - dir, height: y(lim.minimo) - y(lim.bom), class: "g-faixa-warn" }),
    svg("rect", { x: esq, y: y(lim.minimo), width: L - esq - dir, height: y(ymin) - y(lim.minimo), class: "g-faixa-bad" }),
  ];
  for (const v of [-10, -15, -20, -25, -30]) {
    partes.push(svg("line", { x1: esq, x2: L - dir, y1: y(v), y2: y(v), class: "g-grade" }),
      svg("text", { x: esq - 6, y: y(v) + 3.5, class: "g-rotulo", "text-anchor": "end" }, String(v).replace("-", "−")));
  }
  partes.push(svg("text", { x: esq, y: A - 6, class: "g-rotulo" }, new Date(t0).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })),
    svg("text", { x: L - dir, y: A - 6, class: "g-rotulo", "text-anchor": "end" }, "agora"));
  if (amostras.length) {
    // o sinal vale até a próxima amostra (grava quando muda 1 dB ou a cada hora): degraus
    let d = "";
    amostras.forEach((a, i) => {
      const px = x(tempos[i]), py = y(a.rx_dbm);
      d += (i ? " H" + px.toFixed(1) + " V" : "M" + px.toFixed(1) + " ") + py.toFixed(1);
    });
    d += " H" + x(t1).toFixed(1);
    partes.push(svg("path", { d, class: "g-linha" }));
    const u = amostras[amostras.length - 1];
    partes.push(svg("circle", { cx: x(t1), cy: y(u.rx_dbm), r: 4, class: "g-ponto" },
      svg("title", {}, "Último registro: " + dbm(u.rx_dbm))));
  }
  return svg("svg", { viewBox: "0 0 " + L + " " + A, class: "grafico grafico-sinal", role: "img",
                      "aria-label": "Sinal óptico recebido pela ONU nos últimos 7 dias, em dBm" }, partes);
}

function formAtendimento(c) {
  const s = state.fa && state.fa.id === c.id ? state.fa : (state.fa = { id: c.id, canal: "telefone", relato: "",
    enc: c.sugestao.codigo, sug: c.sugestao.codigo, just: "", data: amanha(), turno: "manha" });
  if (s.sug !== c.sugestao.codigo) {        // a conexão mudou e a sugestão também: o formulário acompanha
    if (s.enc === s.sug) s.enc = c.sugestao.codigo;
    s.sug = c.sugestao.codigo;
  }
  const guardar = (k, v) => { s[k] = v; };
  const muda = s.enc !== c.sugestao.codigo;
  return h("form", { class: "form", onsubmit: ev => {
      ev.preventDefault();
      enviar(ev.target, async () => {
        const r = await api("/clientes/" + c.id + "/atendimentos", { method: "POST", json: {
          canal: s.canal, relato: s.relato || null, encaminhamento: s.enc, justificativa: muda ? s.just : null,
          data_visita: s.enc === "visita" ? s.data || null : null, turno: s.enc === "visita" ? s.turno || null : null } });
        state.fa = null;
        toast(r.code + " registrado: " + ENCAMINHAMENTO[r.encaminhamento] + ".", "ok");
        location.hash = "#/atendimento/" + r.id;
      });
    } },
    campo("Canal", "fa-canal", h("select", { id: "fa-canal", onchange: ev => guardar("canal", ev.target.value) }, opcoes(CANAL, s.canal))),
    campo("Encaminhamento", "fa-enc", h("select", { id: "fa-enc", onchange: ev => { guardar("enc", ev.target.value); desenhar(true); } },
      Object.entries(ENCAMINHAMENTO).filter(([k]) => k !== "vincular" || c.falha_coletiva)
        .map(([k, t]) => h("option", { value: k, selected: k === s.enc }, t + (k === c.sugestao.codigo ? " (sugerido)" : ""))))),
    s.enc === "visita" ? campo("Data da visita", "fa-data", h("input", { id: "fa-data", type: "date", value: s.data, min: amanha().slice(0, 10),
      onchange: ev => guardar("data", ev.target.value) })) : null,
    s.enc === "visita" ? campo("Turno", "fa-turno", h("select", { id: "fa-turno", onchange: ev => guardar("turno", ev.target.value) },
      opcoes(TURNO, s.turno))) : null,
    h("label", { for: "fa-relato", class: "largo" }, "O que o cliente relata",
      h("input", { id: "fa-relato", maxlength: "300", value: s.relato, placeholder: "ex.: internet caindo à noite",
        oninput: ev => guardar("relato", ev.target.value) }), h("span", { class: "dica" }, AVISO_PESSOAL)),
    muda ? h("label", { for: "fa-just", class: "largo" }, "Por que mudar a sugestão",
      h("input", { id: "fa-just", required: "", maxlength: "300", value: s.just,
        placeholder: "ex.: cliente já reiniciou o roteador duas vezes", oninput: ev => guardar("just", ev.target.value) }),
      h("span", { class: "dica" }, "Fica registrado para comparar a sugestão com o que foi decidido")) : null,
    h("div", { class: "form-fim" }, h("button", { class: "btn primary", type: "submit" }, icone("check"), "Registrar atendimento")));
}

function tabelaAtendimentos(lista, comCliente = true) {
  return h("table", { class: "tabela cartoes" },
    h("thead", {}, h("tr", {}, ["Código", comCliente ? "Cliente" : null, "Estado", "Encaminhamento", "Visita", "Aberto"]
      .filter(Boolean).map(t => h("th", {}, t)))),
    h("tbody", {}, lista.map(a => h("tr", { class: "clicavel", onclick: () => { location.hash = "#/atendimento/" + a.id; } },
      celula("Código", h("a", { href: "#/atendimento/" + a.id }, a.code)),
      comCliente ? celula("Cliente", h("a", { href: ligacaoCliente(a.cliente_id), onclick: ev => ev.stopPropagation() }, a.cliente)) : null,
      celula("Estado", estadoAtdChip(a.estado)),
      celula("Encaminhamento", h("span", { class: "chips" }, ENCAMINHAMENTO[a.encaminhamento],
        a.encaminhamento !== a.sugestao ? chip("sugerido: " + ENCAMINHAMENTO[a.sugestao], "mute") : null,
        a.incident_code ? chip(a.incident_code, "bad") : null)),
      celula("Visita", a.data_visita ? diaMes(a.data_visita) + (a.turno ? " · " + TURNO[a.turno] : "") : "—"),
      celula("Aberto", quando(a.aberto_em) + " · " + a.aberto_por)))));
}

async function telaCliente(id) {
  const voltar = h("a", { class: "btn", href: "#/clientes" }, icone("voltar"), "Clientes");
  let c;
  try {
    if (!/^\d+$/.test(id || "")) throw new Error("Cliente inválido");
    c = await api("/clientes/" + id);
  } catch (e) {
    if (!state.user) throw e;
    return shell("Cliente", "", [voltar], h("div", { class: "card" }, vazio("erro", "Não foi possível abrir o cliente", e.message)), "clientes");
  }
  const pode = podeEditarClientes();
  const info = linhas => h("dl", { class: "info" }, linhas.filter(Boolean).flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
  const caminho = c.caminho.length ? h("span", { class: "caminho" }, c.caminho.slice().reverse().flatMap((n, i) =>
    [i ? h("span", { class: "muted", "aria-hidden": "true" }, " → ") : null, h("a", { href: ligacao(n) }, n)])) : "—";
  const coletiva = c.falha_coletiva ? h("div", { class: "notice bad", role: "status" }, icone("alerta"), h("span", {},
    h("strong", {}, "Falha em andamento em " + c.falha_coletiva.raiz + ": "),
    h("a", { href: "#/incidente/" + c.falha_coletiva.id }, c.falha_coletiva.code + " · " + c.falha_coletiva.priority),
    c.falha_coletiva.causa_provavel ? " · " + c.falha_coletiva.causa_provavel : "",
    ". Diga ao cliente que é uma falha geral, já em atendimento; não abra chamado duplicado.")) : null;
  const conexao = h("div", { class: "card conexao " + c.cor },
    h("div", { class: "card-cab" }, h("h3", {}, icone("pulso"), "Conexão"), corChip(c.cor)),
    h("p", { class: "conexao-linha" }, textoConexao(c)),
    h("p", { class: "muted" }, c.porque),
    info([
      ["ONU", c.onu ? h("span", {}, h("span", { class: "mono" }, c.onu), c.modelo ? " · " + c.modelo : "") : "—"],
      ["Caminho", caminho],
      ["Quedas em 24 h", String(c.quedas_24h)],
      c.status === "offline" && c.motivo_texto ? ["Motivo da queda", c.motivo_texto] : null,
      ["Última leitura", quando(c.ultima_leitura)],
    ]));
  const cadastro = state.editarCliente === c.id && pode
    ? h("div", { class: "card" }, h("div", { class: "card-cab" }, h("h3", {}, "Editar cadastro"),
        botao("Cancelar", () => { state.editarCliente = null; desenhar(); }, "ghost", "fechar")),
      formularioCliente(state.pontosCache || [], c, () => { state.editarCliente = null; toast("Cadastro salvo.", "ok"); desenhar(); }))
    : h("div", { class: "card" }, h("div", { class: "card-cab" }, h("h3", {}, "Cadastro"),
        pode ? botao("Editar", async () => { state.pontosCache = await api("/clientes/pontos"); state.editarCliente = c.id; desenhar(); },
          "ghost", "reparar") : null),
      info([["Código no ERP", h("strong", {}, c.codigo)], ["Plano", c.plano || "—"],
        ["Situação", SITUACAO_CLIENTE[c.situacao] || c.situacao], ["Ligada na", c.ponto || "—"]]),
      h("p", { class: "dica" }, "Nome, CPF, telefone e endereço: consulte no ERP pelo código."));
  const quedas = c.quedas.length ? h("table", { class: "tabela cartoes" },
      h("thead", {}, h("tr", {}, ["Início", "Duração", "Motivo"].map(t => h("th", {}, t)))),
      h("tbody", {}, c.quedas.map(q => h("tr", {}, celula("Início", quando(q.inicio)),
        celula("Duração", q.fim ? duracaoCurta(q.duracao_s) : chip("em andamento", "bad")),
        celula("Motivo", q.motivo ? MOTIVO_CURTO[q.motivo] : "—")))))
    : h("p", { class: "muted" }, "Nenhuma queda nos últimos 30 dias.");
  const sinal = h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("pulso"), "Sinal óptico (RX) · 7 dias"),
      h("span", { class: "muted" }, "faixa amarela: degradado · vermelha: abaixo do mínimo")),
    graficoSinal(c.sinal, c.limites));
  const sug = c.sugestao;
  const atend = h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("fone"), "Atendimento")),
    h("div", { class: "notice info" }, icone("info"), h("span", {}, h("strong", {}, "Sugestão: " + sug.titulo + ". "), sug.texto)),
    pode && c.situacao !== "cancelado" ? h("details", { class: "dobra-interna", open: state.faAberto === c.id ? "" : false,
        ontoggle: ev => { state.faAberto = ev.target.open ? c.id : null; } },
      h("summary", {}, icone("mais"), "Registrar atendimento"), formAtendimento(c)) : null,
    c.atendimentos.length ? h("div", { class: "tabela-caixa secao" }, tabelaAtendimentos(c.atendimentos, false))
      : h("p", { class: "muted secao" }, "Nenhum atendimento registrado para este cliente."));
  const simular = state.user.role === "noc" && c.onu ? h("div", { class: "card" },
    h("h3", {}, icone("raio"), "Simulação (laboratório)"),
    h("p", { class: "muted" }, "Mexe só na ONU deste cliente, no simulador de OLT. Avance o ciclo para a coleta ler."),
    h("div", { class: "chips" },
      botao("Fibra rompida (LOS)", () => simular("/simulate/onu/" + c.id + "/los", "ONU com LOS. Avance o ciclo."), "danger", "raio"),
      botao("Falta de energia", () => simular("/simulate/onu/" + c.id + "/energia", "ONU sem energia. Avance o ciclo."), "ghost", "raio"),
      botao("Sinal degradado", () => simular("/simulate/onu/" + c.id + "/atenuar", "Sinal 7 dB pior. Avance o ciclo."), "ghost", "pulso"),
      botao("Normalizar", () => simular("/simulate/onu/" + c.id + "/normal", "ONU normal. Avance o ciclo."), "ghost", "reparar"),
      botao("Avançar ciclo", () => simular("/simulate/ciclo", "Ciclo avançado"), "primary", "avancar"))) : null;
  return shell("Cliente " + c.codigo, textoConexao(c), [voltar], [
    coletiva,
    h("div", { class: "grid cols" }, conexao, cadastro),
    cardRoteador(c),
    sinal,
    atend,
    h("div", { class: "card" }, h("h3", {}, "Últimas quedas"), quedas),
    simular,
  ], "clientes");
}

function duracaoCurta(seg) {
  if (seg < 60) return seg + " s";
  if (seg < 3600) return Math.round(seg / 60) + " min";
  return Math.floor(seg / 3600) + " h " + Math.round((seg % 3600) / 60) + " min";
}


// ---------- roteador do cliente (TR-069) ----------
const ESTADO_TAREFA = { pendente: ["Pendente", "warn"], feita: ["Feito", "ok"], falhou: ["Falhou", "bad"] };

function cardRoteador(c) {
  const r = c.roteador;
  if (!r || !r.modo) return null;
  const cpe = r.cpe;
  const pode = podeEditarClientes();
  const reiniciar = pode && cpe ? botao("Reiniciar roteador", async () => {
    if (!confirm("Reiniciar o roteador do cliente " + c.codigo + "? A internet dele cai por 1 a 2 minutos.")) return;
    try {
      const t = await api("/clientes/" + c.id + "/roteador/reiniciar", { method: "POST" });
      toast(t.estado === "feita" ? (t.resultado || "Roteador reiniciado.") : t.estado === "pendente"
        ? "Pedido enviado: o coletor repassa ao roteador no próximo ciclo." : (t.resultado || "Não foi possível reiniciar."),
        t.estado === "falhou" ? "bad" : "ok");
    } catch (e) { toast(e.message); }
    desenhar(true);
  }, "ghost", "restaurar") : null;
  const info = linhas => h("dl", { class: "info" }, linhas.filter(Boolean).flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
  let corpo;
  if (!cpe) {
    corpo = vazio("info", "O ACS ainda não conhece este roteador",
      "Ele aparece aqui depois do primeiro contato com a gerência TR-069 (" + (r.descricao || r.modo) + ").");
  } else {
    const wifiDesligado = cpe.wifi.length && !cpe.wifi.some(w => w.ativo);
    corpo = [
      cpe.sem_contato ? h("div", { class: "notice warn" }, icone("alerta"), h("span", {},
        "O roteador não fala com a gerência há mais de um dia: pode estar desligado ou desconectado da ONU.")) : null,
      wifiDesligado ? h("div", { class: "notice warn" }, icone("alerta"), h("span", {},
        "O Wi-Fi está desligado em todas as bandas: os aparelhos sem cabo ficam sem internet.")) : null,
      info([
        ["Aparelho", [cpe.fabricante, cpe.modelo].filter(Boolean).join(" ") || "—"],
        ["Último contato", cpe.ultimo_contato ? quando(cpe.ultimo_contato) + " (" + atras(cpe.ultimo_contato) + ")" : "nunca"],
        ["Ligado há", cpe.uptime_s != null ? (cpe.uptime_s < 600 ? "menos de 10 min (reiniciou há pouco)" : duracao(cpe.uptime_s)) : "—"],
        ["Wi-Fi", cpe.wifi.length ? h("span", { class: "chips" }, cpe.wifi.map(w => chip(w.banda + (w.ativo ? " ligado" : " desligado"), w.ativo ? "ok" : "bad"))) : "—"],
        ["Aparelhos conectados", cpe.aparelhos != null ? String(cpe.aparelhos) : "—"],
        ["Firmware", cpe.firmware || "—"],
      ]),
      h("p", { class: "dica" }, "Por LGPD, o ProvNOC não guarda o nome da rede, a senha nem a lista de aparelhos: só quantos estão conectados."),
    ];
  }
  const tarefas = r.tarefas.length ? h("ul", { class: "lista-curta" }, r.tarefas.map(t => h("li", {},
    chip(...(ESTADO_TAREFA[t.estado] || [t.estado, "mute"])), " Reinício pedido por " + t.pedida_por + " em " + quando(t.pedida_em)
    + (t.resultado ? " · " + t.resultado : "")))) : null;
  const sim = state.user.role === "noc" && cpe ? h("div", { class: "chips" }, h("span", { class: "rotulo muted" }, "Simulação:"),
    botao("Sem contato", () => simular("/simulate/roteador/" + c.id + "/sem_contato", "O roteador parou de falar com o ACS. Avance o ciclo."), "ghost", "raio"),
    botao("Wi-Fi desligado", () => simular("/simulate/roteador/" + c.id + "/wifi_desligado", "Wi-Fi desligado. Avance o ciclo."), "ghost", "raio"),
    botao("Normal", () => simular("/simulate/roteador/" + c.id + "/normal", "Roteador normal. Avance o ciclo."), "ghost", "reparar")) : null;
  return h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("servidor"), "Roteador do cliente (TR-069)"), reiniciar),
    corpo, tarefas, sim);
}

// ---------- atendimentos ----------
async function telaAtendimentos() {
  const tecnico = state.user.role === "tecnico";
  state.fatd ||= "abertos";
  const filtros = { abertos: "Abertos", visita: "Visitas", vinculado: "Vinculados à rede", escalado: "Escalados",
                    resolvido: "Resolvidos", cancelado: "Cancelados", "": "Todos" };
  const [lista, met] = await Promise.all([api("/atendimentos" + (state.fatd ? "?estado=" + state.fatd : "")),
    tecnico ? Promise.resolve(null) : api("/atendimentos/metricas")]);
  const seletor = h("select", { "aria-label": "Filtro", onchange: ev => { state.fatd = ev.target.value; desenhar(); } },
    Object.entries(filtros).map(([v, t]) => h("option", { value: v, selected: v === state.fatd }, t)));
  const pct = v => (v == null ? "—" : v.toLocaleString("pt-BR") + "%");
  const metricas = met ? h("div", { class: "grid kpis" },
    h("div", { class: "card kpi " + (met.acerto_sugestao == null ? "" : met.acerto_sugestao >= 80 ? "ok" : "warn") },
      h("span", {}, "Acerto da sugestão"), h("span", { class: "kpi-ic" }, icone("check")), h("strong", {}, pct(met.acerto_sugestao)),
      h("small", {}, met.avaliados ? "Em " + met.avaliados + " atendimento(s) com diagnóstico" : "Aparece quando houver atendimentos resolvidos")),
    h("div", { class: "card kpi" }, h("span", {}, "NOC seguiu a sugestão"), h("span", { class: "kpi-ic" }, icone("pessoas")),
      h("strong", {}, pct(met.concordancia_noc)), h("small", {}, met.total + " atendimento(s) no total")),
    h("div", { class: "card kpi " + (met.visitas_evitaveis ? "warn" : "") }, h("span", {}, "Visitas que não precisavam"),
      h("span", { class: "kpi-ic" }, icone("casa")), h("strong", {}, met.visitas_evitaveis + " de " + met.visitas),
      h("small", {}, "O técnico achou um defeito que se resolvia à distância ou na rede")),
    h("div", { class: "card kpi " + (met.abertos ? "warn" : "ok") }, h("span", {}, "Em aberto"), h("span", { class: "kpi-ic" }, icone("relogio")),
      h("strong", {}, String(met.abertos)), h("small", {}, "Tentativa remota, visita, vinculados e escalados"))) : null;
  return shell(tecnico ? "Minha fila de campo" : "Atendimentos",
    tecnico ? "Visitas e pedidos escalados; pensada para o celular" : "Pedidos dos clientes, com a sugestão do sistema e a decisão do NOC",
    [seletor], [
      metricas,
      h("div", { class: "card" }, h("div", { class: "card-cab" }, h("h3", {}, icone("fone"), lista.length + " atendimento(s)")),
        lista.length ? h("div", { class: "tabela-caixa" }, tabelaAtendimentos(lista))
          : vazio("ok", "Nada neste filtro", tecnico ? "Nenhuma visita na fila." : "Os pedidos são registrados na ficha do cliente.")),
    ], "atendimentos");
}

function acoesAtendimento(a) {
  const papel = state.user.role;
  const aberto = ["remoto", "orientacao", "visita", "vinculado", "escalado"].includes(a.estado);
  if (!aberto) return null;
  const doNoc = ["noc", "gestor"].includes(papel);
  const campo_ = ["visita", "escalado"].includes(a.estado);
  const acoes = {};
  if (doNoc && a.estado !== "visita") acoes.visita = "Encaminhar para visita";
  if (doNoc && a.estado !== "vinculado") acoes.vincular = "Vincular à falha de rede";
  if (papel === "tecnico" && campo_ && !a.tecnico) acoes.assumir = "Assumir a visita";
  if ((doNoc || (papel === "tecnico" && campo_)) && a.estado === "visita") acoes.ausente = "Cliente ausente (reagendar)";
  if ((doNoc || (papel === "tecnico" && campo_)) && a.estado !== "vinculado" && a.estado !== "escalado") acoes.escalar = "Escalar para a rede";
  if (doNoc || (papel === "tecnico" && campo_)) acoes.resolver = "Resolver";
  if (doNoc) acoes.cancelar = "Cancelar";
  const nomes = Object.keys(acoes);
  if (!nomes.length) return null;
  const s = state.aa && state.aa.id === a.id && acoes[state.aa.acao] ? state.aa
    : (state.aa = { id: a.id, acao: nomes.includes("resolver") ? "resolver" : nomes[0], nota: "", diag: "", sol: "", data: amanha(), turno: "manha" });
  const g = (k, v) => { s[k] = v; };
  const precisaNota = ["escalar", "cancelar"].includes(s.acao);
  return h("div", { class: "card" }, h("h3", {}, "Ações"),
    h("form", { class: "form", onsubmit: ev => {
        ev.preventDefault();
        enviar(ev.target, async () => {
          await api("/atendimentos/" + a.id + "/" + s.acao, { method: "POST", json: {
            nota: s.nota || null, diagnostico: s.acao === "resolver" ? s.diag : null, solucao: s.acao === "resolver" ? s.sol || null : null,
            data_visita: s.acao === "visita" ? s.data || null : null, turno: s.acao === "visita" ? s.turno : null } });
          toast(acoes[s.acao] + ": feito.", "ok");
          state.aa = null;
          desenhar();
        });
      } },
      campo("Ação", "aa-acao", h("select", { id: "aa-acao", onchange: ev => { g("acao", ev.target.value); desenhar(true); } },
        nomes.map(k => h("option", { value: k, selected: k === s.acao }, acoes[k])))),
      s.acao === "visita" ? campo("Data", "aa-data", h("input", { id: "aa-data", type: "date", value: s.data, min: amanha(),
        onchange: ev => g("data", ev.target.value) })) : null,
      s.acao === "visita" ? campo("Turno", "aa-turno", h("select", { id: "aa-turno", onchange: ev => g("turno", ev.target.value) },
        opcoes(TURNO, s.turno))) : null,
      s.acao === "resolver" ? campo("O que foi encontrado", "aa-diag", h("select", { id: "aa-diag", required: "",
        onchange: ev => g("diag", ev.target.value) }, opcoes(DIAGNOSTICO, s.diag, "Escolha…")),
        "Compara com a sugestão do sistema") : null,
      s.acao === "resolver" ? h("label", { for: "aa-sol", class: "largo" }, "Solução",
        h("input", { id: "aa-sol", maxlength: "300", value: s.sol, placeholder: "ex.: conector limpo e drop refeito",
          oninput: ev => g("sol", ev.target.value) })) : null,
      h("label", { for: "aa-nota", class: "largo" }, precisaNota ? "Descrição (obrigatória)" : "Observação",
        h("input", { id: "aa-nota", maxlength: "300", value: s.nota, required: precisaNota ? "" : false,
          placeholder: s.acao === "escalar" ? "ex.: CTO sem sinal na porta 3" : s.acao === "resolver"
            ? "obrigatória se a conexão não estiver verde" : "", oninput: ev => g("nota", ev.target.value) }),
        h("span", { class: "dica" }, AVISO_PESSOAL)),
      h("div", { class: "form-fim" }, h("button", { class: "btn primary", type: "submit" }, icone("check"), acoes[s.acao]))));
}

async function telaAtendimento(id) {
  const voltar = h("a", { class: "btn", href: "#/atendimentos" }, icone("voltar"), "Atendimentos");
  let a;
  try {
    if (!/^\d+$/.test(id || "")) throw new Error("Atendimento inválido");
    a = await api("/atendimentos/" + id);
  } catch (e) {
    if (!state.user) throw e;
    return shell("Atendimento", "", [voltar], h("div", { class: "card" }, vazio("erro", "Não foi possível abrir o atendimento", e.message)), "atendimentos");
  }
  const r = a.retrato || {};
  const info = linhas => h("dl", { class: "info" }, linhas.filter(Boolean).flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
  return shell(a.code + " · cliente " + a.cliente, "Aberto em " + quando(a.aberto_em) + " por " + a.aberto_por + " · " + CANAL[a.canal],
    [voltar, h("a", { class: "btn primary", href: ligacaoCliente(a.cliente_id) }, icone("casa"), "Ficha do cliente")], [
      h("div", { class: "chips" }, estadoAtdChip(a.estado), chip(ENCAMINHAMENTO[a.encaminhamento], "info"),
        a.sugestao !== a.encaminhamento ? chip("Sugerido: " + ENCAMINHAMENTO[a.sugestao], "mute") : chip("Seguiu a sugestão", "ok"),
        a.acertou === true ? chip("Sugestão confirmada pelo diagnóstico", "ok") : a.acertou === false ? chip("Sugestão não bateu com o diagnóstico", "warn") : null),
      h("div", { class: "grid cols" },
        h("div", { class: "card" }, h("h3", {}, "Retrato da conexão na abertura"), info([
          ["Cor", h("span", { class: "chips" }, corChip(r.cor), h("span", {}, r.porque || ""))],
          ["ONU", h("span", { class: "mono" }, r.onu || "—")],
          ["Ligada na", r.ponto || "—"],
          ["Sinal", dbm(r.rx_dbm)],
          ["Quedas em 24 h", String(r.quedas_24h ?? "—")],
          r.falha_coletiva ? ["Falha coletiva", r.falha_coletiva] : null])),
        h("div", { class: "card" }, h("h3", {}, "Pedido"), info([
          ["Relato", a.relato || "—"],
          a.justificativa ? ["Mudou a sugestão porque", a.justificativa] : null,
          a.incident_code ? ["Chamado de rede", h("a", { href: "#/incidente/" + a.incident_id }, a.incident_code)] : null,
          a.data_visita ? ["Visita", diaMes(a.data_visita) + (a.turno ? " · " + TURNO[a.turno] : "")] : null,
          a.tecnico ? ["Técnico", a.tecnico] : null,
          a.diagnostico ? ["Encontrado", DIAGNOSTICO[a.diagnostico]] : null,
          a.solucao ? ["Solução", a.solucao] : null,
          a.cor_ao_fechar ? ["Conexão ao fechar", corChip(a.cor_ao_fechar)] : null]))),
      acoesAtendimento(a),
      h("div", { class: "card" }, h("h3", {}, "Linha do tempo"),
        h("ol", { class: "linha" }, a.eventos.map(e => h("li", {}, h("time", {}, quando(e.at) + " · " + e.autor), h("span", {}, e.descricao))))),
    ], "atendimentos");
}

// ---------- resumo no painel e nos equipamentos ----------
function cardAcesso(res) {
  if (!res || !res.clientes) return null;
  const t = res.totais;
  const irPara = ponto => () => { state.cf = { q: "", cor: "", situacao: "", ponto }; };
  const piores = res.portas.length ? res.portas : res.ctos;
  const linhas = piores.slice(0, 6);
  return h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("casa"), "Rede de acesso: " + res.clientes + " clientes"),
      h("a", { href: "#/clientes", onclick: irPara("") }, "Ver clientes", icone("seta"))),
    h("div", { class: "chips" }, Object.entries(COR_CLIENTE).map(([k, [rot, cor]]) => chip(rot + ": " + t[k], t[k] || k === "verde" ? cor : "mute"))),
    res.preventivos.map(p => h("div", { class: "notice warn" }, icone("alerta"), h("span", {},
      h("strong", {}, "Manutenção preventiva em " + p.ponto + ": "), p.motivo + ". Possível splitter, conector ou fibra degradando. ",
      h("a", { href: "#/clientes", onclick: irPara(p.ponto) }, "Ver clientes")))),
    h("p", { class: "muted" }, "Portas ordenadas pelas piores. Uma ONU caída sozinha não abre chamado; metade ou mais das ONUs de uma CTO ou porta PON, sim."),
    linhas.length ? h("div", { class: "tabela-caixa secao" }, h("table", { class: "tabela cartoes" },
      h("thead", {}, h("tr", {}, ["Ponto", "OLT", "Online", "Offline", "Sinal fraco", "Sem leitura", "Sinal médio"]
        .map(x => h("th", { class: ["Online", "Offline", "Sinal fraco", "Sem leitura"].includes(x) ? "num" : false }, x)))),
      h("tbody", {}, linhas.map(p => h("tr", {},
        celula("Ponto", h("a", { href: "#/clientes", onclick: irPara(p.ponto) }, h("strong", {}, p.ponto))),
        celula("OLT", p.olt || "—"),
        Object.assign(celula("Online", p.online + " / " + p.total), { className: "num" }),
        Object.assign(celula("Offline", p.offline ? chip(String(p.offline), "bad") : "0"), { className: "num" }),
        Object.assign(celula("Sinal fraco", p.sinal_fraco ? chip(String(p.sinal_fraco), "warn") : "0"), { className: "num" }),
        Object.assign(celula("Sem leitura", String(p.sem_leitura)), { className: "num" }),
        celula("Sinal médio", dbm(p.media_rx))))))) : null);
}

async function cardPontoAcesso(d) {
  if (!["olt", "pon", "cto"].includes(d.type)) return null;
  const l = await api("/clientes?ponto=" + encodeURIComponent(d.name)).catch(() => null);
  if (!l || !l.total) return null;
  const sim = state.user.role === "noc" && d.type !== "olt";
  const nome = encodeURIComponent(d.name);
  return h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("casa"), "Clientes neste ponto: " + l.total),
      h("a", { href: "#/clientes", onclick: () => { state.cf = { q: "", cor: "", situacao: "", ponto: d.name }; } }, "Ver lista", icone("seta"))),
    h("div", { class: "chips" }, Object.entries(COR_CLIENTE).map(([k, [rot, cor]]) => chip(rot + ": " + l.por_cor[k], l.por_cor[k] ? cor : "mute"))),
    sim ? h("div", { class: "chips" }, h("span", { class: "rotulo muted" }, "Simulação nas ONUs:"),
      botao("Falta de energia", () => simular("/simulate/ponto/" + nome + "/energia", "ONUs de " + d.name + " sem energia. Avance os ciclos."), "danger", "raio"),
      botao("Degradar sinal", () => simular("/simulate/ponto/" + nome + "/atenuar", "Sinal das ONUs de " + d.name + " 8 dB pior. Avance o ciclo."), "ghost", "pulso"),
      botao("Normalizar ONUs", () => simular("/simulate/ponto/" + nome + "/normal", "ONUs de " + d.name + " normais. Avance os ciclos."), "ghost", "reparar")) : null);
}

async function cardAtendimentosDoIncidente(d) {
  const lista = await api("/incidents/" + d.id + "/atendimentos").catch(() => []);
  if (!lista.length) return null;
  const vinculados = lista.filter(a => a.estado === "vinculado");
  const podeFechar = ["noc", "gestor"].includes(state.user.role) && !ATIVOS.includes(d.status) && vinculados.length;
  return h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("fone"), "Pedidos de clientes vinculados (" + lista.length + ")"),
      podeFechar ? botao("Fechar os que voltaram ao verde", async () => {
        try {
          const r = await api("/incidents/" + d.id + "/atendimentos/fechar-verdes", { method: "POST" });
          toast(r.fechados.length + " fechado(s)" + (r.pendentes.length ? "; " + r.pendentes.length + " continuam com problema e ficaram abertos" : "") + ".", "ok");
        } catch (e) { toast(e.message); }
        desenhar();
      }, "primary", "check") : null),
    ATIVOS.includes(d.status) && vinculados.length ? h("p", { class: "muted" },
      "Quando a falha for resolvida, feche em lote os pedidos cujo cliente voltou ao verde. Os outros tinham outro defeito.") : null,
    h("div", { class: "tabela-caixa" }, tabelaAtendimentos(lista)));
}

// ---------- piloto: avaliação do chamado e relatório P1 a P6 ----------
const AVALIACAO = { correta: ["Causa raiz correta", "ok"], incorreta: ["Causa raiz errada", "bad"],
                    falso_alarme: ["Não era falha", "warn"] };
const SITUACAO_META = { atingida: ["Atingida", "ok"], nao_atingida: ["Não atingida", "bad"],
                        sem_dados: ["Sem dados", "mute"], informativo: ["Informativo", "info"] };

function cardAvaliacao(d) {
  if (!["noc", "gestor"].includes(state.user.role) || d.status === "merged") return null;
  const atual = d.avaliacao;
  const s = state.av && state.av.id === d.id ? state.av
    : (state.av = { id: d.id, valor: atual ? atual.valor : "correta", clientes: atual && atual.clientes != null ? String(atual.clientes) : "",
                    nota: atual && atual.nota ? atual.nota : "" });
  return h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("check"), "Avaliação do NOC (piloto)"),
      atual ? chip(...AVALIACAO[atual.valor]) : chip("Ainda não avaliado", "mute")),
    h("p", { class: "muted" }, "Responde às perguntas P2, P4 e P5 do plano do piloto: a causa raiz estava certa? Era falha mesmo? Quantos clientes ficaram sem serviço de verdade?"),
    atual ? h("p", { class: "muted" }, "Avaliado por " + atual.por + " em " + quando(atual.em)
      + (atual.clientes != null ? " · clientes confirmados: " + atual.clientes : "") + (atual.nota ? " · " + atual.nota : "")) : null,
    h("form", { class: "form", onsubmit: ev => {
        ev.preventDefault();
        enviar(ev.target, async () => {
          await api("/incidents/" + d.id + "/avaliacao", { method: "POST", json: { avaliacao: s.valor,
            clientes: s.clientes === "" ? null : Number(s.clientes), nota: s.nota || null } });
          state.av = null;
          toast("Avaliação registrada.", "ok");
          desenhar();
        });
      } },
      campo("Avaliação", "av-valor", h("select", { id: "av-valor", onchange: ev => { s.valor = ev.target.value; desenhar(true); } },
        Object.entries(AVALIACAO).map(([k, [t]]) => h("option", { value: k, selected: k === s.valor }, t)))),
      campo("Clientes confirmados", "av-clientes", h("input", { id: "av-clientes", type: "number", min: "0", value: s.clientes,
        placeholder: "chamado diz " + d.clients, oninput: ev => { s.clientes = ev.target.value; } }), "Pelo NOC ou pelo ERP (opcional)"),
      h("label", { for: "av-nota", class: "largo" }, s.valor === "incorreta" ? "Qual era a causa raiz de verdade (obrigatório)" : "Observação",
        h("input", { id: "av-nota", maxlength: "300", value: s.nota, required: s.valor === "incorreta" ? "" : false,
          oninput: ev => { s.nota = ev.target.value; } })),
      h("div", { class: "form-fim" }, h("button", { class: "btn primary", type: "submit" }, icone("check"),
        atual ? "Atualizar avaliação" : "Registrar avaliação"))));
}

async function telaPiloto() {
  state.pdias ||= "";
  const q = state.pdias ? "?dias=" + state.pdias : "";
  const rel = await api("/piloto/relatorio" + q);
  const seletor = h("select", { "aria-label": "Período", onchange: ev => { state.pdias = ev.target.value; desenhar(); } },
    [["", "Todo o período"], ["7", "Últimos 7 dias"], ["14", "Últimos 14 dias"], ["30", "Últimos 30 dias"]]
      .map(([v, t]) => h("option", { value: v, selected: v === state.pdias }, t)));
  const baixar = botao("Baixar (Markdown)", async () => {
    try {
      const r = await fetch("/piloto/relatorio.md" + q, { headers: { "X-ProvNOC": "1" }, credentials: "same-origin" });
      if (!r.ok) throw new Error("Erro " + r.status);
      const url = URL.createObjectURL(new Blob([await r.text()], { type: "text/markdown" }));
      const a = h("a", { href: url, download: "relatorio-piloto.md" });
      document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (e) { toast(e.message); }
  }, "ghost", "arquivo");
  const r = rel.resumo;
  const tabela = h("table", { class: "tabela cartoes" },
    h("thead", {}, h("tr", {}, ["#", "Pergunta", "Resultado", "Meta", "Situação"].map(t => h("th", {}, t)))),
    h("tbody", {}, rel.perguntas.map(p => h("tr", {},
      celula("#", h("strong", {}, p.codigo)), celula("Pergunta", h("span", { title: p.detalhe }, p.pergunta)),
      celula("Resultado", p.resultado), celula("Meta", p.meta),
      celula("Situação", chip(...SITUACAO_META[p.situacao]))))));
  const pendentes = rel.chamados.filter(c => !c.avaliacao);
  const chamados = rel.chamados.length ? h("table", { class: "tabela cartoes" },
    h("thead", {}, h("tr", {}, ["Chamado", "Causa raiz", "Alertas brutos", "Ciclos", "Clientes", "Confirmados", "Avaliação"]
      .map(t => h("th", { class: ["Alertas brutos", "Ciclos", "Clientes", "Confirmados"].includes(t) ? "num" : false }, t)))),
    h("tbody", {}, rel.chamados.slice().reverse().slice(0, 100).map(c => h("tr", { class: "clicavel", onclick: () => { location.hash = "#/incidente/" + c.id; } },
      celula("Chamado", h("a", { href: "#/incidente/" + c.id }, c.code)),
      celula("Causa raiz", c.raiz + " (" + (TIPOS[c.tipo_raiz] || c.tipo_raiz) + ")"),
      Object.assign(celula("Alertas brutos", String(c.alertas_brutos)), { className: "num" }),
      Object.assign(celula("Ciclos", c.ciclos == null ? "—" : String(c.ciclos)), { className: "num" }),
      Object.assign(celula("Clientes", String(c.clientes)), { className: "num" }),
      Object.assign(celula("Confirmados", c.clientes_confirmados == null ? "—" : String(c.clientes_confirmados)), { className: "num" }),
      celula("Avaliação", c.avaliacao ? chip(...AVALIACAO[c.avaliacao]) : chip("Pendente", "mute")))))) : null;
  return shell("Relatório do piloto", "As perguntas P1 a P6 do plano do piloto, medidas nos chamados deste provedor",
    [seletor, baixar], [
      h("div", { class: "grid kpis" },
        h("div", { class: "card kpi " + (r.metas_medidas && r.metas_atingidas === r.metas_medidas ? "ok" : r.metas_medidas ? "warn" : "") },
          h("span", {}, "Metas atingidas"), h("span", { class: "kpi-ic" }, icone("check")),
          h("strong", {}, r.metas_atingidas + " de " + r.metas_medidas), h("small", {}, "P6 é informativa")),
        h("div", { class: "card kpi" }, h("span", {}, "Chamados no período"), h("span", { class: "kpi-ic" }, icone("alerta")),
          h("strong", {}, String(r.chamados)), h("small", {}, r.quedas_com_dependentes + " quedas com dependentes")),
        h("div", { class: "card kpi " + (pendentes.length ? "warn" : "ok") }, h("span", {}, "Sem avaliação do NOC"),
          h("span", { class: "kpi-ic" }, icone("relogio")), h("strong", {}, String(pendentes.length)),
          h("small", {}, pendentes.length ? "Avalie na página de cada chamado" : "Todos avaliados"))),
      h("div", { class: "card" }, h("div", { class: "card-cab" }, h("h3", {}, icone("camadas"), "Respostas")),
        h("div", { class: "tabela-caixa" }, tabela)),
      h("div", { class: "card" }, h("div", { class: "card-cab" }, h("h3", {}, icone("alerta"), "Chamados")),
        chamados ? h("div", { class: "tabela-caixa" }, chamados) : vazio("ok", "Nenhum chamado no período", "Os números aparecem quando houver chamados.")),
    ], "piloto");
}

// ---------- mapa da rede ----------
// Mapa próprio, sem biblioteca: imagens (tiles) do OpenStreetMap em Web Mercator e, por cima, um
// SVG com as ligações e os equipamentos. Sem internet, o mapa fica sem fundo, mas funciona.
const TILE = 256, Z_MIN = 3, Z_MAX = 19;
const RAIO = { router: 10, pop: 10, olt: 9, switch: 8, radio: 8, pon: 7, cto: 6 };

const mundoX = (lon, z) => (lon + 180) / 360 * TILE * 2 ** z;
const mundoY = (lat, z) => {
  const s = Math.sin(lat * Math.PI / 180);
  return (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * TILE * 2 ** z;
};
const lonDe = (x, z) => x / (TILE * 2 ** z) * 360 - 180;
const latDe = (y, z) => { const n = Math.PI - 2 * Math.PI * y / (TILE * 2 ** z); return 180 / Math.PI * Math.atan(Math.sinh(n)); };

function enquadrar(pontos, largura, altura) {
  if (!pontos.length) return { lat: -14.2, lon: -51.9, z: 4 };          // Brasil inteiro
  const lats = pontos.map(p => p.latitude), lons = pontos.map(p => p.longitude);
  const lat = (Math.min(...lats) + Math.max(...lats)) / 2, lon = (Math.min(...lons) + Math.max(...lons)) / 2;
  let z = Z_MAX;
  while (z > Z_MIN) {
    const w = mundoX(Math.max(...lons), z) - mundoX(Math.min(...lons), z);
    const hh = mundoY(Math.min(...lats), z) - mundoY(Math.max(...lats), z);
    if (w <= largura - 80 && hh <= altura - 80) break;
    z--;
  }
  return { lat, lon, z: Math.min(z, 16) };
}

function mapaRede(topo, info) {
  const caixa = h("div", { class: "mapa-tela", tabindex: "0", "aria-label": "Mapa da rede. Use as setas para mover e + ou − para o zoom." });
  const fundo = h("div", { class: "mapa-fundo", "aria-hidden": "true" });
  const camada = svg("svg", { class: "mapa-svg" });
  const credito = h("p", { class: "mapa-credito" }, "Mapa: © ",
    h("a", { href: "https://www.openstreetmap.org/copyright", target: "_blank", rel: "noopener noreferrer" }, "colaboradores do OpenStreetMap"));
  caixa.append(fundo, camada, credito);
  const comPos = topo.filter(n => n.latitude != null);
  const porNome = Object.fromEntries(topo.map(n => [n.name, n]));
  const tiles = new Map();

  const tamanho = () => [caixa.clientWidth || 800, caixa.clientHeight || 520];
  const vista = () => {
    if (!state.mapaVista) { const [w, hh] = tamanho(); state.mapaVista = enquadrar(comPos, w, hh); }
    return state.mapaVista;
  };
  const tela = (lat, lon) => { const v = vista(), [w, hh] = tamanho();
    return [mundoX(lon, v.z) - mundoX(v.lon, v.z) + w / 2, mundoY(lat, v.z) - mundoY(v.lat, v.z) + hh / 2]; };

  function desenharFundo() {
    const v = vista(), [w, hh] = tamanho();
    const cx = mundoX(v.lon, v.z), cy = mundoY(v.lat, v.z), n = 2 ** v.z;
    const x0 = Math.floor((cx - w / 2) / TILE), x1 = Math.floor((cx + w / 2) / TILE);
    const y0 = Math.max(0, Math.floor((cy - hh / 2) / TILE)), y1 = Math.min(n - 1, Math.floor((cy + hh / 2) / TILE));
    const usados = new Set();
    for (let tx = x0; tx <= x1; tx++) {
      for (let ty = y0; ty <= y1; ty++) {
        const xx = ((tx % n) + n) % n, chave = v.z + "/" + xx + "/" + ty;
        usados.add(chave);
        let img = tiles.get(chave);
        if (!img) {
          // o OpenStreetMap recusa pedidos sem a origem (Referer); a página não manda Referer por
          // padrão, então só as imagens do mapa informam a origem (o endereço do ProvNOC, sem caminho)
          img = h("img", { src: "https://tile.openstreetmap.org/" + chave + ".png", alt: "", draggable: "false",
                           referrerpolicy: "origin", width: String(TILE), height: String(TILE) });
          img.addEventListener("error", () => img.classList.add("falhou"));
          tiles.set(chave, img);
          fundo.append(img);
        }
        img.style.transform = "translate(" + Math.round(tx * TILE - cx + w / 2) + "px," + Math.round(ty * TILE - cy + hh / 2) + "px)";
      }
    }
    for (const [k, img] of tiles) if (!usados.has(k)) { img.remove(); tiles.delete(k); }
  }

  function desenharRede() {
    const v = vista(), linhas = [], marcas = [];
    for (const n of comPos) {
      const [x, y] = tela(n.latitude, n.longitude);
      for (const [pai, tipo] of [[n.parent, ""], [n.reserva, " reserva"]]) {
        const p = pai && porNome[pai];
        if (!p || p.latitude == null) continue;
        const [px, py] = tela(p.latitude, p.longitude);
        linhas.push(svg("line", { x1: px, y1: py, x2: x, y2: y, class: "mapa-lig" + tipo + (n.status === "down" && !tipo ? " fora" : "") }));
      }
      const cor = corDoNo(n), r = RAIO[n.type] || 7;
      const onus = info.onus[n.name];
      const dica = n.name + " (" + (TIPOS[n.type] || n.type) + "): " + (ESTADO_EQ[n.status] || n.status) + ", "
        + n.clients_total + " clientes" + (onus && onus.offline ? ", " + onus.offline + " ONUs fora do ar" : "");
      const rotulo = v.z >= 15 || !["cto"].includes(n.type);
      marcas.push(svg("a", { href: ligacao(n.name), class: "mapa-no " + cor + (n.type === "cto" ? " cto" : ""), "aria-label": dica },
        svg("title", {}, dica),
        cor === "bad" ? svg("circle", { cx: x, cy: y, r: r + 7, class: "mapa-pulso" }) : null,
        svg("circle", { cx: x, cy: y, r, class: "mapa-ponto" }),
        rotulo ? svg("text", { x: x + r + 5, y: y + 4, class: "mapa-rotulo" }, n.name
          + (onus && onus.offline && n.status !== "down" ? " · " + onus.offline + " ONU fora" : "")) : null));
    }
    camada.replaceChildren(svg("g", {}, linhas), svg("g", {}, marcas));
  }

  const redesenhar = () => { desenharFundo(); desenharRede(); };
  const mover = (dx, dy) => { const v = vista();
    v.lon = lonDe(mundoX(v.lon, v.z) + dx, v.z);
    v.lat = Math.max(-85, Math.min(85, latDe(mundoY(v.lat, v.z) + dy, v.z)));
    redesenhar(); };
  const zoom = (dz, px, py) => { const v = vista(), z = Math.max(Z_MIN, Math.min(Z_MAX, v.z + dz));
    if (z === v.z) return;
    const [w, hh] = tamanho();
    // mantém parado o ponto sob o ponteiro (ou o centro)
    const ox = (px ?? w / 2) - w / 2, oy = (py ?? hh / 2) - hh / 2;
    const lon = lonDe(mundoX(v.lon, v.z) + ox, v.z), lat = latDe(mundoY(v.lat, v.z) + oy, v.z);
    v.z = z;
    v.lon = lonDe(mundoX(lon, z) - ox, z);
    v.lat = latDe(mundoY(lat, z) - oy, z);
    redesenhar(); };
  caixa.mapa = { zoom, mover, redesenhar, enquadrar: () => { state.mapaVista = null; redesenhar(); },
                 pontoEm: (px, py) => { const v = vista(), [w, hh] = tamanho();
                   return [latDe(mundoY(v.lat, v.z) + py - hh / 2, v.z), lonDe(mundoX(v.lon, v.z) + px - w / 2, v.z)]; } };

  let inicio = null, moveu = false;
  caixa.addEventListener("pointerdown", ev => {
    if (ev.button !== 0 || ev.target.closest(".mapa-zoom, .mapa-credito")) return;
    inicio = { x: ev.clientX, y: ev.clientY }; moveu = false;
  });
  caixa.addEventListener("pointermove", ev => {
    if (!inicio) return;
    const dx = ev.clientX - inicio.x, dy = ev.clientY - inicio.y;
    if (!moveu && Math.hypot(dx, dy) < 4) return;
    if (!moveu) { moveu = true; state.arrastando = true; caixa.setPointerCapture(ev.pointerId); caixa.classList.add("arrastando"); }
    inicio = { x: ev.clientX, y: ev.clientY };
    mover(-dx, -dy);
  });
  const soltar = () => { inicio = null; state.arrastando = false; caixa.classList.remove("arrastando"); };
  caixa.addEventListener("pointerup", soltar);
  caixa.addEventListener("pointercancel", soltar);
  caixa.addEventListener("click", ev => {
    if (moveu) { ev.preventDefault(); ev.stopPropagation(); moveu = false; return; }
    if (state.posicionando && !ev.target.closest("a, button")) {
      const r = caixa.getBoundingClientRect();
      ev.preventDefault();
      info.aoPosicionar(...caixa.mapa.pontoEm(ev.clientX - r.left, ev.clientY - r.top));
    }
  }, true);
  caixa.addEventListener("wheel", ev => {
    ev.preventDefault();
    const r = caixa.getBoundingClientRect();
    zoom(ev.deltaY > 0 ? -1 : 1, ev.clientX - r.left, ev.clientY - r.top);
  }, { passive: false });
  caixa.addEventListener("dblclick", ev => { const r = caixa.getBoundingClientRect(); zoom(1, ev.clientX - r.left, ev.clientY - r.top); });
  caixa.addEventListener("keydown", ev => {
    const passo = 80, k = { ArrowLeft: [-passo, 0], ArrowRight: [passo, 0], ArrowUp: [0, -passo], ArrowDown: [0, passo] }[ev.key];
    if (k) { ev.preventDefault(); mover(...k); }
    else if (ev.key === "+" || ev.key === "=") zoom(1);
    else if (ev.key === "-") zoom(-1);
  });
  caixa.append(h("div", { class: "mapa-zoom topo-zoom", role: "group", "aria-label": "Zoom do mapa" },
    h("button", { type: "button", class: "btn icone", "aria-label": "Aproximar", title: "Aproximar", onclick: () => zoom(1) }, icone("mais")),
    h("button", { type: "button", class: "btn icone", "aria-label": "Afastar", title: "Afastar", onclick: () => zoom(-1) }, h("span", { "aria-hidden": "true" }, "−")),
    h("button", { type: "button", class: "btn icone", "aria-label": "Mostrar a rede inteira", title: "Mostrar a rede inteira",
                  onclick: () => caixa.mapa.enquadrar() }, icone("restaurar"))));
  // o tamanho só existe depois que a tela entra na página
  requestAnimationFrame(redesenhar);
  new ResizeObserver(() => redesenhar()).observe(caixa);
  return caixa;
}

async function telaMapa() {
  const [topo, acessoRes] = await Promise.all([api("/topology"), api("/acesso/resumo").catch(() => null)]);
  const onus = {};
  if (acessoRes) for (const p of [...acessoRes.portas, ...acessoRes.ctos]) onus[p.ponto] = p;
  const pode = ["noc", "gestor"].includes(state.user.role);
  const semPos = topo.filter(n => n.latitude == null);
  const fora = topo.filter(n => n.status === "down");
  const aoPosicionar = async (lat, lon) => {
    const nome = state.posicionando;
    try {
      await api("/devices/" + encodeURIComponent(nome) + "/posicao", { method: "PUT",
        json: { latitude: Number(lat.toFixed(6)), longitude: Number(lon.toFixed(6)) } });
      toast(nome + " posicionado no mapa.", "ok");
      state.posicionando = null;
    } catch (e) { toast(e.message); }
    desenhar(true);
  };
  const mapa = mapaRede(topo, { onus, aoPosicionar });
  if (state.posicionando) mapa.classList.add("posicionando");
  const nomes = topo.map(n => n.name).sort((a, b) => a.localeCompare(b, "pt-BR", { numeric: true }));
  const posicionar = pode ? h("div", { class: "card" },
    h("div", { class: "card-cab" }, h("h3", {}, icone("rede"), "Posicionar equipamento"),
      semPos.length ? chip(semPos.length + " sem posição", "warn") : chip("Todos no mapa", "ok")),
    h("p", { class: "muted" }, "Escolha o equipamento e clique no lugar dele no mapa. Serve também para corrigir uma posição."),
    h("div", { class: "chips" },
      h("select", { id: "mapa-equip", "aria-label": "Equipamento a posicionar" },
        nomes.map(n => h("option", { value: n, selected: n === (state.posicionando || (semPos[0] && semPos[0].name)) },
          n + (porSemPos(semPos, n) ? " (sem posição)" : "")))),
      state.posicionando
        ? botao("Cancelar", () => { state.posicionando = null; desenhar(true); }, "ghost", "fechar")
        : botao("Clicar no mapa", () => { state.posicionando = document.querySelector("#mapa-equip").value; desenhar(true); }, "primary", "seta"),
      state.posicionando ? h("span", { class: "chip info" }, "Clique no mapa onde fica " + state.posicionando) : null)) : null;
  return shell("Mapa da rede", fora.length ? fora.length + " equipamento(s) fora do ar" : "Operação normal: todos os equipamentos online",
    [], [
      h("div", { class: "card topo-card" },
        h("div", { class: "card-cab" },
          h("div", { class: "legenda" },
            h("span", {}, h("i", { class: "ponto ok" }), "Online"),
            h("span", {}, h("i", { class: "ponto susp" }), "Falha em confirmação"),
            h("span", {}, h("i", { class: "ponto bad" }), "Causa raiz"),
            h("span", {}, h("i", { class: "ponto warn" }), "Suprimido"),
            h("span", {}, h("i", { class: "traco-reserva" }), "Pai reserva")),
          h("span", { class: "muted" }, (topo.length - semPos.length) + " de " + topo.length + " equipamentos no mapa")),
        topo.length - semPos.length ? null : h("div", { class: "notice info" }, icone("info"), h("span", {},
          "Nenhum equipamento tem posição ainda. " + (pode ? "Use \"Posicionar equipamento\", abaixo do mapa." : "O NOC ou o gestor posicionam os equipamentos."))),
        mapa,
        h("p", { class: "muted secao-curta" }, "As linhas ligam cada equipamento ao pai (caminho lógico, não o traçado da fibra). "
          + "Arraste para mover, use a roda do mouse ou os botões para o zoom e clique num equipamento para ver os detalhes.")),
      posicionar,
    ], "mapa");
}

const porSemPos = (lista, nome) => lista.some(n => n.name === nome);

// ---------- roteamento ----------
function telaPorRota(nome, arg) {
  switch (nome) {
    case "topologia": return telaTopologia();
    case "manutencoes": return telaManutencoes();
    case "incidentes": return telaIncidentes();
    case "incidente": return telaIncidente(arg);
    case "usuarios": return state.user.role === "gestor" ? telaUsuarios() : telaDashboard();
    case "importar": return ["noc", "gestor"].includes(state.user.role) ? telaImportar() : telaDashboard();
    case "equipamento": return telaEquipamento(arg);
    case "clientes": return telaClientes();
    case "mapa": return telaMapa();
    case "piloto": return ["noc", "gestor"].includes(state.user.role) ? telaPiloto() : telaDashboard();
    case "cliente": return telaCliente(arg);
    case "atendimentos": return telaAtendimentos();
    case "atendimento": return telaAtendimento(arg);
    case "coletores": return ["noc", "gestor"].includes(state.user.role) ? telaColetores() : telaDashboard();
    case "backup": return ["noc", "gestor"].includes(state.user.role) && daPlataforma() ? telaBackup() : telaDashboard();
    case "notificacoes": return ["noc", "gestor"].includes(state.user.role) ? telaNotificacoes() : telaDashboard();
    case "conta": return telaConta();
    default: return telaDashboard();
  }
}

let sequencia = 0;
let rotaAnterior = null;
// silencioso === true: atualização automática ou troca de tema (sem barra de progresso
// e sem voltar ao topo da página)
async function desenhar(silencioso = false) {
  const minha = ++sequencia;
  const rota = location.hash;
  const navegou = silencioso !== true && rota !== rotaAnterior;
  if (silencioso !== true) document.body.classList.add("carregando");
  try {
    if (!state.user) {
      try { state.user = await api("/me"); }
      catch (e) {
        if (minha === sequencia) raiz.replaceChildren(telaLogin(e.status === 401 ? "" : e.message));
        return;
      }
    }
    try {
      const [, nome = "dashboard", arg] = rota.split("/");
      if (nome !== "coletores") { state.tokenNovo = null; state.revogar = null; }   // o token não fica na memória
      if (nome !== "usuarios") { state.redefinir = null; state.remover2fa = null; }
      if (nome !== "conta") { state.config2fa = null; state.codigosRec = null; }   // segredo e códigos não ficam na memória
      if (nome !== "notificacoes") state.destino = null;
      if (nome !== "topologia") state.destaque = null;
      if (nome !== "mapa") state.posicionando = null;
      if (nome !== "importar") { state.erpTexto = state.erpColunas = state.erp = null; }   // o relatório não fica na memória
      if (nome !== "clientes") state.ciTexto = null;                                        // nem a lista de clientes
      if (nome !== "cliente") { state.fa = null; state.editarCliente = null; }
      if (nome !== "atendimento") state.aa = null;
      if (nome !== "incidente") state.av = null;
      const tela = await telaPorRota(nome, arg);
      if (minha === sequencia) {
        raiz.replaceChildren(tela);
        rotaAnterior = rota;
        if (navegou) window.scrollTo(0, 0);
      }
    } catch (e) {
      if (minha === sequencia && state.user) raiz.replaceChildren(telaErro(e.message));
    }
  } finally {
    if (minha === sequencia) document.body.classList.remove("carregando");
  }
}

window.addEventListener("hashchange", () => desenhar());
setInterval(() => {
  const digitando = ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement && document.activeElement.tagName);
  const menuAberto = document.querySelector(".layout.aberto");
  if (!state.user || document.hidden || digitando || menuAberto || state.arrastando || state.posicionando || state.tokenNovo || state.revogar || state.destino
      || location.hash.startsWith("#/usuarios") || location.hash.startsWith("#/importar")
      || location.hash.startsWith("#/clientes") || location.hash.startsWith("#/atendimento/")
      || (location.hash.startsWith("#/cliente/") && (state.faAberto || state.editarCliente))) return;
  desenhar(true);
}, 10000);
desenhar();