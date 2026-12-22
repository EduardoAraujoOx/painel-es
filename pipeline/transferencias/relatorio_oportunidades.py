#!/usr/bin/env python3
"""PDF "Oportunidades de apoio do Estado para um município" (padrão: Vitória), a partir de data/transferencias/oportunidades-<slug>.json
(gerado por oportunidades.py). Reaproveita estilos e tabelas do relatorio.py. Requer reportlab.

Uso: python3 -I pipeline/transferencias/relatorio_oportunidades.py [Município] [saida]
"""
import json
import os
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
    mediana = sorted(r["pc"] for r in ordem)[n // 2]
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
    h = [Paragraph(esc("Resumo"), ST["obsh"])]
    h.append(par(f"De {d['janela'][0]} a {d['janela'][1]} o Estado pagou {valor_txt(C['estado_6_anos'])} a prefeituras e fundos municipais em convênios, auxílios e repasses discricionários, "
                 f"isto é, o dinheiro que se negocia e que não decorre de critério legal. {a} recebeu {valor_txt(C['recebido_6_anos'])}, o equivalente a {pct(C['recebido_6_anos'] / C['estado_6_anos'], 2)} do total, "
                 f"embora tenha {pct(C['pop_share'])} da população do Estado e {pct(C['cons_share'])} dos repasses constitucionais. Por habitante, são R$ {num(L['pc_6']['valor'])} contra uma mediana de "
                 f"R$ {num(L['pc_6']['mediana'])} nos 78 municípios. {a} ocupa a última posição do ranking nessa medida, e também no recorte dos quatro últimos anos, no de 2026 isolado, "
                 f"na razão sobre a receita corrente líquida e na razão sobre o que o município recebe de repasses constitucionais. A conclusão não depende de um critério escolhido a dedo: "
                 f"ela se repete em todas as medidas que mexem com a transferência à prefeitura. O que muda é a posição no investimento direto do Estado no território, porque o orçamento só localiza "
                 f"parte das obras, e esse ponto está tratado com ressalvas na seção 1."))
    h.append(par(f"Para dimensionar o pleito, a seção 3 compara {a} com referências crescentes. Se o município tivesse recebido o mesmo por habitante que a mediana das {len(C['grandes'])} outras cidades com 100 mil "
                 f"habitantes ou mais, teria recebido {valor_txt(es['grandes']['devido'])} a mais no período; com a mediana dos outros 77, {valor_txt(es['mediana']['devido'])}. Como a dívida acumulada não se paga "
                 f"em dezoito meses, o pedido proposto olha o fluxo: o que {a} receberia entre janeiro de 2027 e junho de 2028 se fosse tratado como os demais. Isso dá {valor_txt(fl['grandes']['pedido'])} no piso, "
                 f"{valor_txt(fl['pop']['pedido'])} no valor central (a parcela da população no fluxo anual do Estado, que em 2026 foi de {valor_txt(C['fluxo_estado_ano'])}) e {valor_txt(fl['mediana']['pedido'])} no teto. "
                 f"O valor central equivale a {pct(fl['pop']['sobre_fluxo_estado'])} do que o Estado deve pagar em transferências voluntárias no mesmo período, proporção compatível com o tamanho do município e que "
                 f"não exige que o Estado tire de ninguém mais do que a sua parcela."))
    h.append(par(f"Quanto ao que pedir, o Estado financia hoje sobretudo obras urbanas pela SEDURB (414 convênios com 73 municípios desde 2021, nenhum com {a}) e repasses fundo a fundo pelo Fundo Cidades "
                 f"({valor_txt(fc['total'])} a {fc['municipios']} municípios entre 2022 e 2026, dos quais {a} recebeu {mil(fc['alvo'])}, enquanto Serra recebeu {valor_txt(fc['pares']['Serra']['total'])}, Vila Velha "
                 f"{valor_txt(fc['pares']['Vila Velha']['total'])} e Cariacica {valor_txt(fc['pares']['Cariacica']['total'])}). A seção 5 reúne treze frentes com precedente em outros municípios, a faixa de valor que o "
                 f"precedente sustenta e o que dá para concluir antes do período eleitoral, e propõe uma montagem de referência do pedido central."))
    h.append(par("O prazo é a restrição que ordena tudo. A lei eleitoral proíbe, nos três meses anteriores ao pleito, a transferência voluntária de recursos do Estado aos municípios, ressalvadas as obras já em andamento. "
                 "Se o primeiro turno de 2028 for no primeiro domingo de outubro (dia 1º), o bloqueio começa em 1º de julho de 2028. Na prática, convênios precisam estar assinados no primeiro semestre de 2027 e "
                 "as obras fisicamente iniciadas antes de julho de 2028, o que favorece frentes com vigência curta e valor médio e obriga a fatiar as obras grandes em lotes."))
    return h


def secao_posicao(d):
    a, L = d["alvo"], {x["chave"]: x for x in d["lentes"]}
    h = [CondPageBreak(60 * mm), Paragraph(esc("1. Quanto o Estado transferiu e onde o município está"), ST["obsh"])]
    h.append(par(f"A medida principal é a transferência voluntária à prefeitura: convênios e auxílios do cadastro do SIGEFES e repasses sem convênio de natureza discricionária, sem emendas parlamentares e sem entidades privadas. "
                 f"São pagamentos a prefeituras e fundos municipais cujo valor o Estado decide. Ficam de fora os repasses que decorrem de lei ou de critério (cofinanciamento da assistência social, atenção básica, SAMU, contratualização, "
                 f"transporte escolar), porque não há o que negociar neles. Os pagamentos por convênio só são rastreáveis nos dados abertos a partir de 2021, que por isso abre a série."))
    h.append(Spacer(1, 2 * mm))
    h.append(grafico_barras(d["ranking"], a))
    h.append(Paragraph(esc("Figura 1. Transferências voluntárias à prefeitura por habitante, 2021 a 2026 (R$ de cada ano, sem correção)."), ST["notap"]))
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
                      f"As duas medidas de investimento direto do Estado são inconclusivas para ranking: o orçamento informa o município em 39% do investimento de 2026 (30% em 2025, 27% em 2024), e dezenas de municípios aparecem com zero. "
                      f"O investimento localizado em {a} é quase todo o Cais das Artes (R$ {num(sum(d['cais_das_artes'].values()) / 1e6, 1)} milhões em 2024 a 2026), equipamento cultural do próprio Estado; sem ele, o valor por habitante cai de R$ {num(L['inv']['valor'])} para R$ {num(L['inv_sem']['valor'])}."],
                     retrato=True))
    # série anual
    h.append(CondPageBreak(70 * mm))
    cab = ["Ano", "Estado, total pago", f"{a}, total pago", "Parcela do Estado", f"{a} por hab. (R$)", "Mediana por hab. (R$)", "Média dos outros por hab. (R$)"]
    linhas = [[str(s["ano"]), mi(s["estado"]), mi(s["alvo"]), pct(s["participacao_alvo"], 2), num(s["pc_alvo"]), num(s["pc_mediana"]), num(s["pc_media_outros"])] for s in d["serie"]]
    C = d["cenarios"]
    linhas.append(["Total", mi(C["estado_6_anos"]), mi(C["recebido_6_anos"]), pct(C["recebido_6_anos"] / C["estado_6_anos"], 2), num(L["pc_6"]["valor"]), num(L["pc_6"]["mediana"]), ""])
    t = tabela(cab, linhas, [14 * mm, 28 * mm, 26 * mm, 24 * mm, 26 * mm, 29 * mm, 35 * mm], direita=(1, 2, 3, 4, 5, 6), negrito=(len(linhas) - 1,), retrato=True, finas=True)
    h += tabela_abnt(f"Transferências voluntárias à prefeitura por ano: o Estado e {a} (R$ milhões)", t, "SIGEFES. Elaboração própria.",
                     [f"O total pago mais que triplicou entre 2021 e 2026 (de R$ {num(d['serie'][0]['estado'] / 1e6)} milhões para R$ {num(d['serie'][-1]['estado'] / 1e6)} milhões) e {a} não acompanhou: "
                      f"a parcela do município caiu de {pct(d['serie'][0]['participacao_alvo'], 2)} para {pct(d['serie'][-1]['participacao_alvo'], 2)}. Em 2026 os dados vão até a posição indicada na capa."], retrato=True)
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
    h = [CondPageBreak(80 * mm), Paragraph(esc("2. O que o Estado vai responder, e o que os dados dizem"), ST["obsh"])]
    ric = d["ricos"]
    aracruz = next(x for x in d["ranking"] if x["nome"] == "Aracruz")
    h.append(par(f"A primeira resposta previsível é que {a} é um município de receita alta e precisa menos. Há fundamento: a receita corrente líquida por habitante, R$ {num(d['rcl_pc_alvo'])}, está acima da mediana de R$ {num(d['rcl_pc_mediana'])}. "
                 f"Mas esse fato justificaria um desconto, não a exclusão. Entre os doze municípios de maior receita por habitante {a} é o que menos recebe, com R$ {num(ric[0]['pc'])} por habitante; o segundo, Presidente Kennedy, "
                 f"recebe R$ {num(ric[1]['pc'])}, e os demais de R$ {num(ric[2]['pc'])} a R$ {num(ric[-1]['pc'])}. Aracruz tem receita por habitante praticamente igual (R$ {num(aracruz['rcl_pc'])}) e recebeu R$ {num(aracruz['pc'])} por habitante, "
                 f"{num(aracruz['pc'] / d['lentes'][0]['valor'])} vezes o valor de {a}. Serra e Vila Velha, com receita por habitante menor, recebem mais, o que é coerente com um critério de necessidade fiscal; o que o critério não explica é que a diferença seja de "
                 f"{num(d['lentes'][0]['mediana'] / d['lentes'][0]['valor'])} vezes em relação à mediana."))
    h.append(par(f"A segunda é que o Estado já gasta muito na capital. Gasta, mas em equipamentos próprios (sedes, hospitais, o Cais das Artes), que o levantamento trata como estrutura do Estado e não como apoio ao município, "
                 f"pela mesma regra aplicada aos outros 77. O que o prefeito pode cobrar é o repasse que vira obra e serviço da cidade. Mesmo se o Cais das Artes fosse contado, {a} somaria R$ {num(d['lentes'][5]['valor'])} por habitante em 2024 a 2026 "
                 f"(voluntárias mais investimento localizado), contra mediana de R$ {num(d['lentes'][5]['mediana'])}, e continuaria em último."))
    h.append(par(f"A terceira é que as cidades grandes recebem menos por habitante por ganho de escala. A comparação com as nove outras cidades de 100 mil habitantes ou mais já considera isso: a mediana delas é "
                 f"R$ {num(d['cenarios']['estoque'][3]['pc'])} por habitante no período, {num(d['cenarios']['estoque'][3]['pc'] / d['lentes'][0]['valor'])} vezes o valor de {a}, e a segunda menor das grandes, Vila Velha, está em R$ {num(d['pares']['Vila Velha']['pc'])}."))
    h.append(par(f"A quarta é de método e merece resposta franca: o Estado pode dizer que o município não pleiteou. O Fundo Cidades funciona por pleito (projetos e pedidos de recursos enviados à Secretaria de Estado do Governo, "
                 f"com prazo, na edição de 2026 até 29 de julho, e condicionado à comprovação da aplicação dos recursos recebidos em 2022, 2023 e 2025). {a} recebeu {mil(fc['alvo'])} do fundo em cinco anos, R$ {num(fc['alvo_pc'], 2)} por habitante, "
                 f"{d['fundo_cidades']['posicao_menor']}ª menor posição entre os 78, com apenas Linhares e Presidente Kennedy sem recebimento. Os dados não dizem se o município deixou de pleitear ou se pleiteou e não foi atendido; "
                 f"vale a Prefeitura levantar os pleitos protocolados, porque a resposta muda o tom da conversa, de reparação para reorientação do fundo."))
    return h


def secao_valor(d):
    a, C = d["alvo"], d["cenarios"]
    h = [CondPageBreak(90 * mm), Paragraph(esc("3. Quanto pleitear"), ST["obsh"])]
    h.append(par("Há duas perguntas diferentes. A primeira é de quanto foi a diferença acumulada entre o que o município recebeu e o que receberia se fosse tratado como os demais, e serve de argumento. "
                 "A segunda é de quanto pedir para os próximos dezoito meses, e serve de proposta. A tabela seguinte responde à primeira com sete referências."))
    cab = ["Referência de tratamento igual", "Por hab. de referência (R$)", "Total devido a " + a + " (R$ milhões)"]
    linhas = [[cel(esc(x["titulo"])), cel(num(x["pc"]), True), cel(mi(x["devido"]), True)] for x in sorted(C["estoque"], key=lambda k: k["devido"])]
    t = tabela(cab, linhas, [100 * mm, 40 * mm, 42 * mm], direita=(1, 2), retrato=True, finas=True)
    h += tabela_abnt(f"Diferença acumulada de 2021 a 2026 entre o que {a} recebeu e o que receberia por cada referência", t, "SIGEFES; TCE-ES; IBGE. Elaboração própria.",
                     [f"O devido é a referência por habitante multiplicada pela população média ({num(d['populacao'])}) menos os R$ {num(C['recebido_6_anos'] / 1e6, 1)} milhões recebidos. A paridade populacional dá a {a} a parcela de "
                      f"{pct(C['pop_share'])} do total pago pelo Estado; a paridade pelo peso nos repasses constitucionais usa {pct(C['cons_share'])}, parcela que reflete o peso da cidade na arrecadação do ICMS."], retrato=True)
    h.append(par(f"A diferença acumulada vai de {valor_txt(min(x['devido'] for x in C['estoque']))} a {valor_txt(max(x['devido'] for x in C['estoque']))}, conforme a régua. A referência mais conservadora, a das cidades grandes, "
                 f"já dá {valor_txt(C['estoque'][3]['devido'])}, o que dispensa discutir qual régua é a justa: qualquer uma delas mostra uma diferença de centenas de milhões de reais."))
    h.append(par(f"Para o pedido, a conta é de fluxo. A janela útil vai de janeiro de 2027 a junho de 2028, {C['janela_meses']} meses. O Estado pagou {valor_txt(C['fluxo_estado_ano'])} em transferências voluntárias em 2026; "
                 f"em dezoito meses, no mesmo ritmo, serão {valor_txt(C['fluxo_estado_ano'] * C['janela_meses'] / 12)}. As três propostas abaixo dizem quanto {a} receberia desse fluxo em cada critério."))
    cab = ["Proposta", "R$ por hab. por ano", f"Pedido em {C['janela_meses']} meses (R$ milhões)", "Parcela do fluxo do Estado"]
    linhas = [[cel(esc(x["titulo"])), cel(num(x["pc_ano"]), True), cel(mi(x["pedido"]), True), cel(pct(x["sobre_fluxo_estado"]), True)] for x in C["fluxo"]]
    t = tabela(cab, linhas, [86 * mm, 30 * mm, 36 * mm, 30 * mm], direita=(1, 2, 3), retrato=True, finas=True)
    fl = {x["chave"]: x for x in C["fluxo"]}
    h += tabela_abnt(f"Pedido para {C['janela_meses']} meses, de janeiro de 2027 a junho de 2028", t, "SIGEFES; IBGE. Elaboração própria.",
                     [f"Os valores por habitante do piso e do teto são a mediana, em média anual de 2024 a 2026, das outras cidades grandes e dos outros 77 municípios. O central parte do fluxo de 2026 e da parcela da população."], retrato=True)
    h.append(par(f"O pedido deve ser apresentado pelo valor central, {valor_txt(fl['pop']['pedido'])}, o teto servindo de referência para quem quiser mais e o piso como o ponto abaixo do qual o município aceitaria continuar em último lugar. "
                 f"O central tem a vantagem de ser a regra mais simples de defender perante qualquer outro prefeito: cada cidade recebe, do que o Estado distribui, a parcela da população que tem. "
                 f"Ele ainda deixa a diferença histórica fora da mesa, o que permite oferecer ao governador uma saída política: o pedido não cobra o passado, apenas interrompe a distorção."))
    return h


def secao_precedentes(d):
    a = d["alvo"]
    h = [CondPageBreak(120 * mm), Paragraph(esc("4. O que o Estado financiou nos outros municípios"), ST["obsh"])]
    h.append(par(f"O catálogo reúne {num(d['n_convenios_catalogo'])} convênios e auxílios celebrados desde 2021 com prefeituras e fundos municipais, sem emendas, no valor pactuado de {valor_txt(d['pactuado_catalogo'])}. "
                 f"A coluna de prazo mostra a vigência mediana, e as duas últimas dizem quanto desses convênios, entre os que começaram há mais de dezoito meses, já tinha sido pago em 90% ou mais: é a evidência de que o "
                 f"dinheiro chega e a obra anda dentro do prazo."))
    cab = ["Concedente", "Convênios", "Municípios", "Valor total (R$ milhões)", "Mediana (R$ mil)", "Quartis (R$ mil)", "Vigência (meses)", "Pagos a 90% ou mais", f"{a}"]
    linhas = []
    for x in d["por_concedente"]:
        linhas.append([cel(esc(f"{x['sigla']}: {x['tema']}")), cel(num(x["n"]), True), cel(num(x["municipios"]), True), cel(mi(x["pactuado"]), True), cel(num(x["mediana"] / 1e3), True),
                       cel(f"{num(x['p25'] / 1e3)} a {num(x['p75'] / 1e3)}", True), cel(num(x["meses_vigencia"]), True), cel(pct(x["pct_90"], 0) if x["pct_90"] is not None else "n/d", True), cel(num(x["alvo"]), True)])
    t = tabela(cab, linhas, [48 * mm, 17 * mm, 17 * mm, 20 * mm, 15 * mm, 24 * mm, 14 * mm, 16 * mm, 14 * mm], direita=tuple(range(1, 9)), retrato=True, finas=True)
    h += tabela_abnt("Convênios e auxílios com prefeituras desde 2021, por secretaria concedente", t, "SIGEFES, cadastro de convênios e pagamentos por convênio. Elaboração própria.",
                     [f"Sem emendas parlamentares. A última coluna conta os convênios de {a} no período: são três, todos pequenos (R$ {num(sum(e['valor'] for e in d['convenios_do_alvo']) / 1e3)} mil no total), de Ciência e Tecnologia e Educação."], retrato=True)
    cab = ["Tipo de obra da SEDURB", "Convênios", "Municípios", "Valor total (R$ milhões)", "Mediana (R$ mil)", "Vigência (meses)", "Pagos a 90% ou mais"]
    linhas = [[cel(esc(x["subtema"])), cel(num(x["n"]), True), cel(num(x["municipios"]), True), cel(mi(x["pactuado"]), True), cel(num(x["mediana"] / 1e3), True), cel(num(x["meses_vigencia"]), True),
               cel(pct(x["pct_90"], 0) if x["pct_90"] is not None else "n/d", True)] for x in d["por_subtema"]]
    t = tabela(cab, linhas, [64 * mm, 18 * mm, 18 * mm, 24 * mm, 20 * mm, 18 * mm, 20 * mm], direita=tuple(range(1, 7)), retrato=True, finas=True)
    h += tabela_abnt("A Secretaria de Saneamento, Habitação e Desenvolvimento Urbano por tipo de obra", t, "SIGEFES. Elaboração própria.",
                     ["O tipo de obra foi lido do texto do objeto do convênio; uma obra que mistura drenagem e pavimentação aparece no primeiro tipo que a regra de leitura encontra."], retrato=True)
    # repasses fundo a fundo
    cab = ["Programa (unidade gestora e ação)", "Pago em 2024 a 2026 (R$ milhões)", "Municípios", f"{a} (R$ milhões)"]
    linhas = [[cel(esc(f"{x['ug']}: {x['acao']}")), cel(mi(x["pago"]), True), cel(num(x["municipios"]), True), cel(mi(x["alvo"]), True)] for x in d["programas_rep"]]
    t = tabela(cab, linhas, [104 * mm, 30 * mm, 20 * mm, 28 * mm], direita=(1, 2, 3), retrato=True, finas=True)
    fc = d["fundo_cidades"]
    h += tabela_abnt("Repasses discricionários sem convênio: os maiores programas", t, "SIGEFES, despesas. Elaboração própria.",
                     [f"O primeiro programa é o Fundo Cidades (Fundo Estadual de Apoio ao Desenvolvimento Municipal), que transfere ao fundo municipal de investimento de cada prefeitura. De 2022 a 2026 pagou {valor_txt(fc['total'])}; "
                      f"{a} recebeu {mil(fc['alvo'])}. Na tabela, o valor é o de 2024 a 2026. As duas linhas do Fundo de Apoio à Educação Infantil e ao Ensino Fundamental (FUNPAES) e a da Secretaria de Educação são cooperação com os municípios no ensino infantil e fundamental."], retrato=True)
    # investimento direto
    cab = ["Unidade gestora e ação", "Pago em 2024 a 2026 (R$ milhões)", "Municípios", f"{a} (R$ milhões)"]
    linhas = [[cel(esc(f"{x['ug']}: {x['acao']}")), cel(mi(x["pago"]), True), cel(num(x["municipios"]), True), cel(mi(x["alvo"]), True)] for x in d["investimento_direto"]]
    t = tabela(cab, linhas, [104 * mm, 30 * mm, 20 * mm, 28 * mm], direita=(1, 2, 3), retrato=True, finas=True)
    h += tabela_abnt("Investimento direto do Estado localizado em municípios: as maiores ações", t, "SIGEFES, orçamento da despesa. Elaboração própria.",
                     ["São obras executadas pelo Estado, não convênios. O orçamento localiza só parte do investimento (39% em 2026), de modo que os valores são piso. Sedes e estrutura administrativa de outros Poderes ficam de fora."], retrato=True)
    # grandes
    cab = ["Município", "Ano", "Conced.", "Objeto", "Pactuado (R$ milhões)", "Pago (%)", "Situação"]
    linhas = [[cel(esc(x["municipio"])), cel(str(x["ano"])), cel(esc(x["sigla"])), cel(esc(x["objeto"])), cel(mi(x["valor"]), True), cel(pct(x["pago"] / x["valor"], 0), True), cel(esc(x["situacao"]))] for x in d["maiores"]]
    t = tabela(cab, linhas, [27 * mm, 10 * mm, 15 * mm, 76 * mm, 19 * mm, 12 * mm, 23 * mm], direita=(4, 5), retrato=True, finas=True)
    h += tabela_abnt("Os dezoito maiores convênios com prefeituras desde 2021", t, "SIGEFES. Elaboração própria.",
                     [f"Serra, Cariacica, Vila Velha e Cachoeiro de Itapemirim concentram os maiores valores. Nenhum é de {a}."], retrato=True)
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
    h.append(par(f"As frentes abaixo têm todas precedente em outro município, com o valor e o ano. A faixa de valor sai dos quartis dos convênios de cada concedente e o prazo da vigência mediana; "
                 f"a coluna de execução diz quantos dos convênios de prazo até {MESES_JANELA} meses chegaram a 90% pagos. As prioridades de {a} que motivam as duas últimas frentes do primeiro bloco (população em situação de rua e "
                 f"acidentes com bicicletas elétricas) foram informadas pela Prefeitura e não foram verificadas nestes dados; as demais frentes são hipóteses a validar com a gestão."))
    cab = ["Pleito", "Precedente no Estado", "Faixa de valor", "Prazo e execução", "Onde pedir"]
    w = [38 * mm, 54 * mm, 28 * mm, 34 * mm, 28 * mm]

    def bloco(titulo, linhas):
        t = tabela(cab, linhas, w, retrato=True, finas=True)
        return [CondPageBreak(55 * mm), Paragraph(f"<b>{esc(titulo)}</b>", ST["ttp"]), t]

    A = [
        ficha("<b>Fundo Cidades: plano de aplicação em obras e equipamentos</b>",
              f"Serra {valor_txt(fc['pares']['Serra']['total'])}, Cariacica {valor_txt(fc['pares']['Cariacica']['total'])} e Vila Velha {valor_txt(fc['pares']['Vila Velha']['total'])} em 2022 a 2026; {a} {mil(fc['alvo'])}.",
              f"Da ordem de R$ 20 milhões por ano, o ritmo de Vila Velha ({valor_txt(fc['pares']['Vila Velha']['total'] / 5)} por ano).",
              "Transferência fundo a fundo, sem convênio; na edição de adaptação climática de 2023, seis meses após o depósito para iniciar a aplicação.",
              "Secretaria de Estado do Governo; edição lançada em maio de 2026, com pleito até 29 de julho, regras por decreto e portaria."),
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
              f"acolhimento por termos de fomento e cooperação com entidades, de R$ 15 mil a R$ 490 mil por ano (Albergue Martim Lutero, Cáritas); projeto emergencial de 2021, em geral R$ 300 mil por município, para {a}, Serra, Vila Velha e Cariacica.",
              "R$ 1 a 1,5 milhão para a obra do equipamento; custeio de acolhimento em centenas de milhares por ano.",
              "Obra pequena e de execução rápida; o custeio é o ponto frágil, porque o Estado cofinancia valores baixos. Pedir também a ampliação do cofinanciamento, que é regular.",
              "Secretaria de Trabalho, Assistência e Desenvolvimento Social, Fundo Estadual de Assistência Social."),
        ficha("<b>Esporte e lazer: quadras, ginásios, praças esportivas</b>",
              f"{fm(ex('esporte', 0))}; {fm(ex('esporte', 2))}.",
              f"R$ {num(cd['SESPORT']['p25'] / 1e3)} mil a R$ {num(cd['SESPORT']['p75'] / 1e6, 1)} milhão por obra; um pacote de cinco a oito obras fica perto de R$ 6 milhões.",
              f"Vigência mediana de {num(cd['SESPORT']['meses_vigencia'])} meses; {pct(cd['SESPORT']['pct_90'], 0)} chegaram a 90% pagos. A frente mais rápida do cardápio.",
              "SESPORT, convênio."),
        ficha("<b>Educação: CMEI, escolas, quadras escolares</b>",
              f"{fm(ex('educacao', 0))}; {fm(ex('educacao', 1))}. O FUNPAES já pagou R$ 2,9 milhões a {a}, para reforma de CMEI, e R$ 311,6 milhões a 74 municípios.",
              f"R$ {num(cd['SEDU']['p25'] / 1e3)} mil a R$ {num(cd['SEDU']['p75'] / 1e6, 1)} milhões por obra; escola nova ou obra com quadra, de R$ 5 a 15 milhões nos exemplos.",
              f"Vigência mediana de {num(cd['SEDU']['meses_vigencia'])} meses; {pct(cd['SEDU']['pct_90'], 0)} chegaram a 90% pagos.",
              "SEDU, convênio; FUNPAES por edital."),
        ficha("<b>Saúde: UPA, unidades e equipamentos</b>",
              f"{fm(ex('saude', 0))}; {fm(ex('saude', 1))}; ambulâncias e equipamentos em quase quarenta municípios.",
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
              "Programa de crédito do BANDES para investimento dos municípios, com garantia em receitas de ICMS e FPM; segundo o Governo do Estado, uma rodada anterior reuniu pedidos de R$ 138 milhões.",
              "Depende da capacidade de endividamento do município; não consultada neste levantamento.",
              "Contratação em meses; a obra fica por conta da prefeitura.",
              "BANDES, por edital."),
    ]
    h += bloco("Bloco C. Crédito, quando o apoio não for a fundo perdido", C_)
    h.append(Paragraph(esc("Fontes externas: Governo do Estado do ES (Fundo Cidades 2026, publicada em 29/05/2026; Procidades) e BANDES. As condições e os prazos do crédito e do Fundo Cidades de 2027 devem ser confirmados nas fontes."), ST["notap"]))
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
                     ["É uma montagem de partida, não uma recomendação fechada: os valores seguem os precedentes (um trecho de orla do tamanho do de Vila Velha, o ritmo anual do Fundo Cidades de Vila Velha, o porte de uma UPA) e as prioridades de uma gestão que "
                      "o levantamento não conhece. O que a prefeita escolher trocar de frente cabe na mesma soma."], retrato=True)
    assert abs(total - central) < 1.5, (total, central)
    return h


def secao_calendario(d):
    a = d["alvo"]
    h = [CondPageBreak(70 * mm), Paragraph(esc("6. Calendário e condições"), ST["obsh"])]
    h.append(par("A vedação eleitoral é o marco que organiza o pedido. O art. 73, VI, alínea a, da Lei 9.504/1997 veda, nos três meses anteriores ao pleito, a transferência voluntária da União aos Estados e Municípios e dos Estados aos Municípios, "
                 "ressalvados os recursos destinados a cumprir obrigação formal preexistente para execução de obra ou serviço em andamento e com cronograma prefixado, e os de emergência e calamidade pública. O TSE exige obra efetivamente em andamento, e não apenas cronograma, e pareceres da "
                 "Advocacia-Geral da União, sobre transferências da União, leem que a obra deve ter início físico anterior aos três meses. Com a eleição prevista para 1º de outubro de 2028, o bloqueio começaria em 1º de julho de 2028. Os fundamentos são jurisprudência e parecer, de modo que o jurídico da "
                 "Prefeitura deve confirmar a leitura vigente quando o calendário do TSE para 2028 for publicado."))
    h.append(par(f"O primeiro marco prático é o de 2027. O governo que toma posse em janeiro recebe um orçamento aprovado e executa pela dotação inicial, que costuma crescer ao longo do ano por créditos adicionais (em 2026 a execução das ações de repasse com base chegou a "
                 f"{pct(d['taxa_execucao_2026'], 0)} da dotação inicial). Pedidos entregues no primeiro trimestre entram na primeira programação financeira; pedidos depois de setembro disputam o que sobrar e dificilmente teriam obra iniciada antes de julho de 2028. "
                 f"O Fundo Cidades de 2026 teve pleito até 29 de julho; se o calendário se repetir, a edição de 2027 abriria em maio ou junho, o que é tarde para tudo que dependa de licitação. Convém pedir ao governador que a edição de 2027 seja antecipada ou "
                 f"que se firme convênio específico fora do edital."))
    h.append(par(f"No lado do município, a transferência voluntária exige a regularidade fiscal e previdenciária prevista no art. 25 da Lei de Responsabilidade Fiscal (certidões, prestações de contas em dia, limites constitucionais e de pessoal). "
                 f"O Fundo Cidades condiciona a liberação à comprovação da correta aplicação dos recursos recebidos em 2022, 2023 e 2025; no caso de {a}, as somas pequenas desses anos tornam a comprovação simples."))
    return h


def secao_metodo(d):
    a = d["alvo"]
    h = [CondPageBreak(60 * mm), Paragraph(esc("7. Método e limites"), ST["obsh"])]
    h.append(par(f"Os valores são pagamentos (pago e restos a pagar pagos no ano), não empenhos nem contratos, e vêm do Portal de Dados Abertos do ES. A população é a média simples de 2019 a 2026 do IBGE, igual para todos os anos, "
                 f"o que dá a {a} {num(d['populacao'])} habitantes. Valores nominais, sem correção pelo IPCA, o que subestima a distância nos primeiros anos e não altera a posição, que é a mesma em todos os anos."))
    h.append(par("A natureza dos repasses sem convênio (regular ou discricionária) segue a classificação do levantamento principal, por unidade gestora e ação, validada com a área técnica. Emendas parlamentares, apoio a entidades privadas e sedes e estrutura "
                 "administrativa do Estado e de outros Poderes ficam fora. A série de convênios começa em 2021 porque, antes, os pagamentos por convênio não são rastreáveis nos dados abertos."))
    h.append(par("O investimento direto localizado só é comparável de 2024 em diante, porque o orçamento passou a informar o município de forma gradual: 3% do investimento em 2021 e 2022, 11% em 2023, 27% em 2024, 30% em 2025 e 39% em 2026. "
                 "Por isso ele não entra no ranking principal. Os precedentes vêm do texto do objeto dos convênios, classificado por palavras-chave, e podem misturar tipos de obra; os exemplos citados foram lidos um a um. "
                 "As faixas de valor e a montagem do pedido são referências, não estimativas de custo de projeto. As informações sobre o Fundo Cidades de 2026, o Procidades e a vedação eleitoral vêm de fontes externas citadas no texto e devem ser confirmadas."))
    return h


def anexo_ranking(d):
    cab = ["#", "Município", "Microrregião", "População", "Convênios e auxílios (R$ milhões)", "Repasses discricionários (R$ milhões)", "Total (R$ milhões)", "Por hab. (R$)", "2026 por hab. (R$)"]
    linhas = []
    for i, r in enumerate(d["ranking"]):
        b = r["nome"] == d["alvo"]
        t = lambda x: f"<b>{x}</b>" if b else x                                                      # noqa: E731
        linhas.append([cel(t(str(i + 1))), cel(t(esc(r["nome"]))), cel(t(esc(r["micro"]))), cel(t(num(r["pop"])), True), cel(t(mi(r["conv"])), True), cel(t(mi(r["rep"])), True),
                       cel(t(mi(r["total"])), True), cel(t(num(r["pc"])), True), cel(t(num(r["pc_26"])), True)])
    t = tabela(cab, linhas, [8 * mm, 36 * mm, 34 * mm, 17 * mm, 20 * mm, 20 * mm, 17 * mm, 15 * mm, 15 * mm], direita=(3, 4, 5, 6, 7, 8), retrato=True, finas=True)
    return [PageBreak(), Paragraph(esc("Anexo. Os 78 municípios, do que menos recebe ao que mais recebe por habitante (2021 a 2026)"), ST["obsh"])] + tabela_abnt(
        "Transferências voluntárias à prefeitura, 2021 a 2026", t, "SIGEFES; IBGE. Elaboração própria.", [f"{d['alvo']} em negrito."], retrato=True)


def main():
    alvo = next((a for a in sys.argv[1:] if not os.path.sep in a and not a.startswith("--")), "Vitória")
    saida = next((a for a in sys.argv[1:] if os.path.sep in a), os.path.join(R.RAIZ, "relatorios", "transferencias", "oportunidades"))
    d = json.load(open(os.path.join(R.DADOS, f"oportunidades-{slug(alvo)}.json"), encoding="utf-8"))
    os.makedirs(saida, exist_ok=True)
    R.reinicia()
    h = capa(d) + resumo(d) + secao_posicao(d) + secao_contrapontos(d) + secao_valor(d) + secao_precedentes(d) + secao_cardapio(d) + secao_calendario(d) + secao_metodo(d) + anexo_ranking(d)
    caminho = os.path.join(saida, f"oportunidades-{slug(alvo)}.pdf")
    R.doc_base(caminho, f"{alvo}: oportunidades de apoio do Estado", f"{alvo}: oportunidades de apoio do Estado · posição em {R.dt_longa(d['gerado_em'])} · fonte: Portal de Dados Abertos do ES (SIGEFES)").build(h)
    print("PDF em", caminho)


if __name__ == "__main__":
    main()
