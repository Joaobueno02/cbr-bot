"""Pedido do próximo radar pela rodada. Não chama o GitHub de verdade."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bot"))
import pedir_radar as pr  # noqa: E402

TARDE = datetime(2026, 12, 25, 21, 10, tzinfo=timezone.utc)  # 18h10 em Brasília


class PedirRadar(unittest.TestCase):
    def rodar(self, agora=TARDE, idade=None, config=None, codigo=0, erro=None):
        chamadas = []

        def executar(cmd, **k):
            chamadas.append(cmd)
            if erro:
                raise erro
            return SimpleNamespace(returncode=codigo)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            raiz = Path(d)
            (raiz / "radar").mkdir()
            if config is not None:
                (raiz / "config.json").write_text(json.dumps(config))
            if idade is not None:
                q = (agora - timedelta(minutes=idade)).strftime("%Y-%m-%dT%H:%M:%SZ")
                (raiz / "radar/triagem.json").write_text(json.dumps({"quando": q}))
            return pr.pedir(agora, raiz, executar), len(chamadas)

    def test_pede_quando_velho_ou_sem_triagem(self):
        self.assertEqual(self.rodar(idade=60), (True, 1))
        self.assertEqual(self.rodar(), (True, 1))

    def test_nao_pede_fresco_madrugada_ou_desligado(self):
        self.assertEqual(self.rodar(idade=5), (False, 0))
        self.assertEqual(self.rodar(agora=datetime(2026, 12, 26, 2, 30, tzinfo=timezone.utc), idade=90), (False, 0))
        self.assertEqual(self.rodar(idade=60, config={"radar_pela_rodada": False}), (False, 0))

    def test_falha_nao_derruba_a_rodada(self):
        self.assertEqual(self.rodar(idade=60, codigo=1), (False, 1))
        self.assertEqual(self.rodar(idade=60, erro=FileNotFoundError("gh")), (False, 1))
        self.assertEqual(self.rodar(idade=60, erro=subprocess.TimeoutExpired("gh", 30)), (False, 1))


if __name__ == "__main__":
    unittest.main()
