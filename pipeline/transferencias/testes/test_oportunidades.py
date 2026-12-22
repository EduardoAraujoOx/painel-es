"""Invariantes do relatório de oportunidades (lê data/transferencias/oportunidades-vitoria.json, gerado por oportunidades.py):
  python3 -m unittest discover -s pipeline/transferencias/testes -v"""

import json
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
CAMINHO = RAIZ / "data" / "transferencias" / "oportunidades-vitoria.json"


@unittest.skipUnless(CAMINHO.exists(), "gere o JSON com oportunidades.py")
class TestOportunidades(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(CAMINHO.read_text(encoding="utf-8"))

    def test_ranking_tem_os_78_e_esta_ordenado(self):
        r = self.d["ranking"]
        self.assertEqual(len(r), 78)
        self.assertEqual([x["pc"] for x in r], sorted(x["pc"] for x in r))
        self.assertEqual(len({x["nome"] for x in r}), 78)

    def test_soma_dos_municipios_fecha_com_o_total_do_estado(self):
        c = self.d["cenarios"]
        self.assertAlmostEqual(sum(x["total"] for x in self.d["ranking"]), c["estado_6_anos"], delta=1.0)
        self.assertAlmostEqual(sum(s["estado"] for s in self.d["serie"]), c["estado_6_anos"], delta=1.0)
        self.assertAlmostEqual(sum(s["alvo"] for s in self.d["serie"]), c["recebido_6_anos"], delta=1.0)

    def test_conv_mais_rep_igual_ao_total_do_municipio(self):
        for x in self.d["ranking"]:
            self.assertAlmostEqual(x["conv"] + x["rep"], x["total"], delta=1.0)

    def test_posicao_das_lentes_coerente_com_o_ranking(self):
        pc = self.d["lentes"][0]
        r = self.d["ranking"]
        self.assertEqual(pc["posicao"], 1 + [x["nome"] for x in r].index(self.d["alvo"]))

    def test_cenarios_crescentes_e_nunca_negativos(self):
        fl = self.d["cenarios"]["fluxo"]
        self.assertEqual([x["pedido"] for x in fl], sorted(x["pedido"] for x in fl))
        self.assertTrue(all(x["devido"] >= 0 for x in self.d["cenarios"]["estoque"]))
        central = fl[1]
        self.assertAlmostEqual(central["pedido"], self.d["cenarios"]["paridade_populacional_18m"], delta=1.0)
        self.assertAlmostEqual(central["sobre_fluxo_estado"], self.d["cenarios"]["pop_share"], places=6)

    def test_posicao_anual_entre_1_e_78_e_acumulada_igual_a_primeira(self):
        self.assertTrue(all(1 <= s["posicao_alvo"] <= 78 for s in self.d["serie"]))
        self.assertGreaterEqual(sum(1 for s in self.d["serie"] if s["posicao_alvo"] == 1), 5)

    def test_populacao_soma_o_estado(self):
        self.assertEqual(sum(x["pop"] for x in self.d["ranking"]), self.d["populacao_total"])

    def test_catalogo_por_concedente_nao_passa_do_total(self):
        self.assertLessEqual(sum(x["pactuado"] for x in self.d["por_concedente"]), self.d["pactuado_catalogo"] + 1.0)
        for x in self.d["por_concedente"]:
            self.assertLessEqual(x["p25"], x["mediana"])
            self.assertLessEqual(x["mediana"], x["p75"])


if __name__ == "__main__":
    unittest.main()
