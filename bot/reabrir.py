"""Lista os posts das últimas 24 h que caíram só pela arte ou porque a fonte não abriu.

A notícia desses estava pronta. O manual manda reabrir, mas nada lembrava a rodada seguinte: na semana de
14 a 20/12, só 2 de 7 voltaram. Só lê; quem decide é a rodada. Uso: python bot/reabrir.py
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BRT = timezone(timedelta(hours=-3))
ARTE = re.compile(r"\barte\b|render|\bfoto\b|\bmarca\b|órfã|orfa|design", re.I)
ACESSO = re.compile(r"n[aã]o abr|bloque|sem acesso|falta de acesso|inacess[ií]ve|pediu aprova|pedem aprova", re.I)


def motivo(p: dict) -> str:
    return str(p.get("motivo") or p.get("motivo_descarte") or "")


def classe(p: dict) -> str | None:
    """'arte' só quando a notícia não foi reprovada; 'acesso' quando a fonte não abriu."""
    if ACESSO.search(motivo(p)):
        return "acesso"
    if motivo(p).lower().startswith("arte"):  # a rodada escreveu que o motivo foi a arte
        return "arte"
    if ARTE.search(motivo(p)) and (p.get("revisao") or {}).get("aprovado") is not False:
        return "arte"
    return None


def candidatos(raiz: Path, agora: datetime, horas: int = 24) -> list[tuple[str, str, str]]:
    posts = {}
    for f in (raiz / "fila").glob("*/post.json"):
        if re.match(r"\d{8}-\d{4}-", f.parent.name):
            try:
                posts[f.parent.name] = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
    refeitos = json.dumps([p.get("reaberto_de") or p.get("reabre") for p in posts.values()])
    out = []
    for i, p in sorted(posts.items()):
        quando = datetime.strptime(i[:13], "%Y%m%d-%H%M").replace(tzinfo=BRT)
        if p.get("status") != "descartado" or not timedelta(0) <= agora - quando <= timedelta(hours=horas) or i in refeitos:
            continue
        assunto = i[14:]
        if any(j > i and j[14:] == assunto for j in posts):  # mesma pauta já refeita em outra pasta
            continue
        if classe(p):
            out.append((i, classe(p), motivo(p)[:160]))
    return out


def main() -> int:
    c = candidatos(RAIZ, datetime.now(timezone.utc))
    for i, k, m in c:
        print(f"{i} | {k} | {m}")
    print(f"{len(c)} post(s) para tentar de novo" if c else "nada para reabrir")
    return 0


if __name__ == "__main__":
    sys.exit(main())
