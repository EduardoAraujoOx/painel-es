#!/usr/bin/env python3
"""Gera o levantamento das transferências do Estado aos municípios: um PDF navegável com a visão geral por tipo de instrumento, a lista
em ordem alfabética dos 78 municípios (com link para cada um) e uma seção de detalhamento por município, mais um PDF por município. O texto fica nas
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
from reportlab.platypus import BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle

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
    "celp": ParagraphStyle("celp", fontName=FONTE, fontSize=8.1, leading=9.9),
    "celdp": ParagraphStyle("celdp", fontName=FONTE, fontSize=8.1, leading=9.9, alignment=TA_RIGHT),
    "cabp": ParagraphStyle("cabp", fontName=NEGRITO, fontSize=8.2, leading=10),
    "cabdp": ParagraphStyle("cabdp", fontName=NEGRITO, fontSize=8.2, leading=10, alignment=TA_RIGHT),
    "ttp": ParagraphStyle("ttp", fontName=FONTE, fontSize=9.6, leading=12.4, spaceBefore=8, spaceAfter=3),
    "notap": ParagraphStyle("notap", fontName=FONTE, fontSize=7.6, leading=9.8, textColor=CINZA, spaceAfter=1.5),
    "obsp": ParagraphStyle("obsp", fontName=FONTE, fontSize=8.8, leading=11.8, spaceAfter=5, alignment=TA_LEFT),
    "tituloc": ParagraphStyle("tituloc", fontName=NEGRITO, fontSize=17, leading=20),
    "capa": ParagraphStyle("capa", fontName=NEGRITO, fontSize=23, leading=27, spaceAfter=3),
    "capasub": ParagraphStyle("capasub", fontName=FONTE, fontSize=10, leading=13.5, textColor=CINZA),
    "indh": ParagraphStyle("indh", fontName=NEGRITO, fontSize=10.5, leading=13, spaceBefore=11, spaceAfter=4),
    "indl": ParagraphStyle("indl", fontName=FONTE, fontSize=9.4, leading=12.2),
    "indd": ParagraphStyle("indd", fontName=FONTE, fontSize=9.4, leading=12.2, alignment=TA_RIGHT, textColor=CINZA),
}

NOME_TIPO = {"conv": "Convênio, acordo ou ajuste", "aux": "Auxílio ou subvenção", "rep": "Repasse ao município sem convênio (apoio e programas)",
             "inv": "Investimento direto do Estado, localizado no município pelo orçamento",
             "inf": "Investimento direto do Estado, município identificado pelo contrato (estimativa)",
             "ent": "Apoio a entidades privadas no município", "ppp": "Parceria público-privada (PPP) no município",
             "reg": "Repasses obrigatórios por lei, critério legal ou contrato (fora do total)"}
LETRA = {"conv": "A", "aux": "B", "rep": "C", "inv": "D", "inf": "E", "ent": "F", "ppp": "G", "reg": "H"}
ORDEM_TIPOS_DISC = ["conv", "aux", "rep", "inv", "inf", "ent", "ppp"]      # ordem fixa: o convênio vem primeiro e a letra de cada tipo é a mesma em todo o documento


def rot(k):
    return f"{LETRA[k]}. {NOME_TIPO[k]}"


def chave_alfabetica(nome):
    return unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()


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
    return "n/d" if not s else f"{s[8:10]}/{s[5:7]}/{s[2:4]}"      # dd/mm/aa: cabe na coluna sem quebrar


def mi(v):
    """Valor em R$ milhões, com duas casas; positivo abaixo de R$ 5 mil aparece como <0,01 para não virar zero."""
    if v is None:
        return "n/d"
    if v and abs(v) < 5000:
        return "<0,01" if v > 0 else "0,00"
    return f"{v / 1e6:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def dt_longa(s):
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
        dados.append([h if isinstance(h, Paragraph) else Paragraph(esc(h), ST[e_cabd] if i in direita else ST[e_cab]) for i, h in enumerate(cabecalho)])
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
           ("LEFTPADDING", (0, 0), (-1, -1), pad), ("RIGHTPADDING", (0, 0), (-1, -1), pad), ("TOPPADDING", (0, 0), (-1, -1), 2.0 if retrato else 2.1), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.0 if retrato else 2.1)]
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


def tabela_abnt(titulo, tab, fonte, notas=(), resto=None, retrato=False, numerar=True):
    """Título acima (com número, ou sem ele nas tabelas de cada município); fonte e observações numeradas abaixo.
    `resto`: últimas linhas da tabela, mantidas na mesma página das observações."""
    en, et = ("notap", "ttp") if retrato else ("nota", "tt")
    fim = [Spacer(1, 1.2 * mm)]
    if fonte:
        fim.append(Paragraph(f"<b>Fonte:</b> {esc(fonte)}", ST[en]))
    for i, n in enumerate(notas):
        fim.append(Paragraph(f"<b>{'Observação' if len(notas) == 1 else 'Observação ' + str(i + 1)}:</b> {n}", ST[en]))
    if numerar:
        _TAB[0] += 1
        cab = Paragraph(f"<b>Tabela {_TAB[0]}.</b> {esc(titulo)}", ST[et])
    else:
        cab = Paragraph(f"<b>{esc(titulo)}</b>", ST[et])
    out = [cab, tab]
    out += [KeepTogether([resto] + fim)] if resto is not None else fim
    return out


FONTE_GERAL = ("Portal de Dados Abertos do Governo do Estado do Espírito Santo (SIGEFES: cadastro de convênios, despesas e orçamento da despesa; SIGA: contratos e empenhos) "
               "e consulta pública de processos do e-Docs. Elaboração própria.")


# ---------------------------------------------------------------- navegação
class Ancora(Flowable):
    """Marca o destino do link interno e a entrada do índice lateral do PDF."""
    def __init__(self, chave, titulo, nivel=0):
        super().__init__()
        self.chave, self.titulo, self.nivel = chave, titulo, nivel
        self.width = self.height = 0

    PAGINAS = {}                                            # chave -> página, preenchido na primeira passagem para montar o índice

    def draw(self):
        Ancora.PAGINAS[self.chave] = self.canv.getPageNumber()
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


# ---------------------------------------------------------------- ordem e totais
def magnitude(c):
    return (c.get("pago") or 0) + (c.get("a_liberar") or 0)


def tipos_presentes(canais):
    """Tipos com valor ou instrumento no município, sempre na ordem fixa A a G."""
    return [k for k in ORDEM_TIPOS_DISC if magnitude(canais[k]) > 0 or (canais[k].get("qtd") or 0) > 0]


def total_disc(m, campo):
    return sum((m["canais"][k][campo] or 0) for k in ORDEM_TIPOS_DISC)


# ---------------------------------------------------------------- definições dos tipos (usadas na Tabela 1 e nas notas)
DEF_TIPOS = {
    "conv": "Convênio, acordo ou ajuste: instrumento formal firmado entre o Estado e a prefeitura, com objeto, prazo e valor definidos, em geral para uma obra ou um projeto específico. O Estado paga conforme o cronograma e a execução.",
    "aux": "Auxílio ou subvenção: ajuda financeira concedida pelo Estado ao município para uma finalidade determinada, formalizada em termo próprio e sujeita a prestação de contas.",
    "rep": "Repasse ao município sem convênio: transferência do Estado ao município por ações e programas do orçamento, sem um instrumento formal para cada repasse (por exemplo, apoio financeiro aos municípios e programas de assistência social). Entram apenas as ações em que o Estado decide o valor.",
    "inv": "Investimento direto do Estado, localizado pelo orçamento: obras e aquisições que o próprio Estado contrata e paga (hospitais, escolas, estradas) e que o orçamento localiza no município. Não é repasse ao município.",
    "inf": "Investimento direto do Estado, município identificado pelo contrato: mesma natureza do tipo D (obras e aquisições de imóveis), mas o orçamento não informa a cidade. Ela foi identificada pelo nome citado no objeto do contrato ou no histórico do pagamento. É uma estimativa e não tem valor a liberar (n/d).",
    "ent": "Apoio a entidades privadas no município: recursos pagos pelo Estado a entidades privadas sem fins lucrativos, como associações e hospitais filantrópicos, em ações que o orçamento localiza no município.",
    "ppp": "Parceria público-privada (PPP): contrato em que o Estado paga a uma empresa privada por obra ou serviço realizado no município. Foi mantida no levantamento porque beneficia a cidade, embora o pagamento seja feito à empresa.",
}
def nota_fora(est):
    """Observação sobre o que não entrou no total do levantamento e por quê (só o que interessa ao rastreamento por município)."""
    v, ano = est["visao_geral"], est["ano"]
    reg = next(l for l in v["linhas"] if l["tipo"] == "reg")["pago"]
    por = {f["nome"]: f["pago"] for f in v["fora"]}
    pega = lambda prefixo: sum(p for n, p in por.items() if n.startswith(prefixo))
    sem_id = pega("Investimentos diretos sem município identificado")
    inter = pega("Investimentos diretos intermunicipais")
    privados = pega("Entidades privadas") + pega("Empresas privadas")
    return (f"O total do levantamento (A a G) não inclui: (i) repasses obrigatórios aos municípios, feitos por força de lei, critério legal ou contrato, como o cofinanciamento da saúde e da assistência social "
            f"e o transporte escolar, em que o Estado não decide o valor ({valor_txt(reg)} pagos em {ano}; as ações estão no Anexo A); (ii) investimentos diretos do Estado cujo município não foi identificado, "
            f"porque nem o orçamento nem o texto do contrato permitem saber a cidade ({valor_txt(sem_id)}); (iii) investimentos diretos que atendem a mais de um município, sem critério para ratear entre as cidades ({valor_txt(inter)}); "
            f"e (iv) pagamentos a hospitais, entidades e empresas privadas que o orçamento não vincula a um município ({valor_txt(privados)}).")


def libera_apos(itens, tipos, ano):
    """Parte do a liberar de convênios e auxílios vigentes cuja vigência termina depois do ano: pode ser paga nos anos seguintes."""
    return sum((i.get("a_liberar") or 0) for i in itens if i["tipo"] in tipos and i.get("situacao") in ("Vigente", "A iniciar") and i.get("fim") and int(i["fim"][:4]) > ano)


# ---------------------------------------------------------------- primeira página: índice navegável
def pagina_indice(est, ms, paginas):
    """Título do levantamento, as partes do documento e os 78 municípios em ordem alfabética, todos com link e número de página."""
    pag = lambda chave: str(paginas.get(chave, ""))
    link = lambda chave, texto: Paragraph(f'<link href="#{chave}" color="{LINK}">{esc(texto)}</link>', ST["indl"])
    h = [Ancora("indice", "Índice", 0), Spacer(1, 6 * mm), Paragraph("Levantamento das transferências do Estado aos municípios capixabas", ST["capa"]),
         Paragraph(f"Recursos que o Governo do Estado do Espírito Santo destinou, de forma discricionária, a cada um dos 78 municípios em {est['ano']} · posição em {data_br(est)} · valores em R$ milhões", ST["capasub"]),
         Paragraph("Conteúdo", ST["indh"])]
    partes = [("visao", "Visão geral por tipo de instrumento (Tabela 1)"), ("ranking", "Levantamento consolidado por município (Tabela 2)"),
              ("municipios", "Detalhamento de cada município, em ordem alfabética"), ("observacoes", "Notas metodológicas"), ("anexos", "Anexo A, classificação das ações de repasse, e Anexo B, perspectivas orçamentárias")]
    t = Table([[link(c, f"{n}. {x}"), Paragraph(pag(c), ST["indd"])] for n, (c, x) in enumerate(partes, 1)], colWidths=[165 * mm, 17 * mm])
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#BDBDBD"))]))
    h += [t, Paragraph("Municípios", ST["indh"])]
    ordem = sorted(ms, key=lambda x: chave_alfabetica(x["nome"]))
    n_col = 3
    por_col = -(-len(ordem) // n_col)
    colunas = [ordem[i * por_col:(i + 1) * por_col] for i in range(n_col)]
    linhas = []
    for k in range(por_col):
        linha = []
        for col in colunas:
            if k < len(col):
                x = col[k]
                linha += [link(f"m_{x['ibge']}", x["nome"]), Paragraph(pag(f"m_{x['ibge']}"), ST["indd"])]
            else:
                linha += ["", ""]
        linhas.append(linha)
    tm = Table(linhas, colWidths=[46 * mm, 9 * mm] * n_col)
    tm.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("LEFTPADDING", (2, 0), (2, -1), 9), ("LEFTPADDING", (4, 0), (4, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, -1), 1.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6),
                            ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#E0E0E0"))]))
    h += [tm, Spacer(1, 6 * mm), Paragraph("Clique em um título ou em um município para ir à página. Em cada página de município, os links no alto levam de volta ao índice ou à tabela consolidada. "
                                           "Os tipos de instrumento são identificados pelas letras A a G, explicadas na Tabela 1.", ST["nota"])]
    return h


# ---------------------------------------------------------------- Tabela 1: visão geral
def pagina_visao_geral(est, det):
    ano = est["ano"]
    v = est["visao_geral"]
    por_tipo = {l["tipo"]: l for l in v["linhas"]}
    disc = [por_tipo[k] for k in ORDEM_TIPOS_DISC]
    linhas, neg = [], []

    def sup(n):
        return f"<super>{n}</super>"
    todos = [i for m in det.values() for i in m["detalhe"]]
    apos = {k: libera_apos(todos, (k,), ano) for k in ("conv", "aux")}
    for n, k in enumerate(ORDEM_TIPOS_DISC, 1):
        l = por_tipo[k]
        linhas.append([Paragraph(f"{LETRA[k]}. {esc(NOME_TIPO[k])}{sup(n)}", ST["celp"]), "" if l["qtd"] is None else str(l["qtd"]), "" if l["pactuado"] is None else mi(l["pactuado"]),
                       mi(l["pago"]), "n/d" if l["a_liberar"] is None else mi(l["a_liberar"]), mi(apos[k]) if k in apos else "", str(l["municipios"])])
    sub_pago, sub_lib = sum(l["pago"] for l in disc), sum((l["a_liberar"] or 0) for l in disc)
    neg.append(len(linhas))
    linhas.append([Paragraph(f"<b>Total do levantamento (A a G)</b>{sup(12)}", ST["celp"]), "", "", mi(sub_pago), mi(sub_lib), mi(sum(apos.values())), ""])
    larg = [72 * mm, 11 * mm, 21 * mm, 21 * mm, 21 * mm, 24 * mm, 12 * mm]
    cab = ["Tipo de instrumento"] + [Paragraph(f"{esc(t)}{sup(n)}", ST["cabdp"]) for t, n in (("Qtd", 8), ("Pactuado", 8), (f"Pago em {ano}", 9), ("A liberar", 10),
                                                                                              (f"Dos quais com vigência após {ano}", 10), ("Mun.", 11))]
    tab = tabela(cab, linhas, larg, direita=(1, 2, 3, 4, 5, 6), negrito=neg, retrato=True, finas=True)
    h = [Paragraph("Transferências do Estado aos municípios capixabas", ST["titulo"]),
         Paragraph(f"Levantamento consolidado por tipo de instrumento · posição em {data_br(est)}", ST["sub"]), Spacer(1, 3 * mm)]
    notas = [esc(DEF_TIPOS[k]) for k in ORDEM_TIPOS_DISC]
    notas += [
        f"Qtd: instrumentos vigentes ou a iniciar em {data_br(est)}. Pactuado: valor original do instrumento mais os aditivos de valor, dos instrumentos vigentes. Os dois só existem para os tipos A e B.",
        f"Pago: valor pago em {ano}, incluindo restos a pagar de anos anteriores pagos no ano.",
        f"A liberar: nos tipos A e B, é o saldo do pactuado ainda não pago, que pode ser pago também nos anos seguintes, até o fim da vigência; no tipo C, é o valor empenhado em {ano} e ainda não pago; "
        f"nos tipos D, F e G, é a dotação de {ano} ainda não empenhada; no tipo E, não há valor associado (n/d). "
        f"Dos quais com vigência após {ano}: parte do saldo dos tipos A e B que pertence a instrumentos que terminam depois de {ano} e, portanto, pode ser paga nos anos seguintes; é uma aproximação, pois o instrumento pode receber o saldo ainda em {ano}. "
        f"O orçamento de {ano + 1} (PLOA) não informa o município e, por isso, não há outra projeção por município para os anos seguintes (Anexo B).",
        "Mun.: número de municípios com valor no tipo.",
        esc(nota_fora(est)),
        f"Valores em R$ milhões, arredondados em duas casas: a soma das parcelas pode diferir do total por arredondamento. Critérios de coleta e de atribuição ao município nas Notas metodológicas, ao final do documento."]
    h += tabela_abnt(f"Recursos do Estado destinados aos municípios em {ano}, por tipo de instrumento (R$ milhões)", tab, FONTE_GERAL, notas, retrato=True)
    return h


# ---------------------------------------------------------------- Tabela 2: todos os municípios, em ordem alfabética, com links
def pagina_ranking(est, ms):
    ano = est["ano"]
    ordem = sorted(ms, key=lambda x: chave_alfabetica(x["nome"]))
    linhas = []
    for x in ordem:
        c = x["canais"]
        nome = f'<link href="#m_{x["ibge"]}" color="{LINK}">{esc(x["nome"])}</link>'
        linhas.append([Paragraph(nome, ST["cel"]),
                       str(c["conv"]["qtd"] or 0), mi(c["conv"]["pago"]), mi(c["conv"]["a_liberar"]),
                       str(c["aux"]["qtd"] or 0), mi(c["aux"]["pago"]), mi(c["aux"]["a_liberar"]),
                       mi(c["rep"]["pago"]), mi(c["inv"]["pago"]), mi(c["inf"]["pago"]), mi((c["ent"]["pago"] or 0) + (c["ppp"]["pago"] or 0)),
                       mi(total_disc(x, "pago")), mi(total_disc(x, "a_liberar"))])

    def soma(campo, ks):
        return sum((m["canais"][k][campo] or 0) for m in ms for k in ks)
    linhas.append(["Estado", str(int(soma("qtd", ["conv"]))), mi(soma("pago", ["conv"])), mi(soma("a_liberar", ["conv"])),
                   str(int(soma("qtd", ["aux"]))), mi(soma("pago", ["aux"])), mi(soma("a_liberar", ["aux"])),
                   mi(soma("pago", ["rep"])), mi(soma("pago", ["inv"])), mi(soma("pago", ["inf"])), mi(soma("pago", ["ent", "ppp"])),
                   mi(soma("pago", ORDEM_TIPOS_DISC)), mi(soma("a_liberar", ORDEM_TIPOS_DISC))])
    larg = [40 * mm, 10 * mm, 21 * mm, 21 * mm, 10 * mm, 19 * mm, 19 * mm, 21 * mm, 23 * mm, 21 * mm, 21 * mm, 25 * mm, 25 * mm]
    cab = ["Município", "Qtd", "Pago", "A liberar", "Qtd", "Pago", "A liberar", "Pago", "Pago", "Pago", "Pago", "Pago", "A liberar"]
    duplo = [("A. Convênio, acordo ou ajuste", 1, 3), ("B. Auxílio ou subvenção", 4, 6), ("C. Repasse sem convênio", 7, 7), ("D. Investimento direto", 8, 8),
             ("E. Invest. pelo contrato", 9, 9), ("F e G. Entidades e PPP", 10, 10), ("Total (A a G)", 11, 12)]
    tab = tabela(cab, linhas, larg, direita=tuple(range(1, 13)), negrito=(len(linhas) - 1,), duplo=duplo, finas=True, zebra=True)
    return tabela_abnt(f"Levantamento consolidado por município: valores pagos em {ano} e a liberar, por tipo de instrumento (R$ milhões)", tab, "Tabela 1 e suas fontes.", [
        "Os municípios estão em ordem alfabética. Clique no nome para ir ao resumo e ao detalhamento do município.",
        "As letras e as colunas são as mesmas da Tabela 1, que explica cada tipo de instrumento (observações 1 a 7) e cada coluna (observações 8 a 11).",
        "Valores em R$ milhões, arredondados em duas casas; <0,01 indica valor positivo abaixo de R$ 5 mil. A soma das parcelas pode diferir do total por arredondamento. A última linha, Estado, é igual à Tabela 1."])


# ---------------------------------------------------------------- detalhamento de um município
def _desc_item(i, rotulo_origem):
    desc = esc(i["titulo"]) + (" †" if i.get("emenda") else "") + (" *" if i.get("a_confirmar") else "")
    if i.get("ref"):
        desc = f"<b>{esc(i['ref'])}</b> {desc}"
    origem_txt = f"{rotulo_origem} {origem(i['origem'])}" if i.get("origem") else ""
    partes = [origem_txt, "vigência encerrada" if i.get("situacao") == "Vigência encerrada" else "", i.get("detalhe") or ""]
    sec = " · ".join(x for x in partes if x)
    return Paragraph(desc + (f'<br/><font size="6.8" color="#555555">{esc(sec)}</font>' if sec else ""), ST["celp"])


def _tabela_com_cauda(cab, rows, larg, grupos, direita):
    """Mantém as duas últimas linhas na mesma página das observações, para a observação não ficar sozinha."""
    n_cauda = 2 if len(rows) > 4 else 0
    corpo, cauda = (rows[:-n_cauda], rows[-n_cauda:]) if n_cauda else (rows, [])
    tab = tabela(cab, corpo, larg, direita=direita, grupos=[g for g in grupos if g < len(corpo)], retrato=True, finas=True, com_base=not n_cauda)
    resto = tabela(cab, cauda, larg, direita=direita, grupos=[g - len(corpo) for g in grupos if g >= len(corpo)], com_cabecalho=False, retrato=True, finas=True) if n_cauda else None
    return tab, resto


def _ordenados(itens, k):
    return sorted([i for i in itens if i["tipo"] == k], key=lambda i: -((i.get("pago") or 0) + (i.get("a_liberar") or 0) + (i.get("pactuado") or 0) * 1e-6))


def secao_municipio(m, est, com_link):
    ano = est["ano"]
    canais, itens, ibge = m["canais"], m["detalhe"], m["ibge"]
    topo = Table([[Paragraph(f'<a name="m_{ibge}"/>{esc(m["nome"])}', ST["tituloc"]),
                   Paragraph(f'<link href="#indice" color="{LINK}">voltar ao índice</link> · <link href="#ranking" color="{LINK}">tabela consolidada</link>' if com_link else "", ST["voltar"])]], colWidths=[112 * mm, 70 * mm])
    topo.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    topo.spaceBefore = 9 * mm                                # quando o município começa no meio da página
    h = [Ancora(f"m_{ibge}", m["nome"], 1 if com_link else 0), topo, Paragraph(f"{esc(m['micro'])} · posição em {data_br(est)} · valores em R$ milhões", ST["sub"]), Spacer(1, 2 * mm)]
    presentes = tipos_presentes(canais)
    onde = "na Tabela 1 e nas Notas metodológicas" if com_link else "nas Notas metodológicas"

    # resumo
    apos = {k: libera_apos(itens, (k,), ano) for k in ("conv", "aux")}

    def lin(k):
        c = canais[k]
        return [rot(k), "" if c["qtd"] is None else str(c["qtd"]), "" if c["pactuado"] is None else mi(c["pactuado"]), mi(c["pago"]), mi(c["a_liberar"]), mi(apos[k]) if k in apos else ""]
    linhas = [lin(k) for k in presentes]
    neg = [len(linhas)]
    linhas.append(["Total do levantamento (A a G)", "", "", mi(total_disc(m, "pago")), mi(total_disc(m, "a_liberar")), mi(sum(apos.values()))])
    tab = tabela(["Tipo de instrumento", "Qtd", "Pactuado", f"Pago em {ano}", "A liberar", f"Dos quais com vigência após {ano}"], linhas,
                 [72 * mm, 11 * mm, 21 * mm, 21 * mm, 21 * mm, 36 * mm], direita=(1, 2, 3, 4, 5), negrito=neg, retrato=True, finas=True)
    h += tabela_abnt(f"Resumo dos recursos do Estado em {m['nome']}, por tipo de instrumento (R$ milhões)", tab, None, [
        f"Qtd e pactuado só existem para convênios e auxílios (A e B). A explicação de cada tipo e de cada coluna está {onde}.",
        f"A liberar: nos tipos A e B, é o saldo do pactuado ainda não pago, que pode ser pago também nos anos seguintes, até o fim da vigência; nos demais tipos, é o valor de {ano} ainda não pago ou não empenhado. "
        f"Dos quais com vigência após {ano}: parte do saldo de A e B em instrumentos que terminam depois de {ano}. <0,01 indica valor positivo abaixo de R$ 5 mil."], retrato=True, numerar=False)
    h.append(Spacer(1, 10 * mm))

    siglas = "DER-ES: Departamento de Edificações e de Rodovias; SEDURB: Saneamento, Habitação e Desenvolvimento Urbano; SEAG: Agricultura; SESPORT: Esportes e Lazer."
    demais = [k for k in presentes if k not in ("conv", "aux")]

    # convênios e auxílios (A e B), com as datas de vigência
    ab = [k for k in ("conv", "aux") if k in presentes]
    if ab:
        rows, grupos = [], []
        for k in ab:
            c = canais[k]
            grupos.append(len(rows))
            rows.append([rot(k) + (f" ({c['qtd']} {'vigente' if c['qtd'] == 1 else 'vigentes'})" if c["qtd"] else ""), "", "", "" if c["pactuado"] is None else mi(c["pactuado"]), mi(c["pago"]), mi(c["a_liberar"])])
            for i in _ordenados(itens, k):
                sem_saldo = i.get("a_liberar") is None
                libera = "" if (sem_saldo and i.get("situacao") == "Vigência encerrada") else ("n/d" if sem_saldo else mi(i["a_liberar"]))
                rows.append([_desc_item(i, "Concedente:"), dt(i.get("inicio")), dt(i.get("fim")), "" if i.get("pactuado") is None else mi(i["pactuado"]), mi(i["pago"]), libera])
        cab = ["Instrumento", "Início", "Fim", "Pactuado", f"Pago em {ano}", "A liberar"]
        larg = [88 * mm, 16 * mm, 16 * mm, 20 * mm, 22 * mm, 20 * mm]
        tab, resto = _tabela_com_cauda(cab, rows, larg, grupos, (3, 4, 5))
        notas = ["Início e Fim: período de vigência do instrumento, com aditivos de prazo, no formato dd/mm/aa. Linhas com fundo cinza: subtotal do tipo, igual ao do resumo. Abaixo do título aparece o concedente, o órgão do Estado que firmou o instrumento. "
                 "† emenda parlamentar estadual. n/d: instrumento anterior a 2021, sem pagamento nos dados abertos, ou saldo não rastreável."]
        if not demais:
            notas.append(f"Siglas: {siglas}")
        h += tabela_abnt("Detalhamento por instrumento: convênios, acordos, ajustes e auxílios (A e B), do maior para o menor valor (R$ milhões)", tab, None if demais else FONTE_GERAL, notas, resto=resto, retrato=True, numerar=False)
        h.append(Spacer(1, 7 * mm))

    # demais recursos (C a G)
    if demais:
        rows, grupos = [], []
        for k in demais:
            c = canais[k]
            grupos.append(len(rows))
            rows.append([rot(k), mi(c["pago"]), mi(c["a_liberar"])])
            for i in _ordenados(itens, k):
                rows.append([_desc_item(i, "Pago por:"), mi(i["pago"]), "n/d" if i.get("a_liberar") is None else mi(i["a_liberar"])])
        cab = ["Iniciativa ou ação orçamentária", f"Pago em {ano}", "A liberar"]
        tab, resto = _tabela_com_cauda(cab, rows, [134 * mm, 24 * mm, 24 * mm], grupos, (1, 2))
        notas = ["Linhas com fundo cinza: subtotal do tipo, igual ao do resumo. Abaixo de cada título aparecem o órgão ou fundo do Estado que paga (Pago por), a empresa ou entidade, o contrato e os processos do e-Docs, o sistema de processos do Estado, para consulta.",
                 "Pagamentos de valor pequeno foram reunidos numa linha, sem mudar a soma. * classificação como discricionário ainda a confirmar (Anexo A). n/d: sem valor a liberar associado. "
                 "Os tipos D a G são localizados no município pelo orçamento ou pelo contrato e não são repasses ao município.",
                 f"Siglas: {siglas}"]
        h += tabela_abnt("Detalhamento por instrumento: demais recursos (C a G), do maior para o menor valor (R$ milhões)", tab, FONTE_GERAL, notas, resto=resto, retrato=True, numerar=False)
    return h


# ---------------------------------------------------------------- observações e anexos
def observacoes(est, com_tipos=False):
    ano = est["ano"]
    inf = est.get("inferidos") or {}
    tot, atr = inf.get("potencial") or 0, inf.get("atribuido") or 0
    pct_atr = f"{100 * atr / tot:.0f}%" if tot else "n/d"
    h = [Paragraph("Notas metodológicas", ST["obsh"])]
    notas = [
        ("Finalidade.", f"Este levantamento reúne os recursos que o Estado do Espírito Santo destinou, em {ano}, a cada um dos 78 municípios capixabas de forma discricionária, isto é, por decisão própria do Estado, para subsidiar o diálogo com os gestores municipais. "
         f"Os valores referem-se à posição de {data_br(est)}."),
        ("Escopo.", "Integram o levantamento, nos tipos A a G: (i) os instrumentos de transferência celebrados com entes municipais, a saber, convênios, acordos, ajustes, auxílios e subvenções; (ii) os repasses a município sem instrumento formal, "
         "classificados como discricionários; e (iii) as despesas do Estado localizadas no território do município, a saber, investimentos diretos, contratos de parceria público-privada e apoio a entidades privadas sem fins lucrativos. "
         "Os repasses obrigatórios, feitos por força de lei, de critério legal ou de contrato, e as demais despesas do orçamento estadual não compõem o total; a Tabela 1 e o Anexo A explicam o que ficou de fora e por quê."),
        ("Fontes e coleta.", "Os dados são públicos e foram obtidos do Portal de Dados Abertos do Governo do Estado do Espírito Santo: cadastro de convênios do SIGEFES, com aditivos e pagamentos por instrumento; execução da despesa; orçamento da despesa de "
         f"{ano}; e contratos e empenhos do SIGA. O SIGA registra contratos de aquisição, não transferências a municípios; é usado apenas para identificar o objeto das obras. A coleta é reprodutível por rotina própria, e o total apurado é conciliado com o orçamento estadual pago."),
        ("Atribuição ao município.", "Instrumentos e repasses: o cadastro não informa o município do convenente, de modo que foi considerado municipal aquele cujo pagamento o Estado classificou nas modalidades de aplicação 40, 41 ou 42 do orçamento (transferências a municípios, fundo a fundo e execução delegada), ou cujo nome identifica ente da administração municipal; "
         "entidades privadas e consórcios intermunicipais foram excluídos. Despesas localizadas: ações do orçamento com município informado no localizador de gasto. "
         f"Localização inferida: as obras e as aquisições de imóveis que o orçamento não localiza em município foram atribuídas ao município citado, pelo nome inteiro, no objeto do contrato do SIGA a que o empenho se vincula ou, subsidiariamente, no histórico do pagamento. "
         f"Texto que cita mais de um município é registrado como intermunicipal, sem rateio; texto sem município ou com nome ambíguo permanece sem identificação. Em {ano}, {pct_atr} dessas obras e aquisições ({valor_txt(atr)} de {valor_txt(tot)}) foram atribuídos por esse critério, e {valor_txt(inf.get("intermunicipal") or 0)} foram registrados como intermunicipais. Equipamentos, bens para distribuição e serviços não foram inferidos. "
         "A atribuição é estimativa e está marcada como inferida."),
        ("Definições.", "Pactuado é o valor original do instrumento mais os aditivos de valor, para instrumentos vigentes ou a iniciar. Pago inclui restos a pagar de exercícios anteriores pagos no ano. A liberar é o saldo do pactuado, nos convênios e auxílios; "
         "o valor empenhado e ainda não pago, nos repasses; e a dotação ainda não empenhada, nos investimentos, nas parcerias público-privadas e no apoio a entidades. Vigência é a efetiva, considerados os aditivos de prazo."),
        ("Obrigatório e discricionário.", "A classificação das ações de repasse é proposta, sujeita a confirmação (Anexo A). O critério é o Estado não ter controle sobre o valor: cofinanciamento obrigatório, serviço contratado ou repasse por critério legal."),
        ("Limitações.", "Os pagamentos por instrumento só constam dos dados abertos de forma contínua a partir de 2021; instrumentos anteriores aparecem como n/d. O saldo é contratual e depende de cronograma, prestação de contas e empenho. "
         "A localização do orçamento indica onde a ação é executada, não o endereço do beneficiário. A PLOA do exercício seguinte não traz município e figura apenas no Anexo B."),
    ]
    if com_tipos:                                      # nos PDFs de um só município não há Tabela 1: as definições vão junto
        notas.insert(1, ("Tipos de instrumento.", " ".join(f"{LETRA[k]}. {DEF_TIPOS[k]}" for k in ORDEM_TIPOS_DISC)))
    for i, (rot_, txt) in enumerate(notas, 1):
        h.append(Paragraph(f"<b>{i}. {rot_}</b> {esc(txt)}", ST["obsp"]))
    return h


def anexo_classificacao(est):
    ano, ac = est["ano"], est["classificacao_acoes"]
    rows = [[a["unidade"], a["acao"], "Obrigatório (fora do total)" if a["natureza"] == "reg" else "Discricionário", "Sim" if a["a_confirmar"] else "", mi(a["pago"])] for a in ac]
    reg = sum(a["pago"] for a in ac if a["natureza"] == "reg")
    dis = sum(a["pago"] for a in ac if a["natureza"] != "reg")
    rows += [["Total obrigatório (fora do total)", "", "", "", mi(reg)], ["Total discricionário", "", "", "", mi(dis)]]
    tab = tabela(["Unidade", "Ação orçamentária", "Natureza proposta", "A confirmar", f"Pago em {ano} (R$ milhões)"], rows, [60 * mm, 105 * mm, 45 * mm, 20 * mm, 37 * mm],
                 direita=(4,), negrito=(len(rows) - 2, len(rows) - 1))
    return tabela_abnt("Proposta de classificação das ações de repasse sem convênio: obrigatórias ou discricionárias", tab,
                       "Portal de Dados Abertos do ES, Despesas (SIGEFES), modalidades 40, 41 e 42. Elaboração própria.",
                       ["Proposta para revisão. Obrigatório: cofinanciamento obrigatório, serviço contratado ou repasse por critério legal, em que o Estado não decide o valor; fica fora do total do levantamento. A confirmar: depende da leitura da lei do fundo."])


def anexo_perspectivas(est):
    ano, prox, pe = est["ano"], est["ano"] + 1, est["perspectivas"]
    rows = [[g["grupo"], mi(g["loa_inicial"]), mi(g["loa_atualizada"]), mi(g["empenhado"]), mi(g["ploa"]), mi(g["saldo_instrumentos_ate_prox"]), mi(g["saldo_instrumentos"])] for g in pe["por_grupo"]]
    t = pe["total"]
    rows.append(["Total", mi(t["loa_inicial"]), mi(t["loa_atualizada"]), mi(t["empenhado"]), mi(t["ploa"]),
                 mi(sum(g["saldo_instrumentos_ate_prox"] for g in pe["por_grupo"])), mi(sum(g["saldo_instrumentos"] for g in pe["por_grupo"]))])
    tab = tabela(["Grupo de unidades orçamentárias", f"LOA {ano} inicial (R$ milhões)", f"LOA {ano} atualizada (R$ milhões)", f"Empenhado {ano} (R$ milhões)", f"PLOA {prox} (R$ milhões)",
                  f"Saldo de instrumentos até {prox} (R$ milhões)", "Saldo de instrumentos, total (R$ milhões)"], rows, [75 * mm, 28 * mm, 28 * mm, 28 * mm, 28 * mm, 40 * mm, 40 * mm],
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


COMECO_MUNICIPIO = 100 * mm      # o município só começa no meio da página se sobrar ao menos este espaço


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    so = sys.argv[sys.argv.index("--so") + 1] if "--so" in sys.argv else None
    est, ms, det = carregar()
    saida = args[0] if args and args[0] != so else os.path.join(RAIZ, "relatorios", "transferencias", est["gerado_em"])
    os.makedirs(saida, exist_ok=True)
    rodape = f"Transferências do Estado aos municípios do ES · posição em {data_br(est)} · fonte: Portal de Dados Abertos do ES (SIGEFES)"
    ordem = sorted(ms, key=lambda x: chave_alfabetica(x["nome"]))
    if not so:
        def historia(paginas):
            reinicia()
            h = pagina_indice(est, ms, paginas)
            h += [PageBreak(), Ancora("visao", "Visão geral por tipo de instrumento", 0)] + pagina_visao_geral(est, det)
            h += [NextPageTemplate("P"), PageBreak(), Ancora("ranking", "Levantamento consolidado por município", 0)]
            h += pagina_ranking(est, ms)
            for i, r in enumerate(ordem):
                h += [NextPageTemplate("R"), PageBreak()] if i == 0 else [CondPageBreak(COMECO_MUNICIPIO)]
                if i == 0:
                    h.append(Ancora("municipios", "Municípios, em ordem alfabética", 0))
                h += secao_municipio(det[r["ibge"]], est, True)
            h += [PageBreak(), Ancora("observacoes", "Notas metodológicas", 0)] + observacoes(est)
            h += [NextPageTemplate("P"), PageBreak(), Ancora("anexos", "Anexos", 0), Paragraph("Anexo A", ST["obsh"])] + anexo_classificacao(est)
            h += [Paragraph("Anexo B", ST["obsh"])] + anexo_perspectivas(est)
            return h
        caminho = os.path.join(saida, "00-levantamento-transferencias.pdf")
        titulo_doc = "Levantamento das transferências do Estado aos municípios do ES"
        Ancora.PAGINAS.clear()
        doc_base(caminho, titulo_doc, rodape).build(historia({}))                   # 1ª passagem: descobre a página de cada parte
        paginas = dict(Ancora.PAGINAS)
        doc_base(caminho, titulo_doc, rodape).build(historia(paginas))              # 2ª passagem: o índice já leva os números de página
        reinicia()
        doc_base(os.path.join(saida, "00-visao-geral.pdf"), "Visão geral por tipo de instrumento", rodape).build(pagina_visao_geral(est, det) + [PageBreak()] + observacoes(est))
    for r in ordem:
        if so and r["nome"] != so:
            continue
        m = det[r["ibge"]]
        reinicia()
        doc_base(os.path.join(saida, f"{slug(m['nome'])}.pdf"), f"Transferências do Estado a {m['nome']}",
                 f"{m['nome']} · posição em {data_br(est)} · fonte: Portal de Dados Abertos do ES (SIGEFES)").build(secao_municipio(m, est, False) + [PageBreak()] + observacoes(est, True))
    print("PDFs em", saida)


if __name__ == "__main__":
    main()
