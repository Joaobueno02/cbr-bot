"""Confere `foto_posicao` antes do render (segurança, 25/12/2026).

O valor entra direto no HTML da arte. Aqui só passa o formato "50% 40%"; qualquer outra coisa sai do post.json e o render
usa a posição padrão. Fica fora de bot/arte.py para não mexer na trava visual.
Uso: python bot/limpar_posicao.py   (posts com status "renderizar")
"""
from __future__ import annotations

import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NUM = r"(?:100|\d{1,2})(?:\.\d{1,2})?%"
FORMATO = re.compile(rf"{NUM} {NUM}")


def limpar(x) -> int:
    """Tira os valores fora do formato em qualquer nível (post e slides). Devolve quantos tirou."""
    n = 0
    if isinstance(x, dict):
        if "foto_posicao" in x and not (isinstance(x["foto_posicao"], str) and FORMATO.fullmatch(x["foto_posicao"])):
            del x["foto_posicao"]
            n += 1
        n += sum(limpar(v) for v in x.values())
    elif isinstance(x, list):
        n += sum(limpar(v) for v in x)
    return n


def main(raiz: Path = RAIZ) -> None:
    for arq in sorted(raiz.glob("fila/*/post.json")):
        try:
            post = json.loads(arq.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if not isinstance(post, dict) or post.get("status") != "renderizar":
            continue
        n = limpar(post)
        if n:
            arq.write_text(json.dumps(post, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"{arq.parent.name}: tirei {n} foto_posicao fora do formato")


if __name__ == "__main__":
    main()
