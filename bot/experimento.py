"""Marca de que lado do experimento cada post está, antes de renderizar.

O experimento aberto fica em experimento.json, só com código, lados e o que fazer em cada lado:
  {"aberto": {"id": "t1", "lados": {"a": "como hoje", "b": "..."}, "editorias": ["politica"], "metrica": "reach"}}
Hipótese, métrica e resultado ficam no cérebro, que é privado. Sem experimento aberto, não faz nada.

Quem escolhe o lado é este script, nunca quem escreve o post: senão a pauta boa cai sempre do mesmo lado.
O lado com menos posts recebe o próximo; no empate, decide o id da pasta.
Uso: python bot/experimento.py fila/<id>/post.json
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def aberto(raiz: Path = RAIZ) -> dict | None:
    try:
        return json.loads((raiz / "experimento.json").read_text(encoding="utf-8")).get("aberto")
    except (OSError, ValueError, AttributeError):
        return None


def participa(exp: dict | None, post: dict) -> bool:
    if not exp or post.get("formato") == "carrossel" or post.get("corrige"):
        return False
    return not exp.get("editorias") or post.get("editoria") in exp["editorias"]


def escolher(exp: dict, pasta: str, posts: list[dict]) -> str:
    lados = sorted(exp["lados"])
    n = Counter((p.get("experimento") or {}).get("lado") for p in posts
                if (p.get("experimento") or {}).get("id") == exp["id"] and p.get("status") != "descartado")
    menor = min(n[l] for l in lados)
    empate = [l for l in lados if n[l] == menor]
    return empate[int(hashlib.sha256(pasta.encode()).hexdigest(), 16) % len(empate)]


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 1
    arq, exp = Path(argv[0]), aberto()
    post = json.loads(arq.read_text(encoding="utf-8"))
    if not participa(exp, post):
        print("sem experimento para este post")
        return 0
    if (post.get("experimento") or {}).get("id") != exp["id"]:
        outros = []
        for f in (RAIZ / "fila").glob("*/post.json"):
            try:
                outros.append(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
        post["experimento"] = {"id": exp["id"], "lado": escolher(exp, arq.parent.name, outros)}
        arq.write_text(json.dumps(post, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lado = post["experimento"]["lado"]
    print(f"experimento {exp['id']}, lado {lado}: {exp['lados'][lado]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
