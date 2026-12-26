#!/usr/bin/env python3
"""Exporta o pacote de dados do relatório de oportunidades (data/transferencias/oportunidades-<slug>.json) em CSV simples,
para revisão por pessoa ou por outra ferramenta de IA. Não recalcula nada: só reorganiza o JSON gerado por oportunidades.py.

Uso: python3 -I pipeline/transferencias/exportar_revisao.py [Município] [pasta_de_saida]
Saída padrão: relatorios/transferencias/oportunidades/dados-<slug>/ (pasta fora do git)."""
import csv
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, "..", ".."))
sys.path.insert(0, AQUI)
from oportunidades import slug  # noqa: E402


def grava(pasta, nome, cabecalho, linhas):
    with open(os.path.join(pasta, nome), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cabecalho)
        for l in linhas:
            w.writerow([round(x, 4) if isinstance(x, float) else x for x in l])
    return nome, len(linhas)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    alvo = args[0] if args else "Vitória"
    origem = os.path.join(RAIZ, "data", "transferencias", f"oportunidades-{slug(alvo)}.json")
    pasta = args[1] if len(args) > 1 else os.path.join(RAIZ, "relatorios", "transferencias", "oportunidades", f"dados-{slug(alvo)}")
    d = json.load(open(origem, encoding="utf-8"))
    os.makedirs(pasta, exist_ok=True)
    feitos = []
    feitos.append(grava(pasta, "01-ranking-78-municipios.csv",
                        ["posicao_do_menor", "municipio", "microrregiao", "populacao_media_2019_2026", "convenios_e_auxilios_pagos_2021_2026_reais", "repasses_sem_convenio_discricionarios_2021_2026_reais",
                         "total_voluntario_2021_2026_reais", "reais_por_habitante_2021_2026", "reais_por_habitante_2026", "rcl_por_habitante_reais"],
                        [[i + 1, r["nome"], r["micro"], r["pop"], r["conv"], r["rep"], r["total"], r["pc"], r["pc_26"], r["rcl_pc"]] for i, r in enumerate(d["ranking"])]))
    feitos.append(grava(pasta, "02-serie-anual.csv",
                        ["ano", "estado_total_pago_reais", "alvo_total_pago_reais", "alvo_convenios_reais", "alvo_repasses_discricionarios_reais", "alvo_reais_por_habitante", "mediana_78_reais_por_habitante",
                         "media_dos_outros_reais_por_habitante", "participacao_do_alvo_no_total", "posicao_do_alvo_1_e_o_menor", "alvo_repasses_regulares_fora_do_total_reais"],
                        [[s["ano"], s["estado"], s["alvo"], s["conv"], s["rep"], s["pc_alvo"], s["pc_mediana"], s["pc_media_outros"], s["participacao_alvo"], s["posicao_alvo"], s["reg_alvo"]] for s in d["serie"]]))
    feitos.append(grava(pasta, "03-lentes-posicao.csv", ["chave", "medida", "valor_do_alvo", "mediana_dos_78", "posicao_1_e_o_menor", "de", "formato", "nota"],
                        [[x["chave"], x["titulo"], x["valor"], x["mediana"], x["posicao"], x["de"], x["formato"], x.get("nota", "")] for x in d["lentes"]]))
    feitos.append(grava(pasta, "04-cenarios-estoque-2021-2026.csv", ["chave", "referencia", "reais_por_habitante_da_referencia", "devido_ao_alvo_reais"],
                        [[x["chave"], x["titulo"], x["pc"], x["devido"]] for x in d["cenarios"]["estoque"]]))
    feitos.append(grava(pasta, "05-cenarios-fluxo-18-meses.csv", ["chave", "proposta", "reais_por_habitante_por_ano", "pedido_em_18_meses_reais", "parcela_do_fluxo_do_estado"],
                        [[x["chave"], x["titulo"], x["pc_ano"], x["pedido"], x["sobre_fluxo_estado"]] for x in d["cenarios"]["fluxo"]]))
    feitos.append(grava(pasta, "06-pares-comparaveis.csv", ["municipio", "populacao", "2021", "2022", "2023", "2024", "2025", "2026", "reais_por_habitante_2021_2026"],
                        [[n, v["pop"]] + list(v["anos"]) + [v["pc"]] for n, v in d["pares"].items()]))
    cab = ["chave", "tipo_ou_concedente", "convenios", "municipios", "pactuado_reais", "mediana_reais", "p25_reais", "p75_reais", "maximo_reais", "vigencia_mediana_meses", "iniciados_ha_mais_de_18_meses", "parte_paga_mediana", "parte_com_90pct_pagos", "convenios_do_alvo"]
    feitos.append(grava(pasta, "07-precedentes-por-concedente.csv", cab,
                        [[x["sigla"], x["tema"], x["n"], x["municipios"], x["pactuado"], x["mediana"], x["p25"], x["p75"], x["maximo"], x["meses_vigencia"], x["n_antigos"], x["pct_pago_mediano"], x["pct_90"], x["alvo"]] for x in d["por_concedente"]]))
    feitos.append(grava(pasta, "08-precedentes-sedurb-por-tipo-de-obra.csv", cab[:-1],
                        [[x["subtema"], x["subtema"], x["n"], x["municipios"], x["pactuado"], x["mediana"], x["p25"], x["p75"], x["maximo"], x["meses_vigencia"], x["n_antigos"], x["pct_pago_mediano"], x["pct_90"]] for x in d["por_subtema"]]))
    cabm = ["cod", "municipio", "ano", "concedente", "pactuado_reais", "pago_reais", "situacao", "inicio", "fim", "objeto"]
    feitos.append(grava(pasta, "09-maiores-convenios.csv", cabm, [[x["cod"], x["municipio"], x["ano"], x["concedente"], x["valor"], x["pago"], x["situacao"], x["inicio"], x["fim"], x["objeto"]] for x in d["maiores"]]))
    feitos.append(grava(pasta, "10-convenios-do-alvo.csv", cabm, [[x["cod"], x["municipio"], x["ano"], x["concedente"], x["valor"], x["pago"], x["situacao"], x["inicio"], x["fim"], x["objeto"]] for x in d["convenios_do_alvo"]]))
    feitos.append(grava(pasta, "11-programas-de-repasse-sem-convenio-2024-2026.csv", ["unidade_gestora", "acao", "pago_reais", "municipios", "alvo_reais"], [[x["ug"], x["acao"], x["pago"], x["municipios"], x["alvo"]] for x in d["programas_rep"]]))
    feitos.append(grava(pasta, "12-investimento-direto-localizado-2024-2026.csv", ["unidade_gestora", "acao", "pago_reais", "municipios", "alvo_reais"], [[x["ug"], x["acao"], x["pago"], x["municipios"], x["alvo"]] for x in d["investimento_direto"]]))
    fc = d["fundo_cidades"]
    feitos.append(grava(pasta, "13-fundo-cidades.csv", ["item", "valor"],
                        [["total_2022_2026_reais", fc["total"]], ["municipios_atendidos", fc["municipios"]], ["alvo_reais", fc["alvo"]], ["alvo_reais_por_habitante", fc["alvo_pc"]], ["mediana_reais_por_habitante", fc["mediana_pc"]],
                         ["posicao_do_alvo_1_e_o_menor", fc["posicao_menor"]]] + [[f"total_{a}_reais", v] for a, v in fc["por_ano"].items()] + [[f"pares_{n}_reais", v["total"]] for n, v in fc["pares"].items()]
                        + [["sem_recurso", ", ".join(fc["sem_recurso"])]]))
    linhas = []
    for tema, p in d["precedentes"].items():
        for e in p.get("exemplos", []):
            linhas.append([tema, "convenio" if "municipio" in e else "entidade privada (termo de fomento ou cooperacao)", e.get("municipio", e.get("convenente", "")), e["ano"], e["concedente"], e["valor"],
                           e.get("pago", ""), e.get("situacao", "emenda parlamentar" if e.get("emenda") else ""), e["objeto"]])
        for e in p.get("repasses", []):
            linhas.append([tema, "repasse sem convenio", e["municipio"], e["ano"], e.get("ug", ""), e["valor"], "", "", e.get("acao", "") + " | " + e.get("historico", "")])
    feitos.append(grava(pasta, "14-exemplos-do-cardapio.csv", ["frente", "instrumento", "municipio", "ano", "concedente_ou_unidade", "valor_reais", "pago_reais", "situacao", "objeto_ou_historico"], linhas))
    feitos.append(grava(pasta, "15-cobertura-da-localizacao-no-orcamento.csv", ["ano", "parcela_do_investimento_com_municipio"], [[a, v] for a, v in d["cobertura_localizacao"].items()]))
    rp_origem = os.path.join(RAIZ, "data", "transferencias", f"recursos-proprios-{slug(alvo)}.json")
    if os.path.exists(rp_origem):                                   # substituição de fonte (recursos_proprios_vitoria.py)
        rp = json.load(open(rp_origem, encoding="utf-8"))
        grupos = ("livre", "vinculado_mde_saude", "credito", "transferencias_e_outros")
        feitos.append(grava(pasta, "16-investimento-por-origem-do-recurso.csv", ["ano", "meses_no_ano", "origem", "empenhada_reais", "paga_reais"],
                            [[a, v["meses"], g, v["investimento_por_fonte"].get(g, {}).get("empenhada", 0), v["investimento_por_fonte"].get(g, {}).get("paga", 0)] for a, v in rp["por_ano"].items() for g in grupos]))
        feitos.append(grava(pasta, "17-frentes-candidatas-a-substituicao-de-fonte.csv", ["frente", "origem", "empenhada_2025", "paga_2025", "empenhada_2026", "paga_2026"],
                            [[f["titulo"], g, f[f"{g}_empenhada_2025"], f[f"{g}_paga_2025"], f[f"{g}_empenhada_2026"], f[f"{g}_paga_2026"]] for f in rp["frentes"].values() for g in grupos]))
        cab = ["programa", "acao", "codigo_acao", "unidade", "funcao"] + [f"{g}_empenhada_{a}" for a in (2025, 2026) for g in ("livre", "vinculado_mde_saude", "credito")] + ["dotacao_2026"]
        feitos.append(grava(pasta, "18-acoes-de-investimento-com-recurso-proprio.csv", cab, [[x[c] for c in cab] for x in rp["ranking"]]))
        with open(os.path.join(pasta, f"recursos-proprios-{slug(alvo)}.json"), "w", encoding="utf-8") as f:
            json.dump(rp, f, ensure_ascii=False, indent=1)
        import pleitos as PL                                          # noqa: E402  (anexo A: três pleitos)
        P = PL.monta(d, rp, os.path.join(RAIZ, "data", "transferencias"), PL.VALORES)
        campos = ("instrumento", "destinatario", "objeto", "valor_txt", "desembolso", "ancora", "efeito_caixa", "contrapartida", "docs", "pend", "fundamentacao", "pedido")
        feitos.append(grava(pasta, "19-pleitos-formalizados.csv", ["pleito", "valor_milhoes"] + list(campos), [[x["titulo"], x["valor"]] + [x[c] for c in campos] for x in P["pleitos"]]))
    with open(os.path.join(pasta, "oportunidades-vitoria.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    for nome, n in feitos:
        print(f"{nome}: {n} linhas")
    print("pasta:", pasta)


if __name__ == "__main__":
    main()
