"""Classe da foto pelo crédito e a trava do publicador, sem rede nem fila real."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bot"))
from bot import publicar as p
from licenca_foto import avaliar, classe
from tests.test_publicar_story import StoryAutomatico as Base


class Classe(unittest.TestCase):
    def test_creditos(self):
        casos = {
            "Foto: Reuters": "agencia_paga",
            "Fulana · Foto: EFE/Beltrano Silva": "agencia_paga",
            "Foto: Presidência da República/AFP": "agencia_paga",
            "Foto de arquivo: Beltrano/AP": "agencia_paga",
            "Foto: Alexandre/EM/D.A Press": "agencia_paga",
            "Foto: Ton Molina/Agência Senado": "oficial",
            "Foto: Agência Brasil (arquivo)": "oficial",
            "Foto: Reprodução/Agência Brasil": "oficial",
            "Foto: Ricardo Stuckert/PR": "oficial",
            "Fulano · Foto: Wikimedia Commons": "aberta",
            "Foto: Fulano/Wikimedia (CC BY-SA 2.0)": "aberta",
            "Foto: Reprodução/g1": "veiculo",
            "Foto: Samuel/O Povo": "veiculo",
            "Foto: Página/12": "veiculo",
            "Foto: C&A/Divulgação": "divulgacao",
            "Foto: Reprodução/Instagram": "a_conferir",
            "Foto: Reprodução": "a_conferir",
            "Fulano de Tal": "a_conferir",
            "": "a_conferir",
        }
        for credito, esperado in casos.items():
            with self.subTest(credito):
                self.assertEqual(classe(credito), esperado)

    def test_nome_parecido_nao_vira_agencia(self):
        for credito in ("Foto: Rafael Apolinário/Agência Senado", "Foto: Stefe Lima/STF"):
            self.assertEqual(classe(credito), "oficial")

    def test_slide_conta(self):
        post = {"formato": "carrossel", "slides": [{"credito_foto": "Foto: STF"}, {"credito_foto": "Foto: AFP"}]}
        self.assertEqual(len(avaliar(post, ["agencia_paga"])["graves"]), 1)
        self.assertEqual(avaliar(post)["graves"], [])

    def test_arte_manual_passa(self):
        self.assertEqual(avaliar({"arte_manual": True}, ["a_conferir"]), {"classes": [], "graves": [], "avisos": []})


class Publicador(Base):
    """Usa o cenário simulado do Story: nenhum token, nenhuma rede."""

    def rodar(self, credito, chave):
        self.post["credito_foto"] = credito
        p.salvar_post(self.arq, self.post)
        with patch.dict(p.CONFIG, {"licenca_foto_bloqueia": chave} if chave else {}):
            p.processar(self.arq, self.estado)
        return self.arq.read_text(encoding="utf-8")

    def test_chave_desligada_publica(self):
        self.assertIn('"status": "publicado"', self.rodar("Foto: Reuters", None))

    def test_chave_ligada_barra_so_a_classe(self):
        saida = self.rodar("Foto: Reuters", ["agencia_paga"])
        self.assertNotIn('"status": "publicado"', saida)
        self.assertIn("licença da foto", saida)
        self.assertEqual(self.api.call_count, 0)

    def test_chave_ligada_deixa_oficial(self):
        self.assertIn('"status": "publicado"', self.rodar("Foto: STF", ["agencia_paga"]))


del Base
if __name__ == "__main__":
    unittest.main()
