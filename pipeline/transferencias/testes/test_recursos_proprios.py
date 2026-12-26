"""Invariantes do levantamento de investimentos com recursos próprios (lê data/transferencias/recursos-proprios-vitoria.json, gerado por recursos_proprios_vitoria.py):
  python3 -m unittest discover -s pipeline/transferencias/testes -v"""

import json
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
CAMINHO = RAIZ / "data" / "transferencias" / "recursos-proprios-vitoria.json"
GRUPOS = ("livre", "vinculado_mde_saude", "credito", "transferencias_e_outros")


@unittest.skipUnless(CAMINHO.exists(), "gere o JSON com recursos_proprios_vitoria.py")
class TestRecursosProprios(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(CAMINHO.read_text(encoding="utf-8"))

    def test_origens_somam_o_investimento_total(self):
        for ano, p in self.d["por_ano"].items():
            soma = sum(v["empenhada"] for v in p["investimento_por_fonte"].values())
            self.assertAlmostEqual(soma, p["investimento_total"]["empenhada"], delta=1.0, msg=ano)

    def test_investimento_e_menor_que_a_despesa_total(self):
        for ano, p in self.d["por_ano"].items():
            self.assertLess(p["investimento_total"]["empenhada"], sum(p["despesa_empenhada_por_grupo"].values()), ano)

    def test_ranking_esta_ordenado_pelo_recurso_livre_dos_dois_anos(self):
        v = [x["livre_empenhada_2anos"] for x in self.d["ranking"]]
        self.assertEqual(v, sorted(v, reverse=True))

    def test_acao_so_entra_uma_vez_por_unidade_e_programa(self):
        chaves = [(x["programa"], x["codigo_acao"], x["unidade"]) for x in self.d["ranking"]]
        self.assertEqual(len(chaves), len(set(chaves)))

    def test_frentes_nao_passam_do_total_por_origem(self):
        for ano in (2025, 2026):
            for g in GRUPOS:
                soma = sum(f[f"{g}_empenhada_{ano}"] for f in self.d["frentes"].values())
                total = self.d["por_ano"][str(ano)]["investimento_por_fonte"][g]["empenhada"]
                self.assertLessEqual(soma, total + 1.0, f"{g} {ano}")

    def test_pago_nao_supera_o_empenhado_na_soma_das_frentes(self):
        for f in self.d["frentes"].values():
            for g in GRUPOS:
                for ano in (2025, 2026):
                    self.assertLessEqual(f[f"{g}_paga_{ano}"], f[f"{g}_empenhada_{ano}"] + 1.0)


if __name__ == "__main__":
    unittest.main()
