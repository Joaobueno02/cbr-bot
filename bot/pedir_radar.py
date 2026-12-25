"""Pede o próximo radar ao fim da rodada (escolha do João, 25/12/2026).

O agendamento do GitHub atrasa até 7 h, e a rodada seguinte encontrava a triagem velha. Quem dispara agora é a própria
rodada, no fim: a próxima abre com dados de uns 50 minutos. Chamado sozinho por bot/registrar_rodada.py (completa) e
bot/rodada_curta.py (curta). O agendamento do GitHub continua como reserva.

Desligar: "radar_pela_rodada": false no config.json.
Nunca derruba a rodada: se o pedido falhar, imprime o motivo e segue. Usa o `gh` da sessão; não lê nem grava segredo.
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BRT = timezone(timedelta(hours=-3))
FRESCO_MIN = 20          # radar mais novo que isto ainda serve; não pede outro
PRIMEIRA, ULTIMA = 6, 22  # horas de Brasília em que vale pedir: depois das 23h não há rodada até as 7h
COMANDO = ["gh", "api", "-X", "POST",
           "repos/Joaobueno02/cbr-bot/actions/workflows/radar.yml/dispatches", "-f", "ref=main"]


def _ler(caminho: Path) -> dict:
    try:
        d = json.loads(caminho.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def motivo_para_nao_pedir(agora: datetime, raiz: Path = RAIZ) -> str:
    """Texto com o motivo, ou "" quando deve pedir."""
    if _ler(raiz / "config.json").get("radar_pela_rodada") is False:
        return "desligado no config.json"
    if not PRIMEIRA <= agora.astimezone(BRT).hour <= ULTIMA:
        return "não há rodada na próxima hora"
    try:
        feito = datetime.strptime(_ler(raiz / "radar/triagem.json").get("quando", ""), "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return ""
    idade = int((agora - feito.replace(tzinfo=timezone.utc)).total_seconds() // 60)
    return f"o radar é de {idade} min atrás" if 0 <= idade < FRESCO_MIN else ""


def pedir(agora: datetime | None = None, raiz: Path = RAIZ, executar=subprocess.run) -> bool:
    motivo = motivo_para_nao_pedir(agora or datetime.now(timezone.utc), raiz)
    if motivo:
        print(f"próximo radar: não pedi ({motivo})")
        return False
    try:
        r = executar(COMANDO, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"próximo radar: o pedido falhou ({type(e).__name__}); fica o agendamento do GitHub")
        return False
    if r.returncode:
        print(f"próximo radar: o pedido falhou (código {r.returncode}); fica o agendamento do GitHub")
        return False
    print("próximo radar: pedido")
    return True


if __name__ == "__main__":
    pedir()
