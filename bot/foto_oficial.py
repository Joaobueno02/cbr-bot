"""Busca de foto com licença clara em órgão oficial (escolha do João, 25/12/2026).

Como a rodada usa: em fila/<id>/sondar.json, junto ou no lugar de "urls":
    {"status": "sondar", "oficial": "Davi Alcolumbre", "urls": []}
O bot/sondar.py chama buscar(), mede cada foto e devolve no fotos.json, com "credito", "licenca" e "legenda".

Fontes: Flickr do Senado, do STF e do TSE (as 20 mais novas de cada, mais as marcadas com o nome) e o Banco de Imagens da
Câmara (as mais novas). É foto recente: para assunto antigo, use o Wikimedia Commons.
O Palácio do Planalto fica de fora: a licença proíbe obra derivada, e a arte corta a foto e põe texto em cima.
A licença é lida na página da própria foto. Sem licença livre, a foto não entra.
"""
from __future__ import annotations

import contextlib
import html
import json
import re
import unicodedata
from html.parser import HTMLParser

FLICKR = {  # nome no crédito -> conta no Flickr
    "Agência Senado": "49143546@N06",
    "STF": "192203401@N04",
    "TSE": "144801833@N06",
}
FEED = "https://www.flickr.com/services/feeds/photos_public.gne?id={conta}&format=json&nojsoncallback=1"
CAMARA = "https://www.camara.leg.br/banco-imagens"
MAX_POR_FONTE = 4
VAZIAS = {"de", "da", "do", "das", "dos", "e", "a", "o", "em", "no", "na", "com", "para"}
NUMEROS = {  # código de licença do Flickr -> endereço equivalente
    "4": "licenses/by/2.0", "5": "licenses/by-sa/2.0", "7": "commons/usage", "8": "usa.gov/copyright",
    "9": "publicdomain/zero/1.0", "10": "publicdomain/mark/1.0", "11": "licenses/by/4.0", "12": "licenses/by-sa/4.0",
}


def normal(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def combina(busca: str, texto: str) -> bool:
    """Todas as palavras da busca aparecem no texto (sem acento, palavra inteira)."""
    palavras = [p for p in normal(busca).split() if p not in VAZIAS]
    achadas = set(normal(texto).split())
    return bool(palavras) and all(p in achadas for p in palavras)


def _nome_licenca(endereco: str) -> str | None:
    m = re.search(r"licenses/([a-z-]+)/([\d.]+)", endereco)
    if m:   # nc proíbe uso comercial e nd proíbe cortar e pôr texto: ficam de fora
        return f"CC {m[1].upper()} {m[2]}" if m[1] in ("by", "by-sa") else None
    if "publicdomain/zero" in endereco:
        return "CC0"
    return "domínio público" if re.search(r"publicdomain/mark|usa\.gov/copyright|commons/usage", endereco) else None


def licencas_na_pagina(pagina: str) -> set[str]:
    """Endereços de licença nos links da página. O código da página lista todas as licenças que existem no Flickr, então só
    valem os links de verdade e, na falta deles, o número de licença da foto, se for um só."""
    achadas = {re.sub(r"/deed.*$|/$", "", e) for e in re.findall(
        r'<a\b[^>]*\bhref="(?:https?:)?//(?:www\.)?((?:creativecommons\.org/|usa\.gov/copyright|flickr\.com/commons/usage)[^"]*)"', pagina)}
    if achadas:
        return achadas
    numeros = set(re.findall(r'"license"\s*:\s*"?(\d+)"?', pagina))
    return {NUMEROS.get(n, f"flickr-{n}") for n in numeros}


def licenca(pagina: str) -> str | None:
    """Nome da licença livre da foto; None quando não há, quando não é livre ou quando a página cita mais de uma."""
    achadas = licencas_na_pagina(pagina)
    return _nome_licenca(next(iter(achadas))) if len(achadas) == 1 else None


def tamanhos_flickr(pagina: str, foto_id: str) -> list[str]:
    """Endereços da mesma foto na página, do maior para o menor. Cada tamanho tem um código próprio: não dá para adivinhar."""
    ordem = "okh"  # original, 2048 e 1600; o "b" (1024) é o último recurso
    urls = {}
    for m in re.finditer(rf"live\.staticflickr\.com/(\d+)/{re.escape(foto_id)}_([0-9a-f]+)_([a-z0-9]+)\.(jpg|png)",
                         pagina.replace("\\/", "/")):
        urls.setdefault(m[3], f"https://live.staticflickr.com/{m[1]}/{foto_id}_{m[2]}_{m[3]}.{m[4]}")
    grandes = [urls[t] for t in ("6k", "5k", "4k", "3k", *ordem) if t in urls]
    return grandes or [urls[t] for t in ("b",) if t in urls]


def credito_flickr(descricao: str, orgao: str) -> str:
    texto = html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(descricao or "")))
    m = re.search(r"(?:Foto|Fotografia|Crédito)s?\s*:\s*([^/\n:.;]{3,60})\s*/", texto)
    autor = " ".join(m[1].split()) if m else ""
    return f"Foto: {autor}/{orgao}" if autor else f"Foto: {orgao}"


def do_flickr(busca: str, orgao: str, conta: str, pegar, contas: dict) -> list[dict]:
    base = FEED.format(conta=conta)
    junto = normal(busca).replace(" ", "")
    saida, vistos = [], set()
    for url, filtrar in ((base, True), (f"{base}&tags={junto}", False)):
        r = pegar(url)
        for item in json.loads(r.text).get("items", []):
            texto = " ".join((item.get("title", ""), re.sub(r"<[^>]+>", " ", html.unescape(item.get("description", ""))),
                              item.get("tags", "")))
            m = re.search(r"/photos/[^/]+/(\d+)", item.get("link", ""))
            if not m or m[1] in vistos:
                continue
            contas["vistas"] += 1
            if filtrar and not combina(busca, texto):
                continue
            vistos.add(m[1])
            contas["combinam"] += 1
            pagina = pegar(item["link"]).text
            lic = licenca(pagina)
            urls = tamanhos_flickr(pagina, m[1])
            if not lic or not urls:
                contas["sem licença livre" if not lic else "sem arquivo grande"] += 1
                if not lic:   # o que a página trouxe, para conferir depois
                    contas["licenças vistas: " + (", ".join(sorted(licencas_na_pagina(pagina))[:4]) or "nenhuma")] += 1
                continue
            credito = credito_flickr(item.get("description", ""), orgao)
            if lic.startswith("CC BY"):
                credito += f" ({lic})"
            saida.append({"urls": urls, "credito": credito, "licenca": lic, "pagina": item["link"],
                          "legenda": item.get("title", "")[:200], "feita_em": item.get("date_taken", "")[:10]})
            if len(saida) >= MAX_POR_FONTE:
                return saida
    return saida


class _Galeria(HTMLParser):
    """Fotos com a legenda e o título do evento em que estão ("Plenário – Sessão Deliberativa")."""
    def __init__(self):
        super().__init__()
        self.fotos: list[tuple[str, str, str]] = []
        self.evento, self._no_titulo = "", False

    def handle_data(self, dado):
        if self._no_titulo:
            self.evento += dado

    def handle_endtag(self, tag):
        if re.fullmatch(r"h[1-6]", tag):
            self._no_titulo = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if re.fullmatch(r"h[1-6]", tag):
            self.evento, self._no_titulo = "", True
        if tag != "img":
            return
        for chave in ("src", "data-src", "data-original"):
            if "/bancoimagem/banco/" in (a.get(chave) or ""):
                self.fotos.append((a[chave], a.get("alt") or a.get("title") or "", " ".join(self.evento.split())))
                return


def da_camara(busca: str, pegar, contas: dict) -> list[dict]:
    """As mais novas do Banco de Imagens. O arquivo grande é o mesmo endereço sem o "PEQ" do fim."""
    from urllib.parse import urljoin
    g = _Galeria()
    g.feed(pegar(CAMARA).text)
    saida, vistos = [], set()
    for src, legenda, evento in g.fotos:
        if src in vistos:
            continue
        contas["vistas"] += 1
        if not combina(busca, f"{evento} {legenda}"):
            continue
        vistos.add(src)
        contas["combinam"] += 1
        legenda = f"{evento}: {legenda}" if evento else legenda
        pequena = urljoin(CAMARA, src)
        grande = re.sub(r"PEQ(?=\.\w+$)", "", pequena)
        m = re.search(r"img(\d{4})(\d{2})(\d{2})", src)
        saida.append({"urls": [grande, pequena], "credito": "Foto: Câmara dos Deputados", "licenca": "CC BY", "pagina": CAMARA,
                      "legenda": legenda[:200], "feita_em": "-".join(m.groups()) if m else "", "autor_no_arquivo": True})
        if len(saida) >= MAX_POR_FONTE:
            break
    return saida


def autor_no_arquivo(im) -> str:
    """Nome do fotógrafo gravado no próprio JPEG (EXIF Artist ou IPTC By-line), se houver."""
    try:
        nome = im.getexif().get(315)
        if not nome:
            from PIL import IptcImagePlugin
            nome = (IptcImagePlugin.getiptcinfo(im) or {}).get((2, 80))
        if isinstance(nome, list):
            nome = nome[0]
        if isinstance(nome, bytes):
            nome = nome.decode("utf-8", "ignore")
        elif isinstance(nome, str):  # o Pillow lê como latin-1 o que muitas câmeras gravam em UTF-8
            with contextlib.suppress(UnicodeError):
                nome = nome.encode("latin-1").decode("utf-8")
    except Exception:
        return ""
    nome = " ".join(str(nome or "").replace("\x00", "").split("/")[0].split())
    return nome if re.fullmatch(r"[A-Za-zÀ-ÿ'.\- ]{4,50}", nome) else ""


def buscar(busca: str, pegar) -> tuple[list[dict], list[str], dict]:
    """Fotos, erros e o que cada fonte tinha (para saber por que não veio nada). Uma fonte fora do ar não atrapalha as outras."""
    from collections import Counter
    fotos, erros, resumo = [], [], {}
    fontes = [(orgao, lambda n, o=orgao, c=conta: do_flickr(busca, o, c, pegar, n)) for orgao, conta in FLICKR.items()]
    fontes.append(("Banco de Imagens da Câmara", lambda n: da_camara(busca, pegar, n)))
    for nome, funcao in fontes:
        n = Counter(vistas=0, combinam=0)
        try:
            fotos += funcao(n)
        except Exception as e:
            erros.append(f"{nome}: {type(e).__name__}")
        resumo[nome] = dict(n)
    return fotos, erros, resumo
