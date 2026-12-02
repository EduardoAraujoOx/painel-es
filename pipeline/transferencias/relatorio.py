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
from reportlab.graphics.shapes import Drawing, Polygon, Rect, String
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
    "banda": ParagraphStyle("banda", fontName=NEGRITO, fontSize=14, leading=17, textColor=colors.white),
    "bandas": ParagraphStyle("bandas", fontName=FONTE, fontSize=8, leading=10, textColor=colors.HexColor("#D5DEEC")),
    "bandal": ParagraphStyle("bandal", fontName=FONTE, fontSize=8, leading=10.5, alignment=TA_RIGHT, textColor=colors.white),
    "subtit": ParagraphStyle("subtit", fontName=NEGRITO, fontSize=8.6, leading=11, spaceBefore=6, spaceAfter=2.5),
    "capa": ParagraphStyle("capa", fontName=NEGRITO, fontSize=23, leading=27, spaceAfter=3),
    "capasub": ParagraphStyle("capasub", fontName=FONTE, fontSize=10, leading=13.5, textColor=CINZA),
    "indh": ParagraphStyle("indh", fontName=NEGRITO, fontSize=10.5, leading=13, spaceBefore=11, spaceAfter=4),
    "indl": ParagraphStyle("indl", fontName=FONTE, fontSize=9.4, leading=12.2),
    "indd": ParagraphStyle("indd", fontName=FONTE, fontSize=9.4, leading=12.2, alignment=TA_RIGHT, textColor=CINZA),
}

NOME_TIPO = {"conv": "Convênio, acordo ou ajuste", "aux": "Auxílio ou subvenção", "rep": "Repasse ao município sem convênio (apoio e programas)",
             "inv": "Investimento direto do Estado, localizado no município pelo orçamento",
             "inf": "Investimento direto do Estado, município identificado pelo contrato (estimativa)",
             "ppp": "Parceria público-privada (PPP) no município",
             "reg": "Repasses obrigatórios por lei, critério legal ou contrato (fora do total)"}
FONTE_TIPO = {   # fonte de cada tipo, em frase curta (grupos da tabela de cada município) e por extenso (Tabela 1)
    "conv": ("SIGEFES, cadastro e pagamentos de convênios", "Convênios do Estado (SIGEFES): cadastro dos instrumentos e pagamentos por instrumento"),
    "aux": ("SIGEFES, cadastro e pagamentos de convênios", "Convênios do Estado (SIGEFES): cadastro dos instrumentos e pagamentos por instrumento"),
    "rep": ("SIGEFES, despesas", "Despesas do Estado (SIGEFES): pagamentos a prefeituras e fundos municipais sem convênio"),
    "inv": ("SIGEFES, orçamento e despesas; SIGA; e-Docs", "Orçamento da despesa e Despesas (SIGEFES), com contratos do SIGA e processos do e-Docs"),
    "inf": ("SIGEFES, despesas; SIGA", "Despesas (SIGEFES), com o município lido no contrato do SIGA ou no histórico do pagamento"),
    "ppp": ("SIGEFES, orçamento da despesa", "Orçamento da despesa (SIGEFES): modalidade 67, parcerias público-privadas"),
}
LETRA = {"conv": "A", "aux": "B", "rep": "C", "inv": "D", "inf": "E", "ppp": "F", "reg": "H"}
ORDEM_TIPOS_DISC = ["conv", "aux", "rep", "inv", "inf", "ppp"]      # ordem fixa: o convênio vem primeiro e a letra de cada tipo é a mesma em todo o documento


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


def tabela(cabecalho, linhas, larguras, direita=(), negrito=(), duplo=None, com_cabecalho=True, com_base=True, retrato=False, finas=False, zebra=False, grupos=(), spans=()):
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
    for r, c0, c1 in spans:                       # (linha de dados, coluna inicial, coluna final): descrição que ocupa mais de uma coluna
        est.append(("SPAN", (c0, n_topo + r), (c1, n_topo + r)))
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
    """Tipos com valor ou instrumento no município, sempre na ordem fixa A a F."""
    return [k for k in ORDEM_TIPOS_DISC if magnitude(canais[k]) > 0 or (canais[k].get("qtd") or 0) > 0]


def total_disc(m, campo):
    return sum((m["canais"][k][campo] or 0) for k in ORDEM_TIPOS_DISC)


# ---------------------------------------------------------------- definições dos tipos (usadas na Tabela 1 e nas notas)
DEF_TIPOS = {
    "conv": "Convênio, acordo ou ajuste: instrumento formal firmado entre o Estado e a prefeitura, com objeto, prazo e valor definidos, em geral para uma obra ou um projeto específico. O Estado paga conforme o cronograma e a execução. Ficam de fora os financiados por emenda parlamentar, que é executada em um só ano.",
    "aux": "Auxílio ou subvenção: ajuda financeira concedida pelo Estado ao município para uma finalidade determinada, formalizada em termo próprio e sujeita a prestação de contas. Ficam de fora os financiados por emenda parlamentar.",
    "rep": "Repasse ao município sem convênio: transferência do Estado ao município por ações e programas do orçamento, sem um instrumento formal para cada repasse (por exemplo, apoio financeiro aos municípios e programas de assistência social). Entram apenas as ações em que o Estado decide o valor, como o apoio financeiro aos municípios e o Funpaes, em que o Estado seleciona por edital os projetos de escolas dos municípios.",
    "inv": "Investimento direto do Estado, localizado pelo orçamento: obras e aquisições que o próprio Estado contrata e paga (hospitais, escolas, estradas) e que o orçamento localiza no município. Não é repasse ao município. Ficam de fora as obras em sedes e na estrutura administrativa do próprio Estado e de outros Poderes e o que é pago com emendas parlamentares.",
    "inf": "Investimento direto do Estado, município identificado pelo contrato: mesma natureza do tipo D (obras e aquisições de imóveis), mas o orçamento não informa a cidade. Ela foi identificada pelo nome citado no objeto do contrato ou no histórico do pagamento. É uma estimativa e não tem valor a liberar (n/d).",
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
    privados = pega("Entidades privadas") + pega("Empresas privadas") + pega("Apoio a entidades privadas")
    emendas = pega("Investimentos, PPP e apoio a entidades pagos com emendas") + pega("Convênios e auxílios financiados por emendas")
    sedes = pega("Investimentos em sedes e estrutura administrativa")
    return (f"O total do levantamento (A a F) não inclui: (i) repasses obrigatórios aos municípios, feitos por força de lei, critério legal ou contrato, como o cofinanciamento da saúde e da assistência social "
            f"e o transporte escolar, em que o Estado não decide o valor ({valor_txt(reg)} pagos em {ano}; a lista das ações está no arquivo 00-notas-e-anexos.pdf); (ii) pagamentos de emendas parlamentares estaduais a convênios, entidades, "
            f"investimentos e PPP, que são executados em um só ano e não deixam compromisso para os seguintes ({valor_txt(emendas)}); (iii) obras em sedes e na estrutura administrativa do próprio Estado e de outros Poderes ({valor_txt(sedes)}); "
            f"(iv) investimentos diretos do Estado cujo município não foi identificado, porque nem o orçamento nem o texto do contrato permitem saber a cidade ({valor_txt(sem_id)}); "
            f"(v) investimentos diretos que atendem a mais de um município, sem critério para ratear entre as cidades ({valor_txt(inter)}); "
            f"e (vi) pagamentos a hospitais, entidades privadas e empresas, que não são recursos para a prefeitura ou que o orçamento não vincula a um município ({valor_txt(privados)}).")


def libera_apos(itens, tipos, ano):
    """Parte do a liberar de convênios e auxílios vigentes cuja vigência termina depois do ano: pode ser paga nos anos seguintes."""
    return sum((i.get("a_liberar") or 0) for i in itens if i["tipo"] in tipos and i.get("situacao") in ("Vigente", "A iniciar") and i.get("fim") and int(i["fim"][:4]) > ano)


# ---------------------------------------------------------------- primeira página: índice navegável
def pagina_indice(est, ms, paginas):
    """Título do levantamento e os 78 municípios em ordem alfabética, com link e número de página; embaixo, as visões consolidadas."""
    pag = lambda chave: str(paginas.get(chave, ""))
    link = lambda chave, texto: Paragraph(f'<link href="#{chave}" color="{LINK}">{esc(texto)}</link>', ST["indl"])
    h = [Ancora("indice", "Índice", 0), Spacer(1, 6 * mm), Paragraph("Levantamento das transferências do Estado aos municípios capixabas", ST["capa"]),
         Paragraph(f"Recursos que o Governo do Estado do Espírito Santo destinou, de forma discricionária, a cada um dos 78 municípios em {est['ano']} · posição em {data_br(est)} · valores em R$ milhões", ST["capasub"]),
         Paragraph("Municípios", ST["indh"])]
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
    tm.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("LEFTPADDING", (2, 0), (2, -1), 9), ("LEFTPADDING", (4, 0), (4, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                            ("TOPPADDING", (0, 0), (-1, -1), 1.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6), ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#E0E0E0"))]))
    h += [tm, Paragraph("Outras visões, nas últimas páginas", ST["indh"])]
    outras = [("notas_municipios", "Notas sobre as páginas dos municípios"), ("visao", "Visão geral por tipo de instrumento (Tabela 1)"), ("ranking", "Levantamento consolidado por município (Tabela 2)"),
              ("mapa", "Mapa do valor pago por município (Figura 1)"), ("radar", "Perspectiva para 2027 (Tabela 3)")]
    t = Table([[link(c, x), Paragraph(pag(c), ST["indd"])] for c, x in outras], colWidths=[165 * mm, 17 * mm])
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#BDBDBD"))]))
    h += [t, Spacer(1, 5 * mm), Paragraph("Clique em um município para ir à página. Na faixa de cada município, os links levam de volta ao índice, à tabela consolidada ou às notas sobre a página. "
                                           "Os tipos de instrumento são identificados pelas letras A a F, explicadas na Tabela 1.", ST["nota"])]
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
        linhas.append([Paragraph(f"{LETRA[k]}. {esc(NOME_TIPO[k])}{sup(n)}<br/><font size=\"6.8\" color=\"#555555\">Fonte: {esc(FONTE_TIPO[k][0])}</font>", ST["celp"]), "" if l["qtd"] is None else str(l["qtd"]), "" if l["pactuado"] is None else mi(l["pactuado"]),
                       mi(l["pago"]), "n/d" if l["a_liberar"] is None else mi(l["a_liberar"]), mi(apos[k]) if k in apos else "", str(l["municipios"])])
    sub_pago, sub_lib = sum(l["pago"] for l in disc), sum((l["a_liberar"] or 0) for l in disc)
    neg.append(len(linhas))
    linhas.append([Paragraph(f"<b>Total do levantamento (A a F)</b>{sup(11)}", ST["celp"]), "", "", mi(sub_pago), mi(sub_lib), mi(sum(apos.values())), ""])
    larg = [72 * mm, 11 * mm, 21 * mm, 21 * mm, 21 * mm, 24 * mm, 12 * mm]
    cab = ["Tipo de instrumento"] + [Paragraph(f"{esc(t)}{sup(n)}", ST["cabdp"]) for t, n in (("Qtd", 7), ("Pactuado", 7), (f"Pago em {ano}", 8), ("A liberar", 9),
                                                                                              (f"Dos quais com vigência após {ano}", 9), ("Mun.", 10))]
    tab = tabela(cab, linhas, larg, direita=(1, 2, 3, 4, 5, 6), negrito=neg, retrato=True, finas=True)
    h = [Paragraph("Transferências do Estado aos municípios capixabas", ST["titulo"]),
         Paragraph(f"Levantamento consolidado por tipo de instrumento · posição em {data_br(est)}", ST["sub"]), Spacer(1, 3 * mm)]
    notas = [esc(DEF_TIPOS[k]) for k in ORDEM_TIPOS_DISC]
    notas += [
        f"Qtd: instrumentos vigentes ou a iniciar em {data_br(est)}. Pactuado: valor original do instrumento mais os aditivos de valor, dos instrumentos vigentes. Os dois só existem para os tipos A e B.",
        f"Pago: valor pago em {ano}, incluindo restos a pagar de anos anteriores pagos no ano.",
        f"A liberar: nos tipos A e B, é o saldo do pactuado ainda não pago, que pode ser pago também nos anos seguintes, até o fim da vigência; no tipo C, é o valor empenhado em {ano} e ainda não pago; "
        f"nos tipos D e F, é o valor já empenhado em {ano} e ainda não pago, isto é, compromisso a desembolsar; a dotação sem empenho não conta, porque ao fim do ano não é compromisso; no tipo E, não há valor associado (n/d). "
        f"Dos quais com vigência após {ano}: parte do saldo dos tipos A e B que pertence a instrumentos que terminam depois de {ano} e, portanto, pode ser paga nos anos seguintes; é uma aproximação, pois o instrumento pode receber o saldo ainda em {ano}. "
        f"O orçamento de {ano + 1} (PLOA) não informa o município e, por isso, não há outra projeção por município para os anos seguintes (arquivo 00-notas-e-anexos.pdf).",
        "Mun.: número de municípios com valor no tipo.",
        esc(nota_fora(est)),
        f"Valores em R$ milhões, arredondados em duas casas: a soma das parcelas pode diferir do total por arredondamento.",
        "Valor relevante: nas páginas dos municípios, itens abaixo de R$ 100 mil de cada tipo são reunidos numa linha Outros, que cita os maiores, e os totais não mudam; os demais limites estão na página de notas.",
        "Método: nos tipos A a C, o beneficiário é município se o Estado classificou o pagamento nas modalidades 40, 41 ou 42 do orçamento ou se o nome é de ente municipal; nos tipos D e F, o município é o que o orçamento informa; "
        "no tipo E, é o município citado pelo nome inteiro no contrato ou no histórico do pagamento (estimativa). Dados de convênios e pagamentos de 2021 em diante; os anteriores aparecem como n/d. Detalhes no arquivo 00-notas-e-anexos.pdf."]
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
                       mi(c["rep"]["pago"]), mi(c["inv"]["pago"]), mi(c["inf"]["pago"]), mi(c["ppp"]["pago"]),
                       mi(total_disc(x, "pago")), mi(total_disc(x, "a_liberar"))])

    def soma(campo, ks):
        return sum((m["canais"][k][campo] or 0) for m in ms for k in ks)
    linhas.append(["Estado", str(int(soma("qtd", ["conv"]))), mi(soma("pago", ["conv"])), mi(soma("a_liberar", ["conv"])),
                   str(int(soma("qtd", ["aux"]))), mi(soma("pago", ["aux"])), mi(soma("a_liberar", ["aux"])),
                   mi(soma("pago", ["rep"])), mi(soma("pago", ["inv"])), mi(soma("pago", ["inf"])), mi(soma("pago", ["ppp"])),
                   mi(soma("pago", ORDEM_TIPOS_DISC)), mi(soma("a_liberar", ORDEM_TIPOS_DISC))])
    larg = [40 * mm, 10 * mm, 21 * mm, 21 * mm, 10 * mm, 19 * mm, 19 * mm, 21 * mm, 23 * mm, 21 * mm, 21 * mm, 25 * mm, 25 * mm]
    cab = ["Município", "Qtd", "Pago", "A liberar", "Qtd", "Pago", "A liberar", "Pago", "Pago", "Pago", "Pago", "Pago", "A liberar"]
    duplo = [("A. Convênio, acordo ou ajuste", 1, 3), ("B. Auxílio ou subvenção", 4, 6), ("C. Repasse sem convênio", 7, 7), ("D. Investimento direto", 8, 8),
             ("E. Invest. pelo contrato", 9, 9), ("F. PPP", 10, 10), ("Total (A a F)", 11, 12)]
    tab = tabela(cab, linhas, larg, direita=tuple(range(1, 13)), negrito=(len(linhas) - 1,), duplo=duplo, finas=True, zebra=True)
    return tabela_abnt(f"Levantamento consolidado por município: valores pagos em {ano} e a liberar, por tipo de instrumento (R$ milhões)", tab, "Tabela 1 e suas fontes.", [
        "Os municípios estão em ordem alfabética. Clique no nome para ir ao resumo e ao detalhamento do município.",
        "As letras e as colunas são as mesmas da Tabela 1, que explica cada tipo de instrumento (observações 1 a 6) e cada coluna (observações 7 a 10).",
        "Valores em R$ milhões, arredondados em duas casas; <0,01 indica valor positivo abaixo de R$ 5 mil. A soma das parcelas pode diferir do total por arredondamento. A última linha, Estado, é igual à Tabela 1."])


# ---------------------------------------------------------------- mapa
CORES_MAPA = ["#E3EDF7", "#B3CFE8", "#78A9D4", "#3A7DB8", "#0B4F8C"]


def _malha():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "malha-es.json"), encoding="utf-8") as f:
        malha = {x["cod"]: x["aneis"] for x in json.load(f)["municipios"]}
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "populacao-es.json"), encoding="utf-8") as f:
        pop = json.load(f)["pop_media"]
    return malha, pop


def _cortes(valores, n=5):
    """Classes por quantis: n faixas com o mesmo número de municípios (limites arredondados a duas casas significativas)."""
    v = sorted(valores)
    cortes = []
    for i in range(1, n):
        x = v[int(len(v) * i / n)]
        cortes.append(float(f"{x:.2g}"))
    return sorted(set(cortes))


def _mapa(malha, valores, nomes, fmt, largura, altura, titulo, n_rotulos=9):
    """Mapa em classes por quantis: município pintado pela faixa do valor, com o nome e o valor dos maiores e a legenda embaixo."""
    import math
    lon = [p[0] for an in malha.values() for r in an for p in r]
    lat = [p[1] for an in malha.values() for r in an for p in r]
    lon0, lat0, lat1 = min(lon), min(lat), max(lat)
    k = math.cos(math.radians((lat0 + lat1) / 2))
    topo, base = 11 * mm, 17 * mm                                   # títulos e legenda
    esc_ = min((largura - 4 * mm) / ((max(lon) - lon0) * k), (altura - topo - base) / (lat1 - lat0))
    ox = (largura - (max(lon) - lon0) * k * esc_) / 2
    proj = lambda p: (ox + (p[0] - lon0) * k * esc_, base + (p[1] - lat0) * esc_)
    cortes = _cortes(list(valores.values()))
    classe = lambda v: sum(1 for c in cortes if v >= c)
    d = Drawing(largura, altura)
    d.add(String(0, altura - 4 * mm, titulo, fontName=NEGRITO, fontSize=9))
    cen = {}
    for cod, aneis in malha.items():
        v = valores.get(cod, 0.0)
        cor = colors.HexColor(CORES_MAPA[classe(v)])
        for r in aneis:
            pts = [c for p in r for c in proj(p)]
            d.add(Polygon(pts, fillColor=cor, strokeColor=colors.white, strokeWidth=0.5))
        r0 = [proj(p) for p in aneis[0]]
        cen[cod] = (sum(x for x, _ in r0) / len(r0), sum(y for _, y in r0) / len(r0))
    colocados = []
    for cod in sorted(valores, key=lambda c: -valores[c])[:n_rotulos + 6]:
        if len(colocados) >= n_rotulos:
            break
        x, y = cen[cod]
        nome, val = nomes[cod], fmt(valores[cod])
        w = max(pdfmetrics.stringWidth(nome, NEGRITO, 5.8), pdfmetrics.stringWidth(val, FONTE, 5.8)) + 3
        caixa = (x - w / 2, y - 5.2, x + w / 2, y + 7.6)
        if any(not (caixa[2] < c[0] or caixa[0] > c[2] or caixa[3] < c[1] or caixa[1] > c[3]) for c in colocados):
            continue
        colocados.append(caixa)
        d.add(Rect(caixa[0], caixa[1], w, 12.8, fillColor=colors.white, fillOpacity=0.78, strokeColor=None, strokeWidth=0))
        d.add(String(x, y + 1.8, nome, fontName=NEGRITO, fontSize=5.8, fillColor=colors.black, textAnchor="middle"))
        d.add(String(x, y - 4.0, val, fontName=FONTE, fontSize=5.8, fillColor=colors.black, textAnchor="middle"))
    # legenda
    limites = [0.0] + cortes + [None]
    for i in range(len(limites) - 1):
        a_, b_ = limites[i], limites[i + 1]
        txt = f"menos de {fmt(b_)}" if i == 0 else (f"{fmt(a_)} ou mais" if b_ is None else f"{fmt(a_)} a {fmt(b_)}")
        x0 = 2 * mm + (i % 3) * 40 * mm
        y0 = 9 * mm - (i // 3) * 5 * mm
        d.add(Rect(x0, y0, 4 * mm, 3 * mm, fillColor=colors.HexColor(CORES_MAPA[i]), strokeColor=colors.HexColor("#999999"), strokeWidth=0.3))
        d.add(String(x0 + 5.5 * mm, y0 + 0.4 * mm, txt, fontName=FONTE, fontSize=6.6))
    return d


def pagina_mapa(est, ms):
    """Figura 1: dois mapas lado a lado, o valor pago em 2026 (tipos A a F) e o valor por habitante."""
    malha, pop = _malha()
    nomes = {str(m["ibge"]): m["nome"] for m in ms}
    total = {str(m["ibge"]): total_disc(m, "pago") for m in ms}
    per_capita = {c: total[c] / pop[c] for c in total if pop.get(c)}
    fmt_mi = lambda v: f"{v / 1e6:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
    fmt_pc = lambda v: f"{v:,.0f}".replace(",", ".")
    ano = est["ano"]
    a = _mapa(malha, total, nomes, fmt_mi, 128 * mm, 156 * mm, f"Valor pago em {ano}, tipos A a F (R$ milhões)")
    b = _mapa(malha, per_capita, nomes, fmt_pc, 128 * mm, 156 * mm, f"Valor pago por habitante em {ano} (R$)")
    t = Table([[a, b]], colWidths=[133 * mm, 133 * mm])
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    nota = [Paragraph(f"<b>Fonte:</b> {esc(FONTE_GERAL)} Malha municipal: IBGE. População: média de 2019 a 2026 (IBGE).", ST["nota"]),
            Paragraph("<b>Observação 1:</b> As cores dividem os 78 municípios em cinco faixas com o mesmo número de municípios cada; os limites aparecem na legenda. Estão nomeados os maiores valores, quando cabem no mapa; os municípios da Grande Vitória são pequenos demais para o rótulo. Total dos tipos A a F, sem os repasses obrigatórios.", ST["nota"]),
            Paragraph("<b>Observação 2:</b> O valor total é muito influenciado por obras grandes de poucos municípios, e municípios pequenos com uma obra grande aparecem escuros no mapa por habitante. Os dois mapas se completam: o primeiro mostra onde o Estado mais gastou, o segundo, o peso por morador.", ST["nota"])]
    return [Ancora("mapa", "Mapa do valor pago por município", 0), Paragraph(f"<b>Figura 1.</b> Valor pago pelo Estado em {ano} em cada município, tipos A a F", ST["tt"]), t] + nota


# ---------------------------------------------------------------- perspectiva para o ano seguinte (Estado)
def pagina_radar(est):
    ano, prox, rd = est["ano"], est["ano"] + 1, est["radar_2027"]

    def variacao(loa, ploa):
        return "n/d" if loa < 1e6 else f"{100 * (ploa / loa - 1):+.0f}%"

    def bi(v):
        return f"{v / 1e9:.2f}".replace(".", ",")

    linhas = []
    for l in rd["linhas"]:
        linhas.append([l["tipo"], Paragraph(f"{esc(l['acao'])}<br/><font size=\"6.8\" color=\"#555555\">{esc(l['unidade'])}</font>", ST["celp"]), mi(l["pago"]), mi(l["loa_2026"]),
                       mi(l["ploa_2027"]) if l["ploa_2027"] else "sem dotação", variacao(l["loa_2026"], l["ploa_2027"])])
    t, d = rd["total_transferencias"], rd["total_investimento_direto"]
    linhas.append(["", "Repasses a municípios, total das modalidades 40, 41 e 42", mi(t["pago"]), mi(t["loa_2026"]), mi(t["ploa_2027"]), variacao(t["loa_2026"], t["ploa_2027"])])
    linhas.append(["", "Investimento direto do Estado, total da modalidade 90, grupo 4", mi(d["pago"]), mi(d["loa_2026"]), mi(d["ploa_2027"]), variacao(d["loa_2026"], d["ploa_2027"])])
    tab = tabela(["Tipo", "Ação orçamentária", f"Pago em {ano}", f"LOA {ano}, dotação inicial", f"PLOA {prox}", f"Variação {prox} sobre {ano}"], linhas, [12 * mm, 84 * mm, 21 * mm, 24 * mm, 20 * mm, 21 * mm],
                 direita=(2, 3, 4, 5), negrito=(len(linhas) - 2, len(linhas) - 1), retrato=True, finas=True)
    return [Ancora("radar", f"Perspectiva para {prox}", 0)] + tabela_abnt(
        f"Perspectiva para {prox}: ações que mais pagaram nos municípios em {ano} e a proposta orçamentária do ano seguinte (R$ milhões)", tab,
        "Orçamento da despesa 2026 (SIGEFES) e PLOA 2027, PL 525/2026 (Assembleia Legislativa), dados de 25/09/2026. Elaboração própria.", [
            f"O que é: a PLOA é a proposta que o Governo enviou à Assembleia, não a lei aprovada. Ela não informa o município, por isso esta tabela mostra o rumo do Estado e não quanto cada prefeitura vai receber; a estimativa por município, feita pela distribuição de {ano}, está no fim da página de cada um. "
            f"Os tipos C e D são os mesmos do levantamento: repasses sem convênio e investimento direto.",
            f"Como comparar: a dotação inicial de {ano} cresce ao longo do ano com créditos adicionais. Em {ano}, os repasses a municípios começaram com R$ {bi(t['loa_2026'])} bilhão e chegaram a R$ {bi(t['pago'])} bilhão pagos. "
            f"Por isso a proposta de {prox} deve ser lida contra a dotação inicial, e o valor final costuma ser maior que a proposta.",
            f"Sem dotação: a ação não tem valor na proposta de {prox} sob a mesma unidade e o mesmo código; pode ter terminado ou mudado de código. As ações são identificadas pelo nome que tinham em {ano}. Variações muito grandes, para mais ou para menos, costumam refletir obra concluída, ação recodificada ou mudança de unidade, e não mudança de política; confirmar na LOA depois de aprovada."], retrato=True)


# ---------------------------------------------------------------- detalhamento de um município
def _desc_item(i, rotulo_origem):
    desc = esc(i["titulo"])
    if i.get("ref"):
        desc = f"<b>{esc(i['ref'])}</b> {desc}"
    origem_txt = f"{rotulo_origem} {origem(i['origem'])}" if i.get("origem") else ""
    partes = [origem_txt, "vigência encerrada" if i.get("situacao") == "Vigência encerrada" else "", "classificação como discricionário ainda a confirmar" if i.get("a_confirmar") else "", i.get("detalhe") or ""]
    sec = " · ".join(x for x in partes if x)
    return Paragraph(desc + (f'<br/><font size="6.8" color="#555555">{esc(sec)}</font>' if sec else ""), ST["celp"])


def _ordenados(itens, k):
    return sorted([i for i in itens if i["tipo"] == k], key=lambda i: -((i.get("pago") or 0) + (i.get("a_liberar") or 0) + (i.get("pactuado") or 0) * 1e-6))


SIGLAS_TXT = "DER-ES: Departamento de Edificações e de Rodovias; SEDURB: Saneamento, Habitação e Desenvolvimento Urbano; SEAG: Agricultura; SESPORT: Esportes e Lazer."


CONTEXTO = {}                        # ibge -> (R$ por habitante, posição entre os 78, % da receita corrente líquida), preenchido em main()

# Itens que concentram o total do município e merecem explicação própria. Chave: nome do município; valor: expressão que seleciona as linhas.
DESTAQUE_ITENS = {"Aracruz": r"desapropria"}
DESTAQUE_EXPLICA = {
    "Aracruz": "O pagamento é a aquisição, por desapropriação, de áreas de terra em Aracruz destinadas à implantação de um empreendimento industrial do setor automotivo "
               "(ação Implantação de Polos Empresariais). É investimento do Estado no território do município, e não repasse à prefeitura.",
}


def _nome_curto(n):
    """Nome do favorecido para o texto corrido: tira a razão social completa de empresas conhecidas e acerta S.A."""
    n = re.sub(r"\bPetrobras\b.*", "Petrobras", n, flags=re.I)
    return re.sub(r"\s+S\.?a\b\.?$", " S.A.", n, flags=re.I).strip()


def destaque_municipio(m, ano):
    """Parágrafo que explica o item (ou o conjunto de itens) que concentra o pago do município nos tipos A a F; None quando nenhum se destaca."""
    nome, ibge = m["nome"], m["ibge"]
    disc = [i for i in m["detalhe"] if i["tipo"] in ORDEM_TIPOS_DISC and (i.get("pago") or 0) > 0]
    total = total_disc(m, "pago")
    if not disc or total <= 0:
        return None
    if nome in DESTAQUE_ITENS:
        sel = [i for i in disc if re.search(DESTAQUE_ITENS[nome], f"{i.get('titulo', '')} {i.get('detalhe', '')}", re.I)]
    else:
        top = max(disc, key=lambda i: i["pago"])
        sel = [top] if top["pago"] >= 30e6 and top["pago"] / total >= 0.35 else []
    soma = sum(i["pago"] for i in sel)
    if not sel or soma / total < 0.35:
        return None
    pct = 100 * soma / total
    quem = "; ".join(f"{esc(_nome_curto((i.get('detalhe') or '').split(' · ')[0]))} (R$ {mi(i['pago'])} milhões)" for i in sorted(sel, key=lambda i: -i["pago"]) if (i.get("detalhe") or "").split(" · ")[0]) if len(sel) > 1 else ""
    obj = esc(sel[0].get("titulo", ""))
    ctx = CONTEXTO.get(ibge)
    sem = ""
    if ctx and (m.get("contexto") or {}).get("populacao"):
        pc_sem = (total - soma) / m["contexto"]["populacao"]
        pos = 1 + sum(1 for k, v in CONTEXTO.items() if k != ibge and v[0] > pc_sem)
        sem = f" Sem esse valor, o município teria R$ {f'{pc_sem:,.0f}'.replace(',', '.')} por habitante e ficaria em {pos}º lugar entre os {ctx[3]}, em vez de {ctx[1]}º."
    txt = (f"<b>Destaque:</b> {'Um único item soma' if len(sel) == 1 else f'{len(sel)} itens do mesmo objeto somam'} R$ {mi(soma)} milhões, {pct:.0f}% do total pago em {ano} neste município nos tipos A a F. "
           f"{'Objeto: ' + obj + '. ' if len(sel) == 1 else ''}{('Pagamentos: ' + quem + '. ') if quem else ''}"
           f"{DESTAQUE_EXPLICA.get(nome, '')} Por ser um valor isolado e de grande porte, ele pesa na posição por habitante e no mapa.{sem}")
    return Paragraph(txt.replace("  ", " "), ST["nota"])


def calcula_contexto(det):
    """Valor pago em A a F por habitante e sua posição (1 é o maior) e o peso na receita corrente líquida de cada município."""
    pc = {}
    for ibge, m in det.items():
        pop = (m.get("contexto") or {}).get("populacao")
        if pop:
            pc[ibge] = total_disc(m, "pago") / pop
    ordem = sorted(pc, key=lambda k: -pc[k])
    for pos, ibge in enumerate(ordem, 1):
        rcl = (det[ibge].get("contexto") or {}).get("rcl")
        CONTEXTO[ibge] = (pc[ibge], pos, (100 * total_disc(det[ibge], "pago") / rcl) if rcl else None, len(ordem))


def estimativa_2027(m, est):
    """Tabela curta no fim da página do município: o que ele recebeu em 2026 e a estimativa para 2027 pela distribuição de 2026 (tipos C e D)."""
    pj = m.get("projecao_2027")
    ano, prox = est["ano"], est["ano"] + 1
    if not pj or max(pj["total_pago_2026"], pj["total_2027"]) < 100000:
        return []
    itens = sorted(pj["itens"], key=lambda i: -max(i["pago_2026"], i["proj_2027"]))
    mostra, resto = itens[:6], itens[6:]
    rows = [[Paragraph(f"{esc(i['acao'])} ({LETRA[i['tipo']]})<br/><font size=\"6.8\" color=\"#555555\">{esc(i['unidade'])}</font>", ST["celp"]),
             mi(i["pago_2026"]), mi(i["proj_2027"]) if i["proj_2027"] else "sem proposta"] for i in mostra]
    if resto:
        rows.append([f"Demais {len(resto)} ações, cada uma menor", mi(sum(i["pago_2026"] for i in resto)), mi(sum(i["proj_2027"] for i in resto))])
    rows.append(["Total estimado (tipos C e D)", mi(pj["total_pago_2026"]), mi(pj["total_2027"])])
    tab = tabela(["Ação (tipo)", f"Pago em {ano}", f"Estimativa {prox}"], rows, [118 * mm, 32 * mm, 32 * mm], direita=(1, 2), negrito=[len(rows) - 1], retrato=True, finas=True)
    nota = Paragraph(f"<b>Estimativa, e não dado oficial.</b> A PLOA {prox} não informa município. A dotação proposta para cada ação foi distribuída pelo peso que este município teve na ação em {ano}. "
                     f"Só entram os tipos C e D; o saldo a liberar dos convênios e auxílios (A e B) está no resumo acima, e o investimento inferido (E) não é projetado. Critério e limites na página de notas.", ST["nota"])
    return [Spacer(1, 4 * mm), KeepTogether([Paragraph(f"Estimativa para {prox}, pela distribuição de {ano}", ST["subtit"]), tab, nota])]


def secao_municipio(m, est, com_link):
    """Faixa com o nome do município, detalhamento por instrumento numa só tabela (tipos A a F, convênios primeiro) e, no fim, o resumo por tipo."""
    ano = est["ano"]
    canais, itens, ibge = m["canais"], m["detalhe"], m["ibge"]
    presentes = tipos_presentes(canais)
    azul = colors.HexColor("#1F3A5F")
    links = (f'<link href="#indice" color="#FFFFFF"><u>índice</u></link> · <link href="#ranking" color="#FFFFFF"><u>consolidado</u></link> · <link href="#notas_municipios" color="#FFFFFF"><u>notas</u></link>'
             if com_link else "")
    ctx = CONTEXTO.get(ibge)
    linha_ctx = (f"R$ {ctx[0]:,.0f}".replace(",", ".") + f" por habitante ({ctx[1]}º entre {ctx[3]} municípios)" + (f" · {ctx[2]:.1f}% da receita corrente líquida".replace(".", ",") if ctx[2] is not None else "")) if ctx else ""
    banda = Table([[[Paragraph(f'<a name="m_{ibge}"/>{esc(m["nome"])}', ST["banda"]), Paragraph(f"{esc(m['micro'])} · posição em {data_br(est)} · valores em R$ milhões", ST["bandas"]),
                     Paragraph(f"Pago em {ano}, tipos A a F: {linha_ctx}", ST["bandas"]) if linha_ctx else Spacer(1, 0)],
                    Paragraph(links, ST["bandal"])]], colWidths=[122 * mm, 60 * mm])
    banda.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), azul), ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                               ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("VALIGN", (0, 0), (0, 0), "MIDDLE"), ("VALIGN", (1, 0), (1, 0), "TOP")]))
    banda.spaceBefore = 9 * mm                                # quando o município começa no meio da página
    h = [Ancora(f"m_{ibge}", m["nome"], 1 if com_link else 0), banda]
    dest = destaque_municipio(m, ano)
    if dest is not None:
        h += [Spacer(1, 2 * mm), dest]
    h.append(Paragraph("Detalhamento por instrumento", ST["subtit"]))

    # detalhamento: uma tabela só, com os tipos na ordem A a F
    apos = {k: libera_apos(itens, (k,), ano) for k in ("conv", "aux")}
    rows, grupos, spans = [], [], []
    for k in presentes:
        c = canais[k]
        grupos.append(len(rows))
        spans.append((len(rows), 0, 2))
        rot_ = Paragraph(f"<b>{esc(rot(k) + (f' ({c['qtd']} {'vigente' if c['qtd'] == 1 else 'vigentes'})' if c['qtd'] else ''))}</b>  "
                         f"<font size=\"6.8\" color=\"#555555\">Fonte: {esc(FONTE_TIPO[k][0])}</font>", ST["celp"])
        rows.append([rot_, "", "", "" if c["pactuado"] is None else mi(c["pactuado"]), mi(c["pago"]), mi(c["a_liberar"])])
        for i in _ordenados(itens, k):
            if k in ("conv", "aux"):
                sem_saldo = i.get("a_liberar") is None
                libera = "" if (sem_saldo and i.get("situacao") == "Vigência encerrada") else ("n/d" if sem_saldo else mi(i["a_liberar"]))
                rows.append([_desc_item(i, "Concedente:"), dt(i.get("inicio")), dt(i.get("fim")), "" if i.get("pactuado") is None else mi(i["pactuado"]), mi(i["pago"]), libera])
            else:
                spans.append((len(rows), 0, 3))               # sem início, fim e pactuado: a descrição usa a largura das quatro primeiras colunas
                rows.append([_desc_item(i, "Pago por:"), "", "", "", mi(i["pago"]), "n/d" if i.get("a_liberar") is None else mi(i["a_liberar"])])
    cab = ["Instrumento ou iniciativa", "Início", "Fim", "Pactuado", f"Pago em {ano}", "A liberar"]
    h.append(tabela(cab, rows, [88 * mm, 16 * mm, 16 * mm, 20 * mm, 22 * mm, 20 * mm], direita=(3, 4, 5), grupos=grupos, spans=spans, retrato=True, finas=True))

    # resumo no fim
    def lin(k):
        c = canais[k]
        return [rot(k), "" if c["qtd"] is None else str(c["qtd"]), "" if c["pactuado"] is None else mi(c["pactuado"]), mi(c["pago"]), mi(c["a_liberar"]), mi(apos[k]) if k in apos else ""]
    linhas = [lin(k) for k in presentes]
    neg = [len(linhas)]
    linhas.append(["Total do levantamento (A a F)", "", "", mi(total_disc(m, "pago")), mi(total_disc(m, "a_liberar")), mi(sum(apos.values()))])
    resumo = tabela(["Tipo de instrumento", "Qtd", "Pactuado", f"Pago em {ano}", "A liberar", f"Dos quais com vigência após {ano}"], linhas,
                    [72 * mm, 11 * mm, 21 * mm, 21 * mm, 21 * mm, 36 * mm], direita=(1, 2, 3, 4, 5), negrito=neg, retrato=True, finas=True)
    vence = sum((i.get("a_liberar") or 0) for i in itens if i["tipo"] in ("conv", "aux") and i.get("situacao") in ("Vigente", "A iniciar") and i.get("fim") and int(i["fim"][:4]) <= ano)
    aviso = [Paragraph(f"<b>Atenção:</b> {mi(vence)} milhões do saldo a liberar estão em instrumentos que vencem ainda em {ano}. Sem aditivo de prazo, esse saldo tende a não ser pago.", ST["nota"])] if vence >= 50000 else []
    h += [Spacer(1, 4 * mm), KeepTogether([Paragraph(f"Resumo de {esc(m['nome'])}", ST["subtit"]), resumo] + aviso)]
    h += estimativa_2027(m, est)
    return h


# ---------------------------------------------------------------- notas sobre as páginas dos municípios (nota única, no fim)
def notas_municipios(est, com_link=True):
    """As notas que valem para todas as páginas de município, reunidas numa página só; cada município aponta para ela."""
    ano = est["ano"]
    tipos = "As letras A a F identificam os tipos de instrumento, e o que é cada tipo está explicado nas observações 1 a 6 da Tabela 1." if com_link else \
        "As letras A a F identificam os tipos de instrumento, explicados nas notas ao final deste arquivo."
    itens = [
        ("Valor relevante.", f"Para o detalhamento não ficar poluído, o documento só mostra uma linha por si quando o valor é relevante, e a soma nunca muda: o que é reunido ou omitido continua nos totais. Os limites são estes. "
         "Em cada município e em cada tipo de C a F, os itens com menos de R$ 100 mil (pago mais a pagar) são reunidos numa só linha, \"Outros\", que cita os quatro maiores; um item pequeno sozinho continua aparecendo. "
         "Dentro do investimento localizado pelo orçamento (tipo D), pagamentos de uma iniciativa abaixo de R$ 10 mil no ano não aparecem isolados e entram na linha da ação. "
         "Convênios e auxílios vigentes ou a iniciar sempre aparecem, mesmo sem pagamento no ano, e os que já terminaram sem nenhum valor são omitidos. "
         "Valores positivos abaixo de R$ 5 mil aparecem como menos de 0,01, para não virarem zero. O aviso Atenção sobre saldo que vence no ano só aparece a partir de R$ 50 mil. "
         "Na Tabela 3, a variação só é calculada quando a dotação de 2026 passa de R$ 1 milhão, e a tabela traz as seis ações de repasse e as oito de investimento que mais pagaram. "
         "A descrição vem do e-Docs para os processos de pagamento acima de R$ 150 mil no ano. Não há corte por valor nos totais: nada que entrou no levantamento deixa de somar."),
        ("Estimativa para 2027.", f"A PLOA 2027 não informa o município; por isso o valor de cada município é uma estimativa, e não um dado oficial. Para cada ação, identificada pela unidade orçamentária e pelo código, "
         f"calculou-se o peso do município no total pago na ação em {ano}, e esse peso foi aplicado à dotação proposta para {ano + 1}. A soma dos municípios em uma ação nunca passa da dotação proposta para ela, e ação sem dotação em {ano + 1} "
         f"aparece como \"sem proposta\". Valem só os tipos C (repasses sem convênio discricionários) e D (investimento localizado pelo orçamento), em que o pagamento traz a unidade e a ação. Os convênios e auxílios (A e B) não são projetados, "
         f"porque a liberação depende do cronograma de cada instrumento, e o que já está pactuado aparece em A liberar; o investimento inferido (E) também não, porque não tem ação vinculada ao município. "
         f"Limites: a estimativa supõe que a distribuição entre municípios se repete, o que falha para obras concluídas ou iniciadas, e usa a dotação proposta, que é inicial e costuma crescer com créditos adicionais ao longo do ano. "
         f"A tabela mostra as seis ações de maior valor, e o resto vai em uma linha; páginas com menos de R$ 100 mil no total não trazem a tabela."),
        ("Faixa do município.", f"Abaixo do nome aparece o total pago em {ano} nos tipos A a F por habitante, a posição do município entre os 78 (1º é o maior valor por habitante) e o peso desse total na receita corrente líquida, que vem do TCE-ES e cobre os 12 meses até outubro de {ano}. "
         "A população é a média de 2019 a 2026 do IBGE. Quando a página traz o aviso Atenção, parte do saldo a liberar está em instrumentos que vencem no próprio ano."),
        ("Destaque.", "Quando um item sozinho, ou um conjunto de itens do mesmo objeto, concentra pelo menos 35% do total pago do município nos tipos A a F e passa de R$ 30 milhões, a página traz, logo abaixo do nome, um parágrafo de destaque que identifica o objeto, o valor e o efeito sobre a posição por habitante. "
         "É o caso de Aracruz, onde a desapropriação de áreas para um empreendimento industrial pesa mais da metade do total. O destaque não altera nenhum valor."),
        ("Tipos.", tipos + " O convênio vem primeiro, e os tipos aparecem sempre na mesma ordem. Dentro de cada tipo, as linhas vão do maior para o menor valor."),
        ("Convênios e auxílios (A e B).", "São os únicos com instrumento formal. Por isso só eles têm Início, Fim e Pactuado: o período de vigência, com aditivos de prazo, no formato dd/mm/aa, e o valor original mais aditivos de valor. "
         "Abaixo do título aparece o concedente, o órgão do Estado que firmou o instrumento. Nos demais tipos essas colunas não existem, e a descrição ocupa o espaço delas."),
        ("Demais tipos (C a F).", "Abaixo de cada título aparecem o órgão ou fundo do Estado que paga (Pago por), a empresa ou entidade, o contrato e os processos do e-Docs, o sistema de processos do Estado, "
         "até quatro, para consulta. Quando o mesmo contratado atende mais de uma obra e o texto não diz qual é a do município, a linha mostra o contratado e os contratos. "
         "Pagamentos de valor pequeno foram reunidos numa linha, e desapropriações e indenizações a pessoas físicas aparecem juntas, sem o nome do proprietário. Os tipos D a F são localizados no município pelo orçamento ou pelo contrato e não são repasses ao município."),
        ("Pago, a liberar e vigência.", f"Pago é o valor pago em {ano}, com restos a pagar de anos anteriores pagos no ano. A liberar, nos tipos A e B, é o saldo do pactuado ainda não pago, que pode ser pago também nos anos seguintes, até o fim da vigência; "
         f"nos demais tipos, é o valor já empenhado em {ano} e ainda não pago. Dos quais com vigência após {ano}: parte do saldo de A e B em instrumentos que terminam depois de {ano}, uma aproximação."),
        ("Abreviações e expressões.", "n/d: sem informação, por exemplo instrumento anterior a 2021 sem pagamento nos dados abertos, saldo não rastreável ou, no tipo E, sem valor a liberar. "
         "<0,01: valor positivo abaixo de R$ 5 mil. Os valores estão em R$ milhões, arredondados em duas casas, e a soma das parcelas pode diferir do total por arredondamento."),
        ("Órgãos.", SIGLAS_TXT),
        ("Fonte.", FONTE_GERAL + " A fonte de cada tipo de instrumento aparece na Tabela 1 e na faixa cinza de cada grupo."),
    ]
    h = [Paragraph("Notas sobre as páginas dos municípios", ST["obsh"])]
    for n, (r_, t_) in enumerate(itens, 1):
        h.append(Paragraph(f"<b>{n}. {r_}</b> {esc(t_)}", ST["obsp"]))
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
        ("Escopo.", "Integram o levantamento, nos tipos A a F: (i) os instrumentos de transferência celebrados com entes municipais, a saber, convênios, acordos, ajustes, auxílios e subvenções; (ii) os repasses a município sem instrumento formal, "
         "classificados como discricionários; e (iii) as despesas do Estado localizadas no território do município, a saber, investimentos diretos e contratos de parceria público-privada. O apoio a entidades privadas, embora seja informação útil, não é recurso para a prefeitura e ficou de fora. "
         "Os repasses obrigatórios, feitos por força de lei, de critério legal ou de contrato, e as demais despesas do orçamento estadual não compõem o total; a Tabela 1 explica o que ficou de fora e por quê."),
        ("Fontes e coleta.", "Os dados são públicos e foram obtidos do Portal de Dados Abertos do Governo do Estado do Espírito Santo: cadastro de convênios do SIGEFES, com aditivos e pagamentos por instrumento; execução da despesa; orçamento da despesa de "
         f"{ano}; e contratos e empenhos do SIGA. O SIGA registra contratos de aquisição, não transferências a municípios; é usado apenas para identificar o objeto das obras. A coleta é reprodutível por rotina própria, e o total apurado é conciliado com o orçamento estadual pago."),
        ("Atribuição ao município.", "Instrumentos e repasses: o cadastro não informa o município do convenente, de modo que foi considerado municipal aquele cujo pagamento o Estado classificou nas modalidades de aplicação 40, 41 ou 42 do orçamento (transferências a municípios, fundo a fundo e execução delegada), ou cujo nome identifica ente da administração municipal; "
         "entidades privadas e consórcios intermunicipais foram excluídos. Despesas localizadas: ações do orçamento com município informado no localizador de gasto. "
         f"Localização inferida: as obras e as aquisições de imóveis que o orçamento não localiza em município foram atribuídas ao município citado, pelo nome inteiro, no objeto do contrato do SIGA a que o empenho se vincula ou, subsidiariamente, no histórico do pagamento. "
         f"Texto que cita mais de um município é registrado como intermunicipal, sem rateio; texto sem município ou com nome ambíguo permanece sem identificação. Em {ano}, {pct_atr} dessas obras e aquisições ({valor_txt(atr)} de {valor_txt(tot)}) foram atribuídos por esse critério, e {valor_txt(inf.get("intermunicipal") or 0)} foram registrados como intermunicipais. Equipamentos, bens para distribuição e serviços não foram inferidos. "
         "A atribuição é estimativa e está marcada como inferida."),
        ("Definições.", "Pactuado é o valor original do instrumento mais os aditivos de valor, para instrumentos vigentes ou a iniciar. Pago inclui restos a pagar de exercícios anteriores pagos no ano. A liberar é o saldo do pactuado, nos convênios e auxílios; "
         "o valor empenhado e ainda não pago, nos repasses, nos investimentos, nas parcerias público-privadas e no apoio a entidades. Vigência é a efetiva, considerados os aditivos de prazo."),
        ("Obrigatório e discricionário.", "A classificação das ações de repasse, com a base legal de cada uma, está no Anexo A do arquivo de notas e anexos. O critério é o Estado não ter controle sobre o valor: cofinanciamento obrigatório, serviço contratado ou repasse por critério legal."),
        ("Limitações.", "Os pagamentos por instrumento só constam dos dados abertos de forma contínua a partir de 2021; instrumentos anteriores aparecem como n/d. O saldo é contratual e depende de cronograma, prestação de contas e empenho. "
         "A localização do orçamento indica onde a ação é executada, não o endereço do beneficiário. A PLOA do exercício seguinte não traz município e figura apenas no Anexo B do arquivo de notas e anexos."),
    ]
    if com_tipos:                                      # nos PDFs de um só município não há Tabela 1: as definições vão junto
        notas.insert(1, ("Tipos de instrumento.", " ".join(f"{LETRA[k]}. {DEF_TIPOS[k]}" for k in ORDEM_TIPOS_DISC)))
    for i, (rot_, txt) in enumerate(notas, 1):
        h.append(Paragraph(f"<b>{i}. {rot_}</b> {esc(txt)}", ST["obsp"]))
    return h


def anexo_classificacao(est):
    ano, ac = est["ano"], est["classificacao_acoes"]
    rows = [[a["unidade"], a["acao"], "Obrigatório (fora do total)" if a["natureza"] == "reg" else "Discricionário", mi(a["pago"]), a.get("base", "")] for a in ac]
    reg = sum(a["pago"] for a in ac if a["natureza"] == "reg")
    dis = sum(a["pago"] for a in ac if a["natureza"] != "reg")
    rows += [["Total obrigatório (fora do total)", "", "", mi(reg), ""], ["Total discricionário", "", "", mi(dis), ""]]
    tab = tabela(["Unidade", "Ação orçamentária", "Natureza", f"Pago em {ano} (R$ milhões)", "Base da classificação"], rows, [40 * mm, 66 * mm, 32 * mm, 24 * mm, 105 * mm],
                 direita=(3,), negrito=(len(rows) - 2, len(rows) - 1))
    return tabela_abnt("Classificação das ações de repasse sem convênio: obrigatórias ou discricionárias", tab,
                       "Portal de Dados Abertos do ES, Despesas (SIGEFES), modalidades 40, 41 e 42. Elaboração própria.",
                       ["Obrigatório: cofinanciamento obrigatório, serviço contratado ou repasse por critério legal, em que o Estado não decide o valor; fica fora do total do levantamento. Discricionário: o Estado decide o valor ou escolhe os projetos. A base de cada ação foi conferida em páginas oficiais do Governo do Estado em 02/12/2026 (leis e portarias citadas na última coluna), e a classificação foi validada na mesma data."])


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
    calcula_contexto(det)
    saida = args[0] if args and args[0] != so else os.path.join(RAIZ, "relatorios", "transferencias", est["gerado_em"])
    os.makedirs(saida, exist_ok=True)
    rodape = f"Transferências do Estado aos municípios do ES · posição em {data_br(est)} · fonte: Portal de Dados Abertos do ES (SIGEFES)"
    ordem = sorted(ms, key=lambda x: chave_alfabetica(x["nome"]))
    if not so:
        def historia(paginas):
            h = pagina_indice(est, ms, paginas)
            for i, r in enumerate(ordem):
                h += [PageBreak()] if i == 0 else [CondPageBreak(COMECO_MUNICIPIO)]
                if i == 0:
                    h.append(Ancora("municipios", "Municípios, em ordem alfabética", 0))
                h += secao_municipio(det[r["ibge"]], est, True)
            reinicia()                                         # a Tabela 1 e a Tabela 2 vêm depois dos municípios, mas levam os números 1 e 2
            h += [PageBreak(), Ancora("notas_municipios", "Notas sobre as páginas dos municípios", 0)] + notas_municipios(est)
            h += [PageBreak(), Ancora("visao", "Visão geral por tipo de instrumento", 0)] + pagina_visao_geral(est, det)
            h += [NextPageTemplate("P"), PageBreak(), Ancora("ranking", "Levantamento consolidado por município", 0)]
            h += pagina_ranking(est, ms)
            h += [PageBreak()] + pagina_mapa(est, ms)
            h += [NextPageTemplate("R"), PageBreak()] + pagina_radar(est)
            return h
        caminho = os.path.join(saida, "00-levantamento-transferencias.pdf")
        titulo_doc = "Levantamento das transferências do Estado aos municípios do ES"
        Ancora.PAGINAS.clear()
        doc_base(caminho, titulo_doc, rodape).build(historia({}))                   # 1ª passagem: descobre a página de cada parte
        paginas = dict(Ancora.PAGINAS)
        doc_base(caminho, titulo_doc, rodape).build(historia(paginas))              # 2ª passagem: o índice já leva os números de página
        reinicia()
        h_na = [NextPageTemplate("P"), Ancora("notas", "Notas metodológicas", 0)]
        h_na = observacoes(est) + [NextPageTemplate("P"), PageBreak(), Paragraph("Anexo A", ST["obsh"])] + anexo_classificacao(est) + [Paragraph("Anexo B", ST["obsh"])] + anexo_perspectivas(est)
        doc_base(os.path.join(saida, "00-notas-e-anexos.pdf"), "Notas metodológicas e anexos do levantamento", rodape).build(h_na)
        reinicia()
        doc_base(os.path.join(saida, "00-visao-geral.pdf"), "Visão geral por tipo de instrumento", rodape).build(pagina_visao_geral(est, det) + [PageBreak()] + observacoes(est))
    for r in ordem:
        if so and r["nome"] != so:
            continue
        m = det[r["ibge"]]
        reinicia()
        doc_base(os.path.join(saida, f"{slug(m['nome'])}.pdf"), f"Transferências do Estado a {m['nome']}",
                 f"{m['nome']} · posição em {data_br(est)} · fonte: Portal de Dados Abertos do ES (SIGEFES)").build(secao_municipio(m, est, False) + [PageBreak()] + notas_municipios(est, False) + observacoes(est, True))
    print("PDFs em", saida)


if __name__ == "__main__":
    main()
