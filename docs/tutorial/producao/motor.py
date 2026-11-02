"""Motor de gravação do tutorial: Chrome headless pelo DevTools, captura por screencast (quadros
reais da tela, com o horário), camada de legenda/cursor/destaque e narração sincronizada.

Modo seco (seco=True): só coleta as falas, para gerar a narração antes da gravação."""
import base64
import hashlib
import json
import queue
import re
import subprocess
import threading
import time
import urllib.request
import wave
from pathlib import Path

from websockets.sync.client import connect

AQUI = Path(__file__).parent
VOZ = AQUI / "voz"
VOZ.mkdir(exist_ok=True)
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
LARG, ALT, ESCALA = 1920, 1080, 1.0          # a página usa zoom 1.25 (overlay.js): texto nítido em 1080p
PAUSA_FRASE = 0.32                           # silêncio entre frases da mesma fala
PAUSA_FALA = 0.55                            # silêncio depois de cada fala


def frases(texto: str) -> list[str]:
    partes = re.split(r"(?<=[.!?:])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9“\"(])", texto.strip())
    return [p.strip() for p in partes if p.strip()]


from pron import PRON  # noqa: E402


def falado(frase: str) -> str:
    for a, b in PRON:
        frase = re.sub(a, b, frase)
    return frase


def id_voz(frase: str) -> str:
    return hashlib.sha1(frase.encode("utf-8")).hexdigest()[:16]


def dur_wav(caminho: Path) -> float:
    with wave.open(str(caminho)) as w:
        return w.getnframes() / w.getframerate()


# ---------------------------------------------------------------- DevTools
class CDP:
    def __init__(self, ws_url: str, ao_quadro):
        self.ws = connect(ws_url, max_size=500_000_000)
        self.trava = threading.Lock()
        self.seq = 0
        self.pend: dict[int, queue.Queue] = {}
        self.ao_quadro = ao_quadro
        self.vivo = True
        threading.Thread(target=self._ler, daemon=True).start()

    def _ler(self):
        while self.vivo:
            try:
                m = json.loads(self.ws.recv())
            except Exception:
                break
            if "id" in m and m["id"] in self.pend:
                self.pend.pop(m["id"]).put(m)
            elif m.get("method") == "Page.screencastFrame":
                p = m["params"]
                self.ao_quadro(p["data"])
                self.enviar("Page.screencastFrameAck", sessionId=p["sessionId"])
            elif m.get("method") == "Runtime.exceptionThrown":
                d = m["params"]["exceptionDetails"]
                print("  [js]", d.get("exception", {}).get("description", d.get("text"))[:300])

    def enviar(self, metodo, **params) -> int:
        with self.trava:
            self.seq += 1
            n = self.seq
            self.ws.send(json.dumps({"id": n, "method": metodo, "params": params}))
        return n

    def __call__(self, metodo, **params):
        with self.trava:
            self.seq += 1
            n = self.seq
            q = queue.Queue()
            self.pend[n] = q
            self.ws.send(json.dumps({"id": n, "method": metodo, "params": params}))
        m = q.get(timeout=60)
        if "error" in m:
            raise RuntimeError(f"{metodo}: {m['error']}")
        return m.get("result", {})


class Gravador:
    def __init__(self, base_url: str, saida: Path, seco: bool = False, porta: int = 9341):
        self.base = base_url
        self.saida = saida
        self.seco = seco
        self.rapido = False                # ensaio sem narração (valida o fluxo)
        self.falas_coletadas: list[tuple[str, str]] = []
        self.cenas: list[dict] = []
        self.quadros: list[tuple[float, str]] = []
        self.eventos: list[dict] = []      # narração: início, arquivo, texto
        self.cenas: list[dict] = []        # roteiro visual: tela, ação, destaque
        self.t0 = None
        self.gravando = False
        self.n_quadro = 0
        self.pasta_q = None
        self.cur = (LARG / 2, ALT / 2)
        if seco:
            return
        perfil = AQUI / "chrome-perfil"
        self.chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={porta}",
                                        "--window-size=1920,1080", "--hide-scrollbars", "--force-color-profile=srgb",
                                        "--lang=pt-BR", f"--user-data-dir={perfil}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(80):
            try:
                alvos = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{porta}/json", timeout=1).read())
                ws_url = next(a["webSocketDebuggerUrl"] for a in alvos if a["type"] == "page")
                break
            except Exception:
                time.sleep(0.25)
        self.cdp = CDP(ws_url, self._quadro)
        for d in ("Page.enable", "Runtime.enable", "Network.enable"):
            self.cdp(d)
        self.cdp("Page.setBypassCSP", enabled=True)
        self.cdp("Emulation.setDeviceMetricsOverride", width=LARG, height=ALT, deviceScaleFactor=ESCALA, mobile=False)
        self.cdp("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "light"}])
        self.cdp("Emulation.setTimezoneOverride", timezoneId="America/Sao_Paulo")
        self.cdp("Emulation.setLocaleOverride", locale="pt-BR")
        self.cdp("Page.addScriptToEvaluateOnNewDocument", source=(AQUI / "overlay.js").read_text(encoding="utf-8"))
        self.cdp("Network.clearBrowserCookies")
        self.cdp("Page.navigate", url=base_url + "/app/")
        self.esperar_js("!!window.TUT && !!document.querySelector('#usuario')", 20)

    # ------------------------------------------------ captura
    def _quadro(self, dados_b64: str):
        if not self.gravando:
            return
        t = time.time() - self.t0
        self.n_quadro += 1
        nome = f"q{self.n_quadro:06d}.jpg"
        (self.pasta_q / nome).write_bytes(base64.b64decode(dados_b64))
        self.quadros.append((t, nome))

    def iniciar(self, nome: str):
        """Começa um segmento (um capítulo): quadros e narração com o tempo a partir de agora."""
        self.nome = nome
        if self.seco:
            return
        self.pasta_q = self.saida / nome / "quadros"
        self.pasta_q.mkdir(parents=True, exist_ok=True)
        for f in self.pasta_q.glob("*.jpg"):
            f.unlink()
        self.quadros, self.eventos, self.cenas, self.n_quadro = [], [], [], 0
        self.t0 = time.time()
        self.gravando = True
        self.cdp("Page.startScreencast", format="jpeg", quality=88, maxWidth=1920, maxHeight=1080, everyNthFrame=1)
        self.js("TUT.legenda(null)")
        # quadro inicial garantido: um repaint mínimo
        self.js("document.documentElement.style.outline='0px solid transparent'")

    def terminar(self):
        if self.seco:
            return
        time.sleep(0.4)
        self.gravando = False
        self.cdp("Page.stopScreencast")
        total = time.time() - self.t0
        man = {"nome": self.nome, "duracao": total, "quadros": self.quadros, "falas": self.eventos, "cenas": self.cenas}
        (self.saida / self.nome / "manifesto.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[{self.nome}] {total:.1f} s, {len(self.quadros)} quadros, {len(self.eventos)} frases")

    # ------------------------------------------------ JavaScript
    def js(self, expr: str):
        if self.seco:
            return None
        r = self.cdp("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError("JS: " + str(r["exceptionDetails"].get("exception", {}).get("description"))[:400])
        return r["result"].get("value")

    def esperar_js(self, cond: str, limite: float = 30) -> bool:
        if self.seco:
            return True
        fim = time.time() + limite
        while time.time() < fim:
            try:
                if self.js(cond):
                    return True
            except RuntimeError:
                pass
            time.sleep(0.15)
        print("  [aviso] condição não atendida:", cond[:120])
        return False

    # ------------------------------------------------ narração
    def fala(self, texto: str, *acoes):
        """Narra o texto (frase a frase, com legenda) enquanto executa as ações em sequência.
        A próxima fala só começa quando a narração e as ações terminam."""
        lista = frases(texto)
        self.falas_coletadas += [(f, falado(f)) for f in lista]
        if self.seco:
            return
        plano, t = [], 0.0
        for f in lista:
            arq = VOZ / (id_voz(falado(f)) + ".wav")
            d = 0.25 if self.rapido else dur_wav(arq)
            plano.append((t, d, f, arq))
            t += d + PAUSA_FRASE
        inicio = time.time()
        for (dt, d, f, arq) in plano:
            self.eventos.append({"t": inicio - self.t0 + dt, "dur": d, "texto": f, "arquivo": arq.name})

        def legendas():
            for (dt, d, f, _arq) in plano:
                espera = inicio + dt - time.time()
                if espera > 0:
                    time.sleep(espera)
                self.js("TUT.legenda(" + json.dumps(f) + ")")
            fim = inicio + plano[-1][0] + plano[-1][1] - time.time()
            if fim > 0:
                time.sleep(fim)
        th = threading.Thread(target=legendas)
        th.start()
        for a in acoes:
            a()
        th.join()
        time.sleep(PAUSA_FALA)

    def cena(self, tela: str, acao: str, destaque: str = ""):
        """Marca o início de uma cena do roteiro visual (vai para o manifesto)."""
        if self.seco:
            self.cenas.append({"tela": tela, "acao": acao, "destaque": destaque})
            return
        self.cenas.append({"t": time.time() - self.t0, "tela": tela, "acao": acao, "destaque": destaque})

    def silencio(self, s: float):
        if not self.seco:
            time.sleep(s)

    # ------------------------------------------------ ações (devolvem funções para usar dentro de fala)
    def A(self, metodo: str, *args, **kw):
        return lambda: getattr(self, metodo)(*args, **kw)

    def esperar(self, s: float):
        if not self.seco:
            time.sleep(s)

    def ir(self, rota: str, pronto: str | None = None):
        if self.seco:
            return
        self.js("TUT.limpar(); TUT.zoom(null)")
        self.js(f"location.hash = {json.dumps(rota)}")
        time.sleep(0.3)
        self.esperar_js(pronto or "!document.body.classList.contains('carregando') && !!document.querySelector('.layout')")
        time.sleep(0.4)

    def abrir(self, caminho: str, pronto: str):
        if self.seco:
            return
        self.cdp("Page.navigate", url=self.base + caminho)
        self.esperar_js(pronto, 20)
        time.sleep(0.5)

    def caixa(self, sel: str):
        return self.js(f"TUT.caixa({json.dumps(sel)}, 0)")

    def mover(self, sel: str, ms: int = 750):
        if self.seco:
            return None
        c = self.caixa(sel)
        if not c:
            print("  [aviso] elemento não achado:", sel)
            return None
        x, y = c["cx"], c["cy"]
        self.js(f"TUT.cursorPara({x}, {y}, {ms})")
        time.sleep(ms / 1000 + 0.12)
        self.cur = (x, y)
        return c

    def clicar(self, sel: str, ms: int = 750, depois: float = 0.6):
        if self.seco:
            return
        c = self.mover(sel, ms)
        if not c:
            return
        x, y = c["cx"], c["cy"]
        self.cdp("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
        self.js(f"TUT.onda({x}, {y})")
        self.cdp("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
        time.sleep(0.07)
        self.cdp("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
        # o mouse real sai de cima (o cursor desenhado fica): evita efeito de hover depois de rolar a página
        self.cdp("Input.dispatchMouseEvent", type="mouseMoved", x=LARG - 2, y=ALT - 2)
        time.sleep(depois)

    def digitar(self, sel: str, texto: str, cps: float = 14, limpar: bool = True):
        if self.seco:
            return
        self.clicar(sel, depois=0.25)
        if limpar:
            self.js(f"(() => {{ const e = TUT.q({json.dumps(sel)}); e.focus(); if ('value' in e) e.value=''; }})()")
        for ch in texto:
            self.cdp("Input.insertText", text=ch)
            time.sleep(1 / cps)
        time.sleep(0.25)

    def escolher(self, sel: str, valor: str):
        """Escolhe uma opção de <select> (o menu nativo não aparece no headless: o cursor clica e o valor muda)."""
        if self.seco:
            return
        self.clicar(sel, depois=0.2)
        self.js(f"(() => {{ const e = TUT.q({json.dumps(sel)}); e.value = {json.dumps(valor)}; "
                "e.dispatchEvent(new Event('change', {bubbles: true})); e.blur(); })()")
        time.sleep(0.6)

    def tecla(self, nome: str, codigo: int):
        if self.seco:
            return
        self.cdp("Input.dispatchKeyEvent", type="keyDown", key=nome, code=nome, windowsVirtualKeyCode=codigo)
        self.cdp("Input.dispatchKeyEvent", type="keyUp", key=nome, code=nome, windowsVirtualKeyCode=codigo)

    def destacar(self, sel: str | None, rotulo: str | None = None, lado: str = "cima", foco: bool = False,
                 id_: str = "a", pad: int = 6):
        if self.seco:
            return
        ok = self.js(f"TUT.destacar({json.dumps(id_)}, {json.dumps(sel)}, {json.dumps(rotulo)}, {json.dumps(lado)}, "
                     f"{json.dumps(foco)}, {pad})")
        if sel and not ok:
            print("  [aviso] destaque sem alvo:", sel)
        time.sleep(0.35)

    def limpar(self):
        self.js("TUT.limpar()")

    def zoom(self, sel: str | None, escala: float = 1.6):
        if self.seco:
            return
        if not self.js(f"TUT.zoom({json.dumps(sel)}, {escala})") and sel:
            print("  [aviso] zoom sem alvo:", sel)
        time.sleep(1.0)

    def rolar(self, sel: str | None, bloco: str = "start", margem: int = 90):
        """Rola a página suavemente até o elemento (None: topo)."""
        if self.seco:
            return
        if sel is None:
            self.js("window.scrollTo({top: 0, behavior: 'smooth'})")
        else:
            self.js(f"(() => {{ const e = TUT.q({json.dumps(sel)}); if (!e) return; const r = e.getBoundingClientRect(); const z = TUT.zoomPagina(); "
                    f"const alvo = {json.dumps(bloco)} === 'center' ? scrollY + (r.top + r.height/2 - innerHeight/2)/z : scrollY + (r.top - {margem})/z; "
                    "window.scrollTo({top: Math.max(0, alvo), behavior: 'smooth'}); })()")
        time.sleep(1.1)

    def cartela(self, k: str | None, titulo: str | None = None, texto: str | None = None, itens=None, rodape=None):
        if self.seco:
            return
        self.js(f"TUT.cartela({json.dumps(k)}, {json.dumps(titulo)}, {json.dumps(texto)}, {json.dumps(itens or [])}, {json.dumps(rodape)})")
        time.sleep(0.7)

    def nota(self, titulo: str | None, texto: str | None = None, tipo: str = "", lado: str = ""):
        if self.seco:
            return
        self.js(f"TUT.nota({json.dumps(titulo)}, {json.dumps(texto)}, {json.dumps(tipo)}, {json.dumps(lado)})")
        time.sleep(0.35)

    def capitulo(self, t: str | None):
        self.js(f"TUT.capitulo({json.dumps(t)})")

    def sigilo(self, on: bool):
        self.js(f"TUT.sigilo({json.dumps(on)})")

    def cursor_some(self):
        self.js("TUT.cursorSome()")

    def foto(self, caminho: Path):
        r = self.cdp("Page.captureScreenshot", format="png")
        caminho.write_bytes(base64.b64decode(r["data"]))

    def fechar(self):
        if self.seco:
            return
        self.cdp.vivo = False
        try:
            self.cdp("Browser.close")
        except Exception:
            pass
        self.chrome.wait(10)
