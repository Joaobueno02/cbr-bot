"""Passagem de bastão entre os agentes da rodada: confere o formato do JSON que um entrega ao outro.

Quem recebe só trabalha com entrega válida. Entrega ilegível ou incompleta conta como NÃO APROVADA:
na dúvida o post não sai. (Ex.: "aprovado": "false", entre aspas, passaria por verdadeiro no publicador.)

Uso: python bot/passe.py porteiro saida.json [quantos itens o script listou]
         python bot/passe.py revisao saida.json
     python bot/passe.py post fila/<id>/post.json
Sai com 0 se a entrega vale e com 1 se não vale. Só biblioteca padrão.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from experimento import aberto, participa  # noqa: E402

TIPOS_CONTEUDO = {"noticia", "placar", "nossa_gente", "frase", "colagem", "servico"}
EDITORIAS = {"eleicoes", "politica", "economia", "educacao", "saude", "gerais", "america_latina", "roca"}
FORMATOS = {"unico", "quadrado", "carrossel"}
DESTINOS = {"apurar", "adiar", "descartar"}
MAX_APURAR = 2  # MANUAL, seção 1: no máximo 2 pautas por rodada
JSON_NO_TEXTO = re.compile(r"\{.*\}", re.S)


def ler(texto: str) -> dict:
    """Aceita o JSON puro ou cercado por texto/```; qualquer outra coisa é erro."""
    m = JSON_NO_TEXTO.search(texto or "")
    if not m:
        raise ValueError("sem JSON na entrega")
    d = json.loads(m.group(0))
    if not isinstance(d, dict):
        raise ValueError("a entrega não é um objeto JSON")
    return d


def _texto(d: dict, campo: str, onde: str, erros: list[str], minimo: int = 1) -> None:
    v = d.get(campo)
    if not isinstance(v, str) or len(v.strip()) < minimo:
        erros.append(f"{onde}: '{campo}' vazio ou curto demais")


def porteiro(d: dict) -> list[str]:
    """{"decisoes": [{"manchete", "destino": apurar|adiar|descartar, "motivo", "sensivel": bool, "volta_em"?}]}"""
    erros: list[str] = []
    dec = d.get("decisoes")
    if not isinstance(dec, list):
        return ["'decisoes' precisa ser uma lista (vazia se não houver candidato)"]
    for i, x in enumerate(dec, 1):
        onde = f"decisão {i}"
        if not isinstance(x, dict):
            erros.append(f"{onde}: não é objeto")
            continue
        _texto(x, "manchete", onde, erros, 10)
        _texto(x, "motivo", onde, erros, 5)
        if x.get("destino") not in DESTINOS:
            erros.append(f"{onde}: destino '{x.get('destino')}' não existe")
        if not isinstance(x.get("sensivel"), bool):
            erros.append(f"{onde}: 'sensivel' precisa ser true ou false")
        if x.get("destino") == "adiar" and not x.get("volta_em"):
            erros.append(f"{onde}: adiar sem 'volta_em' (o que precisa acontecer para voltar)")
    n = sum(1 for x in dec if isinstance(x, dict) and x.get("destino") == "apurar")
    if n > MAX_APURAR:
        erros.append(f"{n} pautas para apurar; o máximo por rodada é {MAX_APURAR}")
    return erros


def revisao(d: dict) -> list[str]:
    """{"aprovado": bool, "problemas": [str], "correcoes": [str], "nao_conferido": [str]}"""
    erros: list[str] = []
    if not isinstance(d.get("aprovado"), bool):
        erros.append("'aprovado' precisa ser true ou false, sem aspas")
    for campo in ("problemas", "correcoes", "nao_conferido"):
        if not isinstance(d.get(campo), list) or not all(isinstance(x, str) for x in d.get(campo) or []):
            erros.append(f"'{campo}' precisa ser uma lista de textos (vazia se não houver)")
    if d.get("aprovado") is False and not d.get("problemas"):
        erros.append("reprovou sem dizer o problema")
    return erros


def post(d: dict) -> list[str]:
    """O mínimo que o render e o publicador esperam; a apuração é conferida pelo conferir_apuracao.py."""
    erros: list[str] = []
    if d.get("formato") not in FORMATOS:
        erros.append(f"formato '{d.get('formato')}' não existe")
    if d.get("editoria") not in EDITORIAS:
        erros.append(f"editoria '{d.get('editoria')}' não existe")
    if d.get("formato") == "carrossel":
        if not isinstance(d.get("slides"), list) or not 4 <= len(d["slides"]) <= 8:
            erros.append("carrossel precisa de 4 a 8 slides")
        elif not all(str(d["slides"][0].get(c) or "").strip() for c in ("titulo", "foto_url", "alt")):
            erros.append("a capa do carrossel precisa de titulo, foto_url e alt")
    else:
        if not d.get("arte_manual"):  # arte feita pelo João não tem foto nem texto para o gerador
            for campo, minimo in (("titulo", 15), ("chapeu", 1), ("foto_url", 1), ("alt", 1)):
                _texto(d, campo, "post", erros, minimo)
    _texto(d, "legenda", "post", erros, 200)
    tags = d.get("hashtags")
    if not isinstance(tags, list) or len(tags) != 5:
        erros.append("hashtags: precisa de exatamente 5")
    elif len(str(d.get("legenda", ""))) + sum(len(str(t)) + 1 for t in tags) > 2200:
        erros.append("legenda com as hashtags passa de 2200 caracteres")
    f = d.get("fontes")
    if not isinstance(f, list) or not f or any(not isinstance(x, dict) or not x.get("veiculo") or
                                               not str(x.get("url", "")).startswith("http") for x in f):
        erros.append("fontes: cada uma precisa de veiculo e url")
    if "tipo_conteudo" in d and d["tipo_conteudo"] not in TIPOS_CONTEUDO:
        erros.append(f"tipo_conteudo '{d['tipo_conteudo']}' não existe")
    serie = d.get("serie")
    if serie is not None and (not isinstance(serie, dict) or not str(serie.get("nome") or "").strip() or
                              type(serie.get("numero")) is not int or serie["numero"] < 1):
        erros.append("serie precisa de nome e de numero inteiro a partir de 1")
    elif serie is None and d.get("tipo_conteudo") in ("placar", "nossa_gente"):
        erros.append("placar e nossa_gente saem em série: falta serie {nome, numero}")
    exp = aberto()
    if participa(exp, d):
        e = d.get("experimento") or {}
        if e.get("id") != exp["id"] or e.get("lado") not in exp["lados"]:
            erros.append(f"experimento {exp['id']} aberto e o post não diz de que lado está (rode bot/experimento.py)")
    for campo in ("revisao", "revisao_design"):
        if campo in d and not isinstance((d.get(campo) or {}).get("aprovado"), bool):
            erros.append(f"{campo}.aprovado precisa ser true ou false, sem aspas")
    return erros


TIPOS = {"porteiro": porteiro, "revisao": revisao, "post": post}


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3) or argv[0] not in TIPOS or (len(argv) == 3 and not argv[2].isdigit()):
        print(__doc__)
        return 1
    try:
        d = ler(Path(argv[1]).read_text(encoding="utf-8"))
        erros = TIPOS[argv[0]](d)
        if argv[0] == "porteiro" and not erros and len(argv) == 3 and len(d["decisoes"]) < int(argv[2]):
            erros = [f"{len(d['decisoes'])} decisões para {argv[2]} itens listados: todo item precisa de destino"]
    except (OSError, ValueError) as e:
        erros = [f"ilegível: {e}"]
    for e in erros:
        print("INVÁLIDO ", e)
    if not erros:
        print("entrega válida")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
