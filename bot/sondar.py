"""Sonda fotos candidatas: para cada fila/<id>/sondar.json com {"urls": [...], "status": "sondar"},
abre cada URL (página de matéria ou imagem direta), encontra as imagens e mede a resolução real.

Resultado em fila/<id>/fotos.json: lista ordenada por área, cada item com url, largura, altura,
origem (og:image, srcset, img...) e a página de onde veio. Nas candidatas com 1000 px ou mais,
"avaliacao" traz nitidez, ampliação estimada no feed e no story e as prévias dos dois recortes
(candidatas/NN-feed.jpg e NN-story.jpg), respeitando "foto_posicao" do pedido. Também salva miniaturas
fila/<id>/candidatas/NN.jpg (600 px) para conferir o conteúdo da foto. Com "grande": N no
pedido, guarda também as N maiores em até 1600 px (NN-grande.jpg), para protótipos de design.

Versão maior (pedido do João, 24/11/2026): quando a imagem achada é pequena para o quadrado ou o story, o sondar
tenta sozinho o endereço da mesma foto sem o redimensionamento (WordPress "-1068x712", Drupal "styles/<estilo>/public",
Thumbor "/fit-in/800x600/", parâmetros "w=", "width=", "resize=") e fica com a maior que abrir. A avaliação mede também
a ampliação no feed quadrado (1080x1080), com prévia NN-quadrado.jpg.

Foto oficial (25/12/2026): com "oficial": "palavras" no pedido, procura também no Flickr do Senado, do STF e do TSE e no
Banco de Imagens da Câmara (bot/foto_oficial.py). Essas candidatas trazem "credito" e "licenca" prontos.
"""
from __future__ import annotations

import io
import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import requests
from PIL import Image, ImageFilter, ImageStat

RAIZ = Path(__file__).resolve().parent.parent
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/141.0 Safari/537.36")
UA_WIKIMEDIA = "cbr-bot/1.0 (robo de pagina de noticias; python-requests)"  # a Wikimedia recusa navegador falso
MAX_POR_PAGINA = 20
# área aproximada da foto na arte (estimativa: o render ajusta pelo tamanho do texto)
AREAS = {"feed": (1080, 880), "story": (1080, 960), "quadrado": (1080, 1080)}
PEQUENA = (1600, 1080)    # abaixo disso (largura ou altura) tenta a versão maior da mesma foto
MAX_VARIANTES = 4
LIMITE_NITIDEZ = 120      # mesmo corte do bot/conferir_design.py
LIMITE_AMPLIACAO = 1.15   # acima disso o conferir_design dá grave


def agente(url: str) -> str:
    """O Wikimedia pede que robô se identifique como robô."""
    from urllib.parse import urlsplit
    casa = urlsplit(url).hostname or ""
    return UA_WIKIMEDIA if casa.endswith(("wikimedia.org", "wikipedia.org")) else UA


def nitidez(im: Image.Image, largura_exibida: int = 1080) -> float:
    """Mesma medida do bot/conferir_design.py (variância das bordas na largura exibida)."""
    g = im.convert("L")
    if g.width > largura_exibida:
        g = g.resize((largura_exibida, round(g.height * largura_exibida / g.width)))
    return round(ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).var[0], 1)


def posicao(texto: str | None) -> tuple[float, float]:
    """'50% 25%' (CSS object-position) -> (0.5, 0.25)."""
    try:
        x, y = (float(v.strip().rstrip("%")) / 100 for v in (texto or "50% 50%").split()[:2])
        return min(max(x, 0), 1), min(max(y, 0), 1)
    except ValueError:
        return 0.5, 0.5


def recorte(im: Image.Image, area: tuple[int, int], pos: tuple[float, float]) -> tuple[Image.Image, float]:
    """Recorta como object-fit: cover com object-position; devolve a prévia e a ampliação."""
    w, h = area
    escala = max(w / im.width, h / im.height)
    nw, nh = round(im.width * escala), round(im.height * escala)
    g = im.resize((nw, nh))
    x, y = round((nw - w) * pos[0]), round((nh - h) * pos[1])
    return g.crop((x, y, x + w, y + h)), round(escala, 2)


def avaliar(im: Image.Image, pasta: Path, i: int, pos: tuple[float, float] | None) -> dict:
    """Nitidez, ampliação, rostos e prévia dos recortes de feed e story, para escolher a foto antes do render.
    Sem posição no pedido, a prévia usa a que o bot/rosto.py sugere, ou o meio da foto."""
    from rosto import avaliar as ver_rostos
    r = ver_rostos(im, AREAS, pos)
    pos = r.pop("_usar", None) or pos or (0.5, 0.5)
    av = {"nitidez": nitidez(im), "ampliacao": {}, "previas": {}, "avisos": []}
    if av["nitidez"] < LIMITE_NITIDEZ:
        av["avisos"].append(f"pouca nitidez ({av['nitidez']}): confira se está borrada")
    av["avisos"] += r.pop("avisos", [])
    av.update(r)
    for nome, area in AREAS.items():
        prev, escala = recorte(im, area, pos)
        av["ampliacao"][nome] = escala
        if escala > LIMITE_AMPLIACAO:
            av["avisos"].append(f"{nome}: ampliada {escala}x (o render dá grave)")
        prev.thumbnail((540, 540))
        arq = f"candidatas/{i:02d}-{nome}.jpg"
        prev.save(pasta / arq, quality=80)
        av["previas"][nome] = arq
    return av


def variantes_maiores(url: str) -> list[str]:
    """Endereços prováveis da mesma foto sem redimensionamento, do mais provável ao menos."""
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
    saida: list[str] = []

    def add(u: str) -> None:
        if u and u != url and u not in saida:
            saida.append(u)

    partes = urlsplit(url)
    caminho = partes.path
    # WordPress e afins: foto-1068x712.jpg -> foto.jpg ; foto-scaled.jpg fica (já é a grande)
    add(urlunsplit(partes._replace(path=re.sub(r"-\d{2,4}x\d{2,4}(?=\.(?:jpe?g|png|webp)$)", "", caminho, flags=re.I))))
    # Drupal (Agência Brasil, gov.br): /styles/<estilo>/public/ -> /
    add(urlunsplit(partes._replace(path=re.sub(r"/styles/[^/]+/public/", "/", caminho), query="")))
    # Thumbor/CDNs: /fit-in/800x600/ , /800x0/ , /filters:.../
    sem = re.sub(r"/(?:fit-in/)?\d{2,4}x\d{1,4}/", "/", caminho)
    sem = re.sub(r"/filters:[^/]+/", "/", sem)
    add(urlunsplit(partes._replace(path=sem)))
    # Parâmetros de tamanho na query: troca por 2000 ou tira
    q = parse_qsl(partes.query, keep_blank_values=True)
    tam = {"w", "width", "h", "height", "resize", "fit", "size", "quality", "crop", "ims", "imwidth"}
    # Banco de Imagens da Câmara: img<número>PEQ.jpg -> img<número>.jpg
    if "/bancoimagem/banco/" in caminho:
        add(urlunsplit(partes._replace(path=re.sub(r"PEQ(?=\.\w+$)", "", caminho))))
    if any(k.lower() in tam for k, _ in q):
        grande = [(k, "2000" if k.lower() in ("w", "width", "imwidth") else v) for k, v in q
                  if k.lower() not in ("h", "height", "resize", "fit", "crop", "size", "ims")]
        add(urlunsplit(partes._replace(query=urlencode(grande))))
        add(urlunsplit(partes._replace(query=urlencode([(k, v) for k, v in q if k.lower() not in tam]))))
    return saida[:MAX_VARIANTES]


class Coletor(HTMLParser):
    def __init__(self, base: str):
        super().__init__()
        self.base = base
        self.achados: list[tuple[str, str, int]] = []  # (url, origem, largura declarada)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and (a.get("property") or a.get("name") or "").lower() in ("og:image", "og:image:url", "twitter:image", "og:image:secure_url"):
            if a.get("content"):
                self.achados.append((urljoin(self.base, a["content"]), "meta", 9999))
        if tag in ("img", "source"):
            for chave in ("srcset", "data-srcset"):
                if a.get(chave):
                    for parte in a[chave].split(","):
                        bits = parte.strip().split()
                        if bits:
                            w = int(re.sub(r"\D", "", bits[1]) or 0) if len(bits) > 1 and bits[1].endswith("w") else 0
                            self.achados.append((urljoin(self.base, bits[0]), "srcset", w))
            for chave in ("src", "data-src", "data-original", "data-lazy-src"):
                if a.get(chave) and not a[chave].startswith("data:"):
                    w = int(a.get("width", "0") or 0) if str(a.get("width", "0")).isdigit() else 0
                    self.achados.append((urljoin(self.base, a[chave]), tag, w))
        if tag == "a" and a.get("href") and re.search(r"\.(jpe?g|png|webp)(\?|$)", a["href"], re.I):
            self.achados.append((urljoin(self.base, a["href"]), "link", 0))


def medir(url: str, referer: str) -> dict | None:
    try:
        r = requests.get(url, headers={"User-Agent": agente(url), "Referer": referer}, timeout=30)
        r.raise_for_status()
        im = Image.open(io.BytesIO(r.content))
        im.load()
        return {"url": url, "largura": im.width, "altura": im.height, "bytes": len(r.content), "_im": im}
    except Exception:
        return None


def sondar(pasta: Path) -> None:
    arq = pasta / "sondar.json"
    pedido = json.loads(arq.read_text(encoding="utf-8"))
    resultados, vistos, erros = [], set(), []
    for url in pedido.get("urls", []):
        try:
            r = requests.get(url, headers={"User-Agent": agente(url)}, timeout=30)
            r.raise_for_status()
        except Exception as e:
            erros.append(f"{url}: {type(e).__name__}")
            continue
        tipo = r.headers.get("content-type", "")
        if tipo.startswith("image/"):
            candidatos = [(url, "direta", 0)]
        elif "json" in tipo and '"imageinfo"' in r.text:
            # busca da API do Wikimedia Commons: guarda autor e licença como "origem"
            candidatos = []
            for pg in (r.json().get("query", {}).get("pages", {}) or {}).values():
                for ii in pg.get("imageinfo", []):
                    meta = ii.get("extmetadata", {})
                    autor = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip()
                    lic = meta.get("LicenseShortName", {}).get("value", "")
                    alvo = ii.get("thumburl") or ii.get("url")
                    if alvo:
                        candidatos.append((alvo, f"commons · {pg.get('title','')} · {autor} · {lic}"[:240], 0))
        else:
            c = Coletor(url)
            c.feed(r.text)
            candidatos = sorted(c.achados, key=lambda x: -x[2])
            # respostas JSON (ex.: API do Wikimedia) ou páginas sem <img>: pega URLs de imagem soltas no texto
            soltas = re.findall(r"https?://[^\s\"'<>,]+\.(?:jpe?g|png|webp)(?:\?[^\s\"'<>,]*)?", r.text.replace("\\/", "/"), re.I)
            # no Wikimedia, fica só com as miniaturas grandes (2000px), não com o original de 20 MB
            candidatos += [(u, "texto", 0) for u in soltas if "upload.wikimedia" not in u or "/thumb/" in u]
        n = 0
        for cand, origem, _ in candidatos:
            if cand in vistos or re.search(r"\.(svg|gif)(\?|$)|logo|icon|sprite|avatar|banner", cand, re.I):
                continue
            vistos.add(cand)
            m = medir(cand, url)
            n += 1
            if m and (m["largura"] < PEQUENA[0] or m["altura"] < PEQUENA[1]):
                for alt in variantes_maiores(cand):
                    if alt in vistos:
                        continue
                    vistos.add(alt)
                    g = medir(alt, url)
                    if g and g["largura"] * g["altura"] > m["largura"] * m["altura"] * 1.2:
                        g["versao_menor"] = cand
                        m = g
                        if m["largura"] >= PEQUENA[0] and m["altura"] >= PEQUENA[1]:
                            break
            if m and m["largura"] >= 400:
                m.update(origem=origem, pagina=url)
                resultados.append(m)
            if n >= MAX_POR_PAGINA:
                break
    busca_oficial = None
    if pedido.get("oficial"):
        from foto_oficial import autor_no_arquivo, buscar

        def pegar(u: str):
            r = requests.get(u, headers={"User-Agent": UA}, timeout=30)
            r.raise_for_status()
            return r
        oficiais, falhas, busca_oficial = buscar(str(pedido["oficial"]), pegar)
        erros += falhas
        for f in oficiais:
            m = next((x for x in (medir(u, f["pagina"]) for u in f["urls"] if u not in vistos) if x), None)
            if not m:
                continue
            vistos.add(m["url"])
            if f.pop("autor_no_arquivo", False):
                autor = autor_no_arquivo(m["_im"])
                if autor:
                    f["credito"] = f["credito"].replace("Foto: ", f"Foto: {autor}/", 1)
                else:
                    f["aviso_credito"] = "a Câmara pede o nome do fotógrafo, e o arquivo não traz: confira na página"
            f.pop("urls")
            m.update(f, origem="oficial")
            resultados.append(m)
    # foto oficial vem primeiro: tem licença conferida
    resultados.sort(key=lambda m: (m.get("origem") != "oficial", -(m["largura"] * m["altura"])))
    (pasta / "candidatas").mkdir(exist_ok=True)
    saida = []
    grandes = int(pedido.get("grande", 0) or 0)   # opcional: guarda também as N maiores em até 1600 px
    pos = posicao(pedido["foto_posicao"]) if pedido.get("foto_posicao") else None
    for i, m in enumerate(resultados[:15], start=1):
        im = m.pop("_im").convert("RGB")
        if im.width >= 1000:
            m["avaliacao"] = avaliar(im, pasta, i, pos)
        if i <= grandes:
            g = im.copy()
            g.thumbnail((1600, 1600))
            g.save(pasta / "candidatas" / f"{i:02d}-grande.jpg", quality=86)
            m["grande"] = f"candidatas/{i:02d}-grande.jpg"
        im.thumbnail((600, 600))
        im.save(pasta / "candidatas" / f"{i:02d}.jpg", quality=80)
        m["miniatura"] = f"candidatas/{i:02d}.jpg"
        saida.append(m)
    (pasta / "fotos.json").write_text(json.dumps({
        "quando": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "candidatas": saida, "erros": erros, **({"busca_oficial": busca_oficial} if busca_oficial is not None else {})},
        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pedido["status"] = "sondado"
    arq.write_text(json.dumps(pedido, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{pasta.name}: {len(saida)} candidatas, {len(erros)} erros")


def main() -> None:
    for arq in sorted((RAIZ / "fila").glob("*/sondar.json")):
        if json.loads(arq.read_text(encoding="utf-8")).get("status") == "sondar":
            sondar(arq.parent)


if __name__ == "__main__":
    main()
