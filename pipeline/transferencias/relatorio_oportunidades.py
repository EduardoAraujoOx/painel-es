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
import pleitos as PL                                      # noqa: E402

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


# ---------------------------------------------------------------- dados de apoio
MONTAGEM = [("Fundo Cidades, plano de aplicação", 20), ("Requalificação de orla ou eixo urbano (um trecho)", 37), ("Drenagem e pavimentação de bairros, em lotes", 41),
            ("Mobilidade ativa e segurança viária (bicicletas elétricas)", 12), ("Encostas e redução de risco", 10), ("Acolhimento e Centro POP (situação de rua)", 3),
            ("Equipamentos de esporte, educação, saúde e cultura", 38)]


def ach(d, tema, mun, ano=None):
    for e in d["precedentes"][tema]["exemplos"]:
        if e["municipio"] == mun and (ano is None or e["ano"] == ano):
            return e
    raise KeyError((tema, mun, ano))


def pc_ano(d, nome, i=-1):
    v = d["pares"][nome]
    return v["anos"][i] / v["pop"]


def corta_palavra(t, n=88):
    t = " ".join(t.split())
    if len(t) <= n:
        return t
    return t[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


# ---------------------------------------------------------------- capa e sumário
def capa(d):
    a = d["alvo"]
    return [Spacer(1, 2 * mm), Paragraph(esc(f"{a} e o apoio financeiro do Estado"), ST["capa"]),
            Paragraph(esc("Quanto pedir ao governador, com que argumentos e com que cardápio de obras, a partir do que o Estado já financiou nos outros 77 municípios"), ST["capasub"]),
            Paragraph(esc(f"Posição dos dados: {R.dt_longa(d['gerado_em'])} (2026 até essa data). Elaboração própria a partir do Portal de Dados Abertos do Espírito Santo (SIGEFES)."), ST["sub"]),
            Spacer(1, 2 * mm)]


def sumario(d, rp):
    a, C = d["alvo"], d["cenarios"]
    L = {x["chave"]: x for x in d["lentes"]}
    fl = {x["chave"]: x for x in C["fluxo"]}
    es = {x["chave"]: x for x in C["estoque"]}
    anos_ultimo = sum(1 for s in d["serie"] if s["posicao_alvo"] == 1)
    h = [Paragraph(esc("Sumário executivo"), ST["obsh"])]
    h.append(par(f"{a} pode pedir ao governador {valor_txt(fl['pop']['pedido'])} para os 18 meses entre janeiro de 2027 e junho de 2028, em obras e equipamentos que o Estado já financiou em outros municípios. "
                 f"O valor é a parcela da população de {a} ({pct(C['pop_share'])}) no fluxo anual de transferências voluntárias do Estado, que somou {valor_txt(C['fluxo_estado_ano'])} em 2026. "
                 f"Isso dá R$ {num(fl['pop']['pc_ano'])} por habitante por ano, pouco acima do que Serra (R$ {num(pc_ano(d, 'Serra'))}) e Cariacica (R$ {num(pc_ano(d, 'Cariacica'))}) receberam em 2026. "
                 f"O pedido olha para frente e não cobra os seis anos anteriores, cuja diferença, de {valor_txt(es['grandes']['devido'])} a {valor_txt(es['mediana']['devido'])}, serve apenas de argumento."))
    h.append(par(f"O argumento mais sólido é a posição do município. De 2021 a 2026 {a} recebeu R$ {num(L['pc_6']['valor'])} por habitante em transferências voluntárias, contra mediana de R$ {num(L['pc_6']['mediana'])}, "
                 f"e ficou em último lugar entre os 78 em {anos_ultimo} dos 6 anos. A posição se repete quando o repasse é medido contra a receita corrente líquida. A capital responde por {pct(C['cons_share'])} dos repasses constitucionais do Estado "
                 f"e por apenas {pct(C['recebido_6_anos'] / C['estado_6_anos'], 2)} dos voluntários. Mesmo entre os doze municípios de maior receita por habitante, é a que menos recebe."))
    h.append(par("O Estado deve levantar quatro objeções: a capital é rica, o Estado já investe nela, cidades grandes recebem menos por escala e o município não pleiteou. As três primeiras têm resposta nos dados. "
                 "A quarta depende de um fato que os dados abertos não mostram, os pleitos que a Prefeitura protocolou sem ser atendida, e deve ser apurada antes da conversa (seção 3). "
                 "O prazo ordena o cardápio. A lei eleitoral veda transferências voluntárias a partir de 1º de julho de 2028, salvo obra já em andamento, e por isso os convênios saem no primeiro semestre de 2027 e as obras maiores entram em lotes."))
    mx = d["maiores"]
    cd = {x["sigla"]: x for x in d["por_concedente"]}
    h.append(par(f"O lastro para valores dessa ordem existe. O Estado celebrou {num(d['n_convenios_catalogo'])} convênios com prefeituras desde 2021, num total de {valor_txt(d['pactuado_catalogo'])}, e assinou obras de {valor_txt(mx[0]['valor'])} com {mx[0]['municipio']}, "
                 f"{valor_txt(mx[1]['valor'])} com {mx[1]['municipio']} e {valor_txt(mx[2]['valor'])} com {mx[2]['municipio']}. Nenhum dos {cd['SEDURB']['n']} convênios da Secretaria de Saneamento, Habitação e Desenvolvimento Urbano (SEDURB) é de {a}, "
                 f"e o Fundo Cidades pagou {mil(d['fundo_cidades']['alvo'])} à capital, contra {valor_txt(d['fundo_cidades']['pares']['Serra']['total'])} a Serra. O cardápio abaixo distribui o pedido central em sete frentes com precedente em outros municípios."))
    total26, livre26, tres, pedido_ano = numeros_substituicao(d, rp)
    h.append(par(f"Um segundo caminho é a substituição de fonte. Em 2026, até novembro, a Prefeitura empenhou {valor_txt(livre26)} de investimento com recursos próprios livres. Desse total, {pct(tres / livre26, 0)}, ou {valor_txt(tres)}, estão em três frentes que o Estado já financia em outros municípios: "
                 f"qualificação urbana e sistema viário, drenagem e orla. Se o Estado assumir etapas ainda não contratadas dessas obras, o caixa municipal fica livre para outras prioridades sem que se crie obra nova. "
                 f"A parcela de orla, drenagem e pavimentação do cardápio equivale a R$ {num(pedido_ano)} milhões por ano, um quinto do que a Prefeitura aplica nelas (seção 5). O anexo A traz três pleitos prontos para protocolo, que somam R$ 98 milhões."))
    linhas = [[cel(esc(k)), cel(num(v), True), cel(esc(c))] for (k, v), c in zip(MONTAGEM, [
        "Secretaria de Estado do Governo", "SEDURB", "SEDURB", "SEDURB e DETRAN-ES", "SEDURB", "Secretaria de Trabalho, Assistência e Desenvolvimento Social", "SESPORT, SEDU, Fundo Estadual de Saúde, SETUR e SECULT"])]
    linhas.append([cel("<b>Total</b>"), cel(f"<b>{num(sum(v for _, v in MONTAGEM))}</b>", True), cel("")])
    t = tabela(["Frente do cardápio", "R$ milhões", "Onde pedir"], linhas, [86 * mm, 22 * mm, 74 * mm], direita=(1,), retrato=True, finas=True)
    h += junto(tabela_abnt("O pedido central distribuído em sete frentes", t, "Elaboração própria, a partir das seções 2 e 4.",
                           [f"A soma de R$ {num(sum(v for _, v in MONTAGEM))} milhões arredonda o valor central de R$ {num(fl['pop']['pedido'] / 1e6, 1)} milhões. A distribuição é uma hipótese de partida, a validar com as secretarias da Prefeitura. "
                            f"Fora da soma ficam as obras que o próprio Estado executaria (DER-ES) e o crédito do BANDES."], retrato=True))
    h.append(par("Quatro conferências devem preceder a conversa com o governador. São elas os pleitos que a Prefeitura já protocolou, as regras e o prazo do Fundo Cidades de 2027, a data do primeiro turno de 2028 e as prioridades de cada secretaria. "
                 "Os números vêm do Portal de Dados Abertos do Estado, com 2026 até 2 de dezembro, e o pacote de dados que acompanha o relatório permite refazê-los. As hipóteses de valor e de prioridade são de partida, e a gestão municipal deve ajustá-las."))
    return h


# ---------------------------------------------------------------- 1. onde o município está
def secao_posicao(d):
    a, L, C = d["alvo"], {x["chave"]: x for x in d["lentes"]}, d["cenarios"]
    ric = d["ricos"]
    h = [CondPageBreak(110 * mm), Paragraph(esc("1. Onde o município está"), ST["obsh"])]
    h.append(par(f"{a} ocupa a última posição entre os 78 municípios em todas as medidas de repasse discricionário à prefeitura. A medida é a transferência voluntária, formada por convênios e auxílios do Sistema Integrado de Gestão das Finanças Públicas do "
                 f"Espírito Santo (SIGEFES) e por repasses sem convênio de natureza discricionária. Ficam de fora as emendas parlamentares, as entidades privadas e os repasses que decorrem de lei ou de critério, como o cofinanciamento da assistência social, "
                 f"porque neles o Estado não tem o que negociar. A série começa em 2021, primeiro ano em que os pagamentos por convênio são rastreáveis nos dados abertos."))
    h.append(Spacer(1, 1 * mm))
    h.append(grafico_barras(d["ranking"], a))
    h.append(Paragraph(esc(f"Figura 1. {a} recebeu R$ {num(L['pc_6']['valor'])} por habitante em seis anos, contra mediana de R$ {num(L['pc_6']['mediana'])}: transferências voluntárias à prefeitura por habitante, 2021 a 2026 (R$ correntes)."), ST["notap"]))
    escolha = ["pc_6", "pc_4", "pc_26", "rcl", "icms", "vol_inv"]
    cab = ["Medida", a, "Mediana dos 78", "Posição (1 = menor)"]
    linhas = []
    for x in (L[k] for k in escolha):
        f = (lambda v: f"R$ {num(v)}") if x["formato"] == "reais" else (lambda v: num(v, 2) + "%")
        linhas.append([cel(esc(x["titulo"])), cel(f(x["valor"]), True), cel(f(x["mediana"]), True), cel(f"{x['posicao']}ª de {x['de']}", True)])
    t = tabela(cab, linhas, [91 * mm, 26 * mm, 30 * mm, 35 * mm], direita=(1, 2, 3), retrato=True, finas=True)
    h += junto(tabela_abnt(f"Posição de {a} entre os 78 municípios em seis medidas", t, "SIGEFES (convênios, despesas e orçamento da despesa); Tribunal de Contas do Estado (receita corrente líquida). Elaboração própria.",
                           [f"A última medida soma o investimento direto localizado ao repasse e inclui o Cais das Artes (R$ {num(sum(d['cais_das_artes'].values()) / 1e6, 1)} milhões em 2024 a 2026), obra do próprio Estado. "
                            f"Isoladamente, o investimento direto localizado coloca {a} na posição {L['inv']['posicao']} de 78, mas o orçamento só informa o município em 39% desse investimento em 2026, e o indicador não serve de ranking."], retrato=True))
    h.append(par(f"A distância não é um artefato de critério nem de ano. {a} foi a menor em {sum(1 for s in d['serie'] if s['posicao_alvo'] == 1)} dos seis anos e a terceira menor em 2024, quando recebeu R$ {num(d['serie'][3]['pc_alvo'])} por habitante. "
                 f"O contraste com os repasses constitucionais é o dado mais eloquente. A cidade responde por {pct(C['cons_share'])} do que o Estado transfere por critério legal e recebe {pct(C['recebido_6_anos'] / C['estado_6_anos'], 2)} do que transfere por decisão. "
                 f"Em 2026 o Estado devolveu à capital R$ {num(L['icms']['valor'], 2)} de apoio discricionário para cada R$ 100 de repasse constitucional, contra mediana de R$ {num(L['icms']['mediana'], 2)}."))
    # pares compactos
    ordem = sorted(d["pares"].items(), key=lambda kv: kv[1]["pc"])
    cab = ["Município", "População", "Total 2021 a 2026 (R$ mi)", "Por hab. em 6 anos (R$)", "Por hab. em 2026 (R$)"]
    linhas = [[n, num(v["pop"]), mi(sum(v["anos"])), num(v["pc"]), num(v["anos"][-1] / v["pop"])] for n, v in ordem]
    t = tabela(cab, linhas, [44 * mm, 28 * mm, 38 * mm, 36 * mm, 36 * mm], direita=(1, 2, 3, 4), negrito=(0,), retrato=True, finas=True)
    h += tabela_abnt(f"{a}, a Região Metropolitana e as cidades com mais de 100 mil habitantes", t, "SIGEFES; IBGE. Elaboração própria.",
                     ["Estão na tabela os municípios da Região Metropolitana e as outras cidades com mais de 100 mil habitantes, mais Aracruz. Os dados de todos os 78 estão no Anexo."], retrato=True)
    return h


# ---------------------------------------------------------------- 2. quanto pedir
def secao_valor(d):
    a, C = d["alvo"], d["cenarios"]
    fl = {x["chave"]: x for x in C["fluxo"]}
    es = {x["chave"]: x for x in C["estoque"]}
    h = [CondPageBreak(100 * mm), Paragraph(esc("2. Quanto pedir"), ST["obsh"])]
    h.append(par(f"O pedido de {valor_txt(fl['pop']['pedido'])} é uma proposta para os próximos 18 meses e não a cobrança dos seis anos que ficaram para trás. As duas contas respondem a perguntas diferentes. "
                 f"A diferença acumulada de 2021 a 2026, entre o que {a} recebeu e o que receberia se fosse tratada como os demais, vai de {valor_txt(es['grandes']['devido'])} a {valor_txt(es['mediana']['devido'])}, conforme a régua. "
                 f"Ela prova a distorção e serve de argumento. O pedido aplica ao futuro um critério simples, o da participação da população no que o Estado distribui, e deixa o passado fora da mesa. "
                 f"Isso dá ao governador uma saída honrosa, pois permite interromper a distorção sem reconhecer uma dívida."))
    cab = ["Referência de tratamento igual", "Por hab. na referência (R$)", f"Diferença devida a {a} (R$ milhões)"]
    linhas = [[cel(esc(es[k]["titulo"])), cel(num(es[k]["pc"]), True), cel(mi(es[k]["devido"]), True)] for k in ("grandes", "rm", "pop", "mediana")]
    t = tabela(cab, linhas, [100 * mm, 40 * mm, 42 * mm], direita=(1, 2), retrato=True, finas=True)
    h += junto(tabela_abnt(f"Diferença acumulada de 2021 a 2026 entre o que {a} recebeu e o que receberia, em quatro réguas", t, "SIGEFES; IBGE. Elaboração própria.",
                           [f"O devido é a referência por habitante multiplicada pela população média ({num(d['populacao'])}) menos os R$ {num(C['recebido_6_anos'] / 1e6, 1)} milhões recebidos. As outras três réguas do cálculo (média ponderada, primeiro quartil e paridade pelo peso nos repasses constitucionais) "
                            f"ficam entre R$ {num(min(x['devido'] for x in C['estoque']) / 1e6, 1)} e R$ {num(max(x['devido'] for x in C['estoque']) / 1e6, 1)} milhões e constam do pacote de dados."], retrato=True))
    cab = ["Proposta para 18 meses", "R$ por hab. por ano", "Pedido (R$ milhões)", "Parcela do fluxo do Estado"]
    linhas = [[cel(esc(x["titulo"])), cel(num(x["pc_ano"]), True), cel(mi(x["pedido"]), True), cel(pct(x["sobre_fluxo_estado"]), True)] for x in C["fluxo"]]
    t = tabela(cab, linhas, [86 * mm, 30 * mm, 36 * mm, 30 * mm], direita=(1, 2, 3), retrato=True, finas=True)
    h += junto(tabela_abnt(f"Pedido para {C['janela_meses']} meses, de janeiro de 2027 a junho de 2028", t, "SIGEFES; IBGE. Elaboração própria.",
                           [f"O orçamento de 2027 não informa o município, e por isso o fluxo anual de {valor_txt(C['fluxo_estado_ano'])} é o de 2026. O piso e o teto usam a mediana por habitante, em média anual de 2024 a 2026, das outras cidades grandes e dos outros 77 municípios."], retrato=True))
    h.append(par(f"Três testes de razoabilidade sustentam o valor central. Primeiro, ele equivale a R$ {num(fl['pop']['pc_ano'])} por habitante por ano, nível próximo ao que Serra (R$ {num(pc_ano(d, 'Serra'))}) e Cariacica (R$ {num(pc_ano(d, 'Cariacica'))}) receberam em 2026. "
                 f"O pedido não exige de {a} um tratamento que o Estado não tenha dado a outra cidade grande. Segundo, ele equivale a {pct(fl['pop']['pedido'] / es['pop']['devido'], 0)} da diferença acumulada pela paridade populacional, fração modesta do que a distorção produziu. "
                 f"Terceiro, o valor é bruto, porque não desconta o que o município já recebe, e equivale a {num(fl['pop']['pedido'] / C['recebido_6_anos'], 1)} vezes tudo o que ele recebeu em seis anos. Isso dificulta o atendimento de uma só vez. "
                 f"Por isso a recomendação é apresentar o valor central como meta e o piso, de {valor_txt(fl['grandes']['pedido'])}, como o mínimo defensável, pois leva a capital à mediana das demais cidades grandes."))
    return h


# ---------------------------------------------------------------- 3. objeções
def secao_objecoes(d):
    a, L, C = d["alvo"], {x["chave"]: x for x in d["lentes"]}, d["cenarios"]
    fc = d["fundo_cidades"]
    ric = d["ricos"]
    aracruz = next(x for x in d["ranking"] if x["nome"] == "Aracruz")
    grandes = {n: v for n, v in d["pares"].items() if v["pop"] >= 100000 and n != a}
    menor = min(grandes.items(), key=lambda kv: kv[1]["pc"])
    h = [CondPageBreak(90 * mm), Paragraph(esc("3. O que o Estado pode objetar, e o que os dados respondem"), ST["obsh"])]
    h.append(par("As objeções previsíveis têm solidez desigual de resposta. As que dizem respeito ao porte e à receita da cidade se resolvem com os dados. A do investimento do Estado na capital se resolve em parte, e a dos pleitos depende de fatos que a Prefeitura deve levantar."))
    linhas = [
        [cel("<b>A capital é rica e precisa menos</b>"),
         cel(esc(f"A receita por habitante (R$ {num(d['rcl_pc_alvo'])}) supera a mediana (R$ {num(d['rcl_pc_mediana'])}) e justificaria um desconto, mas não o último lugar. Entre os 12 municípios de maior receita por habitante, {a} recebeu R$ {num(ric[0]['pc'])} e "
                     f"o segundo que menos recebeu, R$ {num(ric[1]['pc'])}. Aracruz, com receita quase igual, recebeu R$ {num(aracruz['pc'])}, ou {num(aracruz['pc'] / L['pc_6']['valor'])} vezes mais.")), cel("<b>Forte</b>")],
        [cel("<b>O Estado já investe na capital, como no Cais das Artes</b>"),
         cel(esc(f"O Cais é obra do Estado, não repasse à cidade, e a medida principal exclui o investimento direto de todos os municípios. Somando-o às transferências voluntárias, {a} acumula R$ {num(L['vol_inv']['valor'])} por habitante em 2024 a 2026, "
                     f"contra mediana de R$ {num(L['vol_inv']['mediana'])}, e continua em último. O Estado pode ainda dizer que equipamentos estaduais já beneficiam a cidade, e esse ponto não se refuta com estes dados.")), cel("<b>Média</b>")],
        [cel("<b>Cidades grandes recebem menos por habitante, por escala</b>"),
         cel(esc(f"A comparação já usa as {len(grandes)} outras cidades de 100 mil habitantes ou mais, cuja mediana é de R$ {num(C['estoque'][3]['pc'])} por habitante em seis anos, {num(C['estoque'][3]['pc'] / L['pc_6']['valor'])} vezes a de {a}. "
                     f"A que menos recebeu entre elas, {menor[0]}, teve R$ {num(menor[1]['pc'])}, {num(menor[1]['pc'] / L['pc_6']['valor'], 1)} vezes a de {a}.")), cel("<b>Forte</b>")],
        [cel("<b>O município não pleiteou</b>"),
         cel(esc(f"O Fundo Cidades funciona por pleito, com prazo, e {a} recebeu {mil(fc['alvo'])} em cinco anos, a {fc['posicao_menor']}ª menor posição por habitante entre 78. Os dados abertos não dizem se o município deixou de pleitear ou pleiteou e não foi atendido. "
                     f"A Prefeitura deve levantar os pleitos que protocolou: se houve pedido sem resposta, o argumento passa a ser o de reparação, e se não houve, o de reorientação do fundo.")), cel("<b>Depende dos fatos</b>")]]
    t = tabela(["Objeção do Estado", "O que os dados respondem", "Solidez"], linhas, [42 * mm, 120 * mm, 20 * mm], retrato=True, finas=True)
    h += tabela_abnt("Quatro objeções previsíveis e as respostas", t, "SIGEFES; Tribunal de Contas do Estado. Elaboração própria.", [], retrato=True)
    return h


# ---------------------------------------------------------------- 4. cardápio
def secao_cardapio(d):
    a = d["alvo"]
    cd = {x["sigla"]: x for x in d["por_concedente"]}
    sub = {x["subtema"]: x for x in d["por_subtema"]}
    fc = d["fundo_cidades"]
    P = d["precedentes"]
    fm = lambda e: f"{e['municipio']} ({e['ano']}), {mil(e['valor'])}"                                  # noqa: E731
    cp = sum(x["valor"] for x in P["situacao_rua"]["repasses"] if x["municipio"] == "Cariacica" and "CENTRO POP" in x["historico"].upper())
    feas = next(x for x in d["programas_rep"] if x["acao"].startswith("Ampliação e Adequação"))
    seg = sub["Ciclovia, mobilidade e sinalização"]
    enc = sub["Contenção de encostas e áreas de risco"]
    rap = cd["SEDURB"]["rapidos"]
    h = [CondPageBreak(100 * mm), Paragraph(esc("4. Cardápio de pleitos"), ST["obsh"])]
    h.append(par(f"O cardápio tem sete frentes, todas com precedente em outro município do Estado. Cada ficha traz o valor proposto, o que o Estado já financiou, a justificativa que o próprio Estado pode usar para atender e a objeção mais provável com a resposta. "
                 f"Os convênios de esporte têm vigência mediana de 12 meses, e as obras de pequeno porte das demais frentes cabem na janela. Drenagem, pavimentação, orla e encostas têm vigência típica de 24 meses e entram em lotes, "
                 f"com início físico antes de julho de 2028. As duas prioridades informadas pela Prefeitura, situação de rua e segurança viária das bicicletas elétricas, são as de menor valor e de precedente mais frágil. "
                 f"Os dados não permitem verificar a demanda de cada uma, e as demais frentes são hipóteses a validar com a gestão."))
    def f1(nome, valor, quem, prazo):
        return cel(f"<b>{esc(nome)}</b><br/>R$ {valor} milhões<br/>{esc(quem)}<br/>{esc(prazo)}")
    linhas = [
        [f1("Fundo Cidades: plano de aplicação", "20", "Secretaria de Estado do Governo", "Sem convênio; depende da edição de 2027"),
         cel(esc(f"{valor_txt(fc['total'])} a {fc['municipios']} municípios em 2022 a 2026: Serra {valor_txt(fc['pares']['Serra']['total'])}, Vila Velha {valor_txt(fc['pares']['Vila Velha']['total'])}, Cariacica {valor_txt(fc['pares']['Cariacica']['total'])}. {a} recebeu {mil(fc['alvo'])}.")),
         cel("É o instrumento desenhado pelo Estado para apoiar o investimento municipal, com finalidades amplas, e a capital é a 3ª menor por habitante."),
         cel("O município não pleiteou ou não comprovou edições anteriores. Resposta: levantar os pleitos, lembrar que os valores pequenos recebidos tornam a comprovação simples e pedir a antecipação da edição de 2027.")],
        [f1("Orla ou eixo urbano", "37", "SEDURB", "Um trecho; 24 a 36 meses"),
         cel(esc(f"Vila Velha, requalificação da orla ({mil(ach(d, 'orla_urbanizacao', 'Vila Velha', 2024)['valor'])} em 2024 e outro convênio de R$ 35,7 mi em 2026); {fm(ach(d, 'orla_urbanizacao', 'Marataízes'))}, ciclovia, praças e drenagem.")),
         cel("O Estado já financiou orla e ciclovia em municípios do litoral, em trechos, e a orla da capital tem uso turístico e metropolitano (a documentar)."),
         cel(esc(f"Obra grande não termina antes da eleição. Resposta: pedir um trecho com projeto pronto e início físico até junho de 2028. Só {pct(sub['Orla, praças e urbanização']['pct_90'], 0)} dos convênios de orla e praças antigos chegaram a 90% pagos, o que exige projeto maduro."))],
        [f1("Drenagem e pavimentação de bairros", "41", "SEDURB", f"Lotes de até {mil(rap['p75'])}; 12 a 18 meses"),
         cel(esc(f"{sub['Drenagem']['n'] + sub['Pavimentação']['n']} convênios em dezenas de municípios; mediana de {mil(sub['Drenagem']['mediana'])} em drenagem e {mil(sub['Pavimentação']['mediana'])} em pavimentação; {fm(ach(d, 'drenagem_pavimentacao', 'Aracruz'))}, macrodrenagem.")),
         cel("É a linha mais usada pelo Estado (414 convênios da SEDURB desde 2021), com valor e prazo padronizados, e resolve alagamentos, tema de saúde pública e proteção civil."),
         cel(f"A capital deve financiar sozinha. Resposta: entre os 12 mais ricos por habitante, é a que menos recebe, e o pedido é proporcional à população. Nos lotes rápidos, {pct(rap['pct_90'], 0)} chegaram a 90% pagos.")],
        [f1("Mobilidade ativa e segurança viária (bicicletas elétricas)", "12", "SEDURB e DETRAN-ES", "Sinalização e campanha; ciclovia, 24 meses"),
         cel(esc(f"{seg['n']} convênios de ciclovia, mobilidade e sinalização, de mediana {mil(seg['mediana'])}; ciclovia em {fm(ach(d, 'mobilidade', 'Serra', 2022))} e {fm(ach(d, 'mobilidade', 'Ponto Belo'))}; semáforos de Serra, R$ 4,1 mi (2014); campanha de educação para o trânsito, R$ 1,7 mi (2025, por emenda).")),
         cel("Segurança viária é tema de saúde pública, e o DETRAN-ES tem competência em educação para o trânsito. O pedido pode vir com meta de redução de acidentes."),
         cel("Sinalização é competência municipal e o precedente de campanha é pequeno. Resposta: propor projeto-piloto com indicadores, apresentar os dados de acidentes da Prefeitura (a levantar) e tratar o DETRAN-ES como parceiro, não como único financiador.")],
        [f1("Encostas e redução de risco", "10", "SEDURB", "Contenções menores; 24 meses"),
         cel(esc(f"{fm(ach(d, 'encostas', 'Colatina'))}; {fm(ach(d, 'encostas', 'Itaguaçu'))}; mediana de {mil(enc['mediana'])} em {enc['n']} convênios; a ação de atendimento à população em áreas de risco pagou R$ 35,6 mi a 24 municípios em 2024 a 2026.")),
         cel("Risco geológico é tema de proteção civil, em que o Estado já financia obras, e a intervenção é preventiva."),
         cel(f"Exige mapeamento e projeto. Resposta: priorizar áreas já mapeadas e contenções menores, porque só {pct(enc['pct_90'], 0)} desses convênios chegaram a 90% pagos.")],
        [f1("Acolhimento e Centro POP (situação de rua)", "3", "Secretaria de Trabalho, Assistência e Desenvolvimento Social", "Obra pequena; prazo a verificar"),
         cel(esc(f"Centro POP de Cariacica, {mil(cp)} em 2025 e 2026, por repasse sem convênio. A ação de ampliação da rede de equipamentos pagou {valor_txt(feas['pago'])} a {feas['municipios']} municípios em 2024 a 2026 e {mil(feas['alvo'])} a {a}. "
                     f"Acolhimento por entidades privadas, de R$ 15 mil a R$ 490 mil por ano, em parte por emenda.")),
         cel("O Estado já financia equipamentos da rede de assistência social, e a Prefeitura informa maior demanda de população em situação de rua (a documentar com dados próprios)."),
         cel("Assistência social é competência municipal, com cofinanciamento regular. Resposta: pedir investimento em equipamento, como no Centro POP de Cariacica, e deixar o custeio no cofinanciamento regular.")],
        [f1("Equipamentos de esporte, educação, saúde e cultura", "38", "SESPORT, SEDU, Fundo Estadual de Saúde, SETUR e SECULT", "Esporte, 12 meses; demais, a verificar"),
         cel(esc(f"Esporte: {cd['SESPORT']['n']} convênios, mediana de {mil(cd['SESPORT']['mediana'])}, {pct(cd['SESPORT']['pct_90'], 0)} pagos a 90%. Educação: {fm(ach(d, 'educacao', 'Cariacica'))}. Saúde: {fm(ach(d, 'saude', 'Itapemirim'))}, Unidade de Pronto Atendimento (UPA). "
                     f"Turismo: {fm(ach(d, 'turismo_cultura', 'Venda Nova do Imigrante'))}.")),
         cel("Valores pequenos e prazo curto: são as entregas que o governo pode inaugurar antes de 2028, o que as torna vantajosas para os dois lados."),
         cel("A capital já tem rede e o Estado prioriza o interior. Resposta: o critério é por habitante, e a capital atende a região metropolitana. Obras novas, como a UPA, demandam prazo maior, e convém combinar reformas e aquisições, como as ambulâncias de Pedro Canário (R$ 0,6 mi).")]]
    t = tabela(["Frente, valor e concedente", "O que o Estado já financiou", "Justificativa que o Estado pode usar", "Objeção provável e resposta"], linhas, [38 * mm, 52 * mm, 40 * mm, 52 * mm], retrato=True, finas=True)
    h += tabela_abnt("Sete frentes do cardápio, com precedente, justificativa e objeção", t, "SIGEFES (cadastro de convênios e despesas); notícias oficiais do Governo do Estado do ES. Elaboração própria.",
                     ["As faixas de valor usam os quartis dos convênios do concedente, e os percentuais de execução referem-se aos convênios iniciados há mais de 18 meses. As prioridades da Prefeitura e os valores propostos são hipóteses a validar."], retrato=True)
    der = next(x for x in d["investimento_direto"] if x["acao"].startswith("Obras de Implantação"))
    h.append(par(f"Duas alternativas ficam fora da soma. A primeira é pedir que o próprio Estado execute a obra, como faz o Departamento de Edificações e Rodovias (DER-ES). Ele aplicou {valor_txt(der['pago'])} em obras de implantação e pavimentação em {der['municipios']} municípios em 2024 a 2026, "
                 f"nenhuma em {a}, e firmou convênios de R$ 58 a 73 milhões com Colatina e Nova Venécia. A vantagem é não depender da capacidade da Prefeitura. O risco é depender de projeto e licitação do Estado antes de julho de 2028. "
                 f"A segunda alternativa é o crédito do Banco de Desenvolvimento do Espírito Santo (BANDES) aos municípios, o Procidades, que dispensa recurso a fundo perdido, mas depende da capacidade de endividamento. "
                 f"A rodada de 2019 reuniu pedidos de cerca de R$ 155 milhões de 27 prefeituras, com limite de R$ 25 milhões por projeto, e as condições atuais devem ser confirmadas com o banco."))
    return h


# ---------------------------------------------------------------- 5. substituição de fonte
def base_rp(rp):
    """Totais de investimento por origem de recurso e das três frentes candidatas (empenhado)."""
    p25, p26 = rp["por_ano"]["2025"], rp["por_ano"]["2026"]
    f = rp["frentes"]
    livres26 = {k: f[k]["livre_empenhada_2026"] for k in ("vias", "drenagem", "orla")}
    return p25, p26, livres26


def numeros_substituicao(d, rp):
    """Totais usados no sumário e na seção 5: investimento de 2026, parcela de recurso livre, três frentes e peso do pedido de orla e drenagem."""
    p26 = rp["por_ano"]["2026"]
    total, livre = p26["investimento_total"]["empenhada"], p26["investimento_por_fonte"]["livre"]["empenhada"]
    tres = sum(rp["frentes"][k]["livre_empenhada_2026"] for k in ("vias", "drenagem", "orla"))
    pedido_ano = (37 + 41) / (d["cenarios"]["janela_meses"] / 12)
    return total, livre, tres, pedido_ano


def secao_substituicao(d, rp):
    """Seção 5: projetos pagos com recurso próprio (TCE-ES) que o Estado poderia financiar no lugar da Prefeitura."""
    a = d["alvo"]
    p25, p26, livres26 = base_rp(rp)
    F = rp["frentes"]
    sub = {x["subtema"]: x for x in d["por_subtema"]}
    inv = lambda p, g: p["investimento_por_fonte"][g]["empenhada"]                                  # noqa: E731
    total26, livre26, tres, pedido_ano = numeros_substituicao(d, rp)
    h = [CondPageBreak(110 * mm), Paragraph(esc("5. Substituição de fonte: o que Vitória já paga com recurso próprio"), ST["obsh"])]
    h.append(par(f"Um segundo caminho consiste em pedir ao Estado que assuma obras que a Prefeitura hoje paga com o próprio caixa, o que libera recursos municipais para outras prioridades sem criar obra nova. "
                 f"Em 2026, até novembro, {a} empenhou {valor_txt(total26)} em investimentos, dos quais {valor_txt(livre26)} ({pct(livre26 / total26, 0)}) com recursos próprios livres, isto é, impostos e transferências de impostos sem vinculação. "
                 f"Três frentes concentram {valor_txt(tres)}, ou {pct(tres / livre26, 0)} desse total, e todas têm precedente de financiamento estadual em outros municípios: qualificação urbana e sistema viário, drenagem e orla. "
                 f"O pedido de R$ {num(37 + 41)} milhões do cardápio para orla, drenagem e pavimentação equivale a R$ {num(pedido_ano)} milhões por ano, {pct(pedido_ano * 1e6 / tres, 0)} do que a Prefeitura aplica por ano nessas frentes."))
    nomes = {"livre": "Recursos próprios livres", "vinculado_mde_saude": "Recursos próprios vinculados (educação e saúde)", "credito": "Operações de crédito", "transferencias_e_outros": "Transferências e outros recursos vinculados"}
    linhas = [[cel(esc(nomes[g])), cel(mi(inv(p25, g)), True), cel(mi(inv(p26, g)), True)] for g in nomes]
    linhas.append([cel("<b>Total de investimentos</b>"), cel(f"<b>{mi(p25['investimento_total']['empenhada'])}</b>", True), cel(f"<b>{mi(total26)}</b>", True)])
    t = tabela(["Origem do recurso (investimento empenhado)", "2025 (R$ milhões)", f"2026 até {['', 'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'][p26['meses']]} (R$ milhões)"],
               linhas, [100 * mm, 38 * mm, 44 * mm], direita=(1, 2), retrato=True, finas=True)
    h += junto(tabela_abnt(f"Investimentos de {a} por origem do recurso", t, "Portal de Dados Abertos do ES, Despesas dos municípios (TCE-ES, CidadES); dados declaratórios. Elaboração própria.",
                           ["Investimento é o grupo de natureza 4. O dado aberto traz a ação orçamentária e a fonte de recursos, mas não o contrato nem o nome da obra. O Portal da Transparência da Prefeitura, que traria o contrato, recusou o acesso automatizado em teste anterior, e o painel não contorna essa recusa."], retrato=True))
    f1, f2, f3 = F["vias"], F["drenagem"], F["orla"]
    par_ = lambda x: f"R$ {num(x / 1e6, 1)} milhões"                                                 # noqa: E731
    linhas = [
        [cel("<b>1. Qualificação urbana e sistema viário</b><br/>" + esc(f"Próprio livre: {par_(f1['livre_empenhada_2025'])} em 2025 e {par_(f1['livre_empenhada_2026'])} em 2026.")),
         cel(esc("A ação é um guarda-chuva e os dados abertos não separam as obras. Reportagens de dezembro de 2026 citam a requalificação da Rua Sete e da Gama Rosa, com drenagem, e o total de 27 km de vias, sem valores.")),
         cel(esc(f"{sub['Pavimentação']['n']} convênios de pavimentação em {sub['Pavimentação']['municipios']} municípios, de mediana {mil(sub['Pavimentação']['mediana'])}; Marataízes, R$ 67,0 mi com ciclovia, praças e drenagem (2022).")),
         cel("Pavimentar rua é tarefa típica do município. Resposta: o Estado já o faz em dezenas de municípios, e lotes de até R$ 2,4 mi com projeto pronto são o formato que ele mais executa.")],
        [cel("<b>2. Drenagem e macrodrenagem</b><br/>" + esc(f"Próprio livre: {par_(f2['livre_empenhada_2025'])} em 2025 e {par_(f2['livre_empenhada_2026'])} em 2026.")),
         cel(esc("Tribuna Online, de agosto de 2026: macrodrenagem da Grande Santo Antônio (R$ 139,6 mi), requalificação das estações de bombeamento (R$ 93,9 mi) e outras macrodrenagens previstas, estimadas em R$ 197 mi (Ilha de Santa Maria, Cruzamento, Monte Belo, Jucutuquara e Fradinhos). A fonte dos recursos não é informada. As previstas são os melhores candidatos, por ainda não estarem contratadas, o que se deve confirmar.")),
         cel(esc(f"{sub['Drenagem']['n']} convênios de drenagem em {sub['Drenagem']['municipios']} municípios; Aracruz, R$ 62,9 mi (2021), e Cachoeiro de Itapemirim, R$ 61,9 mi (2022).")),
         cel("A capital já faz drenagem em grande escala com o próprio caixa. Resposta: o pedido cobre uma fração do que ela aplica por ano, e a drenagem da capital protege a região metropolitana.")],
        [cel("<b>3. Orla (Vitória de Frente para o Mar)</b><br/>" + esc(f"Próprio livre: {par_(f3['livre_empenhada_2025'])} em 2025 e {par_(f3['livre_empenhada_2026'])} em 2026, além de {par_(f3['credito_empenhada_2025'])} e {par_(f3['credito_empenhada_2026'])} de crédito.")),
         cel(esc("A Gazeta, de dezembro de 2025: orlas de Santo Antônio, Mangue Seco e Resistência e segunda etapa do Canal de Camburi em planejamento, e urbanização da Beira-Mar a licitar. Os valores divulgados do Canal de Camburi divergem (R$ 122 mi e R$ 179 mi) e não pude confirmá-los. Uma reportagem de dezembro de 2026 que não pude abrir indicaria ordem de serviço em janeiro de 2027, e nesse caso a etapa já estará contratada.")),
         cel(esc("Vila Velha, requalificação da orla, R$ 37,1 mi (2024) e R$ 35,7 mi (2026); Marataízes, urbanização da lagoa com ciclovia e praças, R$ 67,0 mi (2022).")),
         cel("Obra grande não termina antes da eleição, e parte já é financiada por crédito. Resposta: pedir um trecho com início físico até junho de 2028 e deixar o crédito para o restante.")]]
    t = tabela(["Candidato e base de recurso próprio", "Projetos identificados", "Precedente do Estado", "Objeção provável e resposta"], linhas, [44 * mm, 56 * mm, 42 * mm, 40 * mm], retrato=True, finas=True)
    h += tabela_abnt("Três candidatos à substituição de fonte", t, "TCE-ES (CidadES); SIGEFES; Tribuna Online (3/8/2026); A Gazeta (17/12/2025); ES Hoje (17/12/2026). Elaboração própria.",
                     ["Valores de recurso próprio em investimento empenhado, em R$ milhões. As reportagens são a única fonte dos nomes e valores das obras, e a lista oficial de contratos por fonte de recurso deve vir da Prefeitura."], retrato=True)
    esc_ = F["escolas"]
    h.append(par(f"A substituição só funciona para etapas ainda não contratadas. O Estado financia a execução futura por convênio e, em regra, não ressarce o que o município já pagou, ponto que o decreto estadual de convênios deve confirmar. "
                 f"O Estado também pode objetar que a capital investe {valor_txt(livre26)} por ano de recurso livre e dispensa ajuda. A resposta é que o pedido corresponde a um quinto do gasto nas três frentes e que a diferença das transferências discricionárias, de R$ {num(L_pc(d))} por habitante contra R$ {num(L_med(d))}, não se explica só pela capacidade fiscal. "
                 f"Ficam de reserva as escolas, com {par_(esc_['vinculado_mde_saude_empenhada_2026'])} de recurso vinculado à educação em 2026, e a contenção de encostas, com {par_(F['encostas']['livre_empenhada_2026'])} de recurso livre. "
                 f"Fora do pedido ficam as ações de manutenção, as sentenças judiciais e a tecnologia da informação, que o Estado não costuma financiar."))
    return h


def L_pc(d):
    return next(x["valor"] for x in d["lentes"] if x["chave"] == "pc_6")


def L_med(d):
    return next(x["mediana"] for x in d["lentes"] if x["chave"] == "pc_6")


# ---------------------------------------------------------------- 6. grandes precedentes
def secao_precedentes(d):
    a = d["alvo"]
    cd = {x["sigla"]: x for x in d["por_concedente"]}
    h = [CondPageBreak(90 * mm), Paragraph(esc("6. Precedentes de grande valor"), ST["obsh"])]
    h.append(par(f"O Estado celebrou {num(d['n_convenios_catalogo'])} convênios e auxílios com prefeituras desde 2021, sem emendas, que somam {valor_txt(d['pactuado_catalogo'])}, e a Secretaria de Saneamento, Habitação e Desenvolvimento Urbano (SEDURB) responde por {cd['SEDURB']['n']} deles, "
                 f"em {cd['SEDURB']['municipios']} municípios, nenhum com {a}. Obras de R$ 35 a R$ 113 milhões foram contratadas em todos os anos, em drenagem, pavimentação e orla, e a tabela lista as oito maiores. "
                 f"O maior deles, de {valor_txt(d['maiores'][0]['valor'])} com {d['maiores'][0]['municipio']}, equivale a {pct(d['maiores'][0]['valor'] / d['cenarios']['fluxo'][1]['pedido'], 0)} do pedido central de {valor_txt(d['cenarios']['fluxo'][1]['pedido'])}, "
                 f"o que mostra que o Estado já assinou, com um só município e em um só instrumento, valores dessa ordem."))
    cab = ["Município", "Ano", "Conced.", "Objeto", "Pactuado (R$ mi)", "Pago (%)"]
    linhas = [[cel(esc(x["municipio"])), cel(str(x["ano"])), cel(esc(x["sigla"])), cel(esc(corta_palavra(x["objeto"]))), cel(mi(x["valor"]), True), cel(pct(x["pago"] / x["valor"], 0), True)] for x in d["maiores"][:8]]
    t = tabela(cab, linhas, [30 * mm, 11 * mm, 17 * mm, 90 * mm, 20 * mm, 14 * mm], direita=(4, 5), retrato=True, finas=True)
    h += tabela_abnt("Os oito maiores convênios com prefeituras desde 2021", t, "SIGEFES. Elaboração própria.",
                     [f"O DER-ES é o Departamento de Edificações e Rodovias do Espírito Santo. Os convênios de maior valor estão em Cariacica, Serra, Nova Venécia, Marataízes, Aracruz, Cachoeiro de Itapemirim, Colatina e Linhares. Nenhum é de {a}."], retrato=True)
    return h


# ---------------------------------------------------------------- 6. calendário e próximos passos
def secao_calendario(d):
    a = d["alvo"]
    h = [CondPageBreak(60 * mm), Paragraph(esc("7. Calendário, condições e próximos passos"), ST["obsh"])]
    h.append(par("A vedação eleitoral organiza o pedido. Ela começa em 1º de julho de 2028 se o primeiro turno ocorrer em 1º de outubro, data inferida porque o calendário do Tribunal Superior Eleitoral para 2028 ainda não foi publicado. "
                 "O artigo 73, VI, alínea a, da Lei 9.504/1997 veda, nos três meses anteriores ao pleito, a transferência voluntária dos Estados aos Municípios. Ficam ressalvados os recursos que cumprem obrigação formal preexistente para obra ou serviço em andamento "
                 "e com cronograma prefixado, além dos casos de emergência e calamidade pública. O Tribunal exige obra efetivamente em andamento, e não apenas cronograma. O jurídico da Prefeitura deve confirmar essa leitura."))
    h.append(par(f"O ano de 2027 decide o resultado, porque a janela para licitar e iniciar obras é curta. Pedidos entregues no primeiro trimestre entram na primeira programação financeira do governo estadual, que costuma executar acima da dotação inicial. "
                 f"Em 2026, as ações de repasse com base chegaram a {pct(d['taxa_execucao_2026'], 0)} da dotação. Pedidos feitos depois de setembro dificilmente terão obra iniciada antes de julho de 2028. "
                 f"Do lado do município, a transferência voluntária exige a regularidade fiscal prevista no artigo 25 da Lei de Responsabilidade Fiscal, e o Fundo Cidades condiciona a liberação à comprovação dos recursos recebidos em 2022, 2023 e 2025. "
                 f"Os próximos passos são levantar os pleitos já protocolados e validar as prioridades com as secretarias. Em seguida, convém acompanhar a abertura do Fundo Cidades de 2027, pois a edição de 2026 encerrou em 29 de julho, e preparar, no primeiro trimestre, os projetos das frentes de execução mais rápida. O anexo A traz os três pleitos prontos para encaminhar."))
    return h


# ---------------------------------------------------------------- 7. método e limites
def secao_metodo(d):
    a = d["alvo"]
    h = [CondPageBreak(50 * mm), Paragraph(esc("8. Método e limites"), ST["obsh"])]
    h.append(par(f"A variável é a transferência voluntária à prefeitura, medida pelo valor pago no ano. Os dados vêm do Portal de Dados Abertos do Estado, da receita corrente líquida do Tribunal de Contas do Estado e da população média de 2019 a 2026 do IBGE ({num(d['populacao'])} habitantes em {a}). "
                 f"Os valores são nominais. O ano de 2026 vai até 2 de dezembro, o que subestima o último ano de todos os municípios do mesmo modo. A série de convênios começa em 2021 porque, antes, os pagamentos por convênio não são rastreáveis."))
    h.append(par(f"O investimento direto localizado só é comparável a partir de 2024, porque o orçamento passou a informar o município aos poucos. A cobertura foi de 3% do investimento em 2021 e 2022, 11% em 2023, 27% em 2024, 30% em 2025 e 39% em 2026. "
                 f"Os precedentes foram classificados por palavras-chave do objeto, e os exemplos citados foram lidos um a um. Os investimentos próprios da Prefeitura vêm do dado declarado ao Tribunal de Contas do Estado, por ação e fonte de recursos, e os nomes e valores das obras vêm de reportagens, sem a lista oficial de contratos. As informações sobre o Fundo Cidades, o Procidades e a vedação eleitoral vêm de fontes públicas externas e precisam de confirmação. "
                 f"A montagem do pedido e as prioridades da Prefeitura são hipóteses. O pacote de dados que acompanha o relatório permite refazer todas as contas."))
    return h


# ---------------------------------------------------------------- anexo A: três pleitos
def pleitos_p(d, rp):
    """Conteúdo dos três pleitos, com os valores do cardápio (milhões de reais)."""
    m = dict(MONTAGEM)
    return PL.monta(d, rp, R.DADOS, {"orla": m["Requalificação de orla ou eixo urbano (um trecho)"], "vias": m["Drenagem e pavimentação de bairros, em lotes"], "fundo": m["Fundo Cidades, plano de aplicação"]})


def anexo_pleitos(d, rp):
    """Anexo A: três pleitos prontos para encaminhar (dois convênios da SEDURB e um pleito ao Fundo Cidades), com base legal, rito e fichas."""
    a = d["alvo"]
    P = pleitos_p(d, rp)
    sd, fu = P["sedurb"], P["fundo"]
    pp = P["pleitos"]
    h = [PageBreak(), Paragraph(esc("Anexo A. Três pleitos prontos para encaminhar ao Estado"), ST["obsh"])]
    h.append(par(f"Três pleitos somam R$ {num(P['total'], 1)} milhões, {pct(P['parcela_do_central'], 0)} do pedido central, e podem ser protocolados com poucas informações adicionais da Prefeitura. Dois seguem como convênios da Secretaria de Estado de Saneamento, Habitação e Desenvolvimento Urbano (SEDURB). Um é para uma etapa de orla, de R$ {num(pp[0]['valor'], 1)} milhões, e o outro para a pavimentação e drenagem de bairros em quatro lotes, de R$ {num(pp[1]['valor'], 1)} milhões. "
                 f"O terceiro vai ao Fundo Cidades, para macrodrenagem, no valor de R$ {num(pp[2]['valor'], 1)} milhões. "
                 f"Cada um financia obra futura de uma frente que a Prefeitura hoje paga com recursos próprios. O conjunto equivale a R$ {num(P['por_ano'], 1)} milhões por ano, {pct(P['parcela_das_tres_frentes'], 0)} do que {a} aplicou nessas frentes em 2026 com recursos livres. "
                 f"A legislação permite os três caminhos, com condições. Dois fatos limitam o desenho, pois a dotação de 2027 é pequena diante dos valores e o prazo do Fundo Cidades de 2026 já encerrou."))
    linhas = []
    for x in pp:
        linhas.append([cel(f"<b>{x['n']}. {esc(x['curto'])}</b>"), cel(esc(x["instrumento"].split(",")[0])), cel(f"<b>{num(x['valor'], 1)}</b>", True), cel(esc(x["ancora"].split(". ")[0] + ".")), cel(esc(x["desembolso"].split(", a validar")[0]))])
    linhas.append([cel("<b>Total</b>"), cel(""), cel(f"<b>{num(P['total'], 1)}</b>", True), cel(esc(f"{pct(P['parcela_do_central'], 0)} do pedido central de R$ {num(d['cenarios']['fluxo'][1]['pedido'] / 1e6, 1)} milhões.")), cel("")])
    t = tabela(["Pleito", "Instrumento", "Valor (R$ milhões)", "Âncora do valor", "Desembolso previsto"], linhas, [34 * mm, 40 * mm, 17 * mm, 52 * mm, 39 * mm], direita=(2,), retrato=True, finas=True)
    h += junto(tabela_abnt("Os três pleitos em síntese", t, "SIGEFES; TCE-ES; PLOA 2027 (PL 525/2026). Elaboração própria.",
                           ["O desembolso é hipótese de 60% em 2027 e 40% no primeiro semestre de 2028, a validar com o cronograma físico de cada obra."], retrato=True))

    h.append(tit("A.1 O que a legislação abre e o que falta conferir", 2))
    h.append(par("O convênio entre Estado e município é uma transferência voluntária no sentido da Lei de Responsabilidade Fiscal e segue o Decreto estadual 2.737-R/2011, que a Norma de Procedimento SCV 007, aprovada em novembro de 2025, ainda cita como base. "
                 "A Secretaria de Estado de Gestão e Recursos Humanos abriu em março de 2025 uma consulta pública sobre um novo decreto de convênios, e não localizei a sua publicação. O Fundo Cidades segue outro caminho, com plano de aplicação e, segundo a edição de 2022, repasse fundo a fundo. "
                 "Os dois exigem que o município esteja regular, e o quadro abaixo separa o que foi conferido no texto do que não foi."))
    lin = [
        [cel("<b>Lei Complementar 101/2000, art. 25</b>"), cel(esc("Define a transferência voluntária e exige dotação específica, regularidade com tributos e empréstimos devidos ao Estado, prestação de contas anterior, limites de educação, saúde, dívida e pessoal, e previsão de contrapartida. Veda o uso em finalidade diversa.")), cel("Texto conferido na fonte oficial.")],
        [cel("<b>Decreto 2.737-R/2011</b>"), cel(esc("Proposta de plano de trabalho (art. 12), contrapartida quando houver (art. 14), projeto executivo ou termo de referência antes da celebração (art. 15), regularidade do ente (art. 17), dotação específica (art. 20, §5º), análise da Secretaria de Controle em obras acima de R$ 3 milhões (art. 13) e análise jurídica (arts. 24 e 25).")), cel("Lido até o art. 28. Vigência confirmada pela Norma SCV 007. Novo decreto em consulta desde março de 2025.")],
        [cel("<b>Norma SCV 007 (Portaria SEGER 040-R/2025)</b>"), cel(esc("Rito completo do convênio no sistema SIGA, do credenciamento à publicação (quadro A.3).")), cel("Texto integral lido.")],
        [cel("<b>Lei Complementar 712/2013 e decreto do Fundo Cidades</b>"), cel(esc("Criam o fundo e regem os pleitos. A edição de 2026 fixa objetos, critérios e prazo por decreto e portaria que o Governo anunciou.")), cel("Lei citada em notícia oficial, texto não lido. Decreto e portaria sem número nas fontes.")],
        [cel("<b>Lei 9.504/1997, art. 73, VI, alínea a</b>"), cel(esc("Veda, nos três meses anteriores à eleição, a transferência voluntária dos Estados aos Municípios, salvo obra em andamento com cronograma e casos de emergência ou calamidade.")), cel("Texto lido só em resumo. Calendário do TSE de 2028 não localizado, e o primeiro turno em 1º de outubro (domingo) é inferência.")],
        [cel("<b>Enunciados CPGE 13, 14, 34 e 37</b>"), cel(esc("Transferência em período eleitoral, minutas padronizadas, prazo de vigência e convênios com municípios.")), cel("Citados na Norma SCV 007, texto não lido.")]]
    t = tabela(["Fundamento", "O que dispõe para o pleito", "Situação da conferência"], lin, [40 * mm, 92 * mm, 50 * mm], retrato=True, finas=True)
    h += junto(tabela_abnt("Base legal dos pleitos e situação da conferência", t, "Planalto; Governo do Espírito Santo; SEGER (Norma SCV 007). Elaboração própria.", ["A conferência do texto do decreto parou no art. 28. O art. 33, inciso V, que a leitura em resumo indica como vedação de despesa anterior à vigência do convênio, deve ser lido na íntegra."], retrato=True))
    h.append(par("A leitura do decreto por resumo sugere que o Estado não paga despesa anterior à vigência do convênio, e essa é a razão de os pleitos mirarem só etapas sem ordem de serviço. Se a Prefeitura já contratou o trecho, o convênio não substitui o caixa já gasto, e o pleito deve migrar para a etapa seguinte. "
                 "O Município também deve estar em dia com o artigo 25 da Lei de Responsabilidade Fiscal, o que o certificado do cadastro de convênios (CRCC) registra. A consulta pública do novo decreto vale um acompanhamento, pois a minuta pretende simplificar o rito e adequá-lo à Lei 14.133/2021."))

    h.append(tit("A.2 Dotação e calendário", 2))
    h.append(par(f"O convênio só nasce de um programa de trabalho com recursos na lei orçamentária, que a SEDURB cadastra no sistema em até 60 dias após a publicação da lei e disponibiliza no Portal de Convênios. "
                 f"A ação que financia obras urbanas nos municípios tem R$ {num(sd['ploa_2027'] / 1e6, 1)} milhões na proposta orçamentária de 2027 (PL 525/2026), contra R$ {num(sd['loa_2026'] / 1e6, 1)} milhões na lei inicial de 2026. "
                 f"Os pleitos 1 e 2, com 60% de desembolso em 2027, pedem R$ {num(P['sedurb_2027_pedido'] / 1e6, 1)} milhões, ou {pct(P['sedurb_parcela_da_ploa'], 0)} da dotação para 78 municípios. "
                 f"A dotação inicial cresce com créditos ao longo do ano, pois os pagamentos da ação somaram R$ {num(sd['pago'] / 1e6, 1)} milhões em 2026, e por isso o ofício ao Governador pede a suplementação de modo expresso."))
    h.append(par(f"O Fundo Cidades de 2026 foi lançado em 28 de maio, com prazo de 29 de julho para os projetos, e a edição está encerrada. O calendário de 2027 não foi divulgado, e as edições conhecidas abriram em janeiro de 2022 e em maio de 2026. "
                 f"A dotação do fundo na proposta de 2027 é de R$ {num(fu['ploa_2027'] / 1e6, 1)} milhões, menos da metade dos R$ {num(fu['loa_2026'] / 1e6, 1)} milhões da lei inicial de 2026, e o pleito de R$ {num(pp[2]['valor'], 1)} milhões equivale a {pct(P['fundo_parcela_da_ploa'], 0)} dela. "
                 f"O fundo pagou R$ {num(fu['pago'] / 1e6, 1)} milhões em 2026, o que mostra que também ele recebe créditos. Por isso o Fundo Cidades entra como terceiro pleito e complemento, com valor ancorado na média anual de Serra, Vila Velha e Cariacica, e deve ser protocolado quando a edição de 2027 abrir. "
                 f"A proposta orçamentária deve ser conferida contra a lei aprovada."))

    h.append(tit("A.3 Como se protocola cada caminho", 2))
    rito = [
        ["1", "Prefeitura", "Credenciar o Município no SIGA e manter o CRCC ativo. O credenciamento é requisito para propor, e o CRCC, com certidões e declarações válidas e sem inadimplência, é requisito para celebrar."],
        ["2", "Prefeitura", "Escolher, no Portal de Convênios, o programa de trabalho que a SEDURB disponibiliza depois da lei orçamentária, e conferir os critérios do programa."],
        ["3", "Prefeitura", "Cadastrar a proposta de plano de trabalho no SIGA, com objeto, metas, etapas, cronogramas físico e de desembolso, plano de aplicação e capacidade técnica (art. 12), acompanhada de projeto ou termo de referência (art. 15)."],
        ["4", "SEDURB e banco", "Abrir a conta específica. A SEDURB emite o Termo de Abertura de Conta e o Município registra a conta no SIGA antes de enviar a proposta."],
        ["5", "Prefeitura", "Enviar a proposta com o Checklist de Envio de Propostas assinado e os documentos nele listados, que ficam no Portal de Convênios (aba Ajuda) e não foram lidos."],
        ["6", "SEDURB", "Analisar a proposta, que pode voltar para complementação em prazo fixado, e aprová-la previamente, com assinatura do prefeito e do ordenador de despesas."],
        ["7", "SEDURB", "Providenciar a nota de reserva e a declaração de adequação à lei orçamentária, às diretrizes e ao plano plurianual. Sem dotação específica não há celebração."],
        ["8", "Procuradoria", "Analisar a minuta padrão e a lista de checagem da Lei 14.133, salvo dispensa prevista em enunciado. A Secretaria de Controle analisa obras acima de R$ 3 milhões."],
        ["9", "SEDURB e Prefeitura", "Designar o gestor, empenhar, assinar e publicar. O convênio passa a existir quando o SIGA registra o empenho, a assinatura e a publicação, e a Câmara Municipal é notificada em até dez dias."]]
    t = tabela(["Passo", "Quem", "O que fazer"], [[cel(x[0]), cel(esc(x[1])), cel(esc(x[2]))] for x in rito], [12 * mm, 30 * mm, 140 * mm], retrato=True, finas=True)
    h += junto(tabela_abnt("Rito do convênio no SIGA (pleitos 1 e 2)", t, "SEGER, Norma de Procedimento SCV 007, versão 01 (Portaria 040-R/2025); Decreto 2.737-R/2011. Elaboração própria.", [], retrato=True))
    h.append(par("O pleito do Fundo Cidades segue outro rito. Na edição de 2026, os municípios encaminharam à Secretaria de Estado do Governo, até 29 de julho, os projetos e pedidos com a documentação exigida. O repasse dependeu da comprovação da aplicação dos recursos recebidos em 2022, 2023 e 2025. "
                 "Os critérios citados foram impacto social, econômico e ambiental, alcance regional, condições de infraestrutura, áreas de risco e segurança hídrica. Entram ainda o número de pessoas beneficiadas, o Índice Firjan de Desenvolvimento Municipal e a receita per capita, sem pesos divulgados. "
                 "Os dois últimos desfavorecem Vitória, e o plano de aplicação deve se apoiar nos demais. Em 2022 o fundo exigia ainda fundo municipal com conselho gestor, e a Prefeitura deve verificar se a exigência permanece."))

    for x in pp:
        h.append(CondPageBreak(120 * mm))
        h.append(tit(f"A.{x['n'] + 3} {x['titulo']}", 2))
        campos = [("Instrumento", x["instrumento"]), ("Destinatário", x["destinatario"]), ("Objeto", x["objeto"]), ("Valor", x["valor_txt"]), ("Desembolso", x["desembolso"]), ("Âncora do valor", x["ancora"]),
                  ("Efeito sobre o caixa", x["efeito_caixa"]), ("Contrapartida", x["contrapartida"]), ("Documentos", x["docs"]), ("Pendências da Prefeitura", x["pend"])]
        t = tabela(["Campo", "Conteúdo"], [[cel(f"<b>{esc(k)}</b>"), cel(esc(v))] for k, v in campos], [34 * mm, 148 * mm], retrato=True, finas=True)
        h += junto(tabela_abnt(f"Ficha do pleito {x['n']}", t, "Elaboração própria, a partir de SIGEFES, TCE-ES e PLOA 2027. Os termos entre colchetes dependem de informação da Prefeitura.", [], retrato=True))
        h.append(par(x["fundamentacao"]))
        h.append(par("<b>Texto do pedido.</b> " + esc(x["pedido"])))

    h.append(CondPageBreak(60 * mm))
    h.append(tit("A.7 Ordem de protocolo e providências da Prefeitura", 2))
    h.append(par("Quatro providências dependem só da Prefeitura e decidem o prazo. A primeira é conferir o credenciamento no SIGA e a validade do CRCC, porque sem eles não há proposta nem convênio. "
                 "A segunda é escolher o trecho da orla, os quatro lotes e a etapa de macrodrenagem, confirmando que nenhum tem contrato assinado e que os projetos estão prontos. "
                 "A terceira é levantar os pleitos já protocolados e a prestação de contas dos repasses do Fundo Cidades de 2022, 2023 e 2025. A quarta é pedir à SEDURB os critérios do programa de 2027 e o checklist da proposta. "
                 "As minutas de ofício ao Governador e dos três pleitos estão no arquivo em Word que acompanha o relatório, com quatro campos entre colchetes para preencher."))
    h.append(par("A ordem recomendada começa pelo ofício ao Governador, enviado logo após a publicação da lei orçamentária de 2027, para pedir a suplementação da dotação e a prioridade dos três pleitos. "
                 "Os pleitos 1 e 2 seguem à SEDURB assim que o programa for disponibilizado, o que a norma fixa em até 60 dias da publicação da lei, e o pleito 3 aguarda a abertura do Fundo Cidades. "
                 "A vedação de 1º de julho de 2028 e o tempo de licitar em 2027 justificam não esperar o segundo semestre. Se o Estado reduzir o valor, a Prefeitura pode manter os três pleitos com menos trechos e lotes, o que preserva o objeto e a fundamentação."))
    return h


# ---------------------------------------------------------------- anexo B
def anexo_ranking(d):
    cab = ["#", "Município", "Microrregião", "População", "Convênios e auxílios (R$ mi)", "Repasses sem convênio (R$ mi)", "Total (R$ milhões)", "Por hab. (R$)", "2026 por hab. (R$)"]
    linhas = []
    for i, r in enumerate(d["ranking"]):
        b = r["nome"] == d["alvo"]
        t = lambda x: f"<b>{x}</b>" if b else x                                                      # noqa: E731
        linhas.append([cel(t(str(i + 1))), cel(t(esc(r["nome"]))), cel(t(esc(r["micro"]))), cel(t(num(r["pop"])), True), cel(t(mi(r["conv"])), True), cel(t(mi(r["rep"])), True),
                       cel(t(mi(r["total"])), True), cel(t(num(r["pc"])), True), cel(t(num(r["pc_26"])), True)])
    t = tabela(cab, linhas, [8 * mm, 34 * mm, 34 * mm, 17 * mm, 22 * mm, 22 * mm, 17 * mm, 14 * mm, 14 * mm], direita=(3, 4, 5, 6, 7, 8), retrato=True, finas=True)
    return [PageBreak(), Paragraph(esc("Anexo B. Os 78 municípios, do que menos recebe ao que mais recebe por habitante (2021 a 2026)"), ST["obsh"])] + tabela_abnt(
        "Transferências voluntárias à prefeitura, 2021 a 2026", t, "SIGEFES; IBGE. Elaboração própria.", [f"{d['alvo']} em negrito."], retrato=True)


def main():
    alvo = next((a for a in sys.argv[1:] if os.path.sep not in a and not a.startswith("--")), "Vitória")
    saida = next((a for a in sys.argv[1:] if os.path.sep in a), os.path.join(R.RAIZ, "relatorios", "transferencias", "oportunidades"))
    d = json.load(open(os.path.join(R.DADOS, f"oportunidades-{slug(alvo)}.json"), encoding="utf-8"))
    rp = json.load(open(os.path.join(R.DADOS, f"recursos-proprios-{slug(alvo)}.json"), encoding="utf-8"))
    os.makedirs(saida, exist_ok=True)
    R.reinicia()
    h = (capa(d) + sumario(d, rp) + secao_posicao(d) + secao_valor(d) + secao_objecoes(d) + secao_cardapio(d) + secao_substituicao(d, rp) + secao_precedentes(d) + secao_calendario(d) + secao_metodo(d) + anexo_pleitos(d, rp) + anexo_ranking(d))
    caminho = os.path.join(saida, f"oportunidades-{slug(alvo)}.pdf")
    R.doc_base(caminho, f"{alvo}: oportunidades de apoio do Estado", f"{alvo}: oportunidades de apoio do Estado · posição em {R.dt_longa(d['gerado_em'])} · fonte: Portal de Dados Abertos do ES (SIGEFES)").build(h)
    print("PDF em", caminho)
    try:
        import pleitos_docx
        print("Word em", pleitos_docx.gerar(pleitos_p(d, rp), d, os.path.join(saida, f"pleitos-{slug(alvo)}-minutas.docx")))
    except ImportError:
        print("python-docx não instalado: minutas em Word não geradas")


if __name__ == "__main__":
    main()
