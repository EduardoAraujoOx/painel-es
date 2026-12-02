#!/usr/bin/env python3
"""Gera o atlas das transferências do Estado aos municípios: um PDF navegável com a visão geral por tipo de instrumento, o ranking
dos 78 municípios (com link para cada um) e uma seção de detalhamento por município, mais um PDF por município. O texto fica nas
notas de rodapé das tabelas e nas observações da última página. Requer reportlab.

Uso: python3 pipeline/transferencias/relatorio.py [saida] [--so NOME_DO_MUNICIPIO]
Padrão de saída: relatorios/transferencias/<AAAA-MM-DD>/
"""
import json
import os
import re
import sys
import unicodedata

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, Flowable, Frame, KeepTogether, NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DADOS = os.path.join(RAIZ, "data", "transferencias")

FONTE, NEGRITO = "Helvetica", "Helvetica-Bold"
for reg, neg in (("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
                 ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")):
    if os.path.exists(reg) and os.path.exists(neg):
        pdfmetrics.registerFont(TTFont("Corpo", reg))
        pdfmetrics.registerFont(TTFont("CorpoB", neg))
        pdfmetrics.registerFontFamily("Corpo", normal="Corpo", bold="CorpoB")
        FONTE, NEGRITO = "Corpo", "CorpoB"
        break

CINZA = colors.HexColor("#555555")
LINK = "#0B3D91"
ST = {
    "titulo": ParagraphStyle("titulo", fontName=NEGRITO, fontSize=15, leading=18),
    "sub": ParagraphStyle("sub", fontName=FONTE, fontSize=8.5, leading=11, textColor=CINZA),
    "voltar": ParagraphStyle("voltar", fontName=FONTE, fontSize=8.5, leading=11, alignment=TA_RIGHT),
    "cel": ParagraphStyle("cel", fontName=FONTE, fontSize=7.3, leading=9.1),
    "celd": ParagraphStyle("celd", fontName=FONTE, fontSize=7.3, leading=9.1, alignment=TA_RIGHT),
    "cab": ParagraphStyle("cab", fontName=NEGRITO, fontSize=7.1, leading=8.8),
    "cabd": ParagraphStyle("cabd", fontName=NEGRITO, fontSize=7.1, leading=8.8, alignment=TA_RIGHT),
    "cabc": ParagraphStyle("cabc", fontName=NEGRITO, fontSize=7.1, leading=8.8, alignment=1),
    "tt": ParagraphStyle("tt", fontName=FONTE, fontSize=8.8, leading=11.5, spaceBefore=8, spaceAfter=3),
    "nota": ParagraphStyle("nota", fontName=FONTE, fontSize=7, leading=9, textColor=CINZA, spaceAfter=1),
    "obs": ParagraphStyle("obs", fontName=FONTE, fontSize=8, leading=10.6, spaceAfter=4, alignment=TA_LEFT),
    "obsh": ParagraphStyle("obsh", fontName=NEGRITO, fontSize=11, leading=14, spaceAfter=6),
    # retrato: letra maior, para leitura no celular
    "celp": ParagraphStyle("celp", fontName=FONTE, fontSize=8.4, leading=10.5),
    "celdp": ParagraphStyle("celdp", fontName=FONTE, fontSize=8.4, leading=10.5, alignment=TA_RIGHT),
    "cabp": ParagraphStyle("cabp", fontName=NEGRITO, fontSize=8.2, leading=10),
    "cabdp": ParagraphStyle("cabdp", fontName=NEGRITO, fontSize=8.2, leading=10, alignment=TA_RIGHT),
    "ttp": ParagraphStyle("ttp", fontName=FONTE, fontSize=9.6, leading=12.4, spaceBefore=8, spaceAfter=3),
    "notap": ParagraphStyle("notap", fontName=FONTE, fontSize=7.6, leading=9.8, textColor=CINZA, spaceAfter=1.5),
    "obsp": ParagraphStyle("obsp", fontName=FONTE, fontSize=8.8, leading=11.8, spaceAfter=5, alignment=TA_LEFT),
    "tituloc": ParagraphStyle("tituloc", fontName=NEGRITO, fontSize=17, leading=20),
}

NOME_TIPO = {"conv": "Convênio, acordo ou ajuste", "aux": "Auxílio ou subvenção", "rep": "Repasse a município sem convênio: apoio e programas",
             "inv": "Investimento direto do Estado no município", "inf": "Investimento direto localizado pelo objeto do contrato (inferido)", "ent": "Apoio a entidades privadas no município", "ppp": "Contrato de PPP no município",
             "reg": "Repasses regulares e vinculados"}
ORDEM_TIPOS_DISC = ["conv", "aux", "rep", "inv", "inf", "ent", "ppp"]


# ---------------------------------------------------------------- formatação
def semtravessao(t):
    """Sem travessão: pausa vira vírgula; faixas e nomes compostos ficam com hífen."""
    t = re.sub(r"\s[–—]\s", ", ", str(t))
    return t.replace("–", "-").replace("—", "-")


def esc(t):
    return semtravessao(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def brl(v):
    if v is None:
        return "n/d"
    s = f"{abs(v):,.0f}".replace(",", ".")
    return ("-" if v < 0 and round(abs(v)) else "") + s


def valor_txt(v):
    """R$ 20,07 bilhões, R$ 405,5 milhões, R$ 1,9 milhão (singular até 1,99)."""
    a = abs(v)
    if a >= 1e9:
        return f"R$ {a / 1e9:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + (" bilhão" if a < 2e9 else " bilhões")
    if a >= 1e6:
        return f"R$ {a / 1e6:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".") + (" milhão" if a < 2e6 else " milhões")
    return f"R$ {brl(a)}"


def dt(s):
    return "n/d" if not s else f"{s[8:10]}/{s[5:7]}/{s[:4]}"


def slug(nome):
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()).strip("-")


def data_br(est):
    g = est["gerado_em"]
    return f"{g[8:]}/{g[5:7]}/{g[:4]}"


SIGLAS = {"Departamento de Edificações e de Rodovias do Estado do Espírito Santo": "DER-ES", "Sec. Saneamento, Habitação e Desenvolvimento Urbano": "SEDURB",
          "Sec. Agricultura, Abastecimento, Aquicultura e Pesca": "SEAG", "Sec. Esportes e Lazer": "SESPORT"}


def origem(txt):
    return SIGLAS.get(txt, txt)


def p(txt, estilo="cel"):
    return Paragraph(txt, ST[estilo])


# ---------------------------------------------------------------- tabelas (padrão ABNT/IBGE: sem fios verticais, sem fundo)
_TAB = [0]


def reinicia():
    _TAB[0] = 0


def tabela(cabecalho, linhas, larguras, direita=(), negrito=(), duplo=None, com_cabecalho=True, com_base=True, retrato=False, finas=False, zebra=False, grupos=()):
    """`linhas`: texto simples ou Paragraph. `negrito`: índices das linhas de dados em negrito. `grupos`: linhas de cabeçalho de grupo (fundo cinza claro).
    `duplo`: cabeçalho de dois níveis, lista de (texto, coluna_inicial, coluna_final). `finas`: fio cinza fino entre as linhas, para acompanhar a linha.
    `zebra`: fundo cinza muito claro em linhas alternadas. `retrato`: letra maior."""
    e_cel, e_celd, e_cab, e_cabd = ("celp", "celdp", "cabp", "cabdp") if retrato else ("cel", "celd", "cab", "cabd")
    dados = []
    if com_cabecalho:
        if duplo:
            linha = [""] * len(cabecalho)
            for texto, a, b in duplo:
                linha[a] = Paragraph(esc(texto), ST["cabc"])
            dados.append(linha)
        dados.append([Paragraph(esc(h), ST[e_cabd] if i in direita else ST[e_cab]) for i, h in enumerate(cabecalho)])
    n_topo = len(dados)

    def texto(x, negrito_):
        recuo = len(x) - len(x.lstrip(" "))
        t = esc(x.strip())
        return "&nbsp;" * recuo + (f"<b>{t}</b>" if negrito_ else t)

    for k, l in enumerate(linhas):
        b = k in negrito or k in grupos
        dados.append([x if isinstance(x, Paragraph) else Paragraph(texto(x, b), ST[e_celd] if i in direita else ST[e_cel]) for i, x in enumerate(l)])
    t = Table(dados, colWidths=larguras, repeatRows=n_topo)
    pad = 3.2 if retrato else 3
    est = [("VALIGN", (0, 0), (-1, -1), "TOP"),
           ("LEFTPADDING", (0, 0), (-1, -1), pad), ("RIGHTPADDING", (0, 0), (-1, -1), pad), ("TOPPADDING", (0, 0), (-1, -1), 2.6 if retrato else 2.1), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6 if retrato else 2.1)]
    if com_cabecalho:
        est += [("LINEABOVE", (0, 0), (-1, 0), 1.0, colors.black), ("LINEBELOW", (0, n_topo - 1), (-1, n_topo - 1), 0.6, colors.black)]
    if finas:
        for r in range(n_topo, len(dados) - 1):
            est.append(("LINEBELOW", (0, r), (-1, r), 0.25, colors.HexColor("#BDBDBD")))
    if zebra:
        for r in range(n_topo + 1, len(dados), 2):
            est.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#F1F1F1")))
    for g in grupos:
        est.append(("BACKGROUND", (0, n_topo + g), (-1, n_topo + g), colors.HexColor("#E6E6E6")))
    if com_base:
        est.append(("LINEBELOW", (0, -1), (-1, -1), 1.0, colors.black))
    if duplo and com_cabecalho:
        for texto_, a, b in duplo:
            if b > a:
                est.append(("SPAN", (a, 0), (b, 0)))
            est.append(("LINEBELOW", (a, 0), (b, 0), 0.4, colors.black))
    t.setStyle(TableStyle(est))
    return t


def tabela_abnt(titulo, tab, fonte, notas=(), resto=None, retrato=False):
    """Título numerado acima; fonte e notas abaixo. `resto`: últimas linhas da tabela, mantidas na mesma página das notas."""
    _TAB[0] += 1
    en, et = ("notap", "ttp") if retrato else ("nota", "tt")
    fim = [Spacer(1, 1.2 * mm), Paragraph(f"<b>Fonte:</b> {esc(fonte)}", ST[en])]
    for i, n in enumerate(notas):
        fim.append(Paragraph(f"<b>{'Nota' if len(notas) == 1 else 'Nota ' + str(i + 1)}:</b> {n}", ST[en]))
    out = [Paragraph(f"<b>Tabela {_TAB[0]}.</b> {esc(titulo)}", ST[et]), tab]
    out += [KeepTogether([resto] + fim)] if resto is not None else fim
    return out


FONTE_GERAL = "Portal de Dados Abertos do ES (SIGEFES): Convênios do Estado, Despesas e Orçamento da despesa 2026. Elaboração própria."


# ---------------------------------------------------------------- navegação
class Ancora(Flowable):
    """Marca o destino do link interno e a entrada do índice lateral do PDF."""
    def __init__(self, chave, titulo, nivel=0):
        super().__init__()
        self.chave, self.titulo, self.nivel = chave, titulo, nivel
        self.width = self.height = 0

    def draw(self):
        self.canv.bookmarkPage(self.chave)
        self.canv.addOutlineEntry(self.titulo, self.chave, self.nivel, closed=False)


def doc_base(caminho, titulo, rodape_txt, inicio="R"):
    """Documento com dois modelos de página: retrato ("R") para a visão geral, os municípios e as notas, e paisagem ("P") para as tabelas largas."""
    def rodape(canv, doc):
        w, _ = canv._pagesize
        canv.saveState()
        canv.setFont(FONTE, 7)
        canv.setFillColor(CINZA)
        canv.drawString(14 * mm, 8 * mm, rodape_txt)
        canv.drawRightString(w - 14 * mm, 8 * mm, str(doc.page))
        canv.restoreState()

    ret, pai = A4, landscape(A4)
    doc = BaseDocTemplate(caminho, pagesize=ret if inicio == "R" else pai, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=14 * mm, title=titulo, author="Painel Fiscal ES")
    modelos = {"R": PageTemplate(id="R", frames=[Frame(14 * mm, 14 * mm, ret[0] - 28 * mm, ret[1] - 26 * mm, id="fr", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)], onPage=rodape, pagesize=ret),
               "P": PageTemplate(id="P", frames=[Frame(15 * mm, 14 * mm, pai[0] - 30 * mm, pai[1] - 26 * mm, id="fp", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)], onPage=rodape, pagesize=pai)}
    ordem = [inicio] + [k for k in ("R", "P") if k != inicio]
    doc.addPageTemplates([modelos[k] for k in ordem])
    return doc


# ---------------------------------------------------------------- ordenação por magnitude
def magnitude(c):
    return (c.get("pago") or 0) + (c.get("a_liberar") or 0)


def tipos_ordenados(canais):
    return sorted([k for k in ORDEM_TIPOS_DISC if magnitude(canais[k]) > 0 or (canais[k].get("qtd") or 0) > 0], key=lambda k: -magnitude(canais[k]))


def total_disc(m, campo):
    return sum((m["canais"][k][campo] or 0) for k in ORDEM_TIPOS_DISC)


# ---------------------------------------------------------------- Tabela 1: visão geral
def pagina_visao_geral(est):
    ano = est["ano"]
    v = est["visao_geral"]
    disc = sorted([l for l in v["linhas"] if l["natureza"] == "disc"], key=lambda l: -magnitude(l))
    reg = next(l for l in v["linhas"] if l["natureza"] == "reg")
    linhas, neg = [], []

    def add(rot, qtd=None, pact=None, pago=None, libera=None, mun=None, negrito=False):
        if negrito:
            neg.append(len(linhas))
        linhas.append([rot, "" if qtd is None else str(qtd), "" if pact is None else brl(pact), "" if pago is None else brl(pago),
                       "" if libera is None else (libera if isinstance(libera, str) else brl(libera)), "" if mun is None else str(mun)])

    add("Discricionários (dentro do total)", negrito=True)
    for l in disc:
        add("   " + l["nome"], l["qtd"], l["pactuado"], l["pago"], "n/d" if l["a_liberar"] is None else l["a_liberar"], l["municipios"])
    sub_pago, sub_lib = sum(l["pago"] for l in disc), sum((l["a_liberar"] or 0) for l in disc)
    add("Subtotal dos discricionários", pago=sub_pago, libera=sub_lib, negrito=True)
    add("Regulares e vinculados (fora do total: força de lei, critério legal ou serviço contratado)", negrito=True)
    add("   Repasses regulares e vinculados", pago=reg["pago"], libera=reg["a_liberar"], mun=reg["municipios"])
    add("Total do escopo do levantamento", pago=sub_pago + reg["pago"], libera=sub_lib + reg["a_liberar"], negrito=True)
    larg = [80 * mm, 11 * mm, 26 * mm, 26 * mm, 26 * mm, 13 * mm]
    tab = tabela(["Tipo de instrumento", "Qtd", "Pactuado (R$)", f"Pago em {ano} (R$)", "A liberar (R$)", "Mun."], linhas, larg, direita=(1, 2, 3, 4, 5), negrito=neg, retrato=True, finas=True)
    h = [Paragraph("Transferências do Estado aos municípios capixabas", ST["titulo"]),
         Paragraph(f"Atlas por tipo de instrumento · posição em {data_br(est)}", ST["sub"]), Spacer(1, 3 * mm)]
    fora = [f for f in v["fora"] if f["pago"]]
    total, dentro = v["total_orcamento"], sub_pago + reg["pago"]
    fora_total = total - dentro
    curto = {"Aplicação direta de custeio": "custeio, pessoal e dívida do próprio Estado", "Investimentos diretos intermunicipais": "investimentos diretos intermunicipais", "Investimentos diretos sem município identificado": "investimentos diretos sem município identificado (equipamentos, bens, serviços e obras sem lugar no texto)", "Investimentos diretos que o orçamento não localiza": "investimentos diretos sem município no orçamento",
             "Entidades privadas: manutenção": "manutenção da rede hospitalar e contratos de saúde com entidades privadas", "Entidades privadas sem município": "demais repasses a entidades privadas sem município",
             "Empresas privadas": "empresas privadas, sobretudo o subsídio ao transporte público", "Consórcios": "consórcios públicos", "Transferências à União": "transferências à União, a Estados e ao exterior",
             "Aplicação entre órgãos": "aplicação entre órgãos e com recursos de outros entes", "Reservas": "reservas a definir"}

    def rotulo(nome):
        return next((c for k, c in curto.items() if nome.startswith(k)), nome)
    itens = "; ".join(f"{rotulo(f['nome'])}, {valor_txt(f['pago'])}" for f in sorted(fora, key=lambda f: -f["pago"]))
    h += tabela_abnt(f"Recursos do Estado destinados aos municípios em {ano}, por tipo de instrumento", tab, FONTE_GERAL, [
        "Qtd: instrumentos vigentes ou a iniciar. Pactuado: valor original mais aditivos de valor dos instrumentos vigentes. Pago: inclui restos a pagar de exercícios anteriores. "
        "A liberar: saldo do pactuado nos convênios e auxílios; empenhado e ainda não pago nos repasses; dotação ainda não empenhada nos investimentos, PPP e apoio a entidades. Mun.: municípios com valor.",
        f"Fora do levantamento: {valor_txt(fora_total)} de {valor_txt(total)} pagos no orçamento estadual de {ano} ({100 * fora_total / total:.0f}%), a saber: {itens}; "
        f"e a diferença entre as fontes nas modalidades 40, 41 e 42 ({valor_txt(v['diferenca_fontes'])}). Parte dos investimentos diretos sem município no orçamento foi atribuída a cidades pelo objeto do contrato ou pelo histórico do pagamento (inferido).",
        "Cada tipo de instrumento é a soma dos 78 municípios das tabelas seguintes. O total do escopo mais o que ficou de fora fecha com o orçamento estadual pago.",
        "Fontes: Portal de Dados Abertos do Governo do Estado do Espírito Santo, obtidas em " + data_br(est) + ". Metodologia de coleta, critérios de atribuição ao município e definições nas Notas metodológicas, ao final deste documento."], retrato=True)
    return h


# ---------------------------------------------------------------- Tabela 2: ranking com links
def pagina_ranking(est, ms):
    ano = est["ano"]
    ordem = sorted(ms, key=lambda x: -(total_disc(x, "pago") + total_disc(x, "a_liberar")))
    linhas = []
    for x in ordem:
        c = x["canais"]
        nome = f'<link href="#m_{x["ibge"]}" color="{LINK}">{esc(x["nome"])}</link>'
        linhas.append([Paragraph(nome, ST["cel"]),
                       str(c["conv"]["qtd"] or 0), brl(c["conv"]["pago"]), brl(c["conv"]["a_liberar"]),
                       str(c["aux"]["qtd"] or 0), brl(c["aux"]["pago"]), brl(c["aux"]["a_liberar"]),
                       brl(c["rep"]["pago"]), brl(c["inv"]["pago"]), brl(c["inf"]["pago"]), brl((c["ent"]["pago"] or 0) + (c["ppp"]["pago"] or 0)),
                       brl(total_disc(x, "pago")), brl(total_disc(x, "a_liberar")), brl(c["reg"]["pago"])])

    def soma(campo, ks):
        return sum((m["canais"][k][campo] or 0) for m in ms for k in ks)
    linhas.append(["Estado", str(int(soma("qtd", ["conv"]))), brl(soma("pago", ["conv"])), brl(soma("a_liberar", ["conv"])),
                   str(int(soma("qtd", ["aux"]))), brl(soma("pago", ["aux"])), brl(soma("a_liberar", ["aux"])),
                   brl(soma("pago", ["rep"])), brl(soma("pago", ["inv"])), brl(soma("pago", ["inf"])), brl(soma("pago", ["ent", "ppp"])),
                   brl(soma("pago", ORDEM_TIPOS_DISC)), brl(soma("a_liberar", ORDEM_TIPOS_DISC)), brl(soma("pago", ["reg"]))])
    larg = [36 * mm, 9 * mm, 20 * mm, 20 * mm, 8 * mm, 17 * mm, 17 * mm, 19 * mm, 20 * mm, 19 * mm, 17 * mm, 23 * mm, 23 * mm, 20 * mm]
    cab = ["Município", "Qtd", "Pago (R$)", "A liberar (R$)", "Qtd", "Pago (R$)", "A liberar (R$)", "Pago (R$)", "Pago (R$)", "Pago (R$)", "Pago (R$)", "Pago (R$)", "A liberar (R$)", "Pago (R$)"]
    duplo = [("Convênio, acordo ou ajuste", 1, 3), ("Auxílio ou subvenção", 4, 6), ("Repasse sem convênio", 7, 7), ("Investimento direto", 8, 8),
             ("Inv. inferido", 9, 9), ("Entidades e PPP", 10, 10), ("Total discricionário", 11, 12), ("Regular, fora do total", 13, 13)]
    tab = tabela(cab, linhas, larg, direita=tuple(range(1, 14)), negrito=(len(linhas) - 1,), duplo=duplo, finas=True, zebra=True)
    return tabela_abnt(f"Municípios capixabas por valor destinado em {ano} e a liberar, segundo o tipo de instrumento", tab, FONTE_GERAL, [
        f"Ordenado pela soma do pago em {ano} e do valor a liberar dos tipos discricionários. Clique no nome do município para ir ao detalhamento.",
        "A última linha é igual à Tabela 1. Inv. inferido: investimento direto localizado pelo objeto do contrato do SIGA (Notas metodológicas)."])


# ---------------------------------------------------------------- detalhamento de um município
def secao_municipio(m, est, com_link):
    ano = est["ano"]
    canais, itens, ibge = m["canais"], m["detalhe"], m["ibge"]
    topo = Table([[Paragraph(f'<a name="m_{ibge}"/>{esc(m["nome"])}', ST["tituloc"]),
                   Paragraph(f'<link href="#ranking" color="{LINK}">voltar ao ranking</link>' if com_link else "", ST["voltar"])]], colWidths=[132 * mm, 50 * mm])
    topo.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    h = [Ancora(f"m_{ibge}", m["nome"], 1 if com_link else 0), topo, Paragraph(f"{esc(m['micro'])} · posição em {data_br(est)}", ST["sub"]), Spacer(1, 2 * mm)]
    ordem = tipos_ordenados(canais)
    linhas = [[NOME_TIPO[k], "" if canais[k]["qtd"] is None else str(canais[k]["qtd"]), "" if canais[k]["pactuado"] is None else brl(canais[k]["pactuado"]),
               brl(canais[k]["pago"]), brl(canais[k]["a_liberar"])] for k in ordem]
    neg = [len(linhas)]
    linhas.append(["Total discricionário", "", "", brl(total_disc(m, "pago")), brl(total_disc(m, "a_liberar"))])
    tem_reg = magnitude(canais["reg"]) > 0
    if tem_reg:
        linhas.append(["Regulares e vinculados (fora do total)", "", "", brl(canais["reg"]["pago"]), brl(canais["reg"]["a_liberar"])])
    tab = tabela(["Tipo de instrumento", "Qtd", "Pactuado (R$)", f"Pago em {ano} (R$)", "A liberar (R$)"], linhas, [78 * mm, 12 * mm, 30 * mm, 31 * mm, 31 * mm], direita=(1, 2, 3, 4),
                 negrito=neg, retrato=True, finas=True)
    h += tabela_abnt(f"{m['nome']}: valores por tipo de instrumento", tab, FONTE_GERAL, ["Definições de pactuado, pago e a liberar nas observações da última página. Estes valores compõem a linha do município no ranking do atlas."], retrato=True)
    rows, grupos = [], []
    for k in ordem + (["reg"] if tem_reg else []):
        c = canais[k]
        grupos.append(len(rows))
        rows.append([NOME_TIPO[k] + (f" ({c['qtd']})" if c["qtd"] else ""), "" if c["pactuado"] is None else brl(c["pactuado"]), brl(c["pago"]), brl(c["a_liberar"])])
        its = sorted([i for i in itens if i["tipo"] == k], key=lambda i: -((i.get("pago") or 0) + (i.get("a_liberar") or 0) + (i.get("pactuado") or 0) * 1e-6))
        for i in its:
            desc = esc(i["titulo"]) + (" †" if i.get("emenda") else "") + (" *" if i.get("a_confirmar") else "")
            if i.get("ref"):
                desc = f"<b>{esc(i['ref'])}</b> {desc}"
            vig = f"{dt(i['inicio'])} a {dt(i['fim'])}" + (" (encerrado)" if i.get("situacao") == "Vigência encerrada" else "") if i.get("inicio") else ""
            sec = " · ".join(x for x in (origem(i["origem"]), vig, i.get("detalhe") or "") if x)
            celula = Paragraph(desc + (f'<br/><font size="7.1" color="#555555">{esc(sec)}</font>' if sec else ""), ST["celp"])
            sem_saldo = i.get("a_liberar") is None
            libera = "" if (sem_saldo and (not i.get("inicio") or i.get("situacao") == "Vigência encerrada")) else ("n/d" if sem_saldo else brl(i["a_liberar"]))
            rows.append([celula, "" if i.get("pactuado") is None else brl(i["pactuado"]), brl(i["pago"]), libera])
    cab_d = ["Instrumento ou ação", "Pactuado (R$)", f"Pago em {ano} (R$)", "A liberar (R$)"]
    larg_d = [97 * mm, 26 * mm, 29 * mm, 30 * mm]
    n_cauda = 2 if len(rows) > 4 else 0
    corpo, cauda = (rows[:-n_cauda], rows[-n_cauda:]) if n_cauda else (rows, [])
    tab = tabela(cab_d, corpo, larg_d, direita=(1, 2, 3), grupos=[g for g in grupos if g < len(corpo)], retrato=True, finas=True, com_base=not n_cauda)
    resto = tabela(cab_d, cauda, larg_d, direita=(1, 2, 3), grupos=[g - len(corpo) for g in grupos if g >= len(corpo)], com_cabecalho=False, retrato=True, finas=True) if n_cauda else None
    h += tabela_abnt(f"{m['nome']}: detalhamento por instrumento e ação, do maior para o menor valor dentro de cada tipo", tab, FONTE_GERAL, [
        "† emenda parlamentar estadual. * natureza a confirmar (Anexo A do atlas). n/d: celebrado antes de 2021, sem pagamento nos dados abertos. Linhas com fundo cinza: subtotal do tipo, igual à tabela anterior. "
        "Investimento, PPP e apoio a entidades são localizados pelo orçamento (o inferido, pelo contrato ou pelo pagamento) e não são repasses ao município. DER-ES: Departamento de Edificações e de Rodovias; SEDURB: Saneamento, Habitação e Desenvolvimento Urbano; SEAG: Agricultura; SESPORT: Esportes e Lazer."], resto=resto, retrato=True)
    return h


# ---------------------------------------------------------------- observações e anexos
def observacoes(est):
    ano = est["ano"]
    inf = est.get("inferidos") or {}
    tot, atr = inf.get("potencial") or 0, inf.get("atribuido") or 0
    pct_atr = f"{100 * atr / tot:.0f}%" if tot else "n/d"
    h = [Paragraph("Notas metodológicas", ST["obsh"])]
    notas = [
        ("Finalidade.", f"Este atlas reúne os recursos que o Estado do Espírito Santo destinou, em {ano}, a cada um dos 78 municípios capixabas de forma discricionária, para subsidiar o diálogo com os gestores municipais. "
         f"Os valores referem-se à posição de {data_br(est)}."),
        ("Escopo.", "Integram o levantamento: (i) os instrumentos de transferência celebrados com entes municipais, a saber, convênios, acordos, ajustes, auxílios e subvenções; (ii) os repasses a município sem instrumento formal, "
         "classificados como discricionários; e (iii) as despesas do Estado localizadas no território do município, a saber, investimentos diretos, contratos de parceria público-privada e apoio a entidades privadas sem fins lucrativos. "
         "Os repasses regulares e vinculados, executados por força de lei, de critério legal ou de contrato, são apresentados à parte e não compõem o total. As demais despesas do orçamento estadual estão fora do levantamento e são discriminadas na visão geral do atlas."),
        ("Fontes e coleta.", "Os dados são públicos e foram obtidos do Portal de Dados Abertos do Governo do Estado do Espírito Santo: cadastro de convênios do SIGEFES, com aditivos e pagamentos por instrumento; execução da despesa; orçamento da despesa de "
         f"{ano}; e contratos e empenhos do SIGA. O SIGA registra contratos de aquisição, não transferências a municípios; é usado apenas para identificar o objeto das obras. A coleta é reprodutível por rotina própria, e o total apurado é conciliado com o orçamento estadual pago."),
        ("Atribuição ao município.", "Instrumentos e repasses: o cadastro não informa o município do convenente, de modo que foi considerado municipal aquele cujo pagamento o Estado classificou nas modalidades de aplicação 40, 41 ou 42, ou cujo nome identifica ente da administração municipal; "
         "entidades privadas e consórcios intermunicipais foram excluídos. Despesas localizadas: ações do orçamento com município informado no localizador de gasto. "
         f"Localização inferida: as obras e as aquisições de imóveis que o orçamento não localiza em município foram atribuídas ao município citado, pelo nome inteiro, no objeto do contrato do SIGA a que o empenho se vincula ou, subsidiariamente, no histórico do pagamento. "
         f"Texto que cita mais de um município é registrado como intermunicipal, sem rateio; texto sem município ou com nome ambíguo permanece sem identificação. Em {ano}, {pct_atr} dessas obras e aquisições ({valor_txt(atr)} de {valor_txt(tot)}) foram atribuídos por esse critério, e {valor_txt(inf.get("intermunicipal") or 0)} foram registrados como intermunicipais. Equipamentos, bens para distribuição e serviços não foram inferidos. "
         "A atribuição é estimativa e está marcada como inferida."),
        ("Definições.", "Pactuado é o valor original do instrumento mais os aditivos de valor, para instrumentos vigentes ou a iniciar. Pago inclui restos a pagar de exercícios anteriores pagos no ano. A liberar é o saldo do pactuado, nos convênios e auxílios; "
         "o valor empenhado e ainda não pago, nos repasses; e a dotação ainda não empenhada, nos investimentos, nas parcerias público-privadas e no apoio a entidades. Vigência é a efetiva, considerados os aditivos de prazo."),
        ("Regular e discricionário.", "A classificação das ações de repasse é proposta, sujeita a confirmação (Anexo A do atlas). O critério é o Estado não ter controle sobre o valor: cofinanciamento obrigatório, serviço contratado ou repasse por critério legal."),
        ("Limitações.", "Os pagamentos por instrumento só constam dos dados abertos de forma contínua a partir de 2021; instrumentos anteriores aparecem como n/d. O saldo é contratual e depende de cronograma, prestação de contas e empenho. "
         "A localização do orçamento indica onde a ação é executada, não o endereço do beneficiário. A PLOA do exercício seguinte não traz município e figura apenas no Anexo B do atlas."),
    ]
    for i, (rot, txt) in enumerate(notas, 1):
        h.append(Paragraph(f"<b>{i}. {rot}</b> {esc(txt)}", ST["obsp"]))
    return h


def anexo_classificacao(est):
    ano, ac = est["ano"], est["classificacao_acoes"]
    rows = [[a["unidade"], a["acao"], "Regular ou vinculado" if a["natureza"] == "reg" else "Discricionário", "Sim" if a["a_confirmar"] else "", brl(a["pago"])] for a in ac]
    reg = sum(a["pago"] for a in ac if a["natureza"] == "reg")
    dis = sum(a["pago"] for a in ac if a["natureza"] != "reg")
    rows += [["Total regular ou vinculado", "", "", "", brl(reg)], ["Total discricionário", "", "", "", brl(dis)]]
    tab = tabela(["Unidade", "Ação orçamentária", "Natureza proposta", "A confirmar", f"Pago em {ano} (R$)"], rows, [60 * mm, 110 * mm, 40 * mm, 20 * mm, 37 * mm],
                 direita=(4,), negrito=(len(rows) - 2, len(rows) - 1))
    return tabela_abnt("Proposta de classificação das ações de repasse sem convênio no cadastro, segundo a natureza", tab,
                       "Portal de Dados Abertos do ES, Despesas (SIGEFES), modalidades 40, 41 e 42. Elaboração própria.",
                       ["Proposta para revisão. Regular ou vinculado: cofinanciamento obrigatório, serviço contratado ou repasse por critério legal; fica fora do total discricionário. A confirmar: depende da leitura da lei do fundo."])


def anexo_perspectivas(est):
    ano, prox, pe = est["ano"], est["ano"] + 1, est["perspectivas"]
    rows = [[g["grupo"], brl(g["loa_inicial"]), brl(g["loa_atualizada"]), brl(g["empenhado"]), brl(g["ploa"]), brl(g["saldo_instrumentos_ate_prox"]), brl(g["saldo_instrumentos"])] for g in pe["por_grupo"]]
    t = pe["total"]
    rows.append(["Total", brl(t["loa_inicial"]), brl(t["loa_atualizada"]), brl(t["empenhado"]), brl(t["ploa"]),
                 brl(sum(g["saldo_instrumentos_ate_prox"] for g in pe["por_grupo"])), brl(sum(g["saldo_instrumentos"] for g in pe["por_grupo"]))])
    tab = tabela(["Grupo de unidades orçamentárias", f"LOA {ano} inicial (R$)", f"LOA {ano} atualizada (R$)", f"Empenhado {ano} (R$)", f"PLOA {prox} (R$)",
                  f"Saldo de instrumentos até {prox} (R$)", "Saldo de instrumentos, total (R$)"], rows, [75 * mm, 28 * mm, 28 * mm, 28 * mm, 28 * mm, 40 * mm, 40 * mm],
                 direita=(1, 2, 3, 4, 5, 6), negrito=(len(rows) - 1,))
    return tabela_abnt(f"Dotação de transferências a municípios (modalidades 40, 41 e 42): LOA {ano}, PLOA {prox} e saldo dos instrumentos, por grupo de unidades orçamentárias", tab,
                       f"Orçamento da despesa {ano} (SIGEFES); PLOA {prox} (PL 525/2026, dados de 25/09/2026); Convênios do Estado (SIGEFES). Elaboração própria.",
                       ["A PLOA é proposta e não inclui as alterações da votação. O saldo dos instrumentos é associado ao grupo pelo nome do concedente, o que é uma aproximação."])


# ---------------------------------------------------------------- montagem dos PDFs
def carregar():
    idx = json.load(open(os.path.join(DADOS, "index.json"), encoding="utf-8"))
    est, ms = idx["estado"], idx["municipios"]
    det = {r["ibge"]: json.load(open(os.path.join(DADOS, "m", f"{r['ibge']}.json"), encoding="utf-8")) for r in ms}
    return est, ms, det


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    so = sys.argv[sys.argv.index("--so") + 1] if "--so" in sys.argv else None
    est, ms, det = carregar()
    saida = args[0] if args and args[0] != so else os.path.join(RAIZ, "relatorios", "transferencias", est["gerado_em"])
    os.makedirs(saida, exist_ok=True)
    rodape = f"Transferências do Estado aos municípios do ES · posição em {data_br(est)} · fonte: Portal de Dados Abertos do ES (SIGEFES)"
    ordem = sorted(ms, key=lambda x: -(total_disc(x, "pago") + total_disc(x, "a_liberar")))
    if not so:
        reinicia()
        doc = doc_base(os.path.join(saida, "00-atlas-transferencias.pdf"), "Transferências do Estado aos municípios do ES: atlas", rodape)
        h = pagina_visao_geral(est)
        h += [NextPageTemplate("P"), PageBreak(), Ancora("ranking", "Ranking dos municípios", 0)]
        h += pagina_ranking(est, ms)
        for i, r in enumerate(ordem):
            h += [NextPageTemplate("R"), PageBreak()] if i == 0 else [PageBreak()]
            if i == 0:
                h.append(Ancora("municipios", "Municípios, do maior para o menor valor", 0))
            h += secao_municipio(det[r["ibge"]], est, True)
        h += [PageBreak(), Ancora("observacoes", "Observações e metodologia", 0)] + observacoes(est)
        h += [NextPageTemplate("P"), PageBreak(), Ancora("anexos", "Anexos", 0), Paragraph("Anexo A", ST["obsh"])] + anexo_classificacao(est)
        h += [Paragraph("Anexo B", ST["obsh"])] + anexo_perspectivas(est)
        doc.build(h)
        reinicia()
        doc_base(os.path.join(saida, "00-visao-geral.pdf"), "Visão geral por tipo de instrumento", rodape).build(pagina_visao_geral(est) + [PageBreak()] + observacoes(est))
    for r in ordem:
        if so and r["nome"] != so:
            continue
        m = det[r["ibge"]]
        reinicia()
        doc_base(os.path.join(saida, f"{slug(m['nome'])}.pdf"), f"Transferências do Estado a {m['nome']}",
                 f"{m['nome']} · posição em {data_br(est)} · fonte: Portal de Dados Abertos do ES (SIGEFES)").build(secao_municipio(m, est, False) + [PageBreak()] + observacoes(est))
    print("PDFs em", saida)


if __name__ == "__main__":
    main()
