"""Roda a conferência da apuração sobre os posts já publicados: não pode quebrar em nenhum.

Também mostra quantos ela acusaria hoje. O número é informação, não meta: os posts antigos foram
escritos sem esta regra. Uso: python tests/medir_conferencia.py
"""
import glob
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "bot"))
from conferir_apuracao import conferir  # noqa: E402

n = graves = avisos = 0
for f in sorted(glob.glob(str(RAIZ / "fila/*/post.json"))):
    p = json.loads(Path(f).read_text(encoding="utf-8"))
    if p.get("status") != "publicado" or not p.get("apuracao"):
        continue
    r = conferir(p)
    n, graves, avisos = n + 1, graves + bool(r["graves"]), avisos + bool(r["avisos"])
print(f"{n} posts publicados lidos sem erro; {graves} teriam um grave e {avisos} um aviso")
sys.exit(0 if n else 1)
