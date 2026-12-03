"""Liga o coletor do laboratório ao provedor altamira-lab.

Registra um coletor "altamira-gerencia" (revogando o anterior, se houver) e grava o token em
lab/altamira/agente.env, que o contêiner lê para ligar o coletor. O arquivo fica fora do Git.

Uso, a partir de backend/ (depois do seed-altamira):
    python ../lab/altamira/preparar.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from sqlalchemy import text  # noqa: E402

from app import provedores, remoto  # noqa: E402
from app.altamira import SLUG  # noqa: E402
from app.db import engine  # noqa: E402

NOME = "altamira-gerencia"
ARQUIVO = Path(__file__).resolve().parent / "agente.env"


def main() -> int:
    p = provedores.por_slug(engine, SLUG)
    if p is None:
        print(f"O provedor {SLUG} não existe. Rode antes: python -m app.cli seed-altamira --dados ../dados/altamira/exemplo")
        return 1
    for c in remoto.listar(engine, p.id):
        if c["nome"] == NOME and c.get("situacao") != "revogado":
            remoto.revogar(engine, c["id"], p.id)
    # o nome é único por provedor, inclusive entre os revogados: o antigo fica no histórico com o id no nome
    with engine.begin() as conn:
        conn.execute(text("UPDATE collectors SET name = left(name, 18) || '-rev' || id "
                          "WHERE provedor_id = :p AND name = :n AND NOT active"), {"p": p.id, "n": NOME})
    _, token = remoto.registrar(engine, NOME, provedor=p.id)
    ARQUIVO.write_text(
        "# gerado por preparar.py; contém o token do coletor: não commitar\n"
        "PROVNOC_URL=http://127.0.0.1:8000\n"          # túnel local até o ProvNOC no Windows (iniciar.sh)
        f"PROVNOC_COLLECTOR_TOKEN={token}\n"
        "SNMP_COMMUNITY=provnoc-lab-ro\n"
        "SNMP_TIMEOUT=1.0\n"
        "PROVNOC_LLDP_HORAS=6\n", encoding="utf-8")
    print(f"Coletor {NOME} registrado no {SLUG}; token gravado em {ARQUIVO}.")
    print("O contêiner provnoc-altamira liga o coletor sozinho em até 15 s.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
