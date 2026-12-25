"""Mede cada post sempre com a mesma idade: uma leitura com 24 h e outra com 72 h de vida.

O relatório de segunda mede posts de 0 a 7 dias juntos, então o de domingo entra com horas de vida.
Aqui cada post ganha no máximo duas linhas em registro/metricas.jsonl, que só cresce. Uma vez por dia
grava também o alcance da conta separado entre quem segue e quem não segue (registro/conta.jsonl).

Roda dentro do alertas.yml. Só chama a API quando um post acaba de completar a idade.
Leitura atrasada mais de TOLERANCIA_H não é gravada: número fora da idade engana mais que falta de número.
Uso: python bot/medir_idade.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from publicar import CONFIG, RAIZ, REGISTRO, ErroAPI, chamar  # noqa: E402

SAIDA = RAIZ / "registro" / "metricas.jsonl"
CONTA = RAIZ / "registro" / "conta.jsonl"
IDADES_H = (24, 72)
TOLERANCIA_H = 12
MAX_LEITURAS = 8  # por execução; o alertas.yml tem 5 min de limite
METRICAS = ["reach", "views", "likes", "comments", "shares", "saved", "total_interactions"]
SO_REELS = ["ig_reels_avg_watch_time", "reels_skip_rate", "reposts"]
BRT = timezone(timedelta(hours=-3))


def ler_linhas(arq: Path) -> list[dict]:
    out = []
    if arq.exists():
        for l in arq.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(l))
            except ValueError:
                continue
    return out


def acrescentar(arq: Path, linha: dict) -> None:
    arq.parent.mkdir(exist_ok=True)
    with arq.open("a", encoding="utf-8") as f:
        f.write(json.dumps(linha, ensure_ascii=False) + "\n")


def data(iso: str) -> datetime:
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def pendentes(posts: list[dict], feitas: list[dict], agora: datetime) -> list[tuple[dict, int]]:
    ja = {(m.get("id"), m.get("idade_h")) for m in feitas}
    out = []
    for p in posts:
        if not p.get("media_id") or not p.get("quando"):
            continue
        vida = (agora - data(p["quando"])).total_seconds() / 3600
        out += [(p, h) for h in IDADES_H if h <= vida <= h + TOLERANCIA_H and (p["id"], h) not in ja]
    return out[:MAX_LEITURAS]


def medir(media_id: str, reels: bool) -> tuple[dict, dict]:
    """Uma métrica por vez: a que falhar vira erro gravado e as outras seguem."""
    valores, erros = {}, {}
    for m in METRICAS + (SO_REELS if reels else []):
        try:
            d = chamar("GET", f"{media_id}/insights", metric=m).get("data") or []
            v = (d[0].get("values") or [{}])[0].get("value") if d else None
            if v is None and d:
                v = (d[0].get("total_value") or {}).get("value")
            if v is None:
                erros[m] = "sem valor"
            else:
                valores[m] = v
        except ErroAPI as e:
            erros[m] = str(e)[:160]
    return valores, erros


def conta_do_dia(agora: datetime) -> dict:
    """Dia de Brasília já fechado (ontem), para não medir um dia pela metade."""
    hoje = agora.astimezone(BRT).replace(hour=0, minute=0, second=0, microsecond=0)
    ini, fim = hoje - timedelta(days=1), hoje
    linha = {"dia": ini.strftime("%Y-%m-%d"), "erros": {}}
    for m in ("reach", "follows_and_unfollows"):
        try:
            d = chamar("GET", f"{CONFIG['ig_user_id']}/insights", metric=m, period="day", metric_type="total_value",
                       breakdown="follow_type", since=int(ini.timestamp()), until=int(fim.timestamp())).get("data") or []
            tv = (d[0].get("total_value") or {}) if d else {}
            partes = {r["dimension_values"][0].lower(): r.get("value") for b in tv.get("breakdowns") or []
                      for r in b.get("results") or [] if r.get("dimension_values")}
            if tv:
                linha[m] = {"total": tv.get("value"), **partes}
            else:
                linha["erros"][m] = "sem valor"
        except ErroAPI as e:
            linha["erros"][m] = str(e)[:160]
    return linha


def main() -> None:
    agora = datetime.now(timezone.utc)
    n = 0
    for p, h in pendentes(ler_linhas(REGISTRO)[-120:], ler_linhas(SAIDA)[-600:], agora):
        reels = p.get("formato") == "reels"
        valores, erros = medir(p["media_id"], reels)
        if not valores:  # queda geral da API: tenta de novo na próxima execução, dentro da tolerância
            print(f"{p['id']}: API não devolveu nada ({next(iter(erros.values()), '')})")
            continue
        linha = {"id": p["id"], "idade_h": h, "lido_em": agora.strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "vida_h": round((agora - data(p["quando"])).total_seconds() / 3600, 1),
                 "formato": p.get("formato"), "editoria": p.get("editoria"), **valores}
        try:  # lado do experimento e tipo de conteúdo, quando o post traz
            post = json.loads((RAIZ / "fila" / p["id"] / "post.json").read_text(encoding="utf-8"))
            linha.update({k: post[k] for k in ("experimento", "tipo_conteudo") if post.get(k)})
        except (OSError, ValueError):
            pass
        if erros:
            linha["erros"] = erros
        acrescentar(SAIDA, linha)
        n += 1
    ontem = (agora.astimezone(BRT) - timedelta(days=1)).strftime("%Y-%m-%d")
    # a Meta avisa que o dado pode atrasar; lê a partir das 9h de Brasília, uma vez por dia
    if agora.astimezone(BRT).hour >= 9 and not any(c.get("dia") == ontem for c in ler_linhas(CONTA)[-10:]):
        acrescentar(CONTA, conta_do_dia(agora))
    print(f"medidas por idade: {n} leitura(s) nova(s)")


if __name__ == "__main__":
    main()
