"""Cria o histórico de demonstração pela API real (banco provnoc_video): dois chamados completos e um backup."""
import json
import time
from pathlib import Path

import httpx

API = "http://127.0.0.1:8790"
SENHA = json.loads((Path(__file__).parent / "credenciais_video.json").read_text())["senha"]


def sessao(u):
    c = httpx.Client(base_url=API, headers={"X-ProvNOC": "1"}, timeout=120)
    r = c.post("/auth/login", data={"username": u, "password": SENHA})
    r.raise_for_status()
    return c


def ok(r):
    if r.status_code >= 400:
        raise SystemExit(f"{r.request.method} {r.request.url}: {r.status_code} {r.text}")
    return r.json()


ana, tiago, carla = sessao("ana.noc"), sessao("tiago.campo"), sessao("carla.gestora")


def chamado_completo(nome, quem_fecha):
    ok(ana.post(f"/simulate/falha/{nome}"))
    for _ in range(3):
        ok(ana.post("/simulate/ciclo"))
        time.sleep(2)
    inc = next(i for i in ok(ana.get("/incidents")) if i["root"] == nome and i["status"] == "open")
    time.sleep(3)
    ok(ana.patch(f"/incidents/{inc['id']}", json={"status": "in_progress"}))
    time.sleep(2)
    ok(ana.patch(f"/incidents/{inc['id']}", json={"assigned_to": "Técnico de campo"}))
    time.sleep(4)
    ok(ana.post(f"/simulate/reparar/{nome}"))
    for _ in range(2):
        ok(ana.post("/simulate/ciclo"))
        time.sleep(2)
    time.sleep(2)
    ok(quem_fecha.patch(f"/incidents/{inc['id']}", json={"status": "closed"}))
    print(inc["code"], nome, inc["priority"], inc["clients"], "clientes, fechado")


chamado_completo("CTO-10", tiago)
time.sleep(5)
chamado_completo("POP-B", tiago)
for _ in range(4):
    ok(ana.post("/simulate/ciclo"))
    time.sleep(1)
print("backup:", ok(carla.post("/backups")))
print(ok(ana.get("/metrics/correlation")))
