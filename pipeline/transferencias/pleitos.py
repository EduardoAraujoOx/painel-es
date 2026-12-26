#!/usr/bin/env python3
"""Conteúdo dos três pleitos de Vitória ao Estado (anexo A do relatório de oportunidades e minutas em Word).

Os números vêm dos JSONs do levantamento (oportunidades, recursos próprios e radar da PLOA 2027 no índice); os textos ficam aqui para que o PDF e o
documento em Word usem a mesma redação. Requer só a biblioteca padrão. Os campos entre colchetes nas minutas são informações que só a Prefeitura tem.
"""
import json
import os

PRAZO_MESES = 18
VALORES = {"orla": 37, "vias": 41, "fundo": 20}                # milhões de reais; devem coincidir com o cardápio do relatório (teste em test_pleitos.py)


def num(v, casas=0):
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def mi(v, casas=1):
    return "R$ " + num(v / 1e6, casas) + " milhões"


def val(v, casas=1):
    """Milhões acima de R$ 1 milhão e milhares abaixo."""
    if abs(v) >= 1e6:
        return "R$ " + num(v / 1e6, casas) + " milhões"
    return "R$ " + num(v / 1e3, casas) + " mil"


def reais(v):
    return "R$ " + num(v, 2)


def radar(pasta_dados):
    """Linhas do radar da PLOA 2027 que interessam aos pleitos: o programa de obras urbanas da SEDURB e o Fundo Cidades."""
    ix = json.load(open(os.path.join(pasta_dados, "index.json"), encoding="utf-8"))["estado"]["radar_2027"]["linhas"]
    sedurb = next(x for x in ix if x["tipo"] == "C" and "Urbanização de Espaços Públicos" in x["acao"])
    fundo = next(x for x in ix if x["tipo"] == "C" and "Desenvolvimento Municipal" in x["unidade"])
    return sedurb, fundo


def monta(d, rp, pasta_dados, valores):
    """valores: dict com os três valores do cardápio, em milhões de reais (orla, vias, fundo)."""
    a = d["alvo"]
    v_orla, v_vias, v_fundo = valores["orla"], valores["vias"], valores["fundo"]
    tot = v_orla + v_vias + v_fundo
    sedurb, fundo = radar(pasta_dados)
    F = rp["frentes"]
    livre = lambda k: F[k]["livre_empenhada_2026"]                                              # noqa: E731
    tres = livre("vias") + livre("drenagem") + livre("orla")
    central = d["cenarios"]["fluxo"][1]["pedido"]
    anos = PRAZO_MESES / 12
    L = {x["chave"]: x for x in d["lentes"]}
    pc, med = L["pc_6"]["valor"], L["pc_6"]["mediana"]
    fc = d["fundo_cidades"]
    assert fc["posicao_menor"] == 3, "os textos dizem terceira menor posição; reescreva se o ranking mudar"
    pares = [fc["pares"][k]["total"] for k in ("Serra", "Vila Velha", "Cariacica")]
    media_pares = sum(pares) / len(pares) / 5
    sub = {x["subtema"]: x for x in d["por_subtema"]}
    orla = sub["Orla, praças e urbanização"]
    dp = d["precedentes"]["drenagem_pavimentacao"]["resumo"]
    parte27 = 0.6                                                                                # hipótese de desembolso: 60% em 2027 e 40% no primeiro semestre de 2028
    sedurb_27 = (v_orla + v_vias) * parte27 * 1e6
    P = {
        "alvo": a, "total": tot, "parcela_do_central": tot * 1e6 / central, "por_ano": tot / anos, "parcela_das_tres_frentes": tot / anos * 1e6 / tres,
        "sedurb": sedurb, "fundo": fundo, "sedurb_2027_pedido": sedurb_27, "sedurb_parcela_da_ploa": sedurb_27 / sedurb["ploa_2027"],
        "fundo_parcela_da_ploa": v_fundo * 1e6 / fundo["ploa_2027"], "parte_2027": parte27,
        "media_pares_ano": media_pares, "pc": pc, "mediana_pc": med, "populacao": d["populacao"],
    }
    pp = [
        {
            "id": "orla", "n": 1, "valor": v_orla, "curto": "Orla, etapa ainda não contratada",
            "titulo": "Pleito 1. Requalificação de um trecho da orla, em etapa ainda não contratada",
            "instrumento": "Convênio de transferência voluntária da SEDURB, por proposta de plano de trabalho no SIGA (Decreto 2.737-R/2011 e Norma SCV 007)",
            "destinatario": "Secretaria de Estado de Saneamento, Habitação e Desenvolvimento Urbano (SEDURB), programa de apoio à infraestrutura e urbanização de espaços públicos",
            "objeto": "Pavimentação, drenagem, urbanismo e mobilidade ativa em [TRECHO DA ORLA], escolhido entre os trechos planejados que ainda não têm ordem de serviço (Canal de Camburi, segunda etapa; orlas de Santo Antônio, Mangue Seco e Resistência; Beira-Mar)",
            "valor_txt": reais(v_orla * 1e6),
            "desembolso": f"{mi(v_orla * parte27 * 1e6)} em 2027 e {mi(v_orla * (1 - parte27) * 1e6)} no primeiro semestre de 2028, a validar com o cronograma físico do projeto",
            "ancora": f"Vila Velha firmou com a SEDURB convênios de orla de {mi(37118130.05)} (trecho 1, 2024) e {mi(35700856.76)} (trecho 2A, 2026). O pedido fica no mesmo patamar e abaixo do maior convênio de orla, pavimentação e urbanização já assinado, de {mi(orla['maximo'])}.",
            "contrapartida": "A definir com a SEDURB. O decreto admite contrapartida em bens e serviços economicamente mensuráveis (art. 14), o que preserva o caixa municipal.",
            "efeito_caixa": f"{mi(v_orla * 1e6 / anos)} por ano, contra {mi(livre('orla'))} de recurso próprio livre e {mi(F['orla']['credito_empenhada_2026'])} de crédito aplicados na orla em 2026. O pedido substitui o caixa e reduz a necessidade de crédito.",
            "fundamentacao": (f"A orla é a frente com o precedente mais direto. A SEDURB já financiou em Vila Velha dois trechos de orla com pavimentação, drenagem, urbanismo e ciclovia, de {mi(37118130.05)} e {mi(35700856.76)}, e o pedido de {a} é do mesmo porte. "
                              f"A capital recebeu {num(pc)} reais por habitante em transferências voluntárias de 2021 a 2026, o último valor entre os 78 municípios, e a mediana é de {num(med)} reais. "
                              f"A Prefeitura aplicou {mi(livre('orla'))} de recurso próprio e {mi(F['orla']['credito_empenhada_2026'])} de crédito na orla em 2026, e o convênio assume a etapa seguinte. "
                              "O trecho não pode ter contrato assinado, porque o Estado financia execução futura, e a obra precisa estar em andamento antes da vedação eleitoral de 2028."),
            "pedido": (f"O Município de {a} solicita à Secretaria de Estado de Saneamento, Habitação e Desenvolvimento Urbano a celebração de convênio no valor de {reais(v_orla * 1e6)}. O objeto é a requalificação de [TRECHO DA ORLA], com pavimentação, drenagem, urbanismo e mobilidade ativa, em etapa ainda não contratada. "
                       f"De 2021 a 2026, o Município recebeu do Estado {num(pc)} reais por habitante em transferências voluntárias, o último valor entre os 78 municípios, contra mediana de {num(med)} reais. "
                       f"O Estado celebrou com Vila Velha convênios de {mi(37118130.05)} e {mi(35700856.76)} para obras de orla da mesma natureza, e o valor pleiteado está no mesmo patamar. "
                       "O Município se compromete a iniciar a obra até [DATA DE INÍCIO], antes da vedação eleitoral de 1º de julho de 2028, e a oferecer a contrapartida que o programa exigir."),
            "docs": "Projeto básico ou executivo do trecho e planilha orçamentária (art. 15 do decreto); licença ambiental prévia, se exigida (art. 20, IV); certidões do CRCC; Termo de Abertura de Conta; Checklist de Envio de Propostas assinado.",
            "pend": "Escolher o trecho, confirmar que não há ordem de serviço emitida, informar o estágio do projeto e do licenciamento e a data provável de início.",
        },
        {
            "id": "vias", "n": 2, "valor": v_vias, "curto": "Pavimentação e drenagem de bairros, em quatro lotes",
            "titulo": "Pleito 2. Pavimentação e drenagem de bairros, em quatro lotes",
            "instrumento": "Quatro convênios de transferência voluntária da SEDURB, no mesmo programa do pleito 1, por quatro propostas de plano de trabalho no SIGA",
            "destinatario": "Secretaria de Estado de Saneamento, Habitação e Desenvolvimento Urbano (SEDURB), mesmo programa do pleito 1",
            "objeto": "Pavimentação, drenagem de ruas e calçadas em [LOTES E BAIRROS], em quatro lotes com projeto executivo pronto e ordem de serviço ainda não emitida, escolhidos na ação de qualificação urbana e sistema viário",
            "valor_txt": f"{reais(v_vias * 1e6)}, em quatro convênios de {reais(v_vias * 1e6 / 4)}",
            "desembolso": f"{mi(v_vias * parte27 * 1e6)} em 2027 e {mi(v_vias * (1 - parte27) * 1e6)} no primeiro semestre de 2028, escalonados por lote",
            "ancora": f"{dp['n']} convênios de pavimentação com drenagem, em {dp['municipios']} municípios, têm mediana de {mi(dp['mediana'])} e terceiro quartil de {mi(dp['p75'])}. Cada lote de {mi(v_vias * 1e6 / 4, 2)} fica entre os dois e mantém o pedido na escala que o Estado já executa.",
            "contrapartida": "A definir com a SEDURB, como no pleito 1.",
            "efeito_caixa": f"{mi(v_vias * 1e6 / anos)} por ano, ou {num(v_vias * 1e6 / anos / livre('vias') * 100)}% dos {mi(livre('vias'))} de recurso próprio livre que a Prefeitura aplicou em qualificação urbana e sistema viário em 2026.",
            "fundamentacao": (f"O Estado já firmou {dp['n']} convênios que combinam pavimentação e drenagem, um em cada um de {dp['municipios']} municípios, com mediana de {mi(dp['mediana'])}. "
                              f"Quatro lotes de {mi(v_vias * 1e6 / 4, 2)} ficam abaixo do terceiro quartil de {mi(dp['p75'])} e permitem ao Estado liberar os lotes conforme a execução. "
                              f"A Prefeitura aplicou {mi(livre('vias'))} de recurso próprio livre nessa frente em 2026, e o pedido corresponde a {num(v_vias * 1e6 / anos / livre('vias') * 100)}% desse gasto anual. "
                              "A escolha de lotes com projeto pronto reduz o risco de atraso e de perda da janela anterior à vedação eleitoral. Os lotes podem ser reduzidos ou reordenados sem desfigurar o pleito, o que dá ao Estado margem de ajuste."),
            "pedido": (f"O Município de {a} solicita à Secretaria de Estado de Saneamento, Habitação e Desenvolvimento Urbano a celebração de quatro convênios, de {reais(v_vias * 1e6 / 4)} cada, no total de {reais(v_vias * 1e6)}. O objeto é a pavimentação e a drenagem de vias em [LOTES E BAIRROS], com projeto executivo pronto e obra ainda não contratada. "
                       f"O Estado já firmou {dp['n']} convênios de drenagem e pavimentação com municípios, de mediana {mi(dp['mediana'])}, e os lotes pleiteados ficam abaixo do terceiro quartil de {mi(dp['p75'])}. "
                       f"O Município recebeu {num(pc)} reais por habitante em transferências voluntárias de 2021 a 2026, o último valor entre os 78, contra mediana de {num(med)} reais. "
                       "Cada lote terá início de obra até [DATA DE INÍCIO], e o Município oferecerá a contrapartida exigida pelo programa."),
            "docs": "Projeto executivo e planilha orçamentária de cada lote; certidões do CRCC; Termo de Abertura de Conta de cada convênio; Checklist de Envio de Propostas assinado.",
            "pend": "Escolher os quatro lotes entre os que têm projeto executivo e ainda não têm ordem de serviço, e confirmar que não coincidem com obras já pagas com o caixa próprio.",
        },
        {
            "id": "fundo", "n": 3, "valor": v_fundo, "curto": "Fundo Cidades, macrodrenagem",
            "titulo": "Pleito 3. Fundo Cidades: plano de aplicação para macrodrenagem e prevenção de alagamentos",
            "instrumento": "Pleito ao Fundo Estadual de Apoio ao Desenvolvimento Municipal (Fundo Cidades), com plano de aplicação e repasse fundo a fundo, sem convênio (LC 712/2013, decreto e portaria da edição)",
            "destinatario": "Secretaria de Estado do Governo (SEG), na abertura da edição de 2027",
            "objeto": "Etapa de macrodrenagem ou de requalificação de estações de bombeamento, em [ETAPA DA MACRODRENAGEM], ainda não contratada, em área de alagamento recorrente",
            "valor_txt": reais(v_fundo * 1e6),
            "desembolso": "Repasse na edição de 2027, em parcela ou parcelas definidas pelo decreto da edição",
            "ancora": f"Serra, Vila Velha e Cariacica receberam do fundo, de 2022 a 2026, uma média de {mi(media_pares)} por ano, e o pedido fica nesse patamar. {a} recebeu {val(fc['alvo'])} em cinco anos, a terceira menor posição por habitante entre 78.",
            "contrapartida": "Não há notícia de contrapartida nas fontes lidas. A Prefeitura deve conferir o decreto da edição.",
            "efeito_caixa": f"{mi(v_fundo * 1e6 / anos)} por ano, ou {num(v_fundo * 1e6 / anos / livre('drenagem') * 100)}% dos {mi(livre('drenagem'))} de recurso próprio livre que a Prefeitura aplicou em drenagem em 2026.",
            "fundamentacao": (f"O Fundo Cidades de 2026 financia prevenção e mitigação de áreas de risco, controle de recursos hídricos e infraestrutura urbana, e a macrodrenagem se encaixa nesses objetos. "
                              f"A capital recebeu {val(fc['alvo'])} do fundo em cinco anos, enquanto o fundo pagou R$ {num(fc['total'] / 1e9, 2)} bilhão a 76 municípios, e a posição de {a} é a terceira menor por habitante entre 78. "
                              "Os critérios divulgados incluem alcance regional, áreas de risco, segurança hídrica e pessoas beneficiadas, em que a drenagem da capital se destaca. A receita per capita e o Índice Firjan de Desenvolvimento Municipal pesam contra, e o plano deve responder a isso com os dados de risco. "
                              "O fundo condiciona o repasse à comprovação dos recursos recebidos em 2022, 2023 e 2025, e a Prefeitura deve conferir essa regularidade antes do protocolo."),
            "pedido": (f"O Município de {a} apresenta à Secretaria de Estado do Governo, no âmbito do Fundo Cidades, plano de aplicação de {reais(v_fundo * 1e6)}. O plano financia [ETAPA DA MACRODRENAGEM], medida de prevenção de alagamentos em área densamente povoada, com alcance sobre a Região Metropolitana. "
                       f"De 2022 a 2026, o Município recebeu do fundo {val(fc['alvo'])}, a terceira menor posição por habitante entre os 78, enquanto Serra, Vila Velha e Cariacica receberam em média {mi(media_pares)} por ano. "
                       f"O valor pleiteado fica próximo dessa média e atende ao critério de pessoas beneficiadas, pois a obra protege parte da população de {num(d['populacao'])} habitantes. "
                       "O Município comprova a aplicação dos recursos recebidos em 2022, 2023 e 2025 e se compromete a iniciar a obra no prazo fixado para a edição."),
            "docs": "Plano de aplicação e justificativa técnica sobre a importância da obra; projeto; documentação exigida pelo decreto e pela portaria da edição de 2027; prova de aplicação dos recursos de 2022, 2023 e 2025; fundo municipal e conselho gestor, se a exigência de 2022 continuar.",
            "pend": "Esperar a abertura da edição de 2027 e ler o decreto e a portaria, escolher a etapa de macrodrenagem, conferir a prestação de contas dos repasses anteriores e a existência de fundo municipal com conselho.",
        },
    ]
    P["pleitos"] = pp
    P["pendencias"] = ["[TRECHO DA ORLA]", "[LOTES E BAIRROS]", "[ETAPA DA MACRODRENAGEM]", "[DATA DE INÍCIO]"]
    return P


def todos_os_textos(P):
    """Todo o texto gerado, para os testes de estilo."""
    t = []
    for p in P["pleitos"]:
        t += [p["fundamentacao"], p["pedido"], p["ancora"], p["efeito_caixa"], p["desembolso"], p["objeto"]]
    return t


def oficio_governador(P, d):
    """Parágrafos do ofício de encaminhamento ao Governador, que apresenta os três pleitos e pede a suplementação das dotações."""
    a, pp, sd, fu = P["alvo"], P["pleitos"], P["sedurb"], P["fundo"]
    fc = d["fundo_cidades"]
    return [
        f"O Município de {a} encaminha a Vossa Excelência três pleitos de apoio financeiro, que somam R$ {num(P['total'], 1)} milhões, para obras em etapas ainda não contratadas e com início previsto antes da vedação eleitoral de 1º de julho de 2028.",
        f"De 2021 a 2026, {a} recebeu do Estado {num(P['pc'])} reais por habitante em transferências voluntárias, o último valor entre os 78 municípios, contra mediana de {num(P['mediana_pc'])} reais. "
        f"No Fundo Cidades, a capital recebeu {val(fc['alvo'])} em cinco anos, enquanto Serra, Vila Velha e Cariacica receberam em média {mi(P['media_pares_ano'])} por ano.",
        f"O primeiro pleito, de R$ {num(pp[0]['valor'], 1)} milhões, é um convênio com a Secretaria de Estado de Saneamento, Habitação e Desenvolvimento Urbano para uma etapa de requalificação da orla. "
        f"O segundo, de R$ {num(pp[1]['valor'], 1)} milhões, reúne quatro convênios da mesma Secretaria para pavimentação e drenagem de bairros. "
        f"O terceiro, de R$ {num(pp[2]['valor'], 1)} milhões, é um plano de aplicação ao Fundo Cidades para macrodrenagem.",
        f"A proposta orçamentária de 2027 reserva {mi(sd['ploa_2027'])} ao programa de obras urbanas da Secretaria e {mi(fu['ploa_2027'])} ao Fundo Cidades. "
        "O Município solicita que Vossa Excelência examine a suplementação dessas dotações, como ocorreu em 2026, para comportar os pleitos, e que determine a prioridade da sua análise.",
        "Os pleitos financiam etapas que o Município hoje custearia com recursos próprios e liberam o caixa municipal para outras prioridades, sem criar obra nova. "
        "O Município coloca à disposição do Governo do Estado os projetos e o cronograma de cada obra.",
    ]


def oficio_secretaria(p, P):
    """Parágrafos de abertura e fecho do ofício de cada pleito, em torno do texto do pedido."""
    abre = "Cumprimentando Vossa Excelência, o Município de Vitória apresenta o pleito descrito a seguir, que acompanha o ofício enviado ao Excelentíssimo Senhor Governador do Estado."
    if p["id"] == "fundo":
        fecho = ("Os documentos exigidos pelo decreto e pela portaria da edição de 2027 seguem anexos. O Município solicita a análise técnica do plano de aplicação e o parecer da Comissão de Apoio do Fundo Cidades, "
                 "e se coloca à disposição para prestar os esclarecimentos que a Secretaria julgar necessários.")
    else:
        fecho = ("A proposta de plano de trabalho foi cadastrada no SIGA, e os documentos do Checklist de Envio de Propostas seguem anexos. O Município solicita a inclusão do pleito no programa de trabalho de 2027, "
                 "a suplementação da dotação do programa se ela for insuficiente e a análise da proposta no menor prazo possível, em razão da vedação eleitoral de 1º de julho de 2028.")
    return abre, p["pedido"], fecho
