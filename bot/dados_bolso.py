"""Números de bolso direto da fonte: DIEESE, IBGE e Banco Central (escolha do João, 25/12/2026).

Grava radar/dados.json. Quando sai número novo, o bot/rodada_curta.py avisa a rodada, que decide se vira pauta nossa.
Roda no radar.yml, no máximo a cada 3 horas. Uma fonte fora do ar mantém o último número e não atrapalha as outras.
Valor fora da faixa esperada não entra: a página pode ter mudado de formato.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "radar" / "dados.json"
INTERVALO_H = 3
UA = {"User-Agent": "Mozilla/5.0 (compatible; cbr-bot; dados)"}
MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()
DIEESE = "https://www.dieese.org.br/analisecestabasica/salarioMinimo.html"
IBGE = "https://servicodados.ibge.gov.br/api/v3/agregados/6381/periodos/-2/variaveis/4099?localidades=N1[all]"
CALENDARIO = "https://servicodados.ibge.gov.br/api/v3/calendario/?qtd=100"
BC = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados/ultimos/{n}?formato=json"
SERIES = {  # chave: (série, nome, unidade, mínimo, máximo)
    "selic": (432, "Selic, a taxa básica de juros", "% ao ano", 1, 40),
    "ipca_mes": (433, "Inflação do mês (IPCA)", "%", -3, 5),
    "ipca_12m": (13522, "Inflação em 12 meses (IPCA)", "%", -1, 30),
    "inpc_mes": (188, "Inflação do mês para quem ganha até 5 mínimos (INPC)", "%", -3, 5),
}


def pegar(url: str):
    import requests
    r = requests.get(url, headers=UA, timeout=20)
    r.raise_for_status()
    return r


def reais(t: str) -> float:
    return float(t.replace("R$", "").replace(".", "").replace(",", ".").strip())


def item(nome, valor, unidade, periodo, fonte, link, anterior=None, **extra) -> dict:
    return {"nome": nome, "valor": valor, "unidade": unidade, "periodo": periodo, "anterior": anterior,
            "fonte": fonte, "link": link, **extra}


def do_dieese(pegar=pegar) -> dict:
    """Salário mínimo necessário: o mês mais novo é a primeira linha com valor."""
    r = pegar(DIEESE)
    r.encoding = r.apparent_encoding if hasattr(r, "apparent_encoding") else None
    texto = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", r.text)).split())
    ano = re.search(r"\b(20\d\d)\b(?=\s+(?:" + "|".join(MESES) + r")\s+R\$)", texto, re.I)
    linhas = re.findall(r"\b(" + "|".join(MESES) + r")\s+R\$\s*([\d.]+,\d\d)\s+R\$\s*([\d.]+,\d\d)", texto, re.I)
    if not ano or not linhas:
        raise ValueError("a tabela do DIEESE mudou de formato")
    mes, minimo, necessario = linhas[0][0].lower(), reais(linhas[0][1]), reais(linhas[0][2])
    if not 1000 < minimo < necessario < 30000:
        raise ValueError("valor do DIEESE fora da faixa")
    return {"minimo_necessario": item(
        "Salário mínimo necessário para uma família de quatro pessoas", necessario, "R$", f"{mes} de {ano[1]}", "DIEESE", DIEESE,
        reais(linhas[1][2]) if len(linhas) > 1 else None, salario_minimo=minimo, vezes_o_minimo=round(necessario / minimo, 2))}


def do_ibge(pegar=pegar) -> dict:
    serie = pegar(IBGE).json()[0]["resultados"][0]["series"][0]["serie"]
    ordem = sorted(serie)
    valor = float(serie[ordem[-1]])
    if not 1 < valor < 30:
        raise ValueError("desemprego fora da faixa")
    ano, mes = int(ordem[-1][:4]), int(ordem[-1][4:])
    return {"desemprego": item("Desemprego", valor, "%", f"trimestre encerrado em {MESES[mes - 1]} de {ano}", "IBGE",
                               "https://www.ibge.gov.br", float(serie[ordem[-2]]) if len(ordem) > 1 else None)}


def do_bc(pegar=pegar) -> dict:
    saida = {}
    for chave, (serie, nome, unidade, minimo, maximo) in SERIES.items():
        pontos = pegar(BC.format(serie=serie, n=2)).json()
        valor = float(pontos[-1]["valor"])
        if not minimo <= valor <= maximo:
            raise ValueError(f"{chave} fora da faixa")
        dia, mes, ano = pontos[-1]["data"].split("/")
        # a Selic é diária: o período é o valor, para não virar "novo" todo dia
        periodo = "em vigor" if chave == "selic" else f"{MESES[int(mes) - 1]} de {ano}"
        saida[chave] = item(nome, valor, unidade, periodo, "Banco Central", "https://www.bcb.gov.br",
                            float(pontos[0]["valor"]) if len(pontos) > 1 else None)
    return saida


def agenda(hoje: date, pegar=pegar) -> list[dict]:
    """O que o IBGE divulga nos próximos 15 dias."""
    saida = []
    for x in pegar(CALENDARIO).json().get("items", []):
        try:
            dia = datetime.strptime(x["data_divulgacao"][:10], "%d/%m/%Y").date()
        except (KeyError, ValueError):
            continue
        if hoje <= dia <= hoje + timedelta(days=15):
            saida.append({"dia": dia.isoformat(), "o_que": x.get("titulo", "")[:140]})
    return sorted(saida, key=lambda x: (x["dia"], x["o_que"]))


def juntar(antes: dict, novos: dict, agora: str) -> dict:
    """Mantém o que não veio e marca "novo_desde" só quando muda período ou valor de um número já conhecido."""
    dados = dict(antes)
    for chave, n in novos.items():
        a = antes.get(chave)
        if a and (a["periodo"], a["valor"]) == (n["periodo"], n["valor"]):
            n["novo_desde"] = a.get("novo_desde", "")
        else:
            n["novo_desde"] = agora if a else ""   # primeira coleta não é notícia
            if a and n["periodo"] == "em vigor":
                n["anterior"] = a["valor"]
        dados[chave] = n
    return dados


def main() -> None:
    agora = datetime.now(timezone.utc)
    iso = agora.strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        antes = json.loads(SAIDA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        antes = {}
    if antes.get("quando", "") > (agora - timedelta(hours=INTERVALO_H)).strftime("%Y-%m-%dT%H:%M:%SZ") and not antes.get("erros"):
        print("dados de bolso: coleta recente, nada a fazer")
        return
    novos, erros = {}, {}
    for nome, funcao in (("DIEESE", do_dieese), ("IBGE", do_ibge), ("Banco Central", do_bc)):
        try:
            novos.update(funcao())
        except Exception as e:
            erros[nome] = f"{type(e).__name__}: {e}"[:120]
    proximas = antes.get("agenda_ibge", [])
    try:
        proximas = agenda(agora.date())
    except Exception as e:
        erros["agenda do IBGE"] = type(e).__name__
    SAIDA.write_text(json.dumps({"quando": iso, "erros": erros, "numeros": juntar(antes.get("numeros", {}), novos, iso),
                                 "agenda_ibge": proximas}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"dados de bolso: {len(novos)} número(s); erros: {erros or 'nenhum'}")


if __name__ == "__main__":
    main()
