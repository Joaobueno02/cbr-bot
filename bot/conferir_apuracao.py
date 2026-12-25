"""Conferência do texto do post contra a própria apuração (sem IA, sem internet, sem custo).

Roda DEPOIS de escrever o post.json e ANTES de mandar renderizar. Pega por script o defeito que mais
reprova no revisor da notícia: número que não está na apuração, dado de uma versão só no título, aspa
que ninguém registrou, frase mais conclusiva que a fonte e linha de fontes que não bate.

Não substitui o revisor: o script só compara o post com o que a própria rodada anotou em `apuracao`.
Se a anotação estiver errada, ele não percebe. Quem abre a fonte é o revisor.

  graves  = corrija antes de renderizar (sai com código 1)
  avisos  = decida: corrija ou siga sabendo (sai com código 0)

Uso: python bot/conferir_apuracao.py fila/<id>/post.json [--json]
Só biblioteca padrão.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

ESCALA = {"mil": 1e3, "milhao": 1e6, "milhoes": 1e6, "mi": 1e6, "bilhao": 1e9, "bilhoes": 1e9, "bi": 1e9,
          "trilhao": 1e12, "trilhoes": 1e12, "tri": 1e12}
EXTENSO = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
           "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "catorze": 14, "quatorze": 14,
           "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19, "vinte": 20,
           "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80,
           "noventa": 90, "cem": 100, "duzentos": 200, "trezentos": 300, "quinhentos": 500}
NUM = re.compile(r"(?<![\w/.,-])(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?)(?![\dºª°/]|[xh]\d?\b)(?:\s*(mil|milh[aã]o|milh[oõ]es|mi|"
                 r"bilh[aã]o|bilh[oõ]es|bi|trilh[aã]o|trilh[oõ]es|tri)\b)?(\s?%)?", re.I)
IGNORAR_ATE = 12  # "2 votos", "3 cidades": número pequeno e solto dá falso alarme
ATRIBUI = re.compile(r"\b(segundo|conforme|de acordo|diz|dizem|disse|disseram|afirm\w+|informou|informa|calcula\w*|"
                     r"estima\w*|aponta\w*|apurou|revel\w+|mostr\w+|relat\w+|contou|escreveu|registr\w+|cita\w*|"
                     r"publicou|declar\w+|neg[ao]\w*|para (o|a) \w+)\b", re.I)
# acusação como fato consumado; "condenado" fica de fora porque é fato processual verificável
CONCLUSIVO = re.compile(r"\b(roubou|roubaram|desviou|desviaram|lavou dinheiro|lavaram dinheiro|fraudou|fraudaram|"
                        r"corrupt[oa]s?|criminos[oa]s?|ladr(ao|oes|a)|bandid[oa]s?|assassin[oa]s?|golpistas?|"
                        r"miliciano?s?|quadrilha|recebeu propina|comprou votos?|cometeu (o )?crime)\b")
HEDGE = re.compile(r"\b(suspeit\w+|acusad\w+|investigad\w+|apura\w*|investiga\w*|teria\w*|pode\w* ter|denunciad\w+|"
                   r"indiciad\w+|condenad\w+|segundo|diz|disse|suposto\w*|suposta\w*|reu|reus|chamou|chama|nega\w*)\b")
# número que é nome, não dado: artigo de lei, emenda, telefone, tema do STF, dia do mês, idade de lei
NOME = re.compile(r"\b(artigos?|art\.?|lei|leis|emendas? constitucional|pec|pl|plp|adi|adpf|re|mp|decreto|resolucao|portaria|"
                  r"tema|ligue|disque|conadas?|n[oº.]*|dias?|as|ate|escala|agenda)\s*$")
MES = r"(?:jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)"
# post sensível: pede o revisor-sensivel-cbr. Lido do texto pronto, não da manchete que o porteiro viu.
SENSIVEL = {
    "acusação ou processo": re.compile(r"\b(indiciad\w+|denunciad[oa]s?|reus?|propina\w*|lavagem de dinheiro|corrupcao|quadrilha|"
                                       r"fraud\w+|desvi(o|ou|aram) (de|do|da|r\$)|prisao (preventiva|de)|pres[oa]s? (por|pela|em)|"
                                       r"condenad[oa]s?|acusad[oa]s? de|investigad[oa]s? por|assedio|estupr\w+|miliciano?s?)\b"),
    "morte ou violência": re.compile(r"\b(mortes? d[eoa]|morto a|mort[oa]s (em|por|a)|assassinat\w+|assassinad\w+|feminicidio|chacina)\b"),
    "menor de idade": re.compile(r"\b(adolescentes? de \d+|menina de \d+|menino de \d+|menor de idade|crianca de \d+)\b"),
    "pesquisa eleitoral": re.compile(r"\b(datafolha|quaest|atlasintel|ipec|intencao de voto|margem de erro)\b"),
}
OPINIAO = re.compile(r"\b(a cbr|pra nos|para nos|repudi\w+|solidari\w+|defendemos|nao aceitamos)\b")


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t or "")).lower()
    return "".join(c for c in t if not unicodedata.combining(c))


def aspas(t: str) -> list[str]:
    """Trechos entre aspas, casando abre e fecha em ordem (com aspas retas a regex simples pega o texto do meio)."""
    t = t or ""
    out = re.findall(r"“([^”]*)”", t)
    for par in re.sub(r"“[^”]*”", " ", t).split("\n"):
        p = par.split('"')
        if len(p) % 2:  # número par de aspas no parágrafo
            out += p[1::2]
    return [a.strip() for a in out if len(a.split()) >= 4]


def limpo(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[*=|]", " ", t or "")).strip()


def numeros(t: str) -> list[tuple[float, int, bool, str]]:
    """(valor, casas decimais mostradas, é porcentagem, trecho) de cada número escrito em algarismo."""
    out = []
    for m in NUM.finditer(t or ""):
        bruto, esc, pct = m.group(1), norm(m.group(2) or ""), bool(m.group(3))
        v = float(bruto.replace(".", "").replace(",", "."))
        casas = len(bruto.split(",")[1]) if "," in bruto else 0
        antes, depois = norm(t[max(0, m.start() - 24):m.start()]), norm(t[m.end():m.end() + 12])
        nome = not esc and not pct and "r$" not in antes[-4:] and bool(
            NOME.search(antes) or re.match(rf"\s*(de {MES}|horas\b)", depois)
            or (antes.endswith("(") and depois.startswith(")")))
        dinheiro = "$" in antes[-3:]
        out.append((v * ESCALA.get(esc, 1), casas, pct, ("R$ " if dinheiro else "") + m.group(0).strip(),
                    ESCALA.get(esc, 1), nome, dinheiro or pct or bool(esc)))
    return out


def extenso(t: str) -> set[float]:
    return {float(EXTENSO[p]) for p in re.findall(r"[a-z]+", norm(t)) if p in EXTENSO}


def bate(n, base: list) -> bool:
    """O número do post existe na base, igual ou arredondado/truncado para as casas que ele mostra."""
    v, casas, pct, _, esc = n[:5]
    for b in base:
        w = b[0]
        if pct != b[2] and (pct and b[2] is False and w > 100):
            continue
        if abs(v - w) <= 1e-9 * max(1, abs(v)):
            return True
        passo = esc * 10 ** -casas
        if w and abs(v - w) < passo and abs(v - w) / abs(w) < 0.05:
            return True
    return False


def _junta(x) -> str:
    if isinstance(x, str):
        return x
    if isinstance(x, dict):
        return " . ".join(_junta(v) for k, v in x.items() if k not in ("url", "veiculo"))
    if isinstance(x, (list, tuple)):
        return " . ".join(_junta(v) for v in x)
    return "" if x is None else str(x)


def textos(post: dict) -> dict[str, str]:
    """O que o leitor vê na arte e na legenda (o carrossel junta os slides)."""
    if post.get("slides"):
        capa = post["slides"][0]
        corpo = " . ".join(_junta({k: v for k, v in s.items() if k in ("titulo", "texto", "itens", "chamada", "numero")})
                           for s in post["slides"])
        return {"titulo": limpo(capa.get("titulo", "")), "subtitulo": "", "slides": limpo(corpo),
                "legenda": post.get("legenda", "")}
    return {"titulo": limpo(post.get("titulo", "")), "subtitulo": limpo(post.get("subtitulo", "")),
            "legenda": post.get("legenda", "")}


def _aspa_na_base(aspa: str, base: str) -> bool:
    a = re.findall(r"[a-z0-9]+", norm(aspa))
    b = " ".join(re.findall(r"[a-z0-9]+", norm(base)))
    if " ".join(a) in b:
        return True
    tri = [" ".join(a[i:i + 3]) for i in range(max(1, len(a) - 2))]
    return sum(t in b for t in tri) / len(tri) >= 0.6


def sensivel(post: dict) -> list[str]:
    """Por que o post é sensível; vazio se não for. Errata sempre é."""
    t = norm(" . ".join(textos(post).values()))
    return (["errata"] if post.get("corrige") else []) + [k for k, rx in SENSIVEL.items() if rx.search(t)]


def conferir(post: dict) -> dict:
    graves, avisos = [], []
    ap = post.get("apuracao") or {}
    versoes = ap.get("versoes") or []
    if len(versoes) < 2 and not ap.get("fonte_primaria"):
        graves.append("apuração com menos de 2 versões e sem fonte primária (o publicador vai recusar)")
        return {"graves": graves, "avisos": avisos}
    if not ap.get("em_comum"):
        graves.append("apuracao.em_comum vazio: é dele que saem o título e o subtítulo")

    tudo = _junta(ap)
    comum = _junta([ap.get("em_comum"), ap.get("conta_nossa"), ap.get("divergencias")])
    # o que está na fonte primária vale como confirmado; ter uma fonte primária não confirma o resto
    url_p = str(ap.get("fonte_primaria") or "").rstrip("/")
    da_primaria = [v for v in versoes if url_p and str(v.get("url", "")).rstrip("/") == url_p]
    comum += " . " + _junta(da_primaria)
    primaria = bool(url_p) and not da_primaria and len(versoes) < 2
    b_tudo, b_comum = numeros(tudo), numeros(comum)
    x_tudo, x_comum = extenso(tudo), extenso(comum)
    tx = textos(post)
    corpo = "\n".join(l for l in tx["legenda"].splitlines()
                      if not norm(l.strip()).startswith(("fonte", "foto:", "imagem:")))

    def relevante(n) -> bool:
        v, _, pct, trecho, esc, nome, _ = n
        if nome:
            return False
        if esc == 1 and not pct and v == int(v) and (v <= IGNORAR_ATE or 1900 <= v <= 2100):
            return False
        return True

    def tem(n, base, ext) -> bool:
        return bate(n, base) or n[0] in ext

    # 1. número na arte e na legenda
    for campo in ("titulo", "subtitulo", "slides"):
        for n in filter(relevante, numeros(tx.get(campo, ""))):
            if not tem(n, b_tudo, x_tudo):
                graves.append(f"{campo}: o número '{n[3]}' não aparece em lugar nenhum da apuração")
            elif campo != "slides" and not primaria and not tem(n, b_comum, x_comum):
                avisos.append(f"{campo}: '{n[3]}' não está em em_comum; título e subtítulo só usam o que as versões confirmam")
    for par in [p for p in corpo.split("\n") if p.strip()]:
        for n in filter(relevante, numeros(par)):
            if not tem(n, b_tudo, x_tudo):
                # dinheiro, porcentagem e milhar com escala derrubam; número solto só avisa
                (graves if n[6] else avisos).append(
                    f"legenda: o número '{n[3]}' não aparece na apuração ({par.strip()[:70]}...)")
            elif not tem(n, b_comum, x_comum) and not primaria and not ATRIBUI.search(par):
                avisos.append(f"legenda: '{n[3]}' só está em uma versão e o parágrafo não diz 'segundo quem' "
                              f"({par.strip()[:60]}...)")

    # 2. aspas
    for campo in ("titulo", "subtitulo", "slides", "legenda"):
        for a in aspas(corpo if campo == "legenda" else tx.get(campo, "")):
            if not _aspa_na_base(a, tudo):
                avisos.append(f"{campo}: a aspa \"{a[:70]}\" não está registrada na apuração; confira a fala na fonte e "
                              "anote-a em versoes.resumo")

    # 3. acusação como fato
    for campo in ("titulo", "subtitulo"):
        t = norm(tx.get(campo, ""))
        m = CONCLUSIVO.search(t)
        if m and not HEDGE.search(t):
            graves.append(f"{campo}: '{m.group(0)}' afirma crime como fato; diga quem acusa ou em que fase está")
    for frase in re.split(r"(?<=[.!?])\s+|\n", corpo):
        m = CONCLUSIVO.search(norm(frase))
        if m and not HEDGE.search(norm(frase)) and not re.search(r"[“\"]", frase):
            avisos.append(f"legenda: '{m.group(0)}' sem atribuição ({frase.strip()[:70]}...)")

    # 4. fontes
    linha = next((l for l in tx["legenda"].splitlines() if norm(l.strip()).startswith("fonte")), "")
    if not linha:
        graves.append("legenda sem a linha 'Fontes:'")
    else:
        citados = norm(linha)
        nomes = [norm(f.get("veiculo", "")) for f in post.get("fontes") or [] if isinstance(f, dict)]
        faltam = [n for n in nomes if n and not any(p in citados for p in re.findall(r"[a-z0-9]{2,}", n) if len(p) > 2 or n == p)]
        if faltam:
            avisos.append(f"linha 'Fontes:' não cita {', '.join(faltam[:3])}, que está em `fontes`")
    urls = [str(f.get("url", "")) for f in (post.get("fontes") or []) if isinstance(f, dict)]
    if any(not u.startswith("https://") and not u.startswith("http://") for u in urls):
        graves.append("fonte sem link")

    # 5. posicionamento cedo (regra de 04/12/2026)
    pars = [p for p in corpo.split("\n") if p.strip()]
    onde = next((i for i, p in enumerate(pars, 1) if OPINIAO.search(norm(p))), None)
    if onde and onde > 3:
        avisos.append(f"o posicionamento só aparece no {onde}º parágrafo (a regra pede no 2º ou 3º)")
    return {"graves": list(dict.fromkeys(graves)), "avisos": list(dict.fromkeys(avisos))}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("arquivo")
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    try:
        post = json.loads(Path(a.arquivo).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"GRAVE  post.json ilegível: {e}")
        return 1
    r = conferir(post)
    s = sensivel(post)
    if a.json:
        print(json.dumps({**r, "sensivel": s}, ensure_ascii=False))
    else:
        for g in r["graves"]:
            print("GRAVE ", g)
        for v in r["avisos"]:
            print("aviso ", v)
        if s:
            print(f"SENSÍVEL ({', '.join(s)}): use o revisor-sensivel-cbr")
        if not r["graves"] and not r["avisos"]:
            print("texto confere com a apuração")
    return 1 if r["graves"] else 0


if __name__ == "__main__":
    sys.exit(main())
