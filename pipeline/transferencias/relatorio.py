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
        if isinstance(n, tuple):                                    # (rótulo, texto): nota com título próprio, mais fácil de entender que "Nota 2"
            fim.append(Paragraph(f"<b>{esc(n[0])}:</b> {n[1]}", ST[en]))
        else:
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


# ---------------------------------------------------------------- ordem e totais
def magnitude(c):
    return (c.get("pago") or 0) + (c.get("a_liberar") or 0)


def tipos_presentes(canais):
    """Tipos com valor ou instrumento no município, sempre na ordem fixa A a G."""
    return [k for k in ORDEM_TIPOS_DISC if magnitude(canais[k]) > 0 or (canais[k].get("qtd") or 0) > 0]


def total_disc(m, campo):
    return sum((m["canais"][k][campo] or 0) for k in ORDEM_TIPOS_DISC)


# ---------------------------------------------------------------- Tabela 1: visão geral
def pagina_visao_geral(est):
    ano = est["ano"]
    v = est["visao_geral"]
    por_tipo = {l["tipo"]: l for l in v["linhas"]}
    reg = por_tipo["reg"]
    linhas, neg = [], []

    def add(rot_, qtd=None, pact=None, pago=None, libera=None, mun=None, negrito=False):
        if negrito:
            neg.append(len(linhas))
        linhas.append([rot_, "" if qtd is None else str(qtd), "" if pact is None else brl(pact), "" if pago is None else brl(pago),
                       "" if libera is None else (libera if isinstance(libera, str) else brl(libera)), "" if mun is None else str(mun)])

    disc = [por_tipo[k] for k in ORDEM_TIPOS_DISC]
    add("Recursos discricionários, que compõem o total do levantamento", negrito=True)
    for k in ORDEM_TIPOS_DISC:
        l = por_tipo[k]
        add("   " + rot(k), l["qtd"], l["pactuado"], l["pago"], "n/d" if l["a_liberar"] is None else l["a_liberar"], l["municipios"])
    sub_pago, sub_lib = sum(l["pago"] for l in disc), sum((l["a_liberar"] or 0) for l in disc)
    add("Total do levantamento (A a G)", pago=sub_pago, libera=sub_lib, negrito=True)
    add("Repasses obrigatórios, mostrados à parte e fora do total", negrito=True)
    add("   " + rot("reg"), pago=reg["pago"], libera=reg["a_liberar"], mun=reg["municipios"])
    total, dentro = v["total_orcamento"], sub_pago + reg["pago"]
    fora_total = total - dentro
    add("Demais despesas do Estado, que não entraram no levantamento", pago=fora_total, negrito=True)
    add(f"Total pago pelo orçamento do Estado em {ano}", pago=total, negrito=True)
    larg = [74 * mm, 11 * mm, 26 * mm, 32 * mm, 26 * mm, 13 * mm]
    tab = tabela(["Tipo de instrumento", "Qtd", "Pactuado (R$)", f"Pago em {ano} (R$)", "A liberar (R$)", "Mun."], linhas, larg, direita=(1, 2, 3, 4, 5), negrito=neg, retrato=True, finas=True)
    h = [Paragraph("Transferências do Estado aos municípios capixabas", ST["titulo"]),
         Paragraph(f"Levantamento consolidado por tipo de instrumento · posição em {data_br(est)}", ST["sub"]), Spacer(1, 3 * mm)]
    fora = [f for f in v["fora"] if f["pago"]]
    curto = {"Aplicação direta de custeio": "custeio, pessoal e dívida do próprio Estado", "Investimentos diretos intermunicipais": "investimentos diretos que atendem a mais de um município",
             "Investimentos diretos sem município identificado": "investimentos diretos cujo texto não cita o município (equipamentos, bens, serviços e obras)",
             "Investimentos diretos que o orçamento não localiza": "investimentos diretos sem município no orçamento",
             "Entidades privadas: manutenção": "hospitais e outras entidades privadas contratadas para a saúde", "Entidades privadas sem município": "demais repasses a entidades privadas sem município definido",
             "Empresas privadas": "empresas privadas, sobretudo o subsídio ao transporte público", "Consórcios": "consórcios públicos", "Transferências à União": "transferências à União, a outros Estados e ao exterior",
             "Aplicação entre órgãos": "aplicação entre órgãos públicos e com recursos de outros entes", "Reservas": "reservas a definir"}

    def rotulo(nome):
        return next((c for k, c in curto.items() if nome.startswith(k)), nome)
    itens = "; ".join(f"{rotulo(f['nome'])}, {valor_txt(f['pago'])}" for f in sorted(fora, key=lambda f: -f["pago"]))
    h += tabela_abnt(f"Recursos do Estado destinados aos municípios em {ano}, por tipo de instrumento", tab, FONTE_GERAL, [
        ("Como ler", "Os tipos A a G são recursos que o Estado destina a um município por decisão própria; somados, formam o total do levantamento. O tipo H reúne repasses que o Estado faz por obrigação, "
         "como o cofinanciamento da saúde e da assistência social e o transporte escolar, e por isso aparece à parte. Qtd: instrumentos vigentes ou a iniciar. Pactuado: valor original mais aditivos, dos instrumentos vigentes. "
         "Pago: inclui restos a pagar de anos anteriores pagos no ano. A liberar: saldo do pactuado, nos tipos A e B; valor empenhado e ainda não pago, no tipo C; dotação ainda não empenhada, nos tipos D, F e G. "
         "Mun.: quantidade de municípios com valor no tipo."),
        ("O que não entrou no levantamento", f"Dos {valor_txt(total)} pagos pelo orçamento do Estado em {ano}, {valor_txt(fora_total)} ({100 * fora_total / total:.0f}%) ficaram de fora, por não serem recursos destinados a um município "
         f"determinado. São eles: {itens}. Entra aqui também a diferença de {valor_txt(v['diferenca_fontes'])} entre as bases de convênios e de despesas do Estado."),
        ("Tipo E", "Parte dos investimentos diretos não tem município no orçamento. Nesses casos, o município foi identificado pelo nome citado no objeto do contrato ou no histórico do pagamento. É uma estimativa e não tem valor a liberar (n/d)."),
        ("Conferência", "Cada linha é a soma dos 78 municípios, que aparecem nas tabelas seguintes. O total do levantamento mais o que ficou de fora fecha com o orçamento pago."),
        ("Fonte e metodologia", f"Portal de Dados Abertos do Governo do Estado do Espírito Santo, obtido em {data_br(est)}. Critérios de coleta e de atribuição ao município nas Notas metodológicas, ao final do documento.")], retrato=True)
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
    duplo = [("A. Convênio, acordo ou ajuste", 1, 3), ("B. Auxílio ou subvenção", 4, 6), ("C. Repasse sem convênio", 7, 7), ("D. Investimento direto", 8, 8),
             ("E. Invest. pelo contrato", 9, 9), ("F e G. Entidades e PPP", 10, 10), ("Total (A a G)", 11, 12), ("H. Obrigatórios", 13, 13)]
    tab = tabela(cab, linhas, larg, direita=tuple(range(1, 14)), negrito=(len(linhas) - 1,), duplo=duplo, finas=True, zebra=True)
    return tabela_abnt(f"Levantamento consolidado por município: valores pagos em {ano} e a liberar, por tipo de instrumento", tab, FONTE_GERAL, [
        ("Como usar", "Os municípios estão em ordem alfabética. Clique no nome para ir ao resumo e ao detalhamento do município. As letras A a H são as mesmas da Tabela 1 e das tabelas de cada município."),
        ("Como ler", "O total (A a G) soma os recursos discricionários. O tipo H, repasses obrigatórios por lei, critério legal ou contrato, fica fora do total. E: investimento direto cujo município foi identificado pelo contrato do SIGA (estimativa)."),
        ("Conferência", "A última linha, Estado, é igual à Tabela 1.")])


# ---------------------------------------------------------------- detalhamento de um município
def _desc_item(i):
    desc = esc(i["titulo"]) + (" †" if i.get("emenda") else "") + (" *" if i.get("a_confirmar") else "")
    if i.get("ref"):
        desc = f"<b>{esc(i['ref'])}</b> {desc}"
    partes = [origem(i["origem"]) if i.get("origem") else "", "vigência encerrada" if i.get("situacao") == "Vigência encerrada" else "", i.get("detalhe") or ""]
    sec = " · ".join(x for x in partes if x)
    return Paragraph(desc + (f'<br/><font size="7.1" color="#555555">{esc(sec)}</font>' if sec else ""), ST["celp"])


def _tabela_com_cauda(cab, rows, larg, grupos, direita):
    """Mantém as duas últimas linhas na mesma página das notas, para a nota não ficar sozinha."""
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
    _TAB[0] = 2 if com_link else 0            # no levantamento as tabelas 1 e 2 são as gerais; cada município começa na Tabela 3
    t_res = _TAB[0] + 1
    topo = Table([[Paragraph(f'<a name="m_{ibge}"/>{esc(m["nome"])}', ST["tituloc"]),
                   Paragraph(f'<link href="#ranking" color="{LINK}">voltar à lista de municípios</link>' if com_link else "", ST["voltar"])]], colWidths=[122 * mm, 60 * mm])
    topo.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    h = [Ancora(f"m_{ibge}", m["nome"], 1 if com_link else 0), topo, Paragraph(f"{esc(m['micro'])} · posição em {data_br(est)}", ST["sub"]), Spacer(1, 2 * mm)]
    presentes = tipos_presentes(canais)
    tem_reg = magnitude(canais["reg"]) > 0

    # Tabela 3: resumo
    def lin(k):
        c = canais[k]
        return [rot(k), "" if c["qtd"] is None else str(c["qtd"]), "" if c["pactuado"] is None else brl(c["pactuado"]), brl(c["pago"]), brl(c["a_liberar"])]
    linhas = [lin(k) for k in presentes]
    neg = [len(linhas)]
    linhas.append(["Total do levantamento (A a G)", "", "", brl(total_disc(m, "pago")), brl(total_disc(m, "a_liberar"))])
    if tem_reg:
        linhas.append(lin("reg"))
    tab = tabela(["Tipo de instrumento", "Qtd", "Pactuado (R$)", f"Pago em {ano} (R$)", "A liberar (R$)"], linhas, [78 * mm, 12 * mm, 30 * mm, 31 * mm, 31 * mm], direita=(1, 2, 3, 4),
                 negrito=neg, retrato=True, finas=True)
    h += tabela_abnt(f"Resumo dos recursos do Estado em {m['nome']}, por tipo de instrumento", tab, FONTE_GERAL, [
        ("Como ler", "Qtd e pactuado existem apenas para convênios e auxílios (A e B), que são instrumentos formais. As letras são as mesmas " + ("da Tabela 1 e " if com_link else "") + "das tabelas de detalhamento a seguir. Definições nas Notas metodológicas."),
        *([("Conferência", "Estes valores compõem a linha do município na Tabela 2, lista de municípios.")] if com_link else [])], retrato=True)
    h.append(Spacer(1, 9 * mm))

    # Tabela 4: convênios e auxílios (A e B), com as datas de vigência
    ab = [k for k in ("conv", "aux") if k in presentes]
    if ab:
        rows, grupos = [], []
        for k in ab:
            c = canais[k]
            grupos.append(len(rows))
            rows.append([rot(k) + (f" ({c['qtd']} {'vigente' if c['qtd'] == 1 else 'vigentes'})" if c["qtd"] else ""), "", "", "" if c["pactuado"] is None else brl(c["pactuado"]), brl(c["pago"]), brl(c["a_liberar"])])
            for i in _ordenados(itens, k):
                sem_saldo = i.get("a_liberar") is None
                libera = "" if (sem_saldo and i.get("situacao") == "Vigência encerrada") else ("n/d" if sem_saldo else brl(i["a_liberar"]))
                rows.append([_desc_item(i), dt(i.get("inicio")), dt(i.get("fim")), "" if i.get("pactuado") is None else brl(i["pactuado"]), brl(i["pago"]), libera])
        cab = ["Instrumento", "Início", "Fim", "Pactuado (R$)", f"Pago em {ano} (R$)", "A liberar (R$)"]
        larg = [58 * mm, 20 * mm, 20 * mm, 26 * mm, 29 * mm, 29 * mm]
        tab, resto = _tabela_com_cauda(cab, rows, larg, grupos, (3, 4, 5))
        h += tabela_abnt(f"Detalhamento por instrumento em {m['nome']}: convênios, acordos, ajustes e auxílios (A e B), do maior para o menor valor", tab, FONTE_GERAL, [
            ("Como ler", "Início e Fim: período de vigência do instrumento, considerados os aditivos de prazo. Linhas com fundo cinza: subtotal do tipo, igual ao da Tabela " + str(t_res) + ". † emenda parlamentar estadual. "
             "n/d: instrumento celebrado antes de 2021, sem pagamento nos dados abertos, ou saldo não rastreável.")], resto=resto, retrato=True)
        h.append(Spacer(1, 6 * mm))

    # Tabela 5: demais recursos (C a G) e repasses obrigatórios (H)
    demais = [k for k in presentes if k not in ("conv", "aux")] + (["reg"] if tem_reg else [])
    if demais:
        rows, grupos = [], []
        for k in demais:
            c = canais[k]
            grupos.append(len(rows))
            rows.append([rot(k), brl(c["pago"]), brl(c["a_liberar"])])
            for i in _ordenados(itens, k):
                rows.append([_desc_item(i), brl(i["pago"]), "n/d" if i.get("a_liberar") is None else brl(i["a_liberar"])])
        cab = ["Iniciativa ou ação orçamentária", f"Pago em {ano} (R$)", "A liberar (R$)"]
        tab, resto = _tabela_com_cauda(cab, rows, [118 * mm, 32 * mm, 32 * mm], grupos, (1, 2))
        nota_ref = ("Como ler", "Linhas com fundo cinza: subtotal do tipo, igual ao da Tabela " + str(t_res) + ". Em cada linha, abaixo do título, aparecem o órgão do Estado, a empresa ou entidade, o contrato e os processos do e-Docs "
                    "(sistema de processos do Estado) para consulta. Os pagamentos de valor pequeno foram reunidos, e a soma das linhas não muda. "
                    "* tipo ainda a confirmar (Anexo A). n/d: sem valor a liberar associado. "
                    "Os tipos D a G são localizados no município pelo orçamento ou pelo contrato e não são repasses ao município. "
                    "DER-ES: Departamento de Edificações e de Rodovias; SEDURB: Saneamento, Habitação e Desenvolvimento Urbano; SEAG: Agricultura; SESPORT: Esportes e Lazer.")
        h += tabela_abnt(f"Detalhamento por instrumento em {m['nome']}: demais recursos (C a G) e repasses obrigatórios (H), do maior para o menor valor", tab, FONTE_GERAL, [nota_ref], resto=resto, retrato=True)
    return h


# ---------------------------------------------------------------- observações e anexos
def observacoes(est):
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
         "Os repasses obrigatórios (tipo H), feitos por força de lei, de critério legal ou de contrato, são apresentados à parte e não compõem o total. As demais despesas do orçamento estadual ficaram de fora do levantamento e são discriminadas na Tabela 1."),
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
    ordem = sorted(ms, key=lambda x: chave_alfabetica(x["nome"]))
    if not so:
        reinicia()
        doc = doc_base(os.path.join(saida, "00-levantamento-transferencias.pdf"), "Transferências do Estado aos municípios do ES: levantamento", rodape)
        h = pagina_visao_geral(est)
        h += [NextPageTemplate("P"), PageBreak(), Ancora("ranking", "Levantamento consolidado por município", 0)]
        h += pagina_ranking(est, ms)
        for i, r in enumerate(ordem):
            h += [NextPageTemplate("R"), PageBreak()] if i == 0 else [PageBreak()]
            if i == 0:
                h.append(Ancora("municipios", "Municípios, em ordem alfabética", 0))
            h += secao_municipio(det[r["ibge"]], est, True)
        h += [PageBreak(), Ancora("observacoes", "Notas metodológicas", 0)] + observacoes(est)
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
