"""Votações nominais do plenário da Câmara e do Senado, com o voto de cada parlamentar (escolha do João, 25/12/2026).

Base para matéria sobre votação e para a futura série Placar. Roda uma vez por dia no manutencao.yml, junto do benchmark.
Grava radar/votos/<casa>-<id>.json (uma por votação) e radar/votos/indice.json (a lista, da mais nova para a mais antiga).

O que o arquivo NÃO diz, e alguém confere antes de publicar:
- "Sim" pode ser contra o trabalhador: depende do que foi votado. Por isso "sentido" vem vazio e "conferido" vem false.
- Votação simbólica não tem lista de votos e não aparece aqui.
- Quem não votou não votou contra. Fica em "outros", com a sigla que a casa usa.
- O partido é o do dia do voto.
"total_confere" compara a contagem dos votos com o total que a própria Câmara escreveu na descrição.

Fontes: https://dadosabertos.camara.leg.br e https://legis.senado.leg.br/dadosabertos (oficiais, sem cadastro).
Uso: python bot/votos.py [--dias 7]
"""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "radar" / "votos"
CAMARA = "https://dadosabertos.camara.leg.br/api/v2"
SENADO = "https://legis.senado.leg.br/dadosabertos/votacao"
UA = {"User-Agent": "Mozilla/5.0 (compatible; cbr-bot; votos)", "Accept": "application/json"}
GUARDAR_DIAS = 60
BRT = timezone(timedelta(hours=-3))


def pegar(url: str, params: dict | None = None):
    import requests
    for tentativa in range(3):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=40)
            r.raise_for_status()
            return r.json()
        except requests.RequestException:
            if tentativa == 2:
                raise
            time.sleep(5 * (tentativa + 1))


def resumir(votos: list[dict]) -> dict:
    """Totais e contagem por partido. Só "Sim" e "Não" viram coluna; o resto vai em "outros" com a sigla original."""
    total, partidos, outros = {"sim": 0, "nao": 0}, {}, {}
    for v in votos:
        p = partidos.setdefault(v["partido"], {"sim": 0, "nao": 0, "outros": 0})
        chave = {"Sim": "sim", "Não": "nao"}.get(v["voto"])
        if chave:
            total[chave] += 1
            p[chave] += 1
        else:
            outros[v["voto"]] = outros.get(v["voto"], 0) + 1
            p["outros"] += 1
    return {"total": total, "outros": outros, "por_partido": dict(sorted(partidos.items()))}


def janelas(inicio: date, fim: date) -> list[tuple[date, date]]:
    """A Câmara recusa período que cruza o ano."""
    if inicio.year == fim.year:
        return [(inicio, fim)]
    return [(inicio, date(inicio.year, 12, 31)), (date(fim.year, 1, 1), fim)]


def da_camara(inicio: date, fim: date, pegar=pegar) -> list[dict]:
    saida = []
    for a, b in janelas(inicio, fim):
        pagina = 1
        while True:
            lista = pegar(f"{CAMARA}/votacoes", {"dataInicio": a.isoformat(), "dataFim": b.isoformat(), "itens": 100,
                                                 "pagina": pagina, "ordem": "DESC", "ordenarPor": "dataHoraRegistro"})["dados"]
            for v in lista:
                m = re.search(r"Sim:\s*(\d+).*?Não:\s*(\d+)", v.get("descricao") or "")
                if v.get("siglaOrgao") != "PLEN" or not m:  # comissão ou votação simbólica
                    continue
                det = pegar(f"{CAMARA}/votacoes/{v['id']}")["dados"]
                votos = [{"nome": x["deputado_"]["nome"], "partido": x["deputado_"].get("siglaPartido") or "S/PARTIDO",
                          "uf": x["deputado_"].get("siglaUf"), "voto": x["tipoVoto"], "id": x["deputado_"]["id"]}
                         for x in pegar(f"{CAMARA}/votacoes/{v['id']}/votos")["dados"]]
                if not votos:
                    continue
                prop = (det.get("proposicoesAfetadas") or [{}])[0]
                r = resumir(votos)
                saida.append({"id": f"camara-{v['id']}", "casa": "Câmara", "data": v["data"],
                              "materia": f"{prop.get('siglaTipo', '')} {prop.get('numero', '')}/{prop.get('ano', '')}".strip(" /"),
                              "ementa": prop.get("ementa", ""), "o_que_se_votou": det.get("descUltimaAberturaVotacao") or "",
                              "resultado": v.get("descricao") or "", "link": f"{CAMARA}/votacoes/{v['id']}",
                              "total_confere": [r["total"]["sim"], r["total"]["nao"]] == [int(m[1]), int(m[2])],
                              **r, "votos": votos})
            if len(lista) < 100 or pagina >= 10:
                break
            pagina += 1
    return saida


def do_senado(inicio: date, fim: date, pegar=pegar) -> list[dict]:
    saida = []
    for ano in sorted({inicio.year, fim.year}):
        for v in pegar(SENADO, {"ano": ano}) or []:
            dia = (v.get("dataSessao") or "")[:10]
            if not inicio.isoformat() <= dia <= fim.isoformat() or v.get("votacaoSecreta") == "S":
                continue
            votos = [{"nome": x["nomeParlamentar"], "partido": x.get("siglaPartidoParlamentar") or "S/PARTIDO",
                      "uf": x.get("siglaUFParlamentar"), "voto": x.get("siglaVotoParlamentar") or "sem registro",
                      "id": x.get("codigoParlamentar")} for x in v.get("votos") or []]
            r = resumir(votos)
            if not r["total"]["sim"] + r["total"]["nao"]:
                continue
            saida.append({"id": f"senado-{v['codigoSessaoVotacao']}", "casa": "Senado", "data": dia,
                          "materia": v.get("identificacao") or "", "ementa": v.get("ementa") or "",
                          "o_que_se_votou": v.get("descricaoVotacao") or "",
                          "resultado": {"A": "aprovado", "R": "rejeitado"}.get(v.get("resultadoVotacao"), str(v.get("resultadoVotacao"))),
                          "link": f"{SENADO}?ano={ano}", "total_confere": None, **r, "votos": votos})
    return saida


def gravar(votacoes: list[dict], saida: Path, hoje: date) -> list[dict]:
    """Uma por arquivo. "sentido" e "conferido" preenchidos à mão nunca são apagados."""
    saida.mkdir(parents=True, exist_ok=True)
    for v in votacoes:
        arq = saida / f"{re.sub(r'[^a-z0-9-]', '', v['id'].lower())}.json"
        antes = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
        v.update(sentido=antes.get("sentido", ""), conferido=antes.get("conferido", False))
        cab = {k: x for k, x in v.items() if k != "votos"}
        linhas = ",\n".join("  " + json.dumps(x, ensure_ascii=False) for x in v["votos"])
        arq.write_text(json.dumps(cab, ensure_ascii=False, indent=1)[:-2] + ',\n "votos": [\n' + linhas + "\n ]\n}\n", encoding="utf-8")
    limite, indice = (hoje - timedelta(days=GUARDAR_DIAS)).isoformat(), []
    for arq in saida.glob("*-*.json"):
        v = json.loads(arq.read_text(encoding="utf-8"))
        if v["data"] < limite and not v.get("conferido"):
            arq.unlink()
            continue
        indice.append({k: v[k] for k in ("id", "casa", "data", "materia", "o_que_se_votou", "resultado", "total",
                                         "total_confere", "conferido")} | {"arquivo": arq.name})
    indice.sort(key=lambda x: (x["data"], x["id"]), reverse=True)
    return indice


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int, default=7)
    a = ap.parse_args()
    hoje = datetime.now(BRT).date()
    votacoes, erros = [], {}
    for casa, funcao in (("Câmara", da_camara), ("Senado", do_senado)):
        try:
            votacoes += funcao(hoje - timedelta(days=a.dias), hoje)
        except Exception as e:  # uma casa fora do ar não atrapalha a outra
            erros[casa] = type(e).__name__
    indice = gravar(votacoes, SAIDA, hoje)
    (SAIDA / "indice.json").write_text(json.dumps(
        {"quando": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "erros": erros, "votacoes": indice},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"votos: {len(votacoes)} votação(ões) nominais em {a.dias} dias; erros: {erros or 'nenhum'}")


if __name__ == "__main__":
    main()
