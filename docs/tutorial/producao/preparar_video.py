"""Prepara o banco provnoc_video (só para a gravação do tutorial): nome do provedor e 3 usuários de teste.
A senha de teste é gerada aqui, ao acaso, e guardada em credenciais_video.json nesta pasta (fora do git)."""
import json, os, secrets, sys
from pathlib import Path
assert os.environ["DATABASE_URL"].endswith("/provnoc_video"), "use só no banco provnoc_video"
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend"))
from sqlalchemy import text
from app.db import engine
from app.security import hash_password

ARQ = Path(__file__).parent / "credenciais_video.json"
if not ARQ.exists():
    ARQ.write_text(json.dumps({"senha": "Demo-" + secrets.token_urlsafe(12)}))
senha = json.loads(ARQ.read_text())["senha"]
USUARIOS = [("carla.gestora", "Carla Mendes", "gestor"), ("ana.noc", "Ana Souza", "noc"),
            ("tiago.campo", "Tiago Lima", "tecnico")]
with engine.begin() as c:
    c.execute(text("UPDATE provedores SET nome = 'Provedor Demonstração' WHERE plataforma"))
    for u, n, r in USUARIOS:
        c.execute(text("INSERT INTO users (provedor_id, username, name, password_hash, role) VALUES "
                       "((SELECT id FROM provedores WHERE plataforma), :u, :n, :h, :r) ON CONFLICT (username) DO NOTHING"),
                  {"u": u, "n": n, "h": hash_password(senha), "r": r})
    print(c.execute(text("SELECT username, role FROM users ORDER BY id")).all())
