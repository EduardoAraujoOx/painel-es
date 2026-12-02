"""Testes da identificação de município e da limpeza de texto do módulo transferencias (usa pandas):
  python3 -m unittest discover -s pipeline/transferencias/testes -v"""

import importlib.util
import os
import sys
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AQUI))
os.environ.setdefault("GERADO_EM", "2026-12-02")


def carrega(nome):
    spec = importlib.util.spec_from_file_location(nome, AQUI / f"{nome}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


C = carrega("comum")
M = carrega("montar")


class Municipio(unittest.TestCase):
    def test_nome_inteiro(self):
        self.assertEqual(C.identifica_municipio("PREFEITURA MUNICIPAL DE VILA VELHA"), "Vila Velha")
        self.assertEqual(C.identifica_municipio("PREFEITURA MUNICIPAL DA SERRA"), "Serra")
        self.assertEqual(C.identifica_municipio("FMS DE AGUA DOCE DO NORTE"), "Água Doce do Norte")

    def test_nome_composto_vence_o_simples(self):
        self.assertEqual(C.identifica_municipio("PREFEITURA MUNICIPAL DE CACHOEIRO DE ITAPEMIRIM"), "Cachoeiro de Itapemirim")
        self.assertEqual(C.identifica_municipio("FMS DE ITAPEMIRIM"), "Itapemirim")
        self.assertEqual(C.identifica_municipio("FUNDO MUNIC ASSIST SOCIAL C.ITAPEMIRIM"), "Cachoeiro de Itapemirim")

    def test_grafias_do_sigefes(self):
        self.assertEqual(C.identifica_municipio("PREFEITURA MUNICIPAL DE GOVERNADOR LINDEMBERG"), "Governador Lindenberg")
        self.assertEqual(C.identifica_municipio("FMS DE BARRA SÃO FRANCISCO"), "Barra de São Francisco")

    def test_abreviado(self):
        self.assertEqual(C.identifica_municipio("FUNDO MUNICIPAL ASSIST.SOCIAL STA.MRIA JETIBA"), "Santa Maria de Jetibá")
        self.assertEqual(C.identifica_municipio("FUNDO MUNICIPAL ASSISTENCIA SOCIAL-M. FREIRE"), "Muniz Freire")
        self.assertEqual(C.identifica_municipio("FUNDO MUNICIPAL DE ASSIT.SOCIAL B.S.FRANCISCO"), "Barra de São Francisco")

    def test_sem_cidade_no_nome(self):
        self.assertIsNone(C.identifica_municipio("FUNDO MUNICIPAL DE PROTECAO E DEFESA CIVIL - FUNMPDEC"))


class Convenente(unittest.TestCase):
    def test_ente_municipal(self):
        for n in ("PREFEITURA MUNICIPAL DE COLATINA", "FMS DE SANTA LEOPOLDINA", "FUNDO MUNIC. DE ASSISTENCIA SOCIAL DE ARACRUZ",
                  "SERVICO AUTONOMO DE AGUA E ESGOTO DE LINHARES"):
            self.assertEqual(C.tipo_convenente(n), "municipal", n)

    def test_entidade_privada_com_nome_de_cidade(self):
        for n in ("APAE DE COLATINA", "SANTA CASA DE MISERICORDIA DE VITORIA", "LIGA DE DESPORTO DA SERRA",
                  "ASSOCIACAO PESTALOZZI DE SANTA TERESA"):
            self.assertEqual(C.tipo_convenente(n), "outro", n)

    def test_consorcio(self):
        self.assertEqual(C.tipo_convenente("CONSORCIO PUBLICO PRODNORTE"), "consorcio")


class Numeros(unittest.TestCase):
    def test_numero_com_e_sem_milhar(self):
        import pandas as pd
        s = pd.Series(["1.234,56", "1234,5600", "0,00", "", "500000,00"])
        self.assertEqual(list(C.numero(s)), [1234.56, 1234.56, 0.0, 0.0, 500000.0])


class TextoDoObjeto(unittest.TestCase):
    def test_retira_texto_padrao_e_ajusta_caixa(self):
        t = ("O PRESENTE CONVÊNIO TEM POR OBJETO OBRA DE MACRODRENAGEM NO BAIRRO INTERLAGOS, NO MUNICÍPIO DE LINHARES/ES, "
             "CONFORME PLANO DE TRABALHO (ANEXO A) ESPECIALMENTE ELABORADO QUE FAZ PARTE INTEGRANTE")
        self.assertEqual(M.limpa_objeto(t), "Obra de Macrodrenagem no Bairro Interlagos, no Município de Linhares/ES")

    def test_artigo_nao_come_a_primeira_letra(self):
        self.assertTrue(M.limpa_objeto("O PRESENTE CONVÊNIO TEM POR OBJETO OBRAS DE DRENAGEM NA RUA SETE").startswith("Obras de"))

    def test_aspas_perdidas_na_origem(self):
        self.assertIn("“Maria Pauli Sperandio”", M.limpa_objeto("CONSTRUÇÃO DE MUROS NA EMEF ?MARIA PAULI SPERANDIO?, NO DISTRITO DE ITAÇU"))

    def test_data_de_registro_e_processo_no_fim(self):
        self.assertEqual(M.limpa_objeto("AQUISIÇÃO DE UM VEÍCULO.DATA DE REGISTRO: 27/06/2014"), "Aquisição de Um Veículo")
        self.assertEqual(M.limpa_objeto("OBRAS DE URBANIZAÇÃO NO MUNICÍPIO DE CARIACICA/ES.DATA DE REGISTRO 12/04/2024PROCESSO 2023-JBRNB"),
                         "Obras de Urbanização no Município de Cariacica/ES")


class Localizados(unittest.TestCase):
    def test_manutencao_da_rede_hospitalar_e_contratual(self):
        self.assertTrue(M.CONTRATUAL_50.search("MANUTENÇÃO DA REDE HOSPITALAR PRÓPRIA"))
        self.assertFalse(M.CONTRATUAL_50.search("PROMOÇÃO E APOIO AO ESPORTE EDUCACIONAL, COMUNITÁRIO E LAZER"))


class Grupos(unittest.TestCase):
    def test_concedente_para_grupo_da_ploa(self):
        g = M.grupo_do_concedente
        self.assertEqual(g("SECRETARIA DE  ESTADO DE SANEAMENTO, HABITAÇÃO E DESENVOLVIMENTO URBANO"), "Infraestrutura, habitação e Rio Doce")
        self.assertEqual(g("FUNDO ESTADUAL DE SAÚDE"), "Saúde (Fundo Estadual de Saúde)")
        self.assertEqual(g("SECRETARIA DE ESTADO DE ESPORTES E LAZER"), M.GRUPO_DEMAIS)


class Conciliacao(unittest.TestCase):
    def test_natureza_das_acoes(self):
        self.assertEqual(M.natureza_acao("TRASPORTE ESCOLAR")[0], "reg")
        self.assertEqual(M.natureza_acao("SERVIÇO DE ATENDIMENTO MÓVEL DE URGÊNCIA - SAMU")[0], "reg")
        self.assertEqual(M.natureza_acao("APOIO FINANCEIRO AOS MUNICÍPIOS")[0], "disc")
        # Funpaes: edital em que o Estado seleciona os projetos, portanto discricionário e já conferido; transporte escolar (PETE, Lei 9.999/2013) é obrigatório
        self.assertEqual(M.natureza_acao("COOPERAÇÃO ESTADO/MUNICÍPIOS NA IMPLEMENTAÇÃO DE POLÍTICAS DE EDUCAÇÃO"), ("disc", False))
        self.assertEqual(M.natureza_acao("TRASPORTE ESCOLAR"), ("reg", False))
        self.assertEqual(M.natureza_acao("ATENDIMENTO À POPULAÇÃO RESIDENTE EM ÁREAS DE RISCO"), ("disc", False))

    def test_sem_travessao(self):
        R = carrega("relatorio")
        self.assertEqual(R.semtravessao("BR-259 \u2013 Km 44"), "BR-259, Km 44")
        self.assertEqual(R.semtravessao("2024\u20132027"), "2024-2027")
        self.assertNotIn("\u2013", R.esc("a \u2013 b \u2014 c"))


class TextoLivre(unittest.TestCase):
    def test_municipio_unico_e_intermunicipal(self):
        f = C.municipios_no_texto
        self.assertEqual(f("obras no município de Castelo/ES"), {"Castelo"})
        self.assertEqual(f("Terceira Ponte de Colatina"), {"Colatina"})
        self.assertEqual(f("rodovia ES-344, trecho Nova Venécia a Vila Valério"), {"Nova Venécia", "Vila Valério"})

    def test_ambiguidades_nao_viram_municipio(self):
        f = C.municipios_no_texto
        self.assertEqual(f("rompimento da barragem de Fundão - Mariana/MG"), set())
        self.assertEqual(f("Região Metropolitana da Grande Vitória"), set())
        self.assertEqual(f("obras na Rua São Mateus"), set())
        self.assertEqual(f("reforma no bairro São Mateus em Vila Velha"), {"Vila Velha"})

    def test_duvida_impede_atribuicao_unica(self):
        certos, duvida = C.municipios_no_texto("ligação entre Vitória e Vila Velha", True)
        self.assertEqual(certos, {"Vila Velha"})
        self.assertEqual(duvida, {"Vitória"})


class ObjetoDoResumo(unittest.TestCase):
    """Limpeza do resumo de processo do e-Docs: some o ruído de medição, período, contrato e empresa; sem descrição devolve vazio."""
    def test_remove_medicao_periodo_e_contrato(self):
        t = "34ª MEDIÇÃO (01/06/2026 - 30/06/2026) - CONTRATO 74/2023 - SESA – Remanescente Construção Hospital Cariacica"
        self.assertEqual(M.objeto_do_resumo(t), "Remanescente Construção Hospital Cariacica")
        self.assertEqual(M.objeto_do_resumo("Medição 44 (Período 01/06/2026 -30/06/2026) - Contrato 086/2022 – Complexo de Saúde São Mateus – RDCI"),
                         "Complexo de Saúde São Mateus – RDCI")

    def test_sem_descricao_devolve_vazio(self):
        self.assertEqual(M.objeto_do_resumo("MEDIÇÕES - CONTRATO 2025.000021.36101.01 – Empresa: MONJARDIM CONSTRUÇ"), "")
        self.assertEqual(M.objeto_do_resumo("6ª MEDIÇÃO PROVISÓRIA - CONTRATO 008/2026 - CONSTRUTORA SCHIMIDT LTDA"), "")

    def test_objeto_explicito(self):
        t = "13ª MP - Contrato N.º 099/2024 - Objeto: Elaboração de Projetos Básico e Executivo e Execução de Obras de Macrodrenagem"
        self.assertTrue(M.objeto_do_resumo(t).startswith("Elaboração de Projetos Básico"))


class ItensDoDetalhe(unittest.TestCase):
    def test_enxuga_remove_zerados_e_junta_pequenos(self):
        itens = [{"tipo": "inv", "titulo": "A", "pago": 0.0, "a_liberar": 0.0}, {"tipo": "inv", "titulo": "B", "pago": 10.0, "a_liberar": 5.0},
                 {"tipo": "inv", "titulo": "C", "pago": 0.0, "a_liberar": 2.5}, {"tipo": "inv", "titulo": "D", "pago": 500000.0, "a_liberar": 0.0},
                 {"tipo": "conv", "titulo": "E", "situacao": "Vigente", "pactuado": 100.0, "pago": 0.0, "a_liberar": None},
                 {"tipo": "conv", "titulo": "F", "situacao": "Vigência encerrada", "pactuado": None, "pago": 0.0, "a_liberar": None}]
        r = M.enxuga_itens(itens)
        self.assertEqual({i["titulo"] for i in r if i["tipo"] == "conv"}, {"E"})
        self.assertEqual(len([i for i in r if i["tipo"] == "inv"]), 2)
        self.assertAlmostEqual(sum(i["pago"] for i in r if i["tipo"] == "inv"), 500010.0)
        self.assertAlmostEqual(sum(i["a_liberar"] for i in r if i["tipo"] == "inv"), 7.5)

    def test_processos_citados_um_a_um(self):
        self.assertEqual(M._rotulo_processos(["2026-B", "2026-A"]), "processos e-Docs 2026-A, 2026-B")
        self.assertEqual(M._rotulo_processos(["2026-A"]), "processo e-Docs 2026-A")
        self.assertIn("e outros 4", M._rotulo_processos([f"2026-{c}" for c in "ABCDEFGH"]))

    def test_aspas_perdidas_e_sufixo_do_cadastro(self):
        self.assertEqual(M.limpa_objeto("Realização do ?Festival Guarapari de Inverno 2026?. Data do Registro: 10/05/2026"), "Realização do “Festival Guarapari de Inverno 2026”")
        self.assertEqual(M.limpa_objeto("Realização do Projeto ?Carnaval Cultural de Mimoso do Sul 2026. Data d"), "Realização do Projeto Carnaval Cultural de Mimoso do Sul 2026")


R = carrega("relatorio")


class Formatacao(unittest.TestCase):
    def test_milhoes(self):
        self.assertEqual(R.mi(2461709636.0), "2.461,71")
        self.assertEqual(R.mi(0.0), "0,00")
        self.assertEqual(R.mi(3000.0), "<0,01")
        self.assertEqual(R.mi(None), "n/d")

    def test_data_curta(self):
        self.assertEqual(R.dt("2026-07-02"), "02/07/26")
        self.assertEqual(R.dt(None), "n/d")


class FechamentoFinal(unittest.TestCase):
    def test_historico_do_pagamento(self):
        self.assertEqual(M.titulo_do_historico("32ª Medição (01 a 30/05/2026) - Contrato 74/2023 - SESA ? Remanescente Construção Hospital Cariacica - 2ª fase ? CDG - NF 2069"),
                         "Remanescente Construção Hospital Cariacica - 2ª fase – CDG")
        self.assertEqual(M.titulo_do_historico("11ª Medição Provisória - Contrato nº 089.2024 - Contek Engenharia S/A - NF 35"), "")
        self.assertEqual(M.titulo_do_historico("PAGAMENTO DAS NOTAS FISCAIS 2873, 2886"), "")

    def test_codigo_solto_antes_da_medicao(self):
        self.assertEqual(M.objeto_do_resumo("S5P7C - 45ª Medição Provisória - Contrato 021/2022 - Consórcio Contek - Trena, Nf 12"), "")
        self.assertEqual(M.objeto_do_resumo("Obras de pavimentação da rodovia ES-230 - NF 35"), "Obras de pavimentação da rodovia ES-230")

    def test_duplicados_de_cadastro(self):
        import pandas as pd
        cv = pd.DataFrame({"municipio": ["Anchieta", "Anchieta", "Guarapari"], "numProcessoEstadual": ["2025006056234"] * 2 + ["999"], "pactuado": [79959.81, 79959.81, 79959.81],
                           "pago_acum": [0.0, 79959.81, 0.0], "pago_ano": [0.0, 0.0, 0.0], "situacao": ["Vigente"] * 3, "inicio": pd.to_datetime(["2025-12-26", "2025-12-16", "2025-12-01"])}, index=[1, 2, 3])
        r = M.tira_duplicados(cv)
        self.assertEqual(sorted(r.index), [2, 3])

    def test_a_liberar_depois_do_ano(self):
        itens = [{"tipo": "conv", "situacao": "Vigente", "fim": "2028-02-28", "a_liberar": 100.0}, {"tipo": "conv", "situacao": "Vigente", "fim": "2026-12-31", "a_liberar": 50.0},
                 {"tipo": "aux", "situacao": "Vigência encerrada", "fim": "2029-01-01", "a_liberar": 7.0}, {"tipo": "inv", "fim": None, "a_liberar": 9.0}]
        self.assertEqual(R.libera_apos(itens, ("conv", "aux"), 2026), 100.0)


    def test_cortes_do_mapa_em_quantis(self):
        c = R._cortes([float(i) for i in range(1, 101)])
        self.assertEqual(len(c), 4)
        self.assertTrue(all(c[i] < c[i + 1] for i in range(3)))


    def test_prefixos_de_empenho_no_historico(self):
        self.assertEqual(M.titulo_do_historico("Empenho para Cobrir Despesa com Obra de Reforma e Ampliação da Escola, Localizada no Município de Guaçuí"),
                         "Obra de Reforma e Ampliação da Escola, Localizada no Município de Guaçuí")
        self.assertTrue(M.texto_de_pagamento("Liquidação da Nfs-e Nº 61 (Peça #48), Ateste"))
        self.assertFalse(M.texto_de_pagamento("Reforma e Ampliação da Escola Estadual"))


    def test_corte_em_palavra_e_siglas(self):
        self.assertEqual(M.corta("Obras de pavimentação da rodovia estadual no trecho", 30), "Obras de pavimentação da…")
        self.assertEqual(M.corta("curto", 30), "curto")
        self.assertEqual(M.titulo("CONTEK ENGENHARIA S/A"), "Contek Engenharia S/A")
        self.assertEqual(M.titulo("BARRAGEM DE FUNDÃO - MARIANA/MG"), "Barragem de Fundão - Mariana/MG")


    def test_imposto_retido_nao_vira_titulo(self):
        self.assertTrue(M.texto_de_pagamento("Despesa Iss/Dam Relativa a"))
        self.assertTrue(M.texto_de_pagamento("Despesa Irrf/Dua Relativa a"))
        self.assertEqual(M.limpa_objeto("Implantação do Corredor Metropolitano Sul - CMS. | Vigência: 22/05/2025 a 22/11/2027. | Valor Global"), "Implantação do Corredor Metropolitano Sul - CMS")


    def test_radar_2027_compara_loa_inicial_com_ploa(self):
        import pandas as pd
        o = pd.DataFrame({"UnidadeOrcamentaria": ["42101", "42101"], "CodigoAcao": ["2014", "2014"], "CodigoModalidade": ["42", "42"], "CodigoGrupoDespesa": ["3", "3"], "Acao": ["COOPERAÇÃO ESTADO/MUNICÍPIOS NA IMPLEMENTAÇÃO DE POLÍTICAS DE EDUCAÇÃO"] * 2,
                          "NomeUnidadeOrcamentaria": ["FUNDO X"] * 2, "UnidadeGestora": ["FUNDO X"] * 2, "DotacaoInicial": [60e6, 15e6], "DespesaPaga": [100e6, 30e6], "Emenda": ["", ""]})
        r = M.radar_2027(o)
        self.assertEqual(r["total_transferencias"]["loa_2026"], 75e6)
        self.assertAlmostEqual(r["linhas"][0]["loa_2026"], 75e6)
        self.assertTrue(r["linhas"][0]["ploa_2027"] > 0)


if __name__ == "__main__":
    unittest.main()
