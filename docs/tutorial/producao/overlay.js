// Camada do tutorial, injetada pelo gravador (fora do #app, que o ProvNOC redesenha).
// Legenda, cursor, destaque, zoom, cartelas e notas. Nada aqui altera dados do sistema.
(() => {
  if (window.TUT) return;
  const css = `
  html{zoom:1.25}
  /* com o zoom, 100vh passaria da tela: alturas de tela inteira voltam a caber (só na gravação) */
  .layout,.tela-carregando,.center,.entrada{min-height:80vh!important}
  @media (min-width: 900px){.side{height:80vh!important}}
  #tut-raiz{zoom:.8}
  #tut-leg,#tut-cartela,#tut-nota,#tut-cap,.tut-rot,#tut-cursor svg,.tut-onda{zoom:1.25}
  #tut-raiz{position:fixed;inset:0;z-index:2147483646;pointer-events:none;font-family:"Segoe UI Variable Text","Segoe UI",system-ui,sans-serif}
  #tut-leg{position:absolute;left:50%;bottom:26px;transform:translateX(-50%);max-width:min(1180px,86vw);
    background:rgba(8,15,27,.88);color:#fff;font-size:24px;line-height:1.38;padding:11px 22px;border-radius:10px;
    text-align:center;box-shadow:0 8px 24px rgba(0,0,0,.28);opacity:0;transition:opacity .18s}
  #tut-leg.on{opacity:1}
  .tut-anel{position:absolute;border:3px solid #f5a524;border-radius:10px;box-shadow:0 0 0 4px rgba(245,165,36,.25);
    transition:left .35s ease,top .35s ease,width .35s ease,height .35s ease,opacity .25s;opacity:0}
  .tut-anel.on{opacity:1}
  .tut-anel.foco{box-shadow:0 0 0 4px rgba(245,165,36,.25),0 0 0 9999px rgba(8,15,27,.38)}
  .tut-rot{position:absolute;background:#f5a524;color:#1b1203;font-weight:650;font-size:18px;padding:5px 12px;border-radius:7px;
    white-space:nowrap;box-shadow:0 4px 12px rgba(0,0,0,.22)}
  .tut-rot::after{content:"";position:absolute;border:8px solid transparent}
  .tut-rot.cima{bottom:calc(100% + 12px);left:0}.tut-rot.cima::after{top:100%;left:18px;border-top-color:#f5a524}
  .tut-rot.baixo{top:calc(100% + 12px);left:0}.tut-rot.baixo::after{bottom:100%;left:18px;border-bottom-color:#f5a524}
  .tut-rot.dir{left:calc(100% + 14px);top:50%;transform:translateY(-50%)}.tut-rot.dir::after{right:100%;top:50%;margin-top:-8px;border-right-color:#f5a524}
  .tut-rot.esq{right:calc(100% + 14px);top:50%;transform:translateY(-50%)}.tut-rot.esq::after{left:100%;top:50%;margin-top:-8px;border-left-color:#f5a524}
  #tut-cursor{position:absolute;left:0;top:0;width:30px;height:30px;transition:transform .7s cubic-bezier(.45,.05,.25,1),opacity .2s;opacity:0}
  #tut-cursor.on{opacity:1}
  #tut-cursor svg{filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))}
  .tut-onda{position:absolute;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;border:3px solid #f5a524;
    animation:tutonda .55s ease-out forwards}
  @keyframes tutonda{from{transform:scale(.3);opacity:1}to{transform:scale(1.25);opacity:0}}
  #tut-cartela{position:absolute;inset:0;background:radial-gradient(1200px 700px at 70% 30%,#15335a 0%,#0c1625 55%,#070d17 100%);
    color:#fff;display:flex;flex-direction:column;justify-content:center;padding:0 9vw;opacity:0;transition:opacity .6s}
  #tut-cartela.on{opacity:1}
  #tut-cartela .k{display:flex;align-items:center;gap:14px;color:#86c9ee;font-size:24px;font-weight:600;letter-spacing:.04em;text-transform:uppercase}
  #tut-cartela .k i{display:inline-grid;place-items:center;width:46px;height:46px;border-radius:12px;background:#0b6fa4}
  #tut-cartela h1{font-family:"Segoe UI Variable Display","Segoe UI",sans-serif;font-size:66px;line-height:1.08;margin:22px 0 18px;font-weight:700;max-width:1100px}
  #tut-cartela p{font-size:27px;color:#c3cedb;max-width:1050px;line-height:1.45;margin:0}
  #tut-cartela ul{margin:26px 0 0;padding:0;list-style:none;display:grid;gap:12px;font-size:25px;color:#d2dbe7}
  #tut-cartela li::before{content:"";display:inline-block;width:10px;height:10px;border-radius:3px;background:#3ea6dd;margin-right:14px;vertical-align:middle}
  #tut-cartela .rod{position:absolute;left:9vw;bottom:44px;color:#8796ab;font-size:19px}
  #tut-nota{position:absolute;right:26px;top:22px;max-width:520px;background:#fff;color:#101828;border-left:6px solid #2f54c9;
    border-radius:10px;padding:14px 18px;font-size:19px;line-height:1.4;box-shadow:0 12px 32px rgba(16,24,40,.25);opacity:0;
    transform:translateY(-8px);transition:opacity .3s,transform .3s}
  #tut-nota.on{opacity:1;transform:none}
  #tut-nota b{display:block;font-size:15px;letter-spacing:.05em;text-transform:uppercase;margin-bottom:4px;color:#2f54c9}
  #tut-nota.lim{border-left-color:#b45309}#tut-nota.lim b{color:#b45309}
  #tut-nota.ok{border-left-color:#16803c}#tut-nota.ok b{color:#16803c}
  #tut-nota.esq{right:auto;left:270px}
  #tut-cap{position:absolute;left:26px;bottom:26px;background:rgba(8,15,27,.72);color:#d2dbe7;font-size:15px;padding:6px 12px;border-radius:7px;opacity:0;transition:opacity .3s}
  #tut-cap.on{opacity:1}
  #tut-cap{display:none}
  html.tut-sigilo .segredo, html.tut-sigilo pre.codigo, html.tut-sigilo .codigos-rec, html.tut-sigilo img.qr{filter:blur(7px)}
  #app{transition:transform .9s cubic-bezier(.45,.05,.25,1)}
  `;
  const raiz = document.createElement("div");
  raiz.id = "tut-raiz";
  const st = document.createElement("style");
  st.textContent = css;
  const leg = Object.assign(document.createElement("div"), { id: "tut-leg" });
  const cursor = Object.assign(document.createElement("div"), { id: "tut-cursor" });
  const NS = "http://www.w3.org/2000/svg";
  const svgDe = (vb, tam, attrs, ds) => {
    const s = document.createElementNS(NS, "svg");
    s.setAttribute("viewBox", vb); s.setAttribute("width", tam); s.setAttribute("height", tam);
    for (const d of ds) { const p = document.createElementNS(NS, "path"); p.setAttribute("d", d); for (const [k, v] of Object.entries(attrs)) p.setAttribute(k, v); s.append(p); }
    return s;
  };
  cursor.append(svgDe("0 0 24 24", 30, { fill: "#fff", stroke: "#101828", "stroke-width": "1.6", "stroke-linejoin": "round" },
    ["M4 2l15 11.5-6.6 1 3.8 7.2-2.9 1.5-3.8-7.3L4 20z"]));
  const cartela = Object.assign(document.createElement("div"), { id: "tut-cartela" });
  const nota = Object.assign(document.createElement("div"), { id: "tut-nota" });
  const cap = Object.assign(document.createElement("div"), { id: "tut-cap" });
  const montar = () => {
    if (!document.documentElement.contains(raiz)) {
      document.documentElement.append(st, raiz);
      raiz.append(cartela, leg, nota, cap, cursor);
    }
  };
  const aneis = {};
  let pos = { x: 760, y: 460 };

  function q(sel) {
    if (!sel) return null;
    if (sel instanceof Element) return sel;
    const visivel = e => e && e.getClientRects().length > 0;
    if (sel.startsWith("btn:")) {
      const t = sel.slice(4);
      return [...document.querySelectorAll("button, a.btn, a.nav, a")].find(b => visivel(b) && b.textContent.trim() === t)
          || [...document.querySelectorAll("button, a.btn, a.nav")].find(b => visivel(b) && b.textContent.trim().startsWith(t));
    }
    if (sel.startsWith("txt:")) {
      const t = sel.slice(4);
      let melhor = null;
      for (const e of document.querySelectorAll("#app *")) {
        if (!visivel(e) || !e.textContent.includes(t)) continue;
        if (!melhor || melhor.contains(e)) melhor = e;
      }
      return melhor;
    }
    if (sel.startsWith("card:")) {   // o cartão cujo título contém o texto ("card:Título >> css" busca dentro dele)
      const [t, dentro] = sel.slice(5).split(" >> ");
      const tit = [...document.querySelectorAll("#app .card h3, #app .card h2")].find(e => visivel(e) && e.textContent.includes(t));
      const card = tit ? tit.closest(".card") : null;
      if (!card || !dentro) return card;
      return [...card.querySelectorAll(dentro)].find(visivel) || null;
    }
    if (sel.startsWith("lbl:")) {   // o campo do rótulo
      const t = sel.slice(4);
      const l = [...document.querySelectorAll("#app label")].find(e => visivel(e) && e.textContent.trim().startsWith(t));
      return l ? (l.querySelector("input, select, textarea") || l) : null;
    }
    return [...document.querySelectorAll(sel)].find(visivel) || null;
  }

  function caixa(sel, pad = 6) {
    const e = q(sel);
    if (!e) return null;
    const r = e.getBoundingClientRect();
    return { x: r.left - pad, y: r.top - pad, w: r.width + 2 * pad, h: r.height + 2 * pad, cx: r.left + r.width / 2, cy: r.top + r.height / 2 };
  }

  function acompanhar() {
    for (const [id, a] of Object.entries(aneis)) {
      const c = caixa(a.sel, a.pad);
      if (!c) { a.el.classList.remove("on"); continue; }
      const v = [c.x, c.y, c.w, c.h].map(Math.round).join(",");
      if (v !== a.ult) {
        a.ult = v;
        Object.assign(a.el.style, { left: c.x + "px", top: c.y + "px", width: c.w + "px", height: c.h + "px" });
      }
      a.el.classList.add("on");
    }
    requestAnimationFrame(acompanhar);
  }

  window.TUT = {
    q, caixa,
    legenda(t) { montar(); if (t) { leg.textContent = t; leg.classList.add("on"); } else leg.classList.remove("on"); },
    destacar(id, sel, rotulo, lado = "cima", foco = false, pad = 6) {
      montar();
      if (aneis[id]) aneis[id].el.remove();
      if (!sel) { delete aneis[id]; return true; }
      const el = document.createElement("div");
      el.className = "tut-anel" + (foco ? " foco" : "");
      if (rotulo) { const r = document.createElement("div"); r.className = "tut-rot " + lado; r.textContent = rotulo; el.append(r); }
      raiz.insertBefore(el, leg);
      aneis[id] = { el, sel, pad, ult: "" };
      return !!q(sel);
    },
    limpar() { for (const id of Object.keys(aneis)) { aneis[id].el.remove(); delete aneis[id]; } },
    cursorPara(x, y, ms = 700) {
      montar();
      cursor.classList.add("on");
      cursor.style.transitionDuration = ms + "ms, .2s";
      cursor.style.transform = `translate(${x - 4}px, ${y - 2}px)`;
      pos = { x, y };
    },
    cursorSome() { cursor.classList.remove("on"); },
    onda(x, y) {
      const o = document.createElement("div");
      o.className = "tut-onda";
      Object.assign(o.style, { left: x + "px", top: y + "px" });
      raiz.append(o);
      setTimeout(() => o.remove(), 650);
    },
    zoom(sel, escala = 1.6) {
      const app = document.getElementById("app");
      const z = parseFloat(getComputedStyle(document.documentElement).zoom) || 1;
      if (!sel) { app.style.transform = ""; return true; }
      const e = q(sel);
      if (!e) return false;
      app.style.transform = "";
      const r = e.getBoundingClientRect();
      const ar = app.getBoundingClientRect();
      // origem no centro do alvo, com limites para não mostrar área fora da página
      const W = innerWidth, H = innerHeight;
      let cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      const meioW = W / (2 * escala), meioH = H / (2 * escala);
      cx = Math.min(Math.max(cx, meioW), W - meioW);
      cy = Math.min(Math.max(cy, meioH), H - meioH);
      // ponto fixo p satisfaz: p + (c - p)*s = W/2  ->  p = (W/2 - c*s)/(1-s)
      const ox = ((W / 2 - cx * escala) / (1 - escala) - ar.left) / z;
      const oy = ((H / 2 - cy * escala) / (1 - escala) - ar.top) / z;
      app.style.transformOrigin = ox + "px " + oy + "px";
      app.style.transform = "scale(" + escala + ")";
      return true;
    },
    cartela(k, titulo, texto, itens, rodape) {
      montar();
      if (!titulo) { cartela.classList.remove("on"); return; }
      this.limpar(); leg.classList.remove("on"); cursor.classList.remove("on"); nota.classList.remove("on");
      cartela.replaceChildren();
      const kk = document.createElement("div"); kk.className = "k";
      const ic = document.createElement("i");
      ic.append(svgDe("0 0 24 24", 28, { fill: "none", stroke: "#fff", "stroke-width": "1.8", "stroke-linejoin": "round" },
        ["M9 2h6v5H9zM12 7v4M5 11h14M5 11v4M19 11v4M2 15h6v5H2zM16 15h6v5h-6z"]));
      kk.append(ic);
      kk.append(k || "");
      const h = document.createElement("h1"); h.textContent = titulo;
      cartela.append(kk, h);
      if (texto) { const p = document.createElement("p"); p.textContent = texto; cartela.append(p); }
      if (itens && itens.length) { const ul = document.createElement("ul"); for (const i of itens) { const li = document.createElement("li"); li.textContent = i; ul.append(li); } cartela.append(ul); }
      const r = document.createElement("div"); r.className = "rod"; r.textContent = rodape || "Tutorial ProvNOC · ambiente de demonstração com dados fictícios"; cartela.append(r);
      requestAnimationFrame(() => cartela.classList.add("on"));
    },
    nota(titulo, texto, tipo = "", lado = "") {
      montar();
      if (!texto) { nota.classList.remove("on"); return; }
      nota.className = (tipo || "") + " " + (lado || "");
      nota.replaceChildren(Object.assign(document.createElement("b"), { textContent: titulo }), document.createTextNode(texto));
      requestAnimationFrame(() => nota.classList.add("on"));
    },
    capitulo(t) { montar(); if (t) { cap.textContent = t; cap.classList.add("on"); } else cap.classList.remove("on"); },
    zoomPagina() { return parseFloat(getComputedStyle(document.documentElement).zoom) || 1; },
    sigilo(on) { document.documentElement.classList.toggle("tut-sigilo", !!on); },
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", montar); else montar();
  requestAnimationFrame(acompanhar);
})();
