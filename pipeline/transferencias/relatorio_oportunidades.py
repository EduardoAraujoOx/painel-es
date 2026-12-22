#!/usr/bin/env python3
"""PDF "Oportunidades de apoio do Estado para um município" (padrão: Vitória), a partir de data/transferencias/oportunidades-<slug>.json
(gerado por oportunidades.py). Reaproveita estilos e tabelas do relatorio.py. Requer reportlab.

Uso: python3 -I pipeline/transferencias/relatorio_oportunidades.py [Município] [saida]
"""
import json
import os
import statistics
import sys

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import CondPageBreak, KeepTogether, PageBreak, Paragraph, Spacer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import relatorio as R                                     # noqa: E402
from relatorio import FONTE, NEGRITO, ST, esc, mi, tabela, tabela_abnt, valor_txt  # noqa: E402
from oportunidades import MESES_JANELA, slug              # noqa: E402

AZUL = colors.HexColor("#0B3D91")
VERM = colors.HexColor("#B3261E")
CLARO = colors.HexColor("#9DB2D6")


def num(v, casas=0):
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(v, casas=1):
    return num(v * 100, casas) + "%"


def rs(v):
    return "R$ " + num(v)


def mil(v):
    """R$ 12,4 mi para valores de milhões; R$ 340 mil abaixo disso."""
    if abs(v) >= 1e6:
        return "R$ " + num(v / 1e6, 1) + " mi"
    return "R$ " + num(v / 1e3) + " mil"


def junto(blocos):
    """Mantém o título e a tabela na mesma página; as notas seguem o fluxo."""
    return [KeepTogether(blocos[:2])] + blocos[2:]


def par(txt, estilo="obsp"):
    return Paragraph(txt, ST[estilo])


def tit(txt, nivel=1):
    return Paragraph(esc(txt), ST["indh"] if nivel == 1 else ST["subtit"])


def cel(txt, d=False):
    return Paragraph(txt, ST["celdp" if d else "celp"])


# ---------------------------------------------------------------- gráfico
def grafico_barras(ranking, alvo, largura=182 * mm, altura=62 * mm, teto=6000):
    """Uma barra por município, do que mais recebe por habitante ao que menos recebe; o município-alvo em vermelho e a mediana em linha."""
    d = Drawing(largura, altura)
    ordem = sorted(ranking, key=lambda r: -r["pc"])
    n = len(ordem)
    x0, y0, h = 30, 16, altura - 28
    w = (largura - x0 - 4) / n
    for t in (0, 2000, 4000, 6000):
        y = y0 + h * t / teto
        d.add(Line(x0, y, largura - 2, y, strokeColor=colors.HexColor("#D0D0D0"), strokeWidth=0.4))
        d.add(String(x0 - 3, y - 2.5, num(t), fontName=FONTE, fontSize=6.5, textAnchor="end", fillColor=R.CINZA))
    mediana = statistics.median(r["pc"] for r in ordem)
    for i, r in enumerate(ordem):
        v = min(r["pc"], teto)
        cor = VERM if r["nome"] == alvo else CLARO
        d.add(Rect(x0 + i * w + 0.3, y0, max(w - 0.6, 0.6), max(h * v / teto, 0.8), fillColor=cor, strokeColor=None))
        if r["pc"] > teto:
            d.add(String(x0 + i * w + w / 2, y0 + h + 2, "+", fontName=NEGRITO, fontSize=7, textAnchor="middle", fillColor=R.CINZA))
        if r["nome"] == alvo:
            d.add(Rect(x0 + i * w - 70, y0 + 15, 68, 11, fillColor=colors.white, strokeColor=None))
            d.add(String(x0 + i * w - 4, y0 + 17, f"{alvo}: R$ {num(r['pc'])}", fontName=NEGRITO, fontSize=7.5, textAnchor="end", fillColor=VERM))
    ym = y0 + h * mediana / teto
    d.add(Line(x0, ym, largura - 2, ym, strokeColor=AZUL, strokeWidth=0.8, strokeDashArray=[3, 2]))
    d.add(String(largura - 4, ym + 3, f"mediana: R$ {num(mediana)}", fontName=NEGRITO, fontSize=7.5, textAnchor="end", fillColor=AZUL))
    d.add(String(x0, 3, "78 municípios, do que mais recebe por habitante (esquerda) ao que menos recebe (direita). Barras acima de R$ 6.000 aparecem cortadas e marcadas com +.",
                 fontName=FONTE, fontSize=6.5, fillColor=R.CINZA))
    return d


# ---------------------------------------------------------------- partes
def capa(d):
    a = d["alvo"]
    return [Spacer(1, 6 * mm), Paragraph(esc(f"{a} e o apoio financeiro do Estado"), ST["capa"]),
            Paragraph(esc("Onde o município está, quanto pleitear e o que pedir ao governador, com base no que o Estado já financiou nos outros 77 municípios"), ST["capasub"]),
            Spacer(1, 2 * mm),
            Paragraph(esc(f"Posição dos dados: {R.dt_longa(d['gerado_em'])}. Exercícios de {d['janela'][0]} a {d['janela'][1]} (2026 até a posição). Elaboração própria a partir do Portal de Dados Abertos do ES (SIGEFES)."), ST["sub"]),
            Spacer(1, 4 * mm)]


def resumo(d):
    a, L, C = d["alvo"], {x["chave"]: x for x in d["lentes"]}, d["cenarios"]
    fl = {x["chave"]: x for x in C["fluxo"]}
    es = {x["chave"]: x for x in C["estoque"]}
    fc = d["fundo_cidades"]
    cd = {x["sigla"]: x for x in d["por_concedente"]}
    aracruz = next(x for x in d["ranking"] if x["nome"] == "Aracruz")
    a1, a2 = d["janela"]
    h = [Paragraph(esc("Resumo"), ST["obsh"])]
    h.append(par(f"{a} recebeu do Estado, em seis anos, uma fração do apoio que o tamanho da cidade justificaria. De {a1} a {a2} o Estado pagou {valor_txt(C['estado_6_anos'])} a prefeituras e fundos municipais "
                 f"em convênios, auxílios e repasses discricionários, o dinheiro cujo valor e destino o governo decide. A capital recebeu só {pct(C['recebido_6_anos'] / C['estado_6_anos'], 2)} do total, "
                 f"embora concentre {pct(C['pop_share'])} da população. São R$ {num(L['pc_6']['valor'])} por habitante, contra uma mediana de R$ {num(L['pc_6']['mediana'])}, o que põe o município na última posição entre os 78. "
                 f"A pergunta do relatório é quanto {a} pode pedir ao governador antes do período eleitoral de 2028 e em que áreas o Estado já financiou municípios semelhantes."))
    h.append(par(f"A última posição resiste à troca de critério. {a} fica em último lugar por habitante em seis anos, nos quatro mais recentes e em 2026 isolado. A posição se repete quando o repasse é medido contra a receita corrente líquida "
                 f"e contra o que a cidade já recebe por critério constitucional. A objeção mais provável é a de que a capital é rica, e de fato a receita por habitante está acima da mediana. "
                 f"Entre os doze municípios de maior receita por habitante, porém, a capital é a que menos recebe, e Aracruz, com receita quase idêntica, recebeu {num(aracruz['pc'] / L['pc_6']['valor'])} vezes mais por habitante. "
                 f"A única medida em que o município não aparece em último é o investimento direto do Estado no território, porque o orçamento localiza só parte das obras (seção 1)."))
    h.append(par(f"O pedido proposto olha o fluxo futuro, e não a dívida passada. A diferença acumulada de 2021 a 2026 fica entre {valor_txt(es['grandes']['devido'])} e {valor_txt(es['mediana']['devido'])}. O primeiro valor supõe que a cidade tivesse recebido o mesmo por habitante que a mediana das "
                 f"{len(C['grandes'])} outras de mais de 100 mil habitantes, e o segundo, a mediana dos outros 77 municípios. Como esse valor não se quita em dezoito meses, a proposta é de "
                 f"{valor_txt(fl['pop']['pedido'])} entre janeiro de 2027 e junho de 2028, a parcela da população no fluxo anual de transferências do Estado. O valor equivale a {pct(fl['pop']['sobre_fluxo_estado'])} "
                 f"do que o Estado deve pagar nesse período, com piso e teto apresentados na seção 3."))
    h.append(par(f"O Estado já financiou, em outros municípios, as áreas que a prefeitura pode pleitear. A Secretaria de Saneamento, Habitação e Desenvolvimento Urbano (SEDURB) celebrou {cd['SEDURB']['n']} convênios com "
                 f"{cd['SEDURB']['municipios']} municípios desde 2021, nenhum com a capital. O Fundo Cidades repassou {valor_txt(fc['total'])} a {fc['municipios']} municípios entre 2022 e 2026, e {a} recebeu {mil(fc['alvo'])}, "
                 f"contra {valor_txt(fc['pares']['Serra']['total'])} de Serra. A seção 5 organiza treze frentes com precedente, faixa de valor e prazo. Entre elas estão as duas prioridades da prefeitura, a população em situação de rua "
                 f"e a segurança viária ligada às bicicletas elétricas. A seção propõe ainda uma montagem de referência do pedido central."))
    h.append(par("O prazo ordena a escolha das frentes. A lei eleitoral veda, nos três meses anteriores ao pleito, a transferência voluntária do Estado aos municípios, salvo para obra já em andamento. "
                 "Supondo o primeiro turno em 1º de outubro de 2028, o bloqueio começa em 1º de julho, de modo que os convênios precisam ser assinados no primeiro semestre de 2027 e as obras iniciadas antes do bloqueio. "
                 "Isso favorece frentes de vigência curta e valor médio e obriga a fatiar as obras grandes em lotes. O texto segue a ordem da pergunta. A seção 1 mostra onde o município está e a 2 responde às objeções previsíveis. "
                 "A seção 3 dimensiona o pedido, a 4 reúne os precedentes e a 5 apresenta o cardápio. A seção 6 trata do calendário, a 7 dos limites do levantamento e a 8 dos próximos passos."))
    quadro = [["Posição", f"Última entre os 78 municípios: R$ {num(L['pc_6']['valor'])} por habitante em 2021 a 2026, contra mediana de R$ {num(L['pc_6']['mediana'])}."],
              ["Pedido", f"{valor_txt(fl['pop']['pedido'])} em 18 meses, com faixa de {valor_txt(fl['grandes']['pedido'])} a {valor_txt(fl['mediana']['pedido'])}."],
              ["Frentes com precedente", "Obras urbanas e mobilidade (SEDURB), Fundo Cidades, esporte, educação, saúde, encostas, turismo e cultura, assistência social, obras do DER-ES e crédito do BANDES."],
              ["Prazo", "Convênios assinados no primeiro semestre de 2027 e obras iniciadas antes de 1º de julho de 2028."],
              ["Condições", "Regularidade fiscal do município (art. 25 da Lei de Responsabilidade Fiscal) e comprovação de aplicação dos recursos já recebidos do Fundo Cidades."]]
    t = tabela(["Item", "Síntese"], [[cel(f"<b>{esc(x)}</b>"), cel(esc(y))] for x, y in quadro], [38 * mm, 144 * mm], retrato=True, finas=True)
    h += tabela_abnt(f"O pedido de {a} em síntese", t, "Elaboração própria, a partir das seções 1 a 6.", [], retrato=True)
    return h


def secao_posicao(d):
    a, L = d["alvo"], {x["chave"]: x for x in d["lentes"]}
    h = [CondPageBreak(60 * mm), Paragraph(esc("1. Quanto o Estado transferiu e onde o município está"), ST["obsh"])]
    h.append(par(f"{a} ocupa a última posição entre os 78 municípios em todas as medidas de repasse discricionário à prefeitura, com R$ {num(L['pc_6']['valor'])} por habitante em seis anos contra R$ {num(L['pc_6']['mediana'])} da mediana. "
                 f"A medida usada é a transferência voluntária, formada pelos convênios e auxílios do cadastro do Sistema Integrado de Gestão das Finanças Públicas do Espírito Santo (SIGEFES) e pelos repasses sem convênio de natureza discricionária. "
                 f"Ficam de fora as emendas parlamentares, as entidades privadas e os repasses que decorrem de lei ou de critério, como o cofinanciamento da assistência social e o transporte escolar. Neles o Estado não tem o que negociar. "
                 f"A série começa em 2021, primeiro ano em que os pagamentos por convênio são rastreáveis nos dados abertos."))
    h.append(Spacer(1, 2 * mm))
    h.append(grafico_barras(d["ranking"], a))
    h.append(Paragraph(esc(f"Figura 1. {a} recebeu R$ {num(L['pc_6']['valor'])} por habitante em seis anos, contra mediana de R$ {num(L['pc_6']['mediana'])}: transferências voluntárias à prefeitura por habitante, 2021 a 2026 (R$ correntes)."), ST["notap"]))
    # tabela de lentes
    cab = ["Medida", f"{a}", "Mediana dos 78", "Posição (1 = menor)"]
    linhas = []
    for x in d["lentes"]:
        f = (lambda v: f"R$ {num(v)}") if x["formato"] == "reais" else (lambda v: num(v, 2) + "%")
        linhas.append([cel(esc(x["titulo"])), cel(f(x["valor"]), True), cel(f(x["mediana"]), True), cel(f"{x['posicao']}ª de {x['de']}", True)])
    t = tabela(cab, linhas, [91 * mm, 26 * mm, 30 * mm, 35 * mm], direita=(1, 2, 3), retrato=True, finas=True)
    h += junto(tabela_abnt("Posição de " + a + " entre os 78 municípios em nove medidas", t,
                     "Portal de Dados Abertos do ES (SIGEFES: convênios, despesas e orçamento da despesa); TCE-ES (receita corrente líquida). Elaboração própria.",
                     [f"As seis primeiras medidas medem repasses à prefeitura e põem {a} em último lugar em todas. A razão sobre a receita corrente líquida tem a ressalva de que {a} tem receita por habitante acima da "
                      f"mediana (R$ {num(d['rcl_pc_alvo'])} contra R$ {num(d['rcl_pc_mediana'])}, a {79 - d['rcl_pc_posicao_menor']}ª maior); a seção 2 mostra que a receita alta não explica a posição.",
                      f"O investimento localizado em {a} é quase todo o Cais das Artes (R$ {num(sum(d['cais_das_artes'].values()) / 1e6, 1)} milhões em 2024 a 2026)."],
                     retrato=True))
    h.append(par(f"A tabela mostra que a conclusão resiste à troca de critério. Nas seis medidas de repasse à prefeitura a posição é a mesma, inclusive quando o valor é dividido pela receita corrente líquida, e só muda no investimento direto do Estado no território. "
                 f"Essa exceção tem explicação: o orçamento informa o município em apenas 39% do investimento de 2026, e dezenas de municípios aparecem com zero. Em {a}, o valor localizado é quase todo o Cais das Artes, equipamento cultural do próprio Estado, "
                 f"e sem ele cai de R$ {num(L['inv']['valor'])} para R$ {num(L['inv_sem']['valor'])} por habitante. Por isso o investimento direto entra como contraponto à análise, e o ranking se apoia nos repasses."))
    s_ = d["serie"]
    melhor = max(s_, key=lambda x: x["alvo"])
    h.append(par(f"A distância cresceu à medida que o Estado ampliou o apoio aos municípios. O total pago a prefeituras mais que triplicou entre 2021 e 2026, de R$ {num(s_[0]['estado'] / 1e6)} milhões para R$ {num(s_[-1]['estado'] / 1e6)} milhões, "
                 f"e a parcela de {a} caiu de {pct(s_[0]['participacao_alvo'], 2)} para {pct(s_[-1]['participacao_alvo'], 2)}. O melhor ano do município foi {melhor['ano']}, com {mil(melhor['alvo'])}, ainda assim a {melhor['posicao_alvo']}ª menor posição por habitante naquele ano. "
                 f"A tabela seguinte traz o detalhamento anual, com a posição de {a} em cada ano, e a outra compara o município com a Região Metropolitana e com as demais cidades de porte semelhante. A queda de participação mostra que o aumento do total não chegou à capital."))
    # série anual
    h.append(CondPageBreak(70 * mm))
    cab = ["Ano", "Estado, total pago", f"{a}, total pago", "Parcela do Estado", f"{a} por hab. (R$)", "Mediana por hab. (R$)", "Média dos outros por hab. (R$)", "Posição (1 = menor)"]
    linhas = [[str(s["ano"]), mi(s["estado"]), mi(s["alvo"]), pct(s["participacao_alvo"], 2), num(s["pc_alvo"]), num(s["pc_mediana"]), num(s["pc_media_outros"]), f"{s['posicao_alvo']}ª"] for s in d["serie"]]
    C = d["cenarios"]
    linhas.append(["Total", mi(C["estado_6_anos"]), mi(C["recebido_6_anos"]), pct(C["recebido_6_anos"] / C["estado_6_anos"], 2), num(L["pc_6"]["valor"]), num(L["pc_6"]["mediana"]), "", f"{L['pc_6']['posicao']}ª"])
    t = tabela(cab, linhas, [13 * mm, 26 * mm, 24 * mm, 22 * mm, 24 * mm, 26 * mm, 28 * mm, 19 * mm], direita=(1, 2, 3, 4, 5, 6, 7), negrito=(len(linhas) - 1,), retrato=True, finas=True)
    h += tabela_abnt(f"Transferências voluntárias à prefeitura por ano: o Estado e {a} (R$ milhões)", t, "SIGEFES. Elaboração própria.",
                     ["Em 2026 os dados vão até a posição indicada na capa, o que subestima o último ano para todos os municípios."], retrato=True)
    # pares
    ordem = sorted(d["pares"].items(), key=lambda kv: kv[1]["pc"])
    cab = ["Município", "População", "2021", "2022", "2023", "2024", "2025", "2026", "Total", "Por hab. (R$)"]
    linhas = [[n, num(v["pop"])] + [mi(x) for x in v["anos"]] + [mi(sum(v["anos"])), num(v["pc"])] for n, v in ordem]
    t = tabela(cab, linhas, [32 * mm, 20 * mm] + [14.5 * mm] * 6 + [16 * mm, 17 * mm], direita=tuple(range(1, 10)), negrito=(0,), retrato=True, finas=True)
    h += tabela_abnt(f"{a} e os municípios de porte comparável, R$ milhões por ano e R$ por habitante", t, "SIGEFES. Elaboração própria.",
                     ["Estão na tabela os municípios da Região Metropolitana e as outras cidades com mais de 100 mil habitantes, mais Aracruz. Os dados de todos os 78 estão no Anexo."], retrato=True)
    return h


def secao_contrapontos(d):
    a = d["alvo"]
    fc = d["fundo_cidades"]
    h = [CondPageBreak(80 * mm), Paragraph(esc("2. As objeções previsíveis do Estado"), ST["obsh"])]
    ric = d["ricos"]
    L0 = d["lentes"][0]
    aracruz = next(x for x in d["ranking"] if x["nome"] == "Aracruz")
    grandes = {n: v for n, v in d["pares"].items() if v["pop"] >= 100000 and n != a}
    menor_grande = min(grandes.items(), key=lambda kv: kv[1]["pc"])
    h.append(par(f"A primeira objeção é a de que {a} tem receita alta e precisa menos, e ela tem fundamento parcial. A receita corrente líquida por habitante, R$ {num(d['rcl_pc_alvo'])}, supera a mediana de R$ {num(d['rcl_pc_mediana'])}, "
                 f"o que justificaria um desconto no critério. O desconto não chega ao último lugar. Entre os doze municípios de maior receita por habitante, {a} recebeu R$ {num(ric[0]['pc'])} por habitante, e o segundo que menos recebeu, "
                 f"Presidente Kennedy, R$ {num(ric[1]['pc'])}. Aracruz, com receita por habitante quase idêntica, recebeu R$ {num(aracruz['pc'])}, ou {num(aracruz['pc'] / L0['valor'])} vezes mais. "
                 f"Serra e Vila Velha, com receita menor que a da capital, também recebem mais, resultado coerente com um critério de necessidade fiscal. Esse critério não explica uma distância de {num(L0['mediana'] / L0['valor'])} vezes até a mediana."))
    h.append(par(f"A segunda objeção é a de que o Estado já investe muito na capital, e o maior exemplo é o Cais das Artes. Essa obra é do Estado e não um repasse à cidade, razão pela qual a medida principal exclui o investimento direto para todos os municípios. "
                 f"Quando o investimento localizado é somado às transferências voluntárias, {a} acumula R$ {num(d['lentes'][5]['valor'])} por habitante em 2024 a 2026, já incluído o Cais, contra mediana de R$ {num(d['lentes'][5]['mediana'])}, e continua em último lugar. "
                 f"O argumento correto a levar ao governador é, portanto, o de que o investimento direto em equipamentos estaduais não substitui o apoio à gestão municipal, que é o que se mede nas transferências."))
    h.append(par(f"A terceira objeção é a de que cidades grandes recebem menos por habitante, por ganho de escala. A comparação já considera isso, porque usa as {len(grandes)} cidades de 100 mil habitantes ou mais, e a mediana delas é "
                 f"R$ {num(d['cenarios']['estoque'][3]['pc'])} por habitante no período, {num(d['cenarios']['estoque'][3]['pc'] / L0['valor'])} vezes o valor de {a}. A que menos recebeu entre as grandes, {menor_grande[0]}, teve R$ {num(menor_grande[1]['pc'])} por habitante, "
                 f"{num(menor_grande[1]['pc'] / L0['valor'], 1)} vezes o de {a}. O porte, portanto, não explica a diferença, e a tabela de municípios comparáveis da seção 1 permite checar a conclusão cidade por cidade. Se o ganho de escala fosse o fator decisivo, a capital apareceria perto das grandes cidades da Região Metropolitana, o que os dados não mostram."))
    h.append(par(f"A quarta objeção é a mais séria, porque é de método: o Estado pode responder que o município não pleiteou. O Fundo Cidades funciona por pleito, com projetos enviados à Secretaria de Estado do Governo dentro de um prazo, "
                 f"e a edição de 2026, segundo a notícia oficial de lançamento, previa o prazo de 29 de julho. {a} recebeu {mil(fc['alvo'])} do fundo em cinco anos, R$ {num(fc['alvo_pc'], 2)} por habitante, "
                 f"a {fc['posicao_menor']}ª menor posição entre os 78, e só Linhares e Presidente Kennedy não receberam nada. Os dados abertos não dizem se o município deixou de pleitear ou pleiteou e não foi atendido. "
                 f"Convém à Prefeitura levantar os pleitos que protocolou, porque a resposta muda a conversa, de reparação para reorientação do fundo."))
    return h


def secao_valor(d):
    a, C = d["alvo"], d["cenarios"]
    h = [CondPageBreak(90 * mm), Paragraph(esc("3. Quanto pleitear"), ST["obsh"])]
    es = {x["chave"]: x for x in C["estoque"]}
    dev = sorted(C["estoque"], key=lambda k: k["devido"])
    h.append(par(f"A diferença acumulada entre o que {a} recebeu e o que receberia se fosse tratada como os demais vai de {valor_txt(dev[0]['devido'])} a {valor_txt(dev[-1]['devido'])}, conforme a régua. "
                 f"A mais conservadora é a mediana por habitante das {len(C['grandes'])} outras cidades com 100 mil habitantes ou mais, e a mais ampla é a mediana dos outros 77 municípios. As demais ficam entre as duas, "
                 f"entre elas a paridade populacional, que dá a {a} a parcela de {pct(C['pop_share'])} do total pago e resulta em {valor_txt(es['pop']['devido'])}. Qualquer das sete réguas aponta uma diferença de centenas de milhões de reais, "
                 f"o que dispensa discutir qual delas é a mais justa."))
    cab = ["Referência de tratamento igual", "Por hab. de referência (R$)", "Total devido a " + a + " (R$ milhões)"]
    linhas = [[cel(esc(x["titulo"])), cel(num(x["pc"]), True), cel(mi(x["devido"]), True)] for x in sorted(C["estoque"], key=lambda k: k["devido"])]
    t = tabela(cab, linhas, [100 * mm, 40 * mm, 42 * mm], direita=(1, 2), retrato=True, finas=True)
    h += tabela_abnt(f"Diferença acumulada de 2021 a 2026 entre o que {a} recebeu e o que receberia por cada referência", t, "SIGEFES; TCE-ES; IBGE. Elaboração própria.",
                     [f"O devido é a referência por habitante multiplicada pela população média ({num(d['populacao'])}) menos os R$ {num(C['recebido_6_anos'] / 1e6, 1)} milhões recebidos. A paridade populacional dá a {a} a parcela de "
                      f"{pct(C['pop_share'])} do total pago pelo Estado; a paridade pelo peso nos repasses constitucionais usa {pct(C['cons_share'])}, parcela que reflete o peso da cidade na arrecadação do ICMS."], retrato=True)
    h.append(par(f"Essa diferença serve de argumento, mas não de pedido, porque dívida acumulada não se paga em dezoito meses. A janela útil vai de janeiro de 2027 a junho de 2028, e o Estado pagou {valor_txt(C['fluxo_estado_ano'])} "
                 f"em transferências voluntárias em 2026, o que dá {valor_txt(C['fluxo_estado_ano'] * C['janela_meses'] / 12)} no mesmo ritmo ao longo da janela. O orçamento de 2027 não informa o município, de modo que o fluxo de 2026 é a melhor aproximação disponível. "
                 f"As três propostas da tabela seguinte dizem quanto {a} receberia desse fluxo. O piso iguala o município à mediana das grandes cidades, o valor central dá a parcela da população, e o teto iguala à mediana dos 77."))
    cab = ["Proposta", "R$ por hab. por ano", f"Pedido em {C['janela_meses']} meses (R$ milhões)", "Parcela do fluxo do Estado"]
    linhas = [[cel(esc(x["titulo"])), cel(num(x["pc_ano"]), True), cel(mi(x["pedido"]), True), cel(pct(x["sobre_fluxo_estado"]), True)] for x in C["fluxo"]]
    t = tabela(cab, linhas, [86 * mm, 30 * mm, 36 * mm, 30 * mm], direita=(1, 2, 3), retrato=True, finas=True)
    fl = {x["chave"]: x for x in C["fluxo"]}
    h += tabela_abnt(f"Pedido para {C['janela_meses']} meses, de janeiro de 2027 a junho de 2028", t, "SIGEFES; IBGE. Elaboração própria.",
                     [f"Os valores por habitante do piso e do teto são a mediana, em média anual de 2024 a 2026, das outras cidades grandes e dos outros 77 municípios. O central parte do fluxo de 2026 e da parcela da população."], retrato=True)
    h.append(par(f"O pedido deve ser apresentado pelo valor central, {valor_txt(fl['pop']['pedido'])}, porque ele tem a justificativa mais simples de defender perante qualquer outro prefeito: cada cidade recebe, do que o Estado distribui, a parcela da população que tem. "
                 f"O piso, de {valor_txt(fl['grandes']['pedido'])}, marca o ponto abaixo do qual o município aceitaria continuar em último lugar, e o teto, de {valor_txt(fl['mediana']['pedido'])}, serve de referência para quem quiser mais. "
                 f"A proposta tem ainda uma vantagem política, a de deixar a diferença histórica fora da mesa. O governador recebe uma saída honrosa, porque o pedido interrompe a distorção sem cobrar o passado. "
                 f"O valor central equivale a {pct(fl['pop']['sobre_fluxo_estado'])} do que o Estado deve pagar em transferências voluntárias no período, a mesma proporção do peso do município na população."))
    return h


def secao_precedentes(d):
    a = d["alvo"]
    h = [CondPageBreak(120 * mm), Paragraph(esc("4. O que o Estado financiou nos outros municípios"), ST["obsh"])]
    cd = {x["sigla"]: x for x in d["por_concedente"]}
    h.append(par(f"O Estado já financiou, em outros municípios, obras e serviços em todas as áreas que {a} pode pleitear, e a maior parte do apoio passa por um só concedente. A Secretaria de Saneamento, Habitação e Desenvolvimento Urbano (SEDURB) "
                 f"responde por {cd['SEDURB']['n']} dos {num(d['n_convenios_catalogo'])} convênios e auxílios celebrados com prefeituras desde 2021, sem emendas, que somam {valor_txt(d['pactuado_catalogo'])} pactuados. "
                 f"A tabela seguinte mostra, por concedente, o valor típico e o prazo mediano. A penúltima coluna diz quantos dos convênios iniciados há mais de dezoito meses já tinham sido pagos em 90% ou mais, "
                 f"o que indica que o dinheiro chega e a obra anda no prazo."))
    cab = ["Concedente", "Convênios", "Municípios", "Valor total (R$ milhões)", "Mediana (R$ mil)", "Quartis (R$ mil)", "Prazo (meses)", "Pagos a 90% ou mais", f"{a}"]
    linhas = []
    for x in d["por_concedente"]:
        linhas.append([cel(esc(f"{x['sigla']}: {x['tema']}")), cel(num(x["n"]), True), cel(num(x["municipios"]), True), cel(mi(x["pactuado"]), True), cel(num(x["mediana"] / 1e3), True),
                       cel(f"{num(x['p25'] / 1e3)} a {num(x['p75'] / 1e3)}", True), cel(num(x["meses_vigencia"]), True), cel(pct(x["pct_90"], 0) if x["pct_90"] is not None else "n/d", True), cel(num(x["alvo"]), True)])
    t = tabela(cab, linhas, [41 * mm, 19 * mm, 21 * mm, 20 * mm, 16 * mm, 23 * mm, 15 * mm, 15 * mm, 12 * mm], direita=tuple(range(1, 9)), retrato=True, finas=True)
    h += tabela_abnt("Convênios e auxílios com prefeituras desde 2021, por secretaria concedente", t, "SIGEFES, cadastro de convênios e pagamentos por convênio. Elaboração própria.",
                     [f"Sem emendas parlamentares. A última coluna conta os convênios de {a} no período: são {len(d['convenios_do_alvo'])}, todos pequenos (R$ {num(sum(e['valor'] for e in d['convenios_do_alvo']) / 1e3)} mil no total), da Secretaria de Ciência, Tecnologia, Inovação e Educação Profissional, que não consta da tabela por ter poucos convênios."], retrato=True)
    cab = ["Tipo de obra da SEDURB", "Convênios", "Municípios", "Valor total (R$ milhões)", "Mediana (R$ mil)", "Prazo (meses)", "Pagos a 90% ou mais"]
    linhas = [[cel(esc(x["subtema"])), cel(num(x["n"]), True), cel(num(x["municipios"]), True), cel(mi(x["pactuado"]), True), cel(num(x["mediana"] / 1e3), True), cel(num(x["meses_vigencia"]), True),
               cel(pct(x["pct_90"], 0) if x["pct_90"] is not None else "n/d", True)] for x in d["por_subtema"]]
    t = tabela(cab, linhas, [64 * mm, 18 * mm, 18 * mm, 24 * mm, 20 * mm, 18 * mm, 20 * mm], direita=tuple(range(1, 7)), retrato=True, finas=True)
    h += tabela_abnt("A Secretaria de Saneamento, Habitação e Desenvolvimento Urbano por tipo de obra", t, "SIGEFES. Elaboração própria.",
                     ["O tipo de obra foi lido do texto do objeto do convênio; uma obra que mistura drenagem e pavimentação aparece no primeiro tipo que a regra de leitura encontra."], retrato=True)
    # repasses fundo a fundo
    fc_ = d["fundo_cidades"]
    apoio = d["programas_rep"][0]
    h.append(par(f"Os repasses sem convênio são o canal em que a ausência de {a} é mais visível. O maior programa discricionário, o Apoio Financeiro aos Municípios do Fundo Cidades, pagou {valor_txt(apoio['pago'])} a {apoio['municipios']} municípios em 2024 a 2026, "
                 f"e {a} não recebeu nada nessa ação. No acumulado do fundo desde 2022 foram {valor_txt(fc_['total'])} a {fc_['municipios']} municípios, e {a} ficou com {mil(fc_['alvo'])}, a {fc_['posicao_menor']}ª menor posição por habitante. "
                 f"Para comparação, Vila Velha recebeu {valor_txt(fc_['pares']['Vila Velha']['total'])} no mesmo período. "
                 f"O fundo repassa direto ao fundo municipal de investimento de cada prefeitura, e o município decide a aplicação dentro das finalidades da edição."))
    cab = ["Programa (unidade gestora e ação)", "Pago em 2024 a 2026 (R$ milhões)", "Municípios", f"{a} (R$ milhões)"]
    linhas = [[cel(esc(f"{x['ug']}: {x['acao']}")), cel(mi(x["pago"]), True), cel(num(x["municipios"]), True), cel(mi(x["alvo"]), True)] for x in d["programas_rep"]]
    t = tabela(cab, linhas, [104 * mm, 30 * mm, 20 * mm, 28 * mm], direita=(1, 2, 3), retrato=True, finas=True)
    fc = d["fundo_cidades"]
    h += tabela_abnt("Repasses discricionários sem convênio: os maiores programas", t, "SIGEFES, despesas. Elaboração própria.",
                     [f"O primeiro programa é o Fundo Cidades (Fundo Estadual de Apoio ao Desenvolvimento Municipal), que transfere ao fundo municipal de investimento de cada prefeitura. De 2022 a 2026 pagou {valor_txt(fc['total'])}; "
                      f"{a} recebeu {mil(fc['alvo'])}. Na tabela, o valor é o de 2024 a 2026. As duas linhas do Fundo de Apoio à Educação Infantil e ao Ensino Fundamental (FUNPAES) e a da Secretaria de Educação são cooperação com os municípios no ensino infantil e fundamental."], retrato=True)
    # investimento direto
    inv = d["investimento_direto"]
    der = next(x for x in inv if x["acao"].startswith("Obras de Implantação"))
    hosp = next(x for x in inv if "Hospital Geral" in x["acao"])
    cais = next(x for x in inv if "Cais das Artes" in x["acao"])
    h.append(par(f"A terceira modalidade é a obra executada pelo próprio Estado dentro do município, sem repasse. Entre 2024 e 2026 o Departamento de Edificações e Rodovias (DER-ES) respondeu pelas maiores ações localizadas, "
                 f"com {valor_txt(der['pago'])} em obras de implantação e pavimentação em {der['municipios']} municípios, nenhuma em {a}. Na mesma tabela aparecem o Hospital Geral de Cariacica, com {valor_txt(hosp['pago'])}, "
                 f"e a conclusão do Cais das Artes, com {valor_txt(cais['pago'])}, em {a}. Como o orçamento localiza só parte do investimento, os valores funcionam como piso, e a ausência de um município na lista pode refletir falta de localização. A leitura correta é a de que o investimento direto complementa o apoio à gestão municipal, e não o substitui."))
    cab = ["Unidade gestora e ação", "Pago em 2024 a 2026 (R$ milhões)", "Municípios", f"{a} (R$ milhões)"]
    linhas = [[cel(esc(f"{x['ug']}: {x['acao']}")), cel(mi(x["pago"]), True), cel(num(x["municipios"]), True), cel(mi(x["alvo"]), True)] for x in d["investimento_direto"]]
    t = tabela(cab, linhas, [104 * mm, 30 * mm, 20 * mm, 28 * mm], direita=(1, 2, 3), retrato=True, finas=True)
    h += tabela_abnt("Investimento direto do Estado localizado em municípios: as maiores ações", t, "SIGEFES, orçamento da despesa. Elaboração própria.",
                     ["São obras executadas pelo Estado, não convênios. O orçamento localiza só parte do investimento (39% em 2026), de modo que os valores são piso. Sedes e estrutura administrativa de outros Poderes ficam de fora."], retrato=True)
    # grandes
    cab = ["Município", "Ano", "Conced.", "Objeto", "Pactuado (R$ milhões)", "Pago (%)", "Situação"]
    linhas = [[cel(esc(x["municipio"])), cel(str(x["ano"])), cel(esc(x["sigla"])), cel(esc(x["objeto"])), cel(mi(x["valor"]), True), cel(pct(x["pago"] / x["valor"], 0), True), cel(esc(x["situacao"]))] for x in d["maiores"][:15]]
    t = tabela(cab, linhas, [27 * mm, 10 * mm, 15 * mm, 76 * mm, 19 * mm, 12 * mm, 23 * mm], direita=(4, 5), retrato=True, finas=True)
    h += tabela_abnt(f"Os {len(linhas)} maiores convênios com prefeituras desde 2021", t, "SIGEFES. Elaboração própria.",
                     [f"Obras de R$ 35 a R$ 113 milhões são celebradas todos os anos, quase todas de drenagem, pavimentação e orla. Nenhuma é de {a}."], retrato=True)
    return h


def ficha(p_, e_, v_, pz_, on_):
    return [cel(p_), cel(e_), cel(v_), cel(pz_), cel(on_)]


def secao_cardapio(d):
    a, P = d["alvo"], d["precedentes"]
    ex = lambda k, i=0: P[k]["exemplos"][i]                                                             # noqa: E731
    fm = lambda e: f"{e['municipio']} ({e['ano']}), {mil(e['valor'])}"                                  # noqa: E731
    cd = {x["sigla"]: x for x in d["por_concedente"]}
    sub = {x["subtema"]: x for x in d["por_subtema"]}
    fc = d["fundo_cidades"]
    rua = P["situacao_rua"]["repasses"]
    centro_pop = [x for x in rua if "CENTRO POP" in x["historico"].upper()]
    cp_total = sum(x["valor"] for x in centro_pop if x["municipio"] == "Cariacica")
    cras = sum(x["valor"] for x in rua if x["municipio"] == "São Roque do Canaã" and "Ampliação" in x["acao"])
    emerg = [x["valor"] for x in rua if x["ano"] == 2021 and "EMERGENCIAL" in x["historico"].upper()]
    rap = lambda s: cd[s]["rapidos"]                                                                    # noqa: E731
    h = [PageBreak(), Paragraph(esc("5. Cardápio de pleitos"), ST["obsh"])]
    h.append(par(f"O cardápio reúne treze frentes em três blocos, todas com precedente em outro município do Estado, e o prazo de dezoito meses separa as que cabem inteiras na janela das que exigem fatiamento. "
                 f"A faixa de valor de cada frente sai dos quartis dos convênios do concedente, e o prazo é a vigência mediana. A coluna de execução informa quantos dos convênios de até {MESES_JANELA} meses chegaram a 90% pagos, "
                 f"indicador de que a obra de fato se conclui no tempo. Duas frentes atendem às prioridades informadas pela Prefeitura, a população em situação de rua e a segurança viária ligada às bicicletas elétricas. "
                 f"Os dados não permitem verificar essa demanda, e as demais frentes são hipóteses a validar com a gestão."))
    cab = ["Pleito", "Precedente no Estado", "Faixa de valor", "Prazo e execução", "Onde pedir"]
    w = [38 * mm, 54 * mm, 28 * mm, 34 * mm, 28 * mm]

    def bloco(titulo, linhas):
        t = tabela(cab, linhas, w, retrato=True, finas=True)
        return [CondPageBreak(55 * mm), Paragraph(f"<b>{esc(titulo)}</b>", ST["ttp"]), t]

    A = [
        ficha("<b>Fundo Cidades: plano de aplicação em obras e equipamentos</b>",
              f"Serra {valor_txt(fc['pares']['Serra']['total'])}, Cariacica {valor_txt(fc['pares']['Cariacica']['total'])} e Vila Velha {valor_txt(fc['pares']['Vila Velha']['total'])} em 2022 a 2026; {a} {mil(fc['alvo'])}.",
              f"Da ordem de R$ 20 milhões por ano, o ritmo de Vila Velha ({valor_txt(fc['pares']['Vila Velha']['total'] / 5)} por ano).",
              "Transferência fundo a fundo, sem convênio, ao fundo municipal de investimento; as regras de aplicação são definidas em cada edição.",
              "Secretaria de Estado do Governo; edição de 2026 lançada em maio, com pleito em julho (a confirmar), regras por decreto e portaria."),
        ficha("<b>Drenagem e pavimentação de bairros, em lotes</b>",
              f"{ex('drenagem_pavimentacao', 0)['municipio']} ({ex('drenagem_pavimentacao', 0)['ano']}), {mil(ex('drenagem_pavimentacao', 0)['valor'])}, macrodrenagem; mediana do tipo de obra: {mil(sub['Drenagem']['mediana'])} para drenagem, {mil(sub['Pavimentação']['mediana'])} para pavimentação.",
              f"{mil(cd['SEDURB']['p25'])} a {mil(cd['SEDURB']['p75'])} por convênio (quartis da SEDURB). Para caber em {MESES_JANELA} meses, lotes de até {mil(rap('SEDURB')['p75'])}.",
              f"Vigência mediana de {num(cd['SEDURB']['meses_vigencia'])} meses; nos de prazo até {MESES_JANELA} meses, {pct(rap('SEDURB')['pct_90'], 0)} chegaram a 90% pagos.",
              "SEDURB, convênio de obras urbanas."),
        ficha("<b>Requalificação de orla ou de eixo urbano (obra de grande montante)</b>",
              f"{fm(ex('orla_urbanizacao', 1))}, orla com pavimentação, drenagem, urbanismo e ciclovia; {fm(ex('orla_urbanizacao', 0))}.",
              f"Da ordem de R$ 35 a 37 milhões por trecho (Vila Velha, 2024 e 2026), até R$ 67 milhões em obra mais ampla (Marataízes).",
              "Vigência de 24 a 36 meses; precisa de trecho já iniciado antes de julho de 2028.",
              "SEDURB, convênio; desenho em trechos."),
        ficha("<b>Mobilidade ativa e segurança viária (bicicletas elétricas): ciclovias, sinalização, semáforos, campanha educativa</b>",
              f"Ciclovia: {fm(ex('mobilidade', 2))}; {fm(ex('mobilidade', 3))}. Sinalização semafórica: Serra, R$ 4,1 milhões (2014, DETRAN-ES). "
              f"Educação para o trânsito: Instituto Salomão Vix, R$ 1,7 milhão (2025, via emenda, DETRAN-ES). O precedente de campanha é escasso: o pleito é inovação, o que exige projeto.",
              f"{mil(sub['Ciclovia, mobilidade e sinalização']['p25'])} a {mil(sub['Ciclovia, mobilidade e sinalização']['p75'])} por convênio de ciclovia e mobilidade (quartis); campanha educativa na casa de R$ 1,7 milhão, pela referência de 2025.",
              f"Ciclovia e mobilidade na SEDURB: {sub['Ciclovia, mobilidade e sinalização']['n']} convênios, vigência mediana de {num(sub['Ciclovia, mobilidade e sinalização']['meses_vigencia'])} meses. Sinalização e campanha cabem em 12 meses.",
              "SEDURB (infraestrutura) e DETRAN-ES (sinalização e educação no trânsito)."),
        ficha("<b>Acolhimento e Centro POP para a população em situação de rua</b>",
              f"Construção do Centro POP em Cariacica, {mil(cp_total)} pagos em 2025 e 2026, por repasse do Fundo Estadual de Assistência Social sem convênio; reforma de CRAS em São Roque do Canaã, {mil(cras)} (2022); "
              f"acolhimento por termos de fomento e cooperação com entidades privadas (Cáritas de Colatina e de Cachoeiro, Albergue Martim Lutero e outras), de R$ 15 mil a R$ 490 mil por ano, em parte por emenda e com localização nem sempre identificada nos dados; projeto emergencial de 2021, em geral R$ 300 mil por município, para {a}, Serra, Vila Velha e Cariacica.",
              "R$ 1 a 1,5 milhão para a obra do equipamento; custeio de acolhimento em centenas de milhares por ano.",
              "Obra pequena e de execução rápida; o custeio é o ponto frágil, porque o Estado cofinancia valores baixos. Pedir também a ampliação do cofinanciamento, que é regular.",
              "Secretaria de Trabalho, Assistência e Desenvolvimento Social, Fundo Estadual de Assistência Social."),
        ficha("<b>Esporte e lazer: quadras, ginásios, praças esportivas</b>",
              f"{fm(ex('esporte', 0))}; {fm(ex('esporte', 2))}.",
              f"R$ {num(cd['SESPORT']['p25'] / 1e3)} mil a R$ {num(cd['SESPORT']['p75'] / 1e6, 1)} milhão por obra; um pacote de cinco a oito obras fica perto de R$ 6 milhões.",
              f"Vigência mediana de {num(cd['SESPORT']['meses_vigencia'])} meses; {pct(cd['SESPORT']['pct_90'], 0)} chegaram a 90% pagos. A frente mais rápida do cardápio.",
              "SESPORT, convênio."),
        ficha("<b>Educação: CMEI, escolas, quadras escolares</b>",
              f"{fm(ex('educacao', 0))}; {fm(ex('educacao', 1))}. O FUNPAES, na linha de educação infantil, pagou R$ 2,9 milhões a {a} e R$ 311,6 milhões a 74 municípios em 2024 a 2026.",
              f"R$ {num(cd['SEDU']['p25'] / 1e3)} mil a R$ {num(cd['SEDU']['p75'] / 1e6, 1)} milhões por obra; escola nova ou obra com quadra, de R$ 5 a 15 milhões nos exemplos.",
              f"Vigência mediana de {num(cd['SEDU']['meses_vigencia'])} meses; {pct(cd['SEDU']['pct_90'], 0)} chegaram a 90% pagos.",
              "SEDU, convênio; FUNPAES por edital."),
        ficha("<b>Saúde: UPA, unidades e equipamentos</b>",
              f"{fm(ex('saude', 0))}; {fm(ex('saude', 1))}; ambulâncias e equipamentos em {cd['FES']['municipios']} municípios no total do Fundo Estadual de Saúde.",
              f"UPA porte 1 em torno de R$ 12 milhões; equipamentos de R$ {num(cd['FES']['p25'] / 1e3)} a R$ {num(cd['FES']['p75'] / 1e3)} mil.",
              f"Vigência mediana de {num(cd['FES']['meses_vigencia'])} meses; {pct(cd['FES']['pct_90'], 0)} dos convênios pagos a 90% ou mais. UPA nova passa de 18 meses.",
              "Fundo Estadual de Saúde."),
        ficha("<b>Contenção de encostas e redução de risco</b>",
              f"{fm(ex('encostas', 0))}, contenção e drenagem; {fm(ex('encostas', 1))}. Direto: ações de redução de riscos e áreas inundáveis, R$ 101 milhões em seis municípios.",
              f"R$ {num(sub['Contenção de encostas e áreas de risco']['p25'] / 1e6, 1)} a R$ {num(sub['Contenção de encostas e áreas de risco']['p75'] / 1e6, 1)} milhões por convênio.",
              f"Vigência mediana de {num(sub['Contenção de encostas e áreas de risco']['meses_vigencia'])} meses; {pct(sub['Contenção de encostas e áreas de risco']['pct_90'], 0)} chegaram a 90% pagos.",
              "SEDURB; Defesa Civil; Fundo Cidades, adaptação climática."),
        ficha("<b>Turismo, cultura e eventos</b>",
              f"{fm(ex('turismo_cultura', 0))}, centro de eventos; {fm(ex('turismo_cultura', 1))}, teatro municipal.",
              f"R$ {num(cd['SETUR']['p25'] / 1e3)} mil a R$ {num(cd['SETUR']['p75'] / 1e6, 1)} milhões.",
              f"Vigência mediana de {num(cd['SETUR']['meses_vigencia'])} meses.",
              "SETUR e SECULT, convênio."),
    ]
    h += bloco("Bloco A. Recurso transferido à prefeitura, que executa", A)
    B = [
        ficha("<b>Obra viária ou de infraestrutura executada pelo DER-ES</b>",
              f"Obras de implantação, pavimentação e reabilitação de infraestruturas: R$ 1,53 bilhão em 59 municípios em 2024 a 2026, nenhum em {a}. Convênios com o DER-ES: {fm(ex('der', 0))}, {fm(ex('der', 1))}.",
              "Sem teto fixo; precedente de R$ 58 a 73 milhões por obra.",
              "Obra estadual não depende da capacidade da prefeitura, mas depende de projeto e de licitação do Estado, e precisa começar antes de julho de 2028.",
              "DER-ES e Secretaria de Estado do Governo."),
        ficha("<b>Intervenções em áreas inundáveis e de risco, executadas pelo Estado</b>",
              "Planos, projetos e obras de redução de riscos e intervenções em áreas inundáveis, da SEDURB: R$ 101 milhões em seis municípios em 2024 a 2026.",
              f"Em média R$ {num(next(x for x in d['investimento_direto'] if x['acao'].startswith('Planos, Projetos e Obras de Redução')) ['pago'] / next(x for x in d['investimento_direto'] if x['acao'].startswith('Planos, Projetos e Obras de Redução'))['municipios'] / 1e6, 1)} milhões por município contemplado em 2024 a 2026.",
              "Obras de média duração; exige projeto.",
              "SEDURB."),
    ]
    h += bloco("Bloco B. Obra executada pelo Estado dentro do município", B)
    C_ = [
        ficha("<b>Financiamento com o BANDES (Procidades)</b>",
              "Programa de crédito do BANDES para investimento dos municípios, com garantia em receitas de ICMS e FPM. Na rodada de 2019, 27 prefeituras pediram cerca de R$ 155 milhões, com limite de R$ 25 milhões por projeto, segundo o Governo do Estado.",
              "Até R$ 25 milhões por projeto na rodada de 2019; as condições atuais dependem do banco e da capacidade de endividamento, não consultados.",
              "Contratação em meses; a obra fica por conta da prefeitura.",
              "BANDES, por edital."),
    ]
    h += bloco("Bloco C. Crédito, quando o apoio não for a fundo perdido", C_)
    h.append(Paragraph(esc("Fontes externas: notícias do Governo do Estado do ES sobre o Fundo Cidades 2026 (maio de 2026) e o Procidades (2019). As condições e os prazos do crédito e do Fundo Cidades de 2027 devem ser confirmados com o BANDES e a Secretaria de Estado do Governo."), ST["notap"]))
    # montagem
    h.append(CondPageBreak(90 * mm))
    h.append(Paragraph(esc("Montagem de referência do pedido central"), ST["subtit"]))
    montagem = [("Fundo Cidades, plano de aplicação", 20), ("SEDURB: requalificação de orla ou eixo urbano (um trecho)", 37), ("SEDURB: drenagem e pavimentação de bairros, em lotes", 41),
                ("Mobilidade ativa, sinalização e campanha de trânsito", 12), ("Contenção de encostas e redução de risco", 10), ("Esporte e lazer, cinco a oito obras", 6),
                ("Educação: CMEI, escolas e quadras", 12), ("Saúde: unidade de pronto atendimento ou unidades básicas e equipamentos", 12), ("Assistência social: Centro POP e acolhimento", 3), ("Turismo, cultura e eventos", 8)]
    total = sum(v for _, v in montagem)
    central = d["cenarios"]["fluxo"][1]["pedido"] / 1e6
    linhas = [[cel(esc(k)), cel(num(v), True)] for k, v in montagem] + [[cel("<b>Total</b>"), cel(f"<b>{num(total)}</b>", True)]]
    t = tabela(["Frente", "R$ milhões"], linhas, [140 * mm, 30 * mm], direita=(1,), retrato=True, finas=True)
    h += tabela_abnt(f"Uma distribuição do pedido central de R$ {num(central, 1)} milhões", t, "Elaboração própria, a partir das tabelas desta seção.",
                     ["A soma de R$ 161 milhões arredonda o valor central. É uma montagem de partida, não uma recomendação fechada: os valores seguem os precedentes (um trecho de orla do tamanho do de Vila Velha, o ritmo anual do Fundo Cidades de Vila Velha, o porte de uma UPA) e as prioridades de uma gestão que "
                      "o levantamento não conhece. O que a prefeita escolher trocar de frente cabe na mesma soma."], retrato=True)
    assert abs(total - central) < 1.5, (total, central)
    return h


def secao_calendario(d):
    a = d["alvo"]
    h = [CondPageBreak(70 * mm), Paragraph(esc("6. Calendário e condições"), ST["obsh"])]
    h.append(par("A vedação eleitoral organiza o pedido, e ela começa em 1º de julho de 2028 se o primeiro turno ocorrer em 1º de outubro. O artigo 73, VI, alínea a, da Lei 9.504/1997 veda, nos três meses anteriores ao pleito, "
                 "a transferência voluntária da União aos Estados e Municípios e dos Estados aos Municípios. Ficam ressalvados os recursos que cumprem obrigação formal preexistente para obra ou serviço em andamento e com cronograma prefixado, "
                 "além dos casos de emergência e calamidade pública. O Tribunal Superior Eleitoral exige obra efetivamente em andamento, e pareceres da Advocacia-Geral da União sobre transferências federais leem o início físico da obra como requisito. "
                 "O jurídico da Prefeitura deve confirmar essa leitura quando o calendário eleitoral de 2028 for publicado."))
    h.append(par(f"O ano de 2027 decide o resultado, porque a janela para licitar e iniciar obras é curta. O governo estadual de 2027, seja de continuidade ou de transição, executa a dotação inicial do orçamento, que costuma crescer por créditos adicionais: "
                 f"em 2026 a execução das ações de repasse com base chegou a {pct(d['taxa_execucao_2026'], 0)} da dotação inicial. Pedidos entregues no primeiro trimestre entram na primeira programação financeira, e os feitos depois de setembro "
                 f"disputam o que sobrar e dificilmente terão obra iniciada antes de julho de 2028. O Fundo Cidades de 2026 foi lançado em maio e previa pleito em julho. Se o calendário se repetir, a edição de 2027 chegaria tarde demais para tudo que dependa de licitação, "
                 f"e convém pedir ao governador que a antecipe ou firme convênio específico fora do edital."))
    h.append(par(f"No lado do município, a transferência voluntária exige a regularidade fiscal e previdenciária prevista no artigo 25 da Lei de Responsabilidade Fiscal. Isso inclui certidões e prestações de contas em dia e o cumprimento dos limites constitucionais e de pessoal. "
                 f"O Fundo Cidades condiciona a liberação à comprovação da aplicação dos recursos recebidos em 2022, 2023 e 2025, e, no caso de {a}, os valores pequenos desses anos tornam a comprovação simples. "
                 f"Convém levantar as pendências de prestação de contas ainda no primeiro trimestre de 2027, porque uma pendência isolada pode travar o convênio inteiro e consumir a janela eleitoral."))
    return h


def secao_metodo(d):
    a = d["alvo"]
    h = [CondPageBreak(60 * mm), Paragraph(esc("7. Método e limites"), ST["obsh"])]
    h.append(par(f"A variável de resultado é a transferência voluntária à prefeitura, medida pelo valor pago no ano (pagamentos do exercício e restos a pagar pagos), e não pelo empenho nem pelo contrato. As fontes são o cadastro de convênios, as despesas e o orçamento da despesa "
                 f"do Portal de Dados Abertos do Estado, além da receita corrente líquida do Tribunal de Contas do Estado. A população é a média de 2019 a 2026 do IBGE, igual para todos os anos, e dá a {a} {num(d['populacao'])} habitantes. "
                 f"Os valores são nominais, sem correção pelo IPCA, o que subestima a distância dos primeiros anos. O ano de 2026 vai até 2 de dezembro, o que subestima o último ano de todos os municípios do mesmo modo."))
    h.append(par("A natureza dos repasses sem convênio, regular ou discricionária, segue a classificação do levantamento principal, feita por unidade gestora e ação com os pagamentos de 2026. Emendas parlamentares, apoio a entidades privadas "
                 "e sedes e estrutura administrativa do Estado e de outros Poderes ficam fora. A série de convênios começa em 2021 porque, antes disso, os pagamentos por convênio não são rastreáveis nos dados abertos. "
                 "A posição de Vitória é a última em cinco dos seis anos e a terceira menor em 2024, de modo que a conclusão se apoia no acumulado e não em um ano isolado. A auditoria independente do levantamento confere que os totais de 2026 coincidem com os dos PDFs municipais."))
    h.append(par("Os cenários de valor são referências de tratamento igual, e não estimativas de custo de projeto. O fluxo de dezoito meses usa o ritmo de 2026, porque o orçamento de 2027 não informa o município, e a faixa de cada frente do cardápio sai dos quartis dos convênios do concedente. "
                 "O investimento direto localizado só é comparável de 2024 em diante, porque o orçamento passou a informar o município aos poucos. A parcela localizada foi de 3% do investimento em 2021 e 2022, 11% em 2023, 27% em 2024, 30% em 2025 e 39% em 2026. "
                 "Os precedentes foram classificados por palavras-chave do objeto, e os exemplos citados foram lidos um a um. As informações sobre o Fundo Cidades, o Procidades e a vedação eleitoral vêm de fontes públicas externas e precisam ser confirmadas."))
    return h


def secao_final(d):
    a, C = d["alvo"], d["cenarios"]
    fl = {x["chave"]: x for x in C["fluxo"]}
    h = [CondPageBreak(60 * mm), Paragraph(esc("8. Considerações finais e próximos passos"), ST["obsh"])]
    h.append(par(f"{a} recebe do Estado uma fração mínima do que o seu tamanho justificaria, e o pedido de {valor_txt(fl['pop']['pedido'])} em dezoito meses devolve ao município a parcela da população no fluxo que o Estado já distribui. "
                 f"A implicação para a gestão é combinar, na conversa com o governador, o argumento da distorção, que cabe em uma página, com um cardápio de obras de execução rápida, que dá ao governo o que anunciar antes de 2028. "
                 f"Os limites são os do levantamento. Os dados de 2026 vão só até 2 de dezembro, e o orçamento localiza apenas parte do investimento direto. A montagem do pedido e as prioridades da prefeitura são hipóteses, "
                 f"e as regras do Fundo Cidades de 2027 e do Procidades precisam ser confirmadas. O passo seguinte é validar as prioridades com as secretarias, levantar os pleitos já protocolados e preparar, no primeiro trimestre de 2027, "
                 f"os projetos básicos das frentes de execução mais rápida."))
    return h


def anexo_ranking(d):
    cab = ["#", "Município", "Microrregião", "População", "Convênios e auxílios (R$ mi)", "Repasses sem convênio (R$ mi)", "Total (R$ milhões)", "Por hab. (R$)", "2026 por hab. (R$)"]
    linhas = []
    for i, r in enumerate(d["ranking"]):
        b = r["nome"] == d["alvo"]
        t = lambda x: f"<b>{x}</b>" if b else x                                                      # noqa: E731
        linhas.append([cel(t(str(i + 1))), cel(t(esc(r["nome"]))), cel(t(esc(r["micro"]))), cel(t(num(r["pop"])), True), cel(t(mi(r["conv"])), True), cel(t(mi(r["rep"])), True),
                       cel(t(mi(r["total"])), True), cel(t(num(r["pc"])), True), cel(t(num(r["pc_26"])), True)])
    t = tabela(cab, linhas, [8 * mm, 34 * mm, 34 * mm, 17 * mm, 22 * mm, 22 * mm, 17 * mm, 14 * mm, 14 * mm], direita=(3, 4, 5, 6, 7, 8), retrato=True, finas=True)
    return [PageBreak(), Paragraph(esc("Anexo. Os 78 municípios, do que menos recebe ao que mais recebe por habitante (2021 a 2026)"), ST["obsh"])] + tabela_abnt(
        "Transferências voluntárias à prefeitura, 2021 a 2026", t, "SIGEFES; IBGE. Elaboração própria.", [f"{d['alvo']} em negrito."], retrato=True)


def main():
    alvo = next((a for a in sys.argv[1:] if not os.path.sep in a and not a.startswith("--")), "Vitória")
    saida = next((a for a in sys.argv[1:] if os.path.sep in a), os.path.join(R.RAIZ, "relatorios", "transferencias", "oportunidades"))
    d = json.load(open(os.path.join(R.DADOS, f"oportunidades-{slug(alvo)}.json"), encoding="utf-8"))
    os.makedirs(saida, exist_ok=True)
    R.reinicia()
    h = capa(d) + resumo(d) + secao_posicao(d) + secao_contrapontos(d) + secao_valor(d) + secao_precedentes(d) + secao_cardapio(d) + secao_calendario(d) + secao_metodo(d) + secao_final(d) + anexo_ranking(d)
    caminho = os.path.join(saida, f"oportunidades-{slug(alvo)}.pdf")
    R.doc_base(caminho, f"{alvo}: oportunidades de apoio do Estado", f"{alvo}: oportunidades de apoio do Estado · posição em {R.dt_longa(d['gerado_em'])} · fonte: Portal de Dados Abertos do ES (SIGEFES)").build(h)
    print("PDF em", caminho)


if __name__ == "__main__":
    main()
