"""Posição da foto antes do render e envio do robô para a main (com repositórios de mentira, sem rede)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "bot"))
import limpar_posicao as lp  # noqa: E402


class Posicao(unittest.TestCase):
    def test_tira_o_que_nao_e_posicao(self):
        for ruim in ("50%", '50% 40%"><script>', "50% 40%;background:url(x)", "150% 40%", None, 5, "50% 40%\n"):
            p = {"foto_posicao": ruim, "slides": [{"foto_posicao": ruim}]}
            self.assertEqual(lp.limpar(p), 2, ruim)
            self.assertEqual(p, {"slides": [{}]})

    def test_mantem_o_valido(self):
        for bom in ("50% 40%", "0% 100%", "33.5% 7%"):
            self.assertEqual(lp.limpar({"foto_posicao": bom}), 0, bom)

    def test_nenhum_post_publicado_mudaria(self):
        for arq in RAIZ.glob("fila/*/post.json"):
            self.assertEqual(lp.limpar(json.loads(arq.read_text(encoding="utf-8"))), 0, arq)


class Empurrar(unittest.TestCase):
    def sh(self, *cmd, em, ok=True):
        amb = dict(os.environ, ESPERA="0", GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null",
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        r = subprocess.run(cmd, cwd=em, capture_output=True, text=True, env=amb)
        if ok:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def montar(self, d):
        d = Path(d)
        self.sh("git", "init", "-q", "--bare", "-b", "main", "central", em=d)
        self.sh("git", "clone", "-q", "central", "a", em=d)
        a = d / "a"
        (a / "registro").mkdir()
        (a / "registro/r.jsonl").write_text("1\n")
        (a / "outro.txt").write_text("base\n")
        (a / ".gitattributes").write_text((RAIZ / ".gitattributes").read_text(encoding="utf-8"))
        self.sh("git", "add", "-A", em=a)
        self.sh("git", "commit", "-qm", "base", em=a)
        self.sh("git", "push", "-q", "origin", "HEAD:main", em=a)
        self.sh("git", "clone", "-q", "central", "b", em=d)
        return a, d / "b"

    def gravar(self, repo, nome, texto, modo="a"):
        with (repo / nome).open(modo) as f:
            f.write(texto)
        self.sh("git", "commit", "-qam", texto.strip(), em=repo)

    def test_dois_robos_no_mesmo_registro(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = self.montar(d)
            self.gravar(a, "registro/r.jsonl", "2a\n")
            self.gravar(b, "registro/r.jsonl", "2b\n")
            self.sh("bash", str(RAIZ / "bot/empurrar.sh"), em=a)
            self.sh("bash", str(RAIZ / "bot/empurrar.sh"), em=b)
            self.assertEqual(sorted((b / "registro/r.jsonl").read_text().split()), ["1", "2a", "2b"])

    def test_conflito_de_verdade_para_sem_deixar_rebase_aberto(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = self.montar(d)
            self.gravar(a, "outro.txt", "a\n", "w")
            self.gravar(b, "outro.txt", "b\n", "w")
            self.sh("bash", str(RAIZ / "bot/empurrar.sh"), em=a)
            self.assertEqual(self.sh("bash", str(RAIZ / "bot/empurrar.sh"), em=b, ok=False).returncode, 1)
            self.assertFalse((b / ".git/rebase-merge").exists())


if __name__ == "__main__":
    unittest.main()
