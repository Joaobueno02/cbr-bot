"""Acha rosto na foto candidata e sugere o corte (escolha do João, 25/12/2026).

Só localiza rosto: não identifica ninguém e não grava nada além da posição sugerida. Modelo YuNet, do OpenCV, licença MIT
(modelos/yunet_2023mar.onnx). Chamado pelo bot/sondar.py antes do render; não mexe em arte.py nem na trava visual.
Sem o OpenCV ou com erro, devolve vazio e a rodada escolhe a posição no olho, como antes.
"""
from __future__ import annotations

from pathlib import Path

MODELO = Path(__file__).resolve().parent.parent / "modelos" / "yunet_2023mar.onnx"
CONFIANCA = 0.8
LADO = 960                 # a foto é reduzida antes da busca
# onde fica a marca do topo em cada arte: (x, y, largura, altura), as mesmas medidas do bot/conferir_design.py
MARCA = {"feed": (80, 46, 480, 100), "quadrado": (64, 52, 260, 100), "story": (80, 176, 480, 100)}
PADRAO = (0.5, 0.4)        # a posição que a arte usa sem nada no post; só sai dela quando precisa


def achar(im) -> list[tuple[float, float, float, float]]:
    """Rostos como (x, y, largura, altura) em pixels da foto original, do maior para o menor."""
    try:
        import cv2
        import numpy as np
        escala = min(1.0, LADO / max(im.size))
        p = im.convert("RGB").resize((max(1, round(im.width * escala)), max(1, round(im.height * escala))))
        det = cv2.FaceDetectorYN.create(str(MODELO), "", p.size, CONFIANCA, 0.3, 50)
        _, faces = det.detect(np.asarray(p)[:, :, ::-1].copy())
    except Exception:
        return []
    if faces is None:
        return []
    r = [tuple(float(v) / escala for v in f[:4]) for f in faces]
    r.sort(key=lambda f: -f[2] * f[3])
    # rosto bem menor que o principal é gente ao fundo
    return [f for f in r if f[2] * f[3] >= 0.15 * r[0][2] * r[0][3]][:6]


def _no_quadro(rosto, tam, area, pos):
    """Rosto em pixels do quadro, com o mesmo object-fit: cover da arte."""
    escala = max(area[0] / tam[0], area[1] / tam[1])
    dx, dy = (tam[0] * escala - area[0]) * pos[0], (tam[1] * escala - area[1]) * pos[1]
    x, y, w, h = (v * escala for v in rosto)
    return x - dx, y - dy, w, h


def _comum(a, b) -> float:
    """Parte de a que está dentro de b, de 0 a 1."""
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(w, 0) * max(h, 0) / (a[2] * a[3]) if a[2] * a[3] else 0.0


def medir(rostos, tam, area, marca, pos) -> tuple[float, float]:
    """(maior parte de um rosto fora do quadro, maior parte embaixo da marca)."""
    q = [_no_quadro(r, tam, area, pos) for r in rostos]
    return (round(max(1 - _comum(r, (0, 0, *area)) for r in q), 6), max(_comum(r, marca) for r in q))


def sugerir(rostos, tam, area, marca) -> tuple[float, float]:
    """Posição que mostra os rostos inteiros, fora da marca e longe da beirada. Se a padrão já serve, fica nela: mexer sem
    precisar pode cortar alguém de perfil que o modelo não viu."""
    def custo(pos):
        fora, coberto = medir(rostos, tam, area, marca, pos)
        q = [_no_quadro(r, tam, area, pos) for r in rostos]
        cx = (min(r[0] for r in q) + max(r[0] + r[2] for r in q)) / 2 / area[0]
        cy = (min(r[1] for r in q) + max(r[1] + r[3] for r in q)) / 2 / area[1]
        beirada = max(abs(cx - 0.5) - 0.2, 0) + max(abs(cy - 0.45) - 0.25, 0)
        return 10 * fora + 5 * coberto + 2 * beirada + 0.3 * (abs(pos[0] - PADRAO[0]) + abs(pos[1] - PADRAO[1]))
    passos = [i / 20 for i in range(21)]
    return min(((x, y) for x in passos for y in passos), key=custo)


def texto(pos) -> str:
    return f"{round(pos[0] * 100)}% {round(pos[1] * 100)}%"


def avaliar(im, areas: dict, pos=None) -> dict:
    """{} sem rosto. Senão: quantos, posição sugerida e os avisos na posição que vai valer (a pedida ou a sugerida)."""
    rostos = achar(im)
    if not rostos:
        return {}
    ideal = {nome: sugerir(rostos, im.size, area, MARCA[nome]) for nome, area in areas.items() if nome in MARCA}
    usar = pos or ideal["feed"]
    avisos = []
    for nome, area in areas.items():
        if nome not in MARCA:
            continue
        fora, coberto = medir(rostos, im.size, area, MARCA[nome], usar)
        if fora > 0.1:
            avisos.append(f"{nome}: rosto cortado ({fora:.0%} fora do quadro)")
        if coberto > 0.2:
            avisos.append(f"{nome}: marca em cima do rosto")
    return {"rostos": len(rostos), "posicao_sugerida": texto(ideal["feed"]),
            "posicao_sugerida_quadrado": texto(ideal["quadrado"]) if "quadrado" in ideal else None,
            "avisos": avisos, "_usar": usar}
