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
const TIPOS = { router: "Roteador", pop: "POP", olt: "OLT", cto: "CTO", switch: "Switch", radio: "Rádio" };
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

const quando = iso => (iso ? new Date(iso).toLocaleString("pt-BR") : "—");
const chip = (texto, cor) => h("span", { class: "chip " + cor }, texto);
const prioridadeChip = p => chip(p, p === "Crítica" ? "bad" : p === "Alta" ? "warn" : "info");
const statusChip = s => chip(STATUS[s] || s, COR_STATUS[s] || "mute");
const botao = (texto, aoClicar, classe = "primary") => h("button", { class: "btn " + classe, type: "button", onclick: aoClicar }, texto);

function toast(msg, tipo = "bad") {
  const t = h("div", { class: "toast " + tipo, role: "status" }, msg);
  document.body.append(t);
  setTimeout(() => t.remove(), 6000);
}

async function sair() {
  // logout no servidor: o token deixa de valer, mesmo se alguém tiver copiado o cookie
  try { await api("/auth/logout", { method: "POST" }); } catch (e) { /* já estava fora */ }
  state.user = null;
  location.hash = "#/";
  desenhar();
}

function shell(titulo, subtitulo, acoes, conteudo, ativo) {
  const itens = [["dashboard", "Dashboard"], ["topologia", "Topologia"], ["incidentes", "Incidentes"]];
  if (["noc", "gestor"].includes(state.user.role)) itens.push(["importar", "Importar topologia"]);
  if (state.user.role === "gestor") itens.push(["usuarios", "Usuários e perfis"]);
  return h("div", { class: "layout" },
    h("aside", { class: "side" },
      h("div", { class: "brand" }, "ProvNOC"),
      h("div", { class: "brand-sub" }, "Gestão de rede para provedores"),
      h("nav", {}, itens.map(([id, nome]) =>
        h("a", { href: "#/" + id, class: "nav" + (id === ativo ? " on" : "") }, nome))),
      h("div", { class: "me" },
        h("strong", {}, state.user.name),
        h("span", {}, "Perfil: " + PERFIL[state.user.role]),
        botao("Sair", sair, "ghost"))),
    h("main", { class: "main" },
      h("header", { class: "top" },
        h("div", {}, h("h1", {}, titulo), h("p", { class: "muted" }, subtitulo)),
        h("div", { class: "actions" }, acoes)),
      conteudo));
}

// ---------- telas ----------
function telaLogin(erro = "") {
  const msg = h("div", { class: "notice bad", role: "alert", hidden: !erro }, erro);
  const usuario = h("input", { id: "usuario", name: "username", autocomplete: "username", required: "" });
  const senha = h("input", { id: "senha", name: "password", type: "password", autocomplete: "current-password", required: "" });
  const entrar = h("button", { class: "btn primary", type: "submit" }, "Entrar");
  const form = h("form", { class: "card login-card", onsubmit: async ev => {
      ev.preventDefault();
      entrar.disabled = true;
      msg.hidden = true;
      try {
        const r = await api("/auth/login", { method: "POST",
          body: new URLSearchParams({ username: usuario.value.trim(), password: senha.value }) });
        state.user = null;   // o cookie de sessão já veio na resposta; /me confirma quem entrou
        location.hash = "#/dashboard";
        desenhar();
      } catch (e) {
        msg.textContent = e.message;
        msg.hidden = false;
        senha.value = "";
      } finally { entrar.disabled = false; }
    } },
    h("h1", {}, "ProvNOC"),
    h("p", { class: "muted" }, "Da falha ao chamado em um único fluxo."),
    msg,
    h("label", { for: "usuario" }, "Usuário", usuario),
    h("label", { for: "senha" }, "Senha", senha),
    entrar);
  return h("div", { class: "center" }, form);
}

function telaErro(msg) {
  return h("div", { class: "center" }, h("div", { class: "card login-card" },
    h("h2", {}, "Não foi possível carregar"), h("p", { class: "muted" }, msg),
    botao("Tentar de novo", desenhar), botao("Sair", sair, "ghost")));
}

function barra(rotulo, pct, cor) {
  const preench = h("i", { class: "preench " + cor });
  preench.style.width = pct + "%";   // por CSSOM: a política de segurança bloqueia style inline
  return h("div", { class: "barra" }, h("span", { class: "muted" }, rotulo),
    h("div", { class: "trilho" }, preench));
}

async function telaDashboard() {
  const pode = ["noc", "gestor"].includes(state.user.role);
  const [topo, incs, met] = await Promise.all([api("/topology"), api("/incidents"),
    pode ? api("/metrics/correlation") : Promise.resolve(null)]);
  const ativos = incs.filter(i => ATIVOS.includes(i.status));
  const total = topo.length;
  const online = topo.filter(n => n.status === "up").length;
  const suprimidos = topo.filter(n => n.role === "suprimido").length;
  const base = (topo.find(n => n.parent === null) || {}).clients_total || 0;
  const afetados = ativos.reduce((s, i) => s + i.clients, 0);
  const pct = base ? Math.round(afetados * 100 / base) : 0;
  const kpi = (rotulo, valor, cor = "") => h("div", { class: "card kpi" },
    h("span", { class: "muted" }, rotulo), h("strong", { class: cor }, valor));
  const recentes = incs.slice().sort((a, b) => b.id - a.id).slice(0, 8);
  const lista = recentes.length
    ? h("div", { class: "rolagem" }, tabelaIncidentes(recentes))
    : h("p", { class: "muted" }, "Nenhum incidente registrado. A rede está operando normalmente.");
  const comparativo = met && met.alertas_em_incidentes > 0 ? h("div", { class: "card" },
    h("h3", {}, "Com e sem correlação"),
    h("p", { class: "muted" }, "Alertas que o NOC teria de tratar, contados como mudanças de estado para “fora do ar”."),
    barra("Sem correlação: " + met.alertas_em_incidentes + " alertas", 100, "bad"),
    barra("Com correlação: " + met.incidentes + " incidente(s)",
      Math.max(2, 100 * met.incidentes / met.alertas_em_incidentes), "ok"),
    h("p", {}, "Redução de " + met.reducao_percentual.toLocaleString("pt-BR") + "% no volume a tratar")) : null;
  return shell("Visão geral da rede", total + " equipamentos monitorados", [], [
    h("div", { class: "grid kpis" },
      kpi("Equipamentos online", online + " / " + total, online === total ? "ok" : "warn"),
      kpi("Incidentes ativos", ativos.length, ativos.length ? "bad" : "ok"),
      kpi("Clientes afetados", afetados + " de " + base + " (" + pct + "%)", afetados ? "bad" : "ok"),
      kpi("Dependentes suprimidos", suprimidos, suprimidos ? "warn" : "ok")),
    comparativo,
    h("div", { class: "card" }, h("h3", {}, "Incidentes recentes"), lista),
  ], "dashboard");
}

const IF_ROTULO = { 2: "interface caída", 3: "interface em teste", 5: "interface dormente",
                    6: "interface ausente", 7: "camada inferior caída" };

function noArvore(n, filhos) {
  const kids = filhos[n.name] || [];
  const suspeito = n.status === "up" && n.fail_streak > 0;
  const cor = n.role === "causa_raiz" ? "bad" : n.role === "suprimido" ? "warn" : suspeito ? "susp" : "ok";
  const caixa = h("div", { class: "node " + cor },
    h("strong", {}, n.name),
    h("span", { class: "muted" }, TIPOS[n.type] || n.type),
    h("span", {}, n.clients_total + " clientes"),
    n.rtt_ms != null ? h("span", { class: "muted" }, "SNMP " + n.rtt_ms.toFixed(1) + " ms") : null,
    n.if_status != null && n.if_status !== 1
      ? h("em", { class: "warn" }, IF_ROTULO[n.if_status] || "interface " + n.if_status) : null,
    n.role ? h("em", {}, n.role === "causa_raiz" ? "causa raiz" : "suprimido") : null,
    suspeito ? h("em", {}, "falha " + n.fail_streak + "/" + n.down_after) : null);
  if (!kids.length) return caixa;
  const folhas = kids.every(k => !(filhos[k.name] || []).length);
  return h("div", { class: "branch" }, caixa,
    h("div", { class: "kids" + (folhas ? " leaf-row" : "") }, kids.map(k => noArvore(k, filhos))));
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
  const topo = await api("/topology");
  const filhos = {};
  topo.forEach(n => { (filhos[n.parent ?? ""] ||= []).push(n); });
  const nomes = topo.map(n => n.name).sort();
  if (!nomes.includes(state.alvo)) state.alvo = nomes[0];
  const acoes = [];
  if (state.user.role === "noc") {
    const alvo = () => encodeURIComponent(state.alvo);
    acoes.push(
      h("select", { "aria-label": "Equipamento", onchange: ev => { state.alvo = ev.target.value; } },
        nomes.map(nm => h("option", { value: nm, selected: nm === state.alvo }, nm))),
      botao("Injetar falha", () => simular("/simulate/falha/" + alvo(),
        "Falha injetada em " + state.alvo + ". Avance os ciclos."), "danger"),
      botao("Avançar ciclo", () => simular("/simulate/ciclo", "Ciclo avançado")),
      botao("Reparar falha", () => simular("/simulate/reparar/" + alvo(),
        "Falha reparada em " + state.alvo + ". Avance os ciclos."), "ghost"),
      botao("Restaurar tudo", () => simular("/simulate/restaurar", "Todos os equipamentos restaurados"), "ghost"));
  }
  const algum = topo.some(n => n.status === "down");
  const confirmando = topo.some(n => n.status === "up" && n.fail_streak > 0);
  const subtitulo = algum ? "Há equipamentos fora do ar"
    : confirmando ? "Falha em confirmação: avance os ciclos de coleta"
    : "Operação normal: todos os equipamentos online";
  return shell("Topologia da rede", subtitulo, acoes, [
      h("div", { class: "legenda" },
        h("span", {}, h("i", { class: "ponto ok" }), "Online"),
        h("span", {}, h("i", { class: "ponto susp" }), "Falha em confirmação (n/3)"),
        h("span", {}, h("i", { class: "ponto bad" }), "Fora do ar (causa raiz)"),
        h("span", {}, h("i", { class: "ponto warn" }), "Suprimido (pai fora do ar)")),
      h("div", { class: "card rolagem" }, (filhos[""] || []).map(n => noArvore(n, filhos))),
    ], "topologia");
}

function tabelaIncidentes(lista) {
  return h("table", { class: "tabela" },
    h("thead", {}, h("tr", {}, ["Código", "Causa raiz", "Prioridade", "Clientes", "Suprimidos", "Status", "Atribuído a"]
      .map(t => h("th", {}, t)))),
    h("tbody", {}, lista.map(i => h("tr", { class: "clicavel", onclick: () => { location.hash = "#/incidente/" + i.id; } },
      h("td", {}, h("a", { href: "#/incidente/" + i.id }, i.code)),
      h("td", {}, i.root), h("td", {}, prioridadeChip(i.priority)),
      h("td", {}, i.clients), h("td", {}, i.suppressed_count),
      h("td", {}, statusChip(i.status)), h("td", {}, i.assigned_to)))));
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
  return shell("Incidentes", "Um incidente por causa raiz; prioridade calculada pelo impacto", [seletor],
    h("div", { class: "card rolagem" },
      lista.length ? tabelaIncidentes(lista) : h("p", { class: "muted" }, "Nenhum incidente neste filtro.")),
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
    for (const s of TRANSICOES[d.status] || []) botoes.push(botao(ROTULO_ACAO[s], () => alterarChamado(d.id, { status: s })));
  }
  if (["noc", "gestor"].includes(papel) && ATIVOS.includes(d.status)) {
    for (const a of ["NOC", "Técnico de campo"]) {
      if (a !== d.assigned_to) botoes.push(botao("Atribuir a " + a, () => alterarChamado(d.id, { assigned_to: a }), "ghost"));
    }
  }
  return h("div", { class: "card" }, h("h3", {}, "Ações"),
    h("div", { class: "chips" }, botoes.length ? botoes
      : h("p", { class: "muted" }, "Sem ações disponíveis para o seu perfil neste estado.")));
}

async function telaIncidente(id) {
  try {
    if (!/^\d+$/.test(id || "")) throw new Error("Incidente inválido");
    const d = await api("/incidents/" + id);
    const afetadas = d.affected.length;
    return shell(d.code + " · " + d.root.name,
      d.merged_into ? "Unido ao " + d.merged_into : "Aberto em " + quando(d.opened_at),
      [h("a", { class: "btn ghost", href: "#/incidentes" }, "← Incidentes")], [
        h("div", { class: "grid cols" },
          h("div", { class: "card" }, h("h3", {}, "Causa raiz"),
            h("dl", { class: "info" },
              h("dt", {}, "Equipamento"), h("dd", {}, d.root.name),
              h("dt", {}, "Tipo"), h("dd", {}, TIPOS[d.root.type] || d.root.type),
              h("dt", {}, "Pai"), h("dd", {}, d.root.parent
                ? d.root.parent + " (" + (ESTADO_EQ[d.root.parent_status] || "—") + ")" : "sem pai"))),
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
        h("div", { class: "card" }, h("h3", {}, "Linha do tempo"),
          h("ol", { class: "linha" }, d.timeline.map(e => h("li", {},
            h("time", {}, quando(e.at) + " · " + e.author), h("span", {}, e.description))))),
      ], "incidentes");
  } catch (e) {
    if (!state.user) throw e;
    return shell("Incidente", "", [], h("div", { class: "card" },
      h("div", { class: "notice bad", role: "alert" }, e.message),
      h("p", {}, h("a", { href: "#/incidentes" }, "← Voltar para a lista"))), "incidentes");
  }
}

async function editarUsuario(id, corpo) {
  try { await api("/users/" + id, { method: "PATCH", json: corpo }); toast("Usuário atualizado.", "ok"); }
  catch (e) { toast(e.message); }
  desenhar();
}

async function telaUsuarios() {
  const [usuarios, log] = await Promise.all([api("/users"), api("/audit?limit=50")]);
  const campo = {
    u: h("input", { id: "n-usuario", required: "", pattern: "[a-z0-9._-]{3,30}", autocomplete: "off", title: "3 a 30 caracteres: a-z, 0-9, ponto, _ e -" }),
    n: h("input", { id: "n-nome", required: "", minlength: "2", maxlength: "100", autocomplete: "off" }),
    s: h("input", { id: "n-senha", type: "password", required: "", minlength: "12", maxlength: "128", autocomplete: "new-password" }),
    p: h("select", { id: "n-perfil" }, Object.entries(PERFIL).map(([v, t]) => h("option", { value: v }, t))),
  };
  const form = h("form", { class: "card form", onsubmit: async ev => {
      ev.preventDefault();
      try {
        await api("/users", { method: "POST", json: { username: campo.u.value.trim(),
          name: campo.n.value.trim(), password: campo.s.value, role: campo.p.value } });
        toast("Usuário criado.", "ok");
        desenhar();
      } catch (e) { toast(e.message); }
    } },
    h("label", { for: "n-usuario" }, "Usuário", campo.u),
    h("label", { for: "n-nome" }, "Nome", campo.n),
    h("label", { for: "n-senha" }, "Senha (mínimo 12)", campo.s),
    h("label", { for: "n-perfil" }, "Perfil", campo.p),
    h("button", { class: "btn primary", type: "submit" }, "Criar usuário"));
  const tUsuarios = h("table", { class: "tabela" },
    h("thead", {}, h("tr", {}, ["Usuário", "Nome", "Perfil", "Ativo", "Último acesso", ""].map(t => h("th", {}, t)))),
    h("tbody", {}, usuarios.map(u => h("tr", {},
      h("td", {}, u.username), h("td", {}, u.name),
      h("td", {}, h("select", { "aria-label": "Perfil de " + u.username, onchange: ev => editarUsuario(u.id, { role: ev.target.value }) },
        Object.entries(PERFIL).map(([v, t]) => h("option", { value: v, selected: v === u.role }, t)))),
      h("td", {}, chip(u.active ? "Ativo" : "Inativo", u.active ? "ok" : "mute")),
      h("td", {}, quando(u.last_login_at)),
      h("td", {}, botao(u.active ? "Desativar" : "Ativar", () => editarUsuario(u.id, { active: !u.active }), "ghost"))))));
  const tLog = h("table", { class: "tabela" },
    h("thead", {}, h("tr", {}, ["Data", "Usuário", "Ação", "Objeto", "Detalhe", "IP"].map(t => h("th", {}, t)))),
    h("tbody", {}, log.map(a => h("tr", {}, h("td", {}, quando(a.at)), h("td", {}, a.username ?? "—"),
      h("td", {}, a.action), h("td", {}, a.object ?? "—"), h("td", {}, a.detail ?? "—"), h("td", {}, a.ip ?? "—")))));
  return shell("Usuários e perfis", "Controle de acesso por perfil (RBAC) com trilha de auditoria", [], [
    form,
    h("div", { class: "card rolagem" }, h("h3", {}, "Usuários"), tUsuarios),
    h("div", { class: "card rolagem" }, h("h3", {}, "Log de auditoria (últimos 50)"), tLog),
  ], "usuarios");
}

const EXEMPLO = "nome;tipo;pai;ip;clientes\nOLT-04;olt;POP-B;127.0.0.14;\nCTO-13;cto;OLT-04;;80\nCTO-14;cto;OLT-04;;75\n";
const ACAO = { criar: ["Criar", "ok"], atualizar: ["Atualizar", "info"],
               igual: ["Sem mudança", "mute"], erro: ["Erro", "bad"] };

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
  return h("table", { class: "tabela" },
    h("thead", {}, h("tr", {}, ["Linha", "Equipamento", "Ação", "Detalhes"].map(t => h("th", {}, t)))),
    h("tbody", {}, p.linhas.map(l => h("tr", {},
      h("td", {}, l.linha), h("td", {}, l.nome || "—"),
      h("td", {}, chip(ACAO[l.acao][0], ACAO[l.acao][1])),
      h("td", {},
        l.mudancas.map(m => h("div", {}, m)),
        l.erros.map(e => h("div", { class: "bad" }, e)),
        l.avisos.map(a => h("div", { class: "warn" }, a)))))));
}

function tabelaHistorico(lista) {
  const acao = imp => {
    if (imp.desfeita_em) return chip("Desfeita por " + (imp.desfeita_por || "—"), "mute");
    if (!imp.desfazivel) return chip("Ativa", "info");
    if (state.desfazer !== imp.id) {
      return botao("Desfazer", () => { state.desfazer = imp.id; desenhar(); }, "ghost");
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
  return h("table", { class: "tabela" },
    h("thead", {}, h("tr", {}, ["#", "Quando", "Por", "Mudanças", "Equipamentos", ""].map(t => h("th", {}, t)))),
    h("tbody", {}, lista.map(imp => h("tr", {},
      h("td", {}, imp.id), h("td", {}, quando(imp.em)), h("td", {}, imp.usuario || "—"),
      h("td", {}, imp.criados + " criado(s), " + imp.atualizados + " atualizado(s)"),
      h("td", {}, imp.equipamentos.join(", ")),
      h("td", {}, acao(imp))))));
}

async function telaImportar() {
  const p = state.previa;
  let historico = null;
  try { historico = await api("/topology/imports"); } catch (e) { historico = null; }
  let zbx = { configurado: false };
  try { zbx = await api("/topology/import/zabbix"); } catch (e) { /* sem Zabbix: o botão não aparece */ }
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
    desenhar();
  });
  const buscarZabbix = zbx.configurado ? botao("Buscar do Zabbix", async () => {
    try {
      const r = await api("/topology/import/zabbix/preview", { method: "POST" });
      state.csv = r.conteudo;
      state.previa = r.previa;
      state.origem = "zabbix";
      state.ignorados = r.ignorados;
      toast(r.hosts + " host(s) lidos do Zabbix" + (zbx.grupo ? " (grupo " + zbx.grupo + ")" : "") + ".", "ok");
    } catch (e) { toast(e.message); }
    desenhar();
  }, "ghost") : null;
  const confirmar = h("button", { id: "confirmar", class: "btn primary", type: "button",
    disabled: p && p.valido ? false : "",
    onclick: async () => {
      try {
        const r = await api("/topology/import", { method: "POST", json: { conteudo: state.csv, origem: state.origem } });
        toast(r.criados + " criado(s), " + r.atualizados + " atualizado(s).", "ok");
        state.csv = "";
        state.previa = null;
        state.origem = "csv";
        state.ignorados = null;
        location.hash = "#/topologia";
      } catch (e) { toast(e.message); state.previa = null; desenhar(); }
    } }, "Confirmar importação");
  const analise = p ? h("div", { class: "card rolagem" }, h("h3", {}, "2. Análise"),
    h("div", { class: "chips" },
      chip(p.resumo.criar + " a criar", "ok"), chip(p.resumo.atualizar + " a atualizar", "info"),
      chip(p.resumo.igual + " sem mudança", "mute"),
      p.resumo.erro ? chip(p.resumo.erro + " com erro", "bad") : null),
    p.erros_globais.map(e => h("div", { class: "notice bad", role: "alert" }, e)),
    state.origem === "zabbix" && state.ignorados && state.ignorados.length ? h("div", {},
      h("p", { class: "warn" }, state.ignorados.length + " host(s) do Zabbix ficaram de fora:"),
      state.ignorados.map(i => h("div", { class: "muted" }, i.host + ": " + i.motivo))) : null,
    p.linhas.length ? tabelaPrevia(p) : null,
    h("p", { class: p.valido ? "ok" : "bad" },
      p.valido ? "Tudo certo: confirme para gravar." : "Corrija os erros e analise de novo. Nada foi gravado.")) : null;
  return shell("Importar topologia", "Cadastre equipamentos por CSV, com análise antes de gravar", [], [
    h("div", { class: "card" }, h("h3", {}, "1. Arquivo"),
      h("p", { class: "muted" }, "Colunas: nome, tipo, pai (obrigatórias); ip e clientes (opcionais). Separador vírgula ou ponto e vírgula. Tipos: router, pop, olt, cto, switch, radio. Clientes só em equipamentos sem filhos. Equipamentos que não estão no arquivo não são alterados."),
      zbx.configurado ? h("p", { class: "muted" }, "Do Zabbix: hosts com as tags provnoc:tipo e provnoc:pai (e provnoc:clientes, nas folhas). O IP vem da interface principal do host.") : null,
      h("div", { class: "actions" }, arquivo,
        botao("Usar exemplo", () => { state.csv = EXEMPLO; state.previa = null; state.origem = "csv"; state.ignorados = null; desenhar(); }, "ghost"),
        buscarZabbix),
      area,
      h("div", { class: "actions" }, analisar, confirmar)),
    analise,
    h("div", { class: "card rolagem" }, h("h3", {}, "3. Importações recentes"),
      h("p", { class: "muted" }, "Só a importação mais recente pode ser desfeita. Desfazer apaga os equipamentos que ela criou e devolve os valores anteriores dos que ela alterou."),
      historico === null ? h("div", { class: "notice bad", role: "alert" }, "Não foi possível carregar o histórico.")
        : historico.length ? tabelaHistorico(historico) : h("p", { class: "muted" }, "Nenhuma importação registrada.")),
  ], "importar");
}

const IF_TEXTO = { 1: "no ar", 2: "caída", 3: "em teste", 4: "desconhecida", 5: "dormente",
                   6: "ausente", 7: "camada inferior caída" };
const ESTADO_TEXTO = { up: "No ar", down: "Fora do ar", unknown: "Desconhecido" };
const ESTADO_COR = { up: "ok", down: "bad", unknown: "mute" };
const SVG_NS = "http://www.w3.org/2000/svg";

function svg(tag, attrs = {}, ...filhos) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  for (const f of filhos.flat()) {
    if (f == null || f === false) continue;
    el.append(f instanceof Node ? f : document.createTextNode(String(f)));
  }
  return el;
}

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

async function telaEquipamento(arg) {
  let nome = "";
  try { nome = decodeURIComponent(arg || ""); } catch { nome = ""; }
  if (!nome) return telaDashboard();
  const voltar = h("a", { class: "btn ghost", href: "#/topologia" }, "← Topologia");
  let d, med;
  try {
    [d, med] = await Promise.all([
      api("/devices/" + encodeURIComponent(nome)),
      api("/devices/" + encodeURIComponent(nome) + "/measurements?limit=60")]);
  } catch (e) {
    if (!state.user) throw e;
    return shell("Equipamento", "", [voltar], h("div", { class: "card" },
      h("div", { class: "notice bad", role: "alert" }, e.message),
      h("p", {}, h("a", { href: "#/topologia" }, "← Voltar para a topologia"))), "topologia");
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
  ].filter(Boolean)));
  const filhos = d.children.length
    ? d.children.map(c => h("a", { class: "chip " + (ESTADO_COR[c.status] || "mute"), href: ligacao(c.name) },
        c.name + (c.clients ? " · " + c.clients + " cl." : "")))
    : [h("span", { class: "muted" }, "Nenhum (equipamento folha)")];
  const hier = h("div", { class: "card" }, h("h3", {}, "Hierarquia"),
    info([["Pai", d.parent ? h("a", { href: ligacao(d.parent) }, d.parent) : "— (raiz da rede)"]]),
    h("p", { class: "muted" }, "Filhos diretos (" + d.children.length + ")"),
    h("div", { class: "chips" }, filhos),
    d.incident ? h("p", {}, "Incidente ativo: ", h("a", { href: "#/incidente/" + d.incident.id },
      d.incident.code + " · " + d.incident.priority)) : null);
  const corpo = [];
  if (med.length) {
    corpo.push(graficoLatencia(med),
      h("div", { class: "legenda-g" },
        h("span", {}, h("i", { class: "ponto ok" }), "tempo de resposta"),
        h("span", {}, h("i", { class: "ponto mu" }), "respondeu só ao ping"),
        h("span", {}, h("i", { class: "ponto bad" }), "sem resposta (" + semResposta + ")")),
      h("p", { class: "muted" }, resumo));
    if (d.snmp_if_index) corpo.push(h("h3", {}, "Interface " + d.snmp_if_index), faixaInterface(med));
    if (reinicioEm) corpo.push(h("p", { class: "warn" }, "O uptime diminuiu às " + hora(reinicioEm)
      + ": o equipamento reiniciou (ou o contador deu a volta)."));
  } else {
    corpo.push(h("p", { class: "muted" }, "Ainda não há medições. Rode o coletor (python -m app.cli coletar) ou avance os ciclos."));
  }
  const metricas = h("div", { class: "card" },
    h("h3", {}, "Tempo de resposta do SNMP · " + med.length + " medições mais recentes"), corpo);
  return shell(d.name, (TIPOS[d.type] || d.type) + " · " + (ESTADO_TEXTO[d.status] || d.status),
    [voltar, d.incident ? h("a", { class: "btn primary", href: "#/incidente/" + d.incident.id }, "Ver " + d.incident.code) : null],
    [h("div", { class: "grid cols" }, ident, hier), metricas], "topologia");
}

// ---------- roteamento ----------
function telaPorRota(nome, arg) {
  switch (nome) {
    case "topologia": return telaTopologia();
    case "incidentes": return telaIncidentes();
    case "incidente": return telaIncidente(arg);
    case "usuarios": return state.user.role === "gestor" ? telaUsuarios() : telaDashboard();
    case "importar": return ["noc", "gestor"].includes(state.user.role) ? telaImportar() : telaDashboard();
    case "equipamento": return telaEquipamento(arg);
    default: return telaDashboard();
  }
}

let sequencia = 0;
async function desenhar() {
  const minha = ++sequencia;
  if (!state.user) {
    try { state.user = await api("/me"); }
    catch (e) {
      if (minha === sequencia) raiz.replaceChildren(telaLogin(e.status === 401 ? "" : e.message));
      return;
    }
  }
  try {
    const [, nome = "dashboard", arg] = location.hash.split("/");
    const tela = await telaPorRota(nome, arg);
    if (minha === sequencia) raiz.replaceChildren(tela);
  } catch (e) {
    if (minha === sequencia && state.user) raiz.replaceChildren(telaErro(e.message));
  }
}

window.addEventListener("hashchange", desenhar);
setInterval(() => {
  const digitando = ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement && document.activeElement.tagName);
  if (!state.user || document.hidden || digitando || location.hash.startsWith("#/usuarios") || location.hash.startsWith("#/importar")) return;
  desenhar();
}, 10000);
desenhar();