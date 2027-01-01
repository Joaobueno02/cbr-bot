#!/usr/bin/env python3
"""De quem é a foto do post, pelo texto do crédito. Dar o crédito não é ter licença.

Uso: python bot/licenca_foto.py fila/<id>/post.json   (saída 1 se a classe estiver bloqueada)

Classes:
  agencia_paga  agência ou banco que vende a foto (Reuters, AFP, EFE, AP, Folhapress, Getty...)
  veiculo       foto de jornal, site ou TV
  sem_derivada  Palácio do Planalto: pode usar inteira e com crédito, mas não cortar nem pôr texto em cima
  oficial       órgão público ou agência pública
  aberta        Wikimedia, Creative Commons, banco livre
  divulgacao    material de divulgação de quem aparece na foto
  a_conferir    crédito vazio, "reprodução", rede social ou nome que o script não conhece

O que bloqueia fica em config.json: "licenca_foto_bloqueia": ["agencia_paga"]. Sem a chave, só avisa.
O script lê o crédito, não a foto: crédito errado passa.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

PADROES = (  # a ordem importa: "Presidência/AFP" é da AFP; "Agência Brasil" vem antes de "Brasil"
    ("agencia_paga", r"reuters|afp|efe|ap|associated press|europa press|epa|folhapress|estadao conteudo|agencia o globo|"
                     r"getty|shutterstock|depositphotos|istock|alamy|adobe stock|bloomberg|anadolu|zuma|xinhua|"
                     r"futura press|d\.?a\.? press|atopress"),
    ("aberta", r"wikimedia(?: commons)?|creative commons|cc|cc[ -]by[\w .-]*|cc0|dominio publico|pexels|unsplash|pixabay"),
    ("sem_derivada", r"ricardo stuckert|planalto|palacio do planalto|pr|presidencia da republica"),
    ("oficial", r"agencia (?:brasil|senado|camara|petrobras|gov|cnj)|(?:camara|senado|supremo|tribunal|ministerio|"
                r"secretaria|secom|governo|prefeitura|presidencia|palacio|casa branca|departamento de estado|cancilleria|"
                r"policia|assembleia|banco central|us army)\b.*|stf|sco|tse|tre\w*|stj|cnj|"
                r"pf|prf|mpf|mpt|mp\w{0,2}|tj\w{2}|trt\w*|ebc|bc|mec|mds|ibge|inpe|inss|fiocruz|butantan|embrapa|anvisa|"
                r"al(?:esp|erj|mg|ba|ece|ep|rs)|pcdf|pm\w{2}|smcs|cmrj|vpr|ms|sasc|oms|onu"),
    ("divulgacao", r"divulgacao.*|imprensa .*"),
    ("a_conferir", r"reproducao.*|redes sociais.*|instagram|youtube|x|twitter|facebook|flickr"),
    ("veiculo", r"g1.*|o globo|globo\w*|uol|folha.*|estadao|metropoles|poder ?360|cnn.*|bbc.*|band.*|r7|record.*|sbt.*|"
                r"terra|veja|exame|valor.*|infomoney|jota|o tempo|o povo|a tarde|a gazeta|gazeta .*|nd|nd mais|brasil 247|"
                r"brasil de fato|icl.*|opera mundi|revista .*|jornal .*|diario .*|portal .*|correio .*|hoje em dia|"
                r"arquivo hoje em dia|alma preta|agencia publica|congresso em foco|pleno news|the guardian|abc.*|"
                r"miami herald|daily .*|la politica online|meganoticias|noticias argentinas|telesur|avn|rios de noticias|"
                r"cbn.*|pagina 12|istoe|radio .*|tv .*|jamildo|viva|br104|clickpb|bpmoney|the pillar|carta ?capital|intercept.*"),
)
GRAVIDADE = ("agencia_paga", "veiculo", "divulgacao", "sem_derivada", "oficial", "aberta", "a_conferir")


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def classe(credito: str) -> str:
    """Classe de um crédito. Com mais de um nome, vale o mais restrito."""
    t = _norm(credito or "")
    t = t.rsplit("foto:", 1)[-1] if "foto:" in t else re.sub(r"^.*foto de arquivo:", "", t)
    t = re.sub(r"\((?:arquivo|\d{4})\)", " ", t)
    t = t.replace("pagina/12", "pagina 12")
    achadas = set()
    for parte in re.split(r"[/·,;()]|\bvia\b|\be\b", t):
        parte = parte.strip(" .-")
        if parte:
            achadas.add(next((c for c, p in PADROES if re.fullmatch(p, parte)), None))
    achadas.discard(None)
    # "Fulano/Senado": o nome do fotógrafo não é conhecido, e não precisa ser
    return next((c for c in GRAVIDADE if c in achadas), "a_conferir")


def creditos(post: dict) -> list[str]:
    if post.get("arte_manual"):
        return []
    lista = [post.get("credito_foto")] if post.get("formato") != "carrossel" or post.get("credito_foto") else []
    lista += [s.get("credito_foto") for s in post.get("slides") or [] if isinstance(s, dict) and s.get("credito_foto")]
    return [c or "" for c in lista] or [""]


def avaliar(post: dict, bloqueia=()) -> dict:
    pares = [(c, classe(c)) for c in creditos(post)]
    return {"classes": sorted({k for _, k in pares}),
            "graves": [f"foto {k}: '{c or 'sem crédito'}'" for c, k in pares if k in bloqueia],
            "avisos": [f"foto {k}: '{c or 'sem crédito'}'" for c, k in pares
                       if k not in bloqueia and k in ("agencia_paga", "veiculo", "sem_derivada", "a_conferir")]}


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 1
    config = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    r = avaliar(json.loads(Path(argv[0]).read_text(encoding="utf-8")), config.get("licenca_foto_bloqueia") or ())
    for g in r["graves"]:
        print("GRAVE ", g)
    for a in r["avisos"]:
        print("aviso ", a)
    if not r["graves"] and not r["avisos"]:
        print("foto:", ", ".join(r["classes"]) or "arte manual")
    return 1 if r["graves"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
