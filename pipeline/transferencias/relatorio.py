#!/usr/bin/env python3
"""Gera os PDFs do diagnóstico de transferências do Estado aos municípios (um por município e um consolidado),
a partir de data/transferencias/ (ver montar.py). Requer reportlab.

Uso: python3 pipeline/transferencias/relatorio.py [saida] [--so NOME_DO_MUNICIPIO]
Padrão de saída: relatorios/transferencias/<AAAA-MM-DD>/
"""
import json
import os
import re
import sys
import unicodedata

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Frame, KeepTogether, PageBreak, PageTemplate, Paragraph, Spacer, Table,
                                TableStyle)

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DADOS = os.path.join(RAIZ, "data", "transferencias")

# ---------------------------------------------------------------- fontes e cores
FONTE, NEGRITO = "Helvetica", "Helvetica-Bold"
for reg, neg in (("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
                 ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")):
    if os.path.exists(reg) and os.path.exists(neg):
        pdfmetrics.registerFont(TTFont("Corpo", reg))
        pdfmetrics.registerFont(TTFont("CorpoB", neg))
        pdfmetrics.registerFontFamily("Corpo", normal="Corpo", bold="CorpoB")
        FONTE, NEGRITO = "Corpo", "CorpoB"
        break

AZUL = colors.HexColor("#1F3A5F")
AZUL_CLARO = colors.HexColor("#DCE6F2")
VERDE = colors.HexColor("#3E7C59")
AMBAR = colors.HexColor("#B7791F")
CINZA = colors.HexColor("#5B6470")
CINZA_CLARO = colors.HexColor("#F2F4F7")
LINHA = colors.HexColor("#D5DAE1")

ST = {
    "titulo": ParagraphStyle("titulo", fontName=NEGRITO, fontSize=20, leading=24, textColor=AZUL),
    "sub": ParagraphStyle("sub", fontName=FONTE, fontSize=10.5, leading=14, textColor=CINZA),
    "h2": ParagraphStyle("h2", fontName=NEGRITO, fontSize=13, leading=17, textColor=AZUL, spaceBefore=10, spaceAfter=4),
    "p": ParagraphStyle("p", fontName=FONTE, fontSize=9.6, leading=13.6, spaceAfter=5, alignment=TA_LEFT),
    "nota": ParagraphStyle("nota", fontName=FONTE, fontSize=8, leading=11, textColor=CINZA, spaceAfter=3),
    "cel": ParagraphStyle("cel", fontName=FONTE, fontSize=7.4, leading=9.2),
    "celb": ParagraphStyle("celb", fontName=NEGRITO, fontSize=7.4, leading=9.2),
    "celd": ParagraphStyle("celd", fontName=FONTE, fontSize=7.4, leading=9.2, alignment=TA_RIGHT),
    "cab": ParagraphStyle("cab", fontName=NEGRITO, fontSize=7.4, leading=9, textColor=colors.black),
    "cabd": ParagraphStyle("cabd", fontName=NEGRITO, fontSize=7.4, leading=9, textColor=colors.black, alignment=TA_RIGHT),
    "abnt_t": ParagraphStyle("abnt_t", fontName=FONTE, fontSize=9, leading=12, spaceBefore=6, spaceAfter=3),
    "abnt_n": ParagraphStyle("abnt_n", fontName=FONTE, fontSize=7.6, leading=10, spaceBefore=0, spaceAfter=1.5),
    "kv": ParagraphStyle("kv", fontName=NEGRITO, fontSize=17, leading=20, textColor=AZUL),
    "kl": ParagraphStyle("kl", fontName=FONTE, fontSize=8, leading=10, textColor=CINZA),
}


# ---------------------------------------------------------------- formatação pt-BR
def brl(v, casas=0):
    if v is None:
        return "–"
    s = f"{abs(v):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("−" if v < 0 else "") + s


def reais(v):
    return "–" if v is None else "R$ " + brl(v)


def mi(v):
    """Valor em bilhões, milhões ou mil, para o texto corrido (singular até 1,99: R$ 1,7 milhão)."""
    if v is None:
        return "sem informação"
    a = abs(v)
    if a >= 1e9:
        return f"R$ {brl(v / 1e9, 2)} " + ("bilhão" if a < 2e9 else "bilhões")
    if a >= 1e6:
        return f"R$ {brl(v / 1e6, 1)} " + ("milhão" if a < 2e6 else "milhões")
    if a >= 1e3:
        return f"R$ {brl(v / 1e3, 0)} mil"
    return f"R$ {brl(v)}"


def dt(s):
    return "–" if not s else f"{s[8:10]}/{s[5:7]}/{s[:4]}"


def pct(a, b):
    return "–" if not b else f"{brl(100 * a / b, 0)}%"


def esc(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def plural(n, um, varios):
    return f"{n} {um if n == 1 else varios}"


def slug(nome):
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()).strip("-")


# ---------------------------------------------------------------- blocos
def cartao(valor, rotulo, cor=AZUL):
    t = Table([[Paragraph(valor, ParagraphStyle("kv2", parent=ST["kv"], textColor=cor))], [Paragraph(rotulo, ST["kl"])]], colWidths=[62 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CINZA_CLARO), ("LINEABOVE", (0, 0), (-1, 0), 2.2, cor),
                           ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (0, 0), 6), ("BOTTOMPADDING", (0, -1), (-1, -1), 6)]))
    return t


def faixa_cartoes(itens):
    t = Table([[cartao(*i) for i in itens]], colWidths=[66 * mm] * len(itens))
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 4 * mm)]))
    return t


def barras(linhas, largura=250 * mm, titulo_col="Concedente"):
    """Barras horizontais empilhadas: pago (azul) e saldo a liberar (âmbar) por concedente."""
    if not linhas:
        return None
    alt = 11
    n = len(linhas)
    d = Drawing(largura, n * (alt + 5) + 22)
    maximo = max(l["pactuado"] or 0 for l in linhas) or 1
    x0, w = 118 * mm, largura - 118 * mm - 70 * mm
    d.add(String(0, n * (alt + 5) + 10, titulo_col + " (pactuado em instrumentos vigentes)", fontName=NEGRITO, fontSize=7.4, fillColor=CINZA))
    d.add(Rect(x0, n * (alt + 5) + 9, 7, 7, fillColor=AZUL, strokeColor=None))
    d.add(String(x0 + 10, n * (alt + 5) + 10, "já pago", fontName=FONTE, fontSize=7.4, fillColor=CINZA))
    d.add(Rect(x0 + 50, n * (alt + 5) + 9, 7, 7, fillColor=AMBAR, strokeColor=None))
    d.add(String(x0 + 60, n * (alt + 5) + 10, "saldo a liberar", fontName=FONTE, fontSize=7.4, fillColor=CINZA))
    for i, l in enumerate(linhas):
        y = (n - 1 - i) * (alt + 5)
        pactuado = l["pactuado"] or 0
        saldo = min(l["saldo"] or 0, pactuado)
        pago = max(pactuado - saldo, 0)
        d.add(String(0, y + 3, l["concedente"][:74], fontName=FONTE, fontSize=7.4, fillColor=colors.black))
        wp, ws = w * pago / maximo, w * saldo / maximo
        d.add(Rect(x0, y, max(wp, 0.01), alt, fillColor=AZUL, strokeColor=None))
        d.add(Rect(x0 + wp, y, max(ws, 0.01), alt, fillColor=AMBAR, strokeColor=None))
        d.add(String(x0 + wp + ws + 4, y + 3, f"{mi(pactuado)}  (saldo {mi(saldo)})", fontName=FONTE, fontSize=7.4, fillColor=CINZA))
    return d


def tabela(cabecalho, linhas, larguras, direita=(), rodape=None, zebra=False, destaque=()):
    """Tabela no padrão ABNT/IBGE: sem fios verticais nem fundo; fio grosso no topo e no fim e fio fino sob o cabeçalho.
    `destaque` põe em negrito as linhas indicadas (índice da linha de dados)."""
    def cel(x, i, negrito=False):
        if isinstance(x, Paragraph):
            return x
        txt = f"<b>{esc(x)}</b>" if negrito else esc(x)
        return Paragraph(txt, ST["celd"] if i in direita else ST["cel"])

    dados = [[Paragraph(esc(h), ST["cabd"] if i in direita else ST["cab"]) for i, h in enumerate(cabecalho)]]
    for k, l in enumerate(linhas):
        dados.append([cel(x, i, k in destaque) for i, x in enumerate(l)])
    if rodape:
        dados.append([Paragraph(esc(x), ParagraphStyle("rb", parent=ST["celd"] if i in direita else ST["cel"], fontName=NEGRITO)) for i, x in enumerate(rodape)])
    t = Table(dados, colWidths=larguras, repeatRows=1)
    est = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEABOVE", (0, 0), (-1, 0), 1.0, colors.black), ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black),
           ("LINEBELOW", (0, -1), (-1, -1), 1.0, colors.black),
           ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 2.2),
           ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2)]
    if rodape:
        est.append(("LINEABOVE", (0, -1), (-1, -1), 0.5, colors.black))
    t.setStyle(TableStyle(est))
    return t


_TAB = [0]


def reinicia_tabelas():
    _TAB[0] = 0


def tabela_abnt(titulo, tab, fonte, notas=(), junto=True, antes=()):
    """Título numerado acima, tabela, e fonte e notas abaixo (ABNT NBR 14724 e normas de apresentação tabular do IBGE)."""
    _TAB[0] += 1
    cab = Paragraph(f"<b>Tabela {_TAB[0]}</b> – {esc(titulo)}", ST["abnt_t"])
    # tabela curta: título, tabela e fonte ficam juntos na página; tabela longa (junto=False) pode quebrar, repetindo o cabeçalho
    out = [KeepTogether([*antes, cab, tab])] if junto else [*antes, cab, tab]
    out += [Spacer(1, 1.5 * mm), Paragraph(f"<b>Fonte:</b> {fonte}", ST["abnt_n"])]
    for i, n in enumerate(notas):
        rot = "Nota" if len(notas) == 1 else f"Nota {i + 1}"
        out.append(Paragraph(f"<b>{rot}:</b> {n}", ST["abnt_n"]))
    out.append(Spacer(1, 2 * mm))
    return out


FONTE_A = "Portal de Dados Abertos do ES, Convênios do Estado (SIGEFES): cadastro, aditivos e execução por convênio. Elaboração própria."
FONTE_B = "Portal de Dados Abertos do ES, Despesas: execução orçamentária e financeira (SIGEFES), modalidades 40, 41 e 42. Elaboração própria."
FONTE_C = "Portal de Dados Abertos do ES, Receitas dos municípios capixabas (TCE-ES, CidadES; dado declaratório) e Índice de Vulnerabilidade Fiscal (TCE-ES). Elaboração própria."


ORDEM = {"Vigente": 0, "A iniciar": 1, "Vigência encerrada": 2}


def doc_base(caminho, titulo, rodape_txt):
    pag = landscape(A4)

    def rodape(canv, doc):
        canv.saveState()
        canv.setFont(FONTE, 7.4)
        canv.setFillColor(CINZA)
        canv.drawString(15 * mm, 8 * mm, rodape_txt)
        canv.drawRightString(pag[0] - 15 * mm, 8 * mm, f"Página {doc.page}")
        canv.setStrokeColor(LINHA)
        canv.line(15 * mm, 12 * mm, pag[0] - 15 * mm, 12 * mm)
        canv.restoreState()

    doc = BaseDocTemplate(caminho, pagesize=pag, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=13 * mm, bottomMargin=16 * mm,
                          title=titulo, author="Painel Fiscal ES")
    doc.addPageTemplates([PageTemplate(id="p", frames=[Frame(15 * mm, 16 * mm, pag[0] - 30 * mm, pag[1] - 29 * mm, id="f", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)], onPage=rodape)])
    return doc


# ---------------------------------------------------------------- relatório do município
def vencimento_proximo(m, est, dias=90):
    """Instrumentos vigentes que terminam em até `dias` com mais da metade do valor ainda por pagar."""
    from datetime import date, timedelta
    base = date.fromisoformat(est["gerado_em"])
    limite = base + timedelta(days=dias)
    achados = [i for i in m["instrumentos"] if i["situacao"] == "Vigente" and i["rastreavel"] and i["saldo"] and i["pactuado"]
               and date.fromisoformat(i["fim"]) <= limite and i["saldo"] > 0.5 * i["pactuado"]]
    return len(achados), sum(i["saldo"] for i in achados)


def texto_resumo(m, est):
    a, b, k = m["convenios"], m["regulares"], m["constitucionais"]
    ano, nome = est["ano"], m["nome"]
    base = f"{est['gerado_em'][8:]}/{est['gerado_em'][5:7]}/{ano}"
    ps = []
    if a["n_vigentes"] == 0:
        ps.append(f"{esc(nome)} não tem, na base do SIGEFES, instrumento de transferência (convênio, termo de fomento ou colaboração, auxílio ou subvenção) vigente ou a iniciar em {base}.")
    else:
        rastr = a["n_vigentes"] - a["n_vigentes_nao_rastreaveis"]
        ps.append(
            f"{esc(nome)} tem {plural(a['n_vigentes'], 'instrumento vigente ou a iniciar', 'instrumentos vigentes ou a iniciar')}, que somam {mi(a['pactuado_vigentes'])} pactuados "
            f"(valor original mais aditivos de valor). Desse total, {mi(a['pago_acum_vigentes'])} já foram pagos e <b>{mi(a['saldo_a_liberar'])} ainda dependem de liberação</b>"
            + (f", considerando os {rastr} instrumentos celebrados desde 2021, para os quais os pagamentos são rastreáveis nos dados abertos" if a["n_vigentes_nao_rastreaveis"] else "")
            + ".")
        if a["saldo_a_liberar"]:
            t = a["saldo_por_termino"]
            frase = (f"O saldo a liberar se distribui no tempo conforme o fim da vigência de cada instrumento: {mi(t['ate_' + str(ano)])} em instrumentos que terminam em {ano}, "
                     f"{mi(t[str(ano + 1)])} em {ano + 1}, {mi(t[str(ano + 2)])} em {ano + 2} e {mi(t['depois'])} depois disso. "
                     f"Como {pct(a['saldo_alem_do_exercicio'], a['saldo_a_liberar'])} do saldo ({mi(a['saldo_alem_do_exercicio'])}) está em instrumentos que ultrapassam {ano}, "
                     f"a liberação dependerá dos orçamentos de {ano + 1} em diante, já na próxima gestão estadual. ")
            n90, v90 = vencimento_proximo(m, est)
            if n90:
                frase += (f"Atenção a prazo: {plural(n90, 'instrumento termina', 'instrumentos terminam')} em até 90 dias com mais da metade do valor ainda por pagar ({mi(v90)}); "
                          "sem aditivo de prazo, esse saldo não será liberado. ")
            frase += (f"Do saldo, {mi(a['empenhado_a_pagar'])} já estão empenhados em {ano} e aguardam pagamento; o restante depende de empenhos futuros. " if a["empenhado_a_pagar"]
                      else "O saldo depende de empenhos futuros. ")
            frase += f"Foram celebrados {plural(a['n_novos_ano'], 'instrumento', 'instrumentos')} em {ano}, num total de {mi(a['pactuado_novos_ano'])}."
            ps.append(frase)
    if a["n_sem_vigencia"]:
        ps.append(
            f"Há ainda {plural(a['n_sem_vigencia'], 'instrumento', 'instrumentos')} com vigência encerrada e valor pactuado não pago, que somam {mi(a['saldo_sem_vigencia'])}. "
            "Esse valor não conta como saldo a liberar: ou foi executado por outra via, ou não será pago sem aditivo de prazo.")
    reg = (b["pago"] or 0) + (b["pago_rap"] or 0)
    loc = m.get("localizados") or {"pago_total": 0}
    pago_ano = (a["pago_ano"] or 0) + reg
    partes = []
    if a["pago_ano"]:
        partes.append(f"{mi(a['pago_ano'])} por meio de instrumentos formais")
    if reg:
        partes.append(f"{mi(reg)} em repasses sem instrumento no cadastro, entre eles os de fundo a fundo"
                      + (f" (valor que inclui {mi(b['pago_rap'])} de restos a pagar de exercícios anteriores)" if b["pago_rap"] else ""))
    if not partes:
        ps.append(f"Em {ano}, até a data da base, o Estado não registrou pagamentos a esse município nas modalidades de transferência a municípios, fundo a fundo ou execução delegada.")
    else:
        ref = (f"o equivalente a {pct(pago_ano, k['total'])} das transferências constitucionais do mesmo período (ICMS, IPVA, IPI e Fundo de Redução das Desigualdades), "
               f"que somaram {mi(k['total'])} de janeiro a {MESES[k['ate_mes'] - 1]}") if k["total"] else ""
        if len(partes) > 1:
            cauda = f". Isso soma {mi(pago_ano)}" + (f", {ref}." if ref else ".")
        else:
            cauda = (f", {ref}." if ref else ".")
        ps.append(f"Em {ano}, até a data da base, o Estado pagou ao município " + " e ".join(partes) + cauda)
    if loc.get("pago_total"):
        tt = loc["totais"]
        partes_d = []
        if "investimento" in tt:
            partes_d.append(f"{mi(tt['investimento']['pago'])} em investimentos diretos (obras e equipamentos)")
        if "ppp" in tt:
            partes_d.append(f"{mi(tt['ppp']['pago'])} em contrato de PPP")
        if "entidades" in tt:
            partes_d.append(f"{mi(tt['entidades']['pago'])} em apoio a entidades privadas")
        ps.append(f"Fora dos repasses, o orçamento estadual localiza em {esc(nome)} {mi(loc['pago_total'])} pagos em {ano}: " + ", ".join(partes_d) + ". "
                  "Esse bloco (D) soma o que o Estado executa ou apoia no território, mas não é repasse ao município, e é um piso: boa parte dos investimentos estaduais não vem localizada em cidade no orçamento.")
    return ps


MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def relatorio_municipio(m, est, caminho):
    ano = est["ano"]
    data_base = f"{est['gerado_em'][8:]}/{est['gerado_em'][5:7]}/{est['gerado_em'][:4]}"
    reinicia_tabelas()
    doc = doc_base(caminho, f"Transferências do Estado a {m['nome']}", f"Transferências do Estado ao município de {m['nome']} · posição em {data_base} · fonte: Portal de Dados Abertos do ES (SIGEFES)")
    a, b = m["convenios"], m["regulares"]
    h = []
    h.append(Paragraph(esc(m["nome"]), ST["titulo"]))
    h.append(Paragraph(f"Transferências do Estado ao município: instrumentos pactuados e repasses · posição em {data_base} · {esc(m['micro'])}", ST["sub"]))
    h.append(Spacer(1, 5 * mm))
    h.append(faixa_cartoes([
        (reais(a["pactuado_vigentes"]), f"pactuado em {plural(a['n_vigentes'], 'instrumento vigente ou a iniciar', 'instrumentos vigentes ou a iniciar')}", AZUL),
        (reais(a["pago_acum_vigentes"]), "já pago desses instrumentos", VERDE),
        (reais(a["saldo_a_liberar"]), "saldo a liberar (vigentes e a iniciar)", AMBAR),
        (reais((a["pago_ano"] or 0) + (b["pago"] or 0) + (b["pago_rap"] or 0)), f"pago em {ano} (instrumentos e repasses sem instrumento)", AZUL),
    ]))
    h.append(Spacer(1, 3 * mm))
    for p in texto_resumo(m, est):
        h.append(Paragraph(p, ST["p"]))
    if a["por_concedente"]:
        h.append(Spacer(1, 2 * mm))
        h.append(barras(a["por_concedente"][:7]))
    h.append(PageBreak())

    # --- A. instrumentos
    vig = [i for i in m["instrumentos"] if i["situacao"] in ("Vigente", "A iniciar")]
    vig.sort(key=lambda i: (-(i["saldo"] if i["saldo"] is not None else i["pactuado"] or 0)))
    h.append(Paragraph("A. Instrumentos vigentes ou a iniciar", ST["h2"]))
    if vig:
        linhas = []
        for i in vig:
            obj = esc(i["objeto"])
            num = esc(i["numero"]) + (" †" if i["emenda"] else "")
            vigtxt = f"{dt(i['inicio'])} a {dt(i['fim'])}" + (f"<br/><font color='#5B6470'>fim original {dt(i['fim_original'])}</font>" if i["fim_original"] else "") + (" (a iniciar)" if i["situacao"] == "A iniciar" else "")
            linhas.append([Paragraph(num, ST["cel"]), Paragraph(esc(i["concedente"]), ST["cel"]), Paragraph(obj, ST["cel"]), Paragraph(vigtxt, ST["cel"]),
                           brl(i["pactuado"]), brl(i["pago_acumulado"]) if i["rastreavel"] else "n/d", brl(i["pago_ano"]),
                           brl(i["saldo"]) if i["rastreavel"] else "n/d"])
        tot = ["", "", f"Total ({len(vig)})", "", brl(sum(i["pactuado"] or 0 for i in vig)), brl(sum(i["pago_acumulado"] or 0 for i in vig if i["rastreavel"])),
               brl(sum(i["pago_ano"] or 0 for i in vig)), brl(sum(i["saldo"] or 0 for i in vig if i["rastreavel"]))]
        tab = tabela(["Nº", "Concedente", "Objeto", "Vigência", "Pactuado (R$)", "Pago acum. (R$)", f"Pago {ano} (R$)", "Saldo (R$)"], linhas,
                     [22 * mm, 38 * mm, 80 * mm, 30 * mm, 23 * mm, 23 * mm, 21 * mm, 23 * mm], direita=(4, 5, 6, 7), rodape=tot)
        h.extend(tabela_abnt(f"Instrumentos de transferência vigentes ou a iniciar, por saldo a liberar: {m['nome']}", tab, FONTE_A, [
            "Vigência efetiva, com os aditivos de prazo; “fim original” aparece quando houve prorrogação. Pactuado é o valor original mais os aditivos de valor. "
            "n/d: o pago acumulado e o saldo só são calculados para instrumentos celebrados desde 2021, porque antes disso o pagamento não consta dos dados abertos.",
            "† Instrumento originado de emenda parlamentar estadual."], junto=False))
    else:
        h.append(Paragraph("Nenhum instrumento vigente ou a iniciar.", ST["p"]))

    enc = [i for i in m["instrumentos"] if i["situacao"] == "Vigência encerrada"]
    enc.sort(key=lambda i: -(i["pago_ano"] or 0))
    if enc:
        h.append(Spacer(1, 4 * mm))
        linhas = [[Paragraph(esc(i["numero"]) + (" †" if i["emenda"] else ""), ST["cel"]), Paragraph(esc(i["concedente"]), ST["cel"]), Paragraph(esc(i["objeto"]), ST["cel"]),
                   f"{dt(i['inicio'])} a {dt(i['fim'])}", brl(i["pactuado"]), brl(i["pago_ano"]), brl(i["saldo"]) if i["rastreavel"] else "n/d"] for i in enc[:40]]
        tab = tabela(["Nº", "Concedente", "Objeto", "Vigência", "Pactuado (R$)", f"Pago {ano} (R$)", "Saldo não pago (R$)"], linhas,
                     [22 * mm, 38 * mm, 88 * mm, 32 * mm, 24 * mm, 24 * mm, 26 * mm], direita=(4, 5, 6))
        notas = ["Instrumentos que já não estão vigentes, mas terminaram em " + str(ano) + " ou receberam pagamento nele (inclusive restos a pagar). "
                 "O saldo é o pactuado não pago e não conta como saldo a liberar."]
        if len(enc) > 40:
            notas.append(f"Mostrados os 40 de maior pagamento em {ano}; há {len(enc) - 40} outros.")
        h.extend(tabela_abnt(f"Instrumentos com vigência encerrada em {ano} ou com pagamento em {ano}: {m['nome']}", tab, FONTE_A, notas, junto=False))

    # --- B. repasses sem instrumento
    h.append(CondPageBreak(110 * mm))
    h.append(Paragraph(f"B. Repasses sem instrumento no cadastro ({ano})", ST["h2"]))
    if b["linhas"]:
        linhas = [[Paragraph(esc(l["ug"]), ST["cel"]), Paragraph(esc(l["acao"]), ST["cel"]), l["modalidade"], brl(l["empenhado"]), brl(l["pago"]), brl(l["pago_rap"]), brl(l["a_pagar"])] for l in b["linhas"]]
        tot = ["", "Total", "", brl(b["empenhado"]), brl(b["pago"]), brl(b["pago_rap"]), brl(b["a_pagar"])]
        tab = tabela(["Fundo ou unidade", "Ação orçamentária", "Modalidade", f"Empenhado {ano} (R$)", f"Pago {ano} (R$)", "Restos a pagar pagos (R$)", "Empenhado a pagar (R$)"], linhas,
                     [58 * mm, 76 * mm, 34 * mm, 24 * mm, 22 * mm, 24 * mm, 24 * mm], direita=(3, 4, 5, 6), rodape=tot)
        h.extend(tabela_abnt(f"Repasses sem instrumento no cadastro de convênios, por fundo e ação orçamentária: {m['nome']}, {ano}", tab, FONTE_B, [
            "Pagamentos classificados no orçamento como Transferências a Municípios, Fundo a Fundo ou Execução Delegada a Municípios (transporte escolar) e não ligados a convênio no SIGEFES. "
            "Os valores deste bloco não se somam aos do bloco A.",
            f"Empenhado a pagar é o valor empenhado em {ano} e ainda não pago. Restos a pagar pagos são pagamentos de {ano} de empenhos de exercícios anteriores.",
            "Algumas ações, como a contratualização de serviços de saúde complementar e o cofinanciamento do SAMU, remuneram serviços prestados; a coluna de ação permite separar o que se queira tratar como discricionário."]))
    else:
        h.append(Paragraph("Nenhum repasse dessa natureza em " + str(ano) + ".", ST["p"]))
    if b["cofinanciamento_suas_plano"]:
        pago_suas = sum((l["pago"] or 0) + (l["pago_rap"] or 0) for l in b["linhas"] if l["ug"] == "Fundo Estadual de Assistência Social" and l["acao"] in ("Proteção Social", "Benefícios Eventuais"))
        h.append(Spacer(1, 2 * mm))
        h.append(Paragraph(
            f"O plano de cofinanciamento estadual da assistência social (SETADES) prevê {mi(b['cofinanciamento_suas_plano'])} ao município em {ano}, repassados fundo a fundo em parcelas; "
            f"nas ações de proteção social e benefícios eventuais do Fundo Estadual de Assistência Social já foram pagos {mi(pago_suas)}.", ST["p"]))
    if b["pago_emendas_ano"]:
        h.append(Paragraph(f"Dos pagamentos de {ano} (blocos A e B), {mi(b['pago_emendas_ano'])} vieram de empenhos identificados como emenda parlamentar estadual.", ST["p"]))

    # --- C. visão do município
    c_ = bloco_tce(m, est)
    if c_:
        h.append(Spacer(1, 4 * mm))
        h.extend(c_)

    # --- D. gasto do Estado localizado no município
    h.extend(bloco_localizados(m, est))

    # --- notas
    h.append(Spacer(1, 4 * mm))
    h.append(KeepTogether([Paragraph("Notas metodológicas", ST["h2"])] + [Paragraph(t, ST["nota"]) for t in NOTAS]))
    doc.build(h)


def bloco_tce(m, est):
    t = m.get("tce")
    if not t:
        return []
    ano, ate = est["ano"], MESES[t["ate_mes"] - 1]
    h = []
    linhas = [
        ["Convênios do Estado (corrente e capital)", brl(t["convenios"]), brl(t["convenios_ant"]), brl(t["convenios_prev"]), brl(t["convenios_nao_arrecadado"])],
        ["Outras transferências do Estado, inclusive repasses do SUS estadual", brl(t["outras"]), brl(t["outras_ant"]), "–", "–"],
        ["Participação na receita do Estado (ICMS, IPVA; só referência)", brl(t["participacao"]), "–", "–", "–"],
    ]
    tab = tabela(["Receita declarada", f"Arrecadado {ano} (R$)", f"Mesmo período de {ano - 1} (R$)", f"Previsão atualizada {ano} (R$)", "Previsto e não arrecadado (R$)"], linhas,
                 [100 * mm, 36 * mm, 36 * mm, 38 * mm, 38 * mm], direita=(1, 2, 3, 4))
    h += tabela_abnt(f"Receitas de transferências do Estado declaradas pelo município, janeiro a {ate} de {ano}: {m['nome']}", tab, FONTE_C, antes=[Paragraph(f"C. O que o município declarou ao TCE-ES (CidadES), janeiro a {ate} de {ano}", ST["h2"])], notas=[
        "Receitas declaradas pelo próprio município na prestação de contas mensal ao Tribunal de Contas (dado declaratório). É o outro lado dos blocos A e B: "
        "serve para conferir os pagamentos do Estado e para ver o que o município esperava receber. A previsão atualizada é a do ano inteiro."])
    b, a = m["regulares"], m["convenios"]
    pago_est_a = a["pago_ano"] or 0
    pago_est_b = (b["pago"] or 0) + (b["pago_rap"] or 0)
    txt = (f"O município registrou {mi(t['convenios'])} de convênios do Estado até {ate}, contra {mi(pago_est_a)} pagos pelo Estado em {ano} por instrumentos formais até a data da base; "
           f"em outras transferências, {mi(t['outras'])} contra {mi(pago_est_b)} nos repasses sem instrumento. As diferenças vêm do período (o município declara até {ate}), da data de contabilização e da classificação da receita.")
    if t["convenios_prev"] and t["convenios_nao_arrecadado"] > 0.2 * t["convenios_prev"]:
        txt += (f" O orçamento municipal de {ano} previa {mi(t['convenios_prev'])} em convênios do Estado e {mi(t['convenios_nao_arrecadado'])} não tinham sido arrecadados: "
                "é receita esperada que, não realizada neste exercício, tende a ser transferida para o seguinte.")
    h.append(Paragraph(txt, ST["p"]))
    if t.get("pago_estado_sobre_rcl") is not None:
        h.append(Paragraph(
            f"Os pagamentos do Estado em {ano} (blocos A e B) equivalem a {brl(100 * t['pago_estado_sobre_rcl'], 1)}% da receita corrente líquida do município, "
            f"que foi de {mi(t['rcl'])} nos 12 meses até {t['rcl_ate'][5:]}/{t['rcl_ate'][:4]} (série do Índice de Vulnerabilidade Fiscal do TCE-ES).", ST["p"]))
    if m.get("dotacao_nao_empenhada"):
        h.append(Paragraph(f"Do orçamento estadual de {ano}, há ainda {mi(m['dotacao_nao_empenhada'])} de dotação localizada neste município, nas modalidades de transferência a municípios, fundo a fundo e execução delegada, sem empenho até a data da base.", ST["p"]))
    return h


def bloco_localizados(m, est):
    loc = m.get("localizados")
    if not loc or not loc["itens"]:
        return []
    ano = est["ano"]
    nomes = est["localizados"]["categorias"]
    fora = est["localizados"]["nao_localizado_pago"]
    h = [Spacer(1, 4 * mm), Paragraph(f"D. Investimentos e apoios do Estado localizados no município ({ano})", ST["h2"])]
    linhas, negrito = [], []
    for cat in ("investimento", "ppp", "entidades"):
        its = [i for i in loc["itens"] if i["categoria"] == cat]
        if not its:
            continue
        for i in its:
            linhas.append([i["unidade"], i["acao"], brl(i["dotacao"]), brl(i["empenhado"]), brl(i["pago"])])
        tt = loc["totais"][cat]
        negrito.append(len(linhas))
        linhas.append([nomes[cat], "Subtotal", brl(tt["dotacao"]), brl(tt["empenhado"]), brl(tt["pago"])])
    tab = tabela(["Unidade", "Ação orçamentária", f"Dotação atualizada {ano} (R$)", f"Empenhado {ano} (R$)", f"Pago {ano} (R$)"], linhas,
                 [62 * mm, 112 * mm, 30 * mm, 30 * mm, 30 * mm], direita=(2, 3, 4), destaque=negrito)
    h += tabela_abnt(f"Investimentos diretos, PPP e apoio a entidades privadas localizados em {m['nome']} pelo orçamento estadual, {ano}", tab,
                     "Portal de Dados Abertos do ES, Orçamento da despesa (SIGEFES), ações com município informado no localizador de gasto. Elaboração própria.", [
        "Critério: ação orçamentária localizada no município. Entram investimentos diretos (modalidade 90, grupo de despesa 4), contratos de PPP (67) e apoio a entidades privadas sem fins lucrativos (50), "
        "exceto a manutenção da rede hospitalar, que é contratual. Ficam fora o custeio das unidades do próprio Estado e o que o orçamento não localiza em município.",
        "O pago inclui restos a pagar de exercícios anteriores. Não são repasses ao município e não se somam aos blocos A e B.",
        f"Piso: em {ano} o orçamento marca como “Estado”, sem município, {mi(fora['investimento'])} pagos em investimentos diretos, que não aparecem por cidade.",
        "A PPP é contrato que pode ser rescindido, com custos; está incluída porque beneficia o município."])
    return h


NOTAS = [
    "<b>Fonte e data.</b> Portal de Dados Abertos do Governo do ES (SEFAZ): Convênios do Estado (cadastro, aditivos e execução por convênio), Despesas (execução orçamentária e financeira, modalidades 40, 41 e 42), "
    "Emendas parlamentares estaduais, cofinanciamento da assistência social (SETADES), transferências constitucionais e, para o lado do município, as receitas declaradas ao TCE-ES (CidadES) e a receita corrente líquida do Índice de Vulnerabilidade Fiscal. A base de despesas é atualizada diariamente; a posição é a da data indicada no rodapé. "
    "O SIGA (sistema de contratos e compras do Estado) não traz transferências a municípios: o número do convênio é gerado nele, mas os valores e pagamentos estão no SIGEFES.",
    "<b>Quem é “município”.</b> O cadastro de convênios não informa o município do convenente. Foram tratados como municipais os convenentes cujos pagamentos o Estado classificou como Transferências a Municípios, Fundo a Fundo ou Execução Delegada a Municípios, "
    "ou cujo nome é de ente da administração municipal (prefeitura, fundo municipal, secretaria municipal, serviço autônomo de água e esgoto). Entidades privadas que levam o nome da cidade (APAE, santas casas, ligas) ficam de fora, assim como consórcios intermunicipais, que não são atribuíveis a um só município.",
    "<b>Valor pactuado e saldo.</b> Pactuado é o valor original (valorConcessao) mais os aditivos de valor; a contrapartida do município não entra. Saldo a liberar é o pactuado menos o pago acumulado, só para instrumentos vigentes ou a iniciar. "
    "A vigência efetiva é a maior entre a data de fim do cadastro e as dos aditivos de prazo. Instrumentos rescindidos ou cancelados têm saldo zero.",
    "<b>Limites.</b> Os pagamentos por convênio constam dos dados abertos de forma contínua só a partir de 2021; por isso instrumentos mais antigos aparecem sem pago acumulado (n/d). O saldo é uma medida contratual: a liberação depende de cronograma, de prestação de contas e de empenho no orçamento do exercício, "
    "e não há, nos dados abertos, o cronograma de desembolso nem a reserva orçamentária para 2027. Os restos a pagar de exercícios anteriores não são totalizados (só os pagos no ano). "
    "O quadro de transferências constitucionais é só referência de escala e não faz parte do diagnóstico.",
]


# ---------------------------------------------------------------- consolidado do Estado
def relatorio_estado(idx, caminho):
    est, ms = idx["estado"], idx["municipios"]
    ano = est["ano"]
    data_base = f"{est['gerado_em'][8:]}/{est['gerado_em'][5:7]}/{est['gerado_em'][:4]}"
    t = est["totais"]
    reinicia_tabelas()
    doc = doc_base(caminho, "Transferências do Estado aos municípios do ES", f"Transferências do Estado aos municípios capixabas · posição em {data_base} · fonte: Portal de Dados Abertos do ES (SIGEFES)")
    h = [Paragraph("Transferências do Estado aos municípios capixabas", ST["titulo"]),
         Paragraph(f"Diagnóstico consolidado dos 78 municípios · posição em {data_base}", ST["sub"]), Spacer(1, 5 * mm)]
    h.append(faixa_cartoes([
        (mi(t["pactuado_vigentes"]), f"pactuado em {est['n_vigentes']} instrumentos vigentes ou a iniciar", AZUL),
        (mi(t["pago_acum_vigentes"]), "já pago desses instrumentos", VERDE),
        (mi(t["saldo_a_liberar"]), "saldo a liberar", AMBAR),
        (mi(t["pago_ano"] + t["b_pago"] + t["b_pago_rap"]), f"pago em {ano}: instrumentos e repasses sem instrumento", AZUL)]))
    h.append(Spacer(1, 3 * mm))
    top = sorted(ms, key=lambda x: -(x["saldo_a_liberar"] or 0))
    conc5 = sum((x["saldo_a_liberar"] or 0) for x in top[:5])
    h.append(Paragraph(
        f"Os 78 municípios têm {est['n_vigentes']} instrumentos vigentes ou a iniciar, que somam {mi(t['pactuado_vigentes'])} pactuados. Desse valor, {mi(t['pago_acum_vigentes'])} já foram pagos e "
        f"<b>{mi(t['saldo_a_liberar'])} ainda dependem de liberação</b>. O saldo é concentrado: os cinco maiores ({', '.join(x['nome'] for x in top[:5])}) respondem por {pct(conc5, t['saldo_a_liberar'])} do total.", ST["p"]))
    h.append(Paragraph(
        f"Além dos instrumentos, o Estado pagou em {ano} {mi(t['b_pago'] + t['b_pago_rap'])} em repasses sem instrumento no cadastro (fundo a fundo e demais transferências a municípios), dos quais {mi(t['b_pago_rap'])} são restos a pagar de exercícios anteriores, "
        f"e {mi(t['pago_ano'])} por meio de instrumentos formais. Há ainda {mi(t['b_a_pagar'])} empenhados em {ano} no bloco de repasses sem instrumento e {mi(t['empenhado_a_pagar'])} empenhados nos instrumentos vigentes, ambos aguardando pagamento. "
        f"Para escala, as transferências constitucionais aos municípios somaram {mi(t['constitucionais'])} no mesmo período.", ST["p"]))
    h.append(Paragraph(
        f"Ficam fora da soma {est['consorcios_vigentes']['n']} instrumentos vigentes com consórcios intermunicipais ({mi(est['consorcios_vigentes']['pactuado'])}), que não são atribuíveis a um só município, "
        f"e {mi(est['sem_municipio_b']['pago'])} de repasses sem instrumento cujo favorecido não pôde ser ligado a um município.", ST["p"]))
    h.append(Spacer(1, 2 * mm))
    h.append(barras([{"concedente": x["nome"], "pactuado": x["pactuado_vigentes"], "saldo": x["saldo_a_liberar"]} for x in top[:12]], titulo_col="Município"))
    h.append(PageBreak())
    h.extend(pagina_escopo(est))
    h.append(PageBreak())

    h.append(Paragraph("Ranking por saldo a liberar", ST["h2"]))
    linhas = []
    for x in top:
        linhas.append([x["nome"], str(x["n_vigentes"]), brl(x["pactuado_vigentes"]), brl(x["pago_acum_vigentes"]), brl(x["saldo_a_liberar"]), brl(x["pago_ano"]),
                       brl((x["b_pago"] or 0) + (x["b_pago_rap"] or 0)), brl(x["b_a_pagar"]), brl(x.get("localizados_pago"))])
    tot = ["Estado", str(est["n_vigentes"]), brl(t["pactuado_vigentes"]), brl(t["pago_acum_vigentes"]), brl(t["saldo_a_liberar"]), brl(t["pago_ano"]), brl(t["b_pago"] + t["b_pago_rap"]), brl(t["b_a_pagar"]), brl(t["localizados_pago"])]
    tab = tabela(["Município", "Instr. vigentes", "Pactuado (R$)", "Pago acum. (R$)", "Saldo a liberar (R$)", f"A: pago {ano} (R$)", f"B: pago {ano} (R$)", "B: empenhado a pagar (R$)", f"D: pago {ano} localizado (R$)"], linhas,
                 [44 * mm, 16 * mm, 28 * mm, 28 * mm, 28 * mm, 26 * mm, 26 * mm, 26 * mm, 26 * mm], direita=(1, 2, 3, 4, 5, 6, 7, 8), rodape=tot)
    h.extend(tabela_abnt(f"Municípios capixabas segundo o saldo a liberar em instrumentos de transferência vigentes ou a iniciar e o pago em {ano}", tab,
                         FONTE_A.rstrip(".") + "; " + FONTE_B[FONTE_B.index("Despesas"):], [
        "Bloco A: instrumentos de transferência vigentes ou a iniciar. Bloco B: repasses sem instrumento no cadastro (fundo a fundo e demais). Bloco D: investimentos diretos, PPP e apoio a entidades localizados no município pelo orçamento (não é repasse ao município). Os blocos não se somam.",
        "Pago acumulado e saldo só para instrumentos celebrados desde 2021."], junto=False))
    h.append(PageBreak())
    h.extend(pagina_perspectivas(est))
    h.append(Spacer(1, 4 * mm))
    h.append(KeepTogether([Paragraph("Notas metodológicas", ST["h2"])] + [Paragraph(tx, ST["nota"]) for tx in NOTAS]))
    doc.build(h)


def pagina_escopo(est):
    ano = est["ano"]
    es = est["escopo"]
    prox = ano + 1
    tot, cob = es["total"], es["coberto"]
    h = [Paragraph("O que o levantamento cobre: modalidades de aplicação da despesa estadual", ST["h2"])]
    h.append(Paragraph(
        "Toda despesa do orçamento estadual tem uma modalidade de aplicação, que diz para quem o dinheiro vai e como é executado (3º e 4º dígitos da natureza da despesa). "
        "É o critério que separa o repasse a município do gasto direto do Estado e do repasse a entidade privada. A tabela mostra todas as modalidades do orçamento de "
        f"{ano} e da PLOA {prox}, com a indicação do que entra neste levantamento; as linhas cobertas estão em negrito.", ST["p"]))
    linhas, dest = [], []
    for i, l in enumerate(es["linhas"]):
        linhas.append([l["codigo"], l["modalidade"], l["o_que_e"], l["cobertura"], l["onde"], brl(l["loa_inicial"]), brl(l["loa_atualizada"]), brl(l["empenhado"]), brl(l["pago"]), brl(l["ploa"])])
        if l["cobertura"] in ("Dentro", "Em parte"):
            dest.append(i)
    rod = ["", "Total das modalidades", "", "", "", brl(tot["loa_inicial"]), brl(tot["loa_atualizada"]), brl(tot["empenhado"]), brl(tot["pago"]), brl(tot["ploa"])]
    tab = tabela(["Cód.", "Modalidade", "O que é", "Escopo", "Onde entra ou por que fica fora", f"LOA {ano} inicial (R$)", f"LOA {ano} atualizada (R$)",
                  f"Empenhado {ano} (R$)", f"Pago {ano} (R$)", f"PLOA {prox} (R$)"], linhas,
                 [9 * mm, 40 * mm, 58 * mm, 13 * mm, 41 * mm, 21 * mm, 21 * mm, 21 * mm, 21 * mm, 21 * mm], direita=(5, 6, 7, 8, 9), rodape=rod, destaque=dest)
    h.extend(tabela_abnt(f"Modalidades de aplicação da despesa estadual: orçamento de {ano}, PLOA {prox} e escopo do levantamento", tab,
                         f"Orçamento da despesa {ano} (SIGEFES); PLOA {prox} (PL 525/2026, detalhamento por elemento de despesa, dados de 25/09/2026). Elaboração própria.", [
        "Em negrito, as modalidades dentro do escopo: 40, 41 e 42 por inteiro e, em parte, 50, 67 e 90, apenas no recorte descrito na coluna de escopo (bloco D, localizado em município).",
        f"O pago inclui restos a pagar de exercícios anteriores pagos em {ano}."]))
    sub = [l for l in es["linhas"] if l["codigo"] in ("40", "41", "42")]
    rows = [[f"{l['codigo']} · {l['modalidade']}", brl(l["pago_com_convenio"]), brl(l["pago_sem_convenio"]), brl((l["pago_com_convenio"] or 0) + (l["pago_sem_convenio"] or 0))] for l in sub]
    rows_tot = ["Total das modalidades cobertas", brl(sum(l["pago_com_convenio"] for l in sub)), brl(sum(l["pago_sem_convenio"] for l in sub)),
                brl(sum((l["pago_com_convenio"] or 0) + (l["pago_sem_convenio"] or 0) for l in sub))]
    tab = tabela(["Modalidade", "Ligado a convênio no SIGEFES: bloco A (R$)", "Sem convênio no cadastro: bloco B (R$)", "Total (R$)"], rows,
                 [100 * mm, 55 * mm, 55 * mm, 40 * mm], direita=(1, 2, 3), rodape=rows_tot)
    h.extend(tabela_abnt(f"Pago em {ano} nas modalidades dentro do escopo, segundo o vínculo com convênio no SIGEFES", tab,
                         f"Portal de Dados Abertos do ES, Despesas: execução orçamentária e financeira (SIGEFES). Elaboração própria.",
                         ["O pago inclui restos a pagar de exercícios anteriores pagos no ano. O valor do bloco A nesta tabela é o pago classificado nessas modalidades e ligado a convênio; "
                          "o bloco A dos demais quadros parte do cadastro de convênios e só mantém os de convenente municipal."]))
    h.append(Spacer(1, 2 * mm))
    lo = est["localizados"]
    pc, nl = lo["por_categoria"], lo["nao_localizado_pago"]
    h.append(Paragraph(
        f"As modalidades 40, 41 e 42 respondem por {pct(cob['loa_atualizada'], tot['loa_atualizada'])} da dotação atualizada de {ano} e por {mi(cob['pago'])} pagos; a PLOA {prox} propõe {mi(cob['ploa'])} nelas. "
        f"Pelo critério de localização, entram também, em parte, as modalidades 90, 67 e 50: o orçamento localiza em município {mi(pc['investimento']['pago'])} pagos em investimentos diretos "
        f"({pc['investimento']['municipios']} municípios), {mi(pc['entidades']['pago'])} em apoio a entidades privadas (excluída a manutenção da rede hospitalar, que é contratual) e {mi(pc['ppp']['pago'])} em contrato de PPP. "
        f"O que o orçamento marca como Estado, sem município, fica de fora do quadro por cidade: {mi(nl['investimento'])} de investimentos diretos pagos em {ano}. "
        "Seguem fora, por não terem município de destino ou por não serem discricionários, as transferências à União, a Estados e ao exterior, as aplicações entre órgãos, os recursos de outros entes, as empresas privadas, os consórcios e as reservas a definir. "
        "No bloco A, a lista de instrumentos parte do cadastro de convênios e só mantém os de convenente municipal; instrumentos ainda sem pagamento são classificados pelo nome do convenente.", ST["p"]))
    return h


def pagina_perspectivas(est):
    ano = est["ano"]
    pe, t = est["perspectivas"], est["totais"]
    tot, term, em = pe["total"], est["saldo_por_termino"], pe["emendas"]
    prox = ano + 1
    var_ini = 100 * (tot["ploa"] / tot["loa_inicial"] - 1)
    var_atu = 100 * (tot["ploa"] / tot["loa_atualizada"] - 1)
    h = [Paragraph("Perspectivas orçamentárias", ST["h2"])]
    h.append(Paragraph(
        f"O saldo a liberar dos instrumentos vigentes ({mi(t['saldo_a_liberar'])}) tem calendário longo: {mi(term['ate_' + str(ano)])} em instrumentos que terminam em {ano}, "
        f"{mi(term[str(prox)])} em {prox}, {mi(term[str(ano + 2)])} em {ano + 2} e {mi(term['depois'])} depois disso. Ou seja, {pct(t['saldo_alem_do_exercicio'], t['saldo_a_liberar'])} do saldo "
        f"({mi(t['saldo_alem_do_exercicio'])}) só pode ser liberado a partir do orçamento de {prox}, o primeiro da próxima gestão estadual, que também elaborará o PPA 2028-2031 (o PPA vigente, Lei 11.955/2023, cobre 2024-2027).", ST["p"]))
    h.append(Paragraph(
        f"A PLOA {prox} (PL 525/2026, dados de 25/09/2026) propõe {mi(tot['ploa'])} nas modalidades Transferências a Municípios, Fundo a Fundo e Execução Delegada a Municípios, "
        f"{brl(var_ini, 0)}% a mais que a dotação inicial de {ano} ({mi(tot['loa_inicial'])}), mas {brl(abs(var_atu), 0)}% a menos que a dotação atualizada de {ano} ({mi(tot['loa_atualizada'])}) "
        f"e que o empenhado ({mi(tot['empenhado'])}). A diferença entre a inicial e a atualizada de {ano} mostra que a maior parte das transferências entra no orçamento ao longo do ano, por créditos adicionais; "
        f"por isso a PLOA deve ser lida como piso e não como previsão do que será repassado. Ela também não inclui as alterações da votação, entre elas as emendas individuais.", ST["p"]))
    rows = []
    for g in pe["por_grupo"]:
        rows.append([g["grupo"], brl(g["loa_inicial"]), brl(g["loa_atualizada"]), brl(g["empenhado"]), brl(g["ploa"]),
                     f"{brl(100 * (g['ploa'] / g['loa_inicial'] - 1), 0)}%" if g["loa_inicial"] else "–", brl(g["saldo_instrumentos_ate_prox"]), brl(g["saldo_instrumentos"])])
    rod = ["Total", brl(tot["loa_inicial"]), brl(tot["loa_atualizada"]), brl(tot["empenhado"]), brl(tot["ploa"]), f"{brl(var_ini, 0)}%",
           brl(sum(g["saldo_instrumentos_ate_prox"] for g in pe["por_grupo"])), brl(sum(g["saldo_instrumentos"] for g in pe["por_grupo"]))]
    tab = tabela(["Grupo de unidades orçamentárias", f"LOA {ano} inicial (R$)", f"LOA {ano} atualizada (R$)", f"Empenhado {ano} (R$)", f"PLOA {prox} (R$)", f"PLOA {prox} sobre inicial",
                  f"Saldo de instrumentos até {prox} (R$)", "Saldo de instrumentos, total (R$)"], rows,
                 [66 * mm, 25 * mm, 25 * mm, 25 * mm, 25 * mm, 20 * mm, 30 * mm, 30 * mm], direita=(1, 2, 3, 4, 5, 6, 7), rodape=rod)
    h.extend(tabela_abnt(f"Dotação de transferências a municípios (modalidades 40, 41 e 42): LOA {ano}, PLOA {prox} e saldo dos instrumentos, por grupo de unidades orçamentárias", tab,
                         "Orçamento da despesa " + str(ano) + " (SIGEFES); PLOA " + str(prox) + " (PL 525/2026, detalhamento por elemento de despesa, dados de 25/09/2026); Convênios do Estado (SIGEFES). Elaboração própria.", [
        "O saldo dos instrumentos é associado ao grupo pelo nome do concedente, o que é uma aproximação: um órgão pode executar dotação de outra unidade orçamentária.",
        "A PLOA é proposta e não inclui as alterações da votação."]))
    dem = next((g for g in pe["por_grupo"] if g["grupo"].startswith("Demais")), None)
    inf = next((g for g in pe["por_grupo"] if g["grupo"].startswith("Infra")), None)
    txt = ""
    if dem and dem["ploa"] and dem["saldo_instrumentos_ate_prox"] > dem["ploa"]:
        txt += (f"A comparação mais sensível está nas unidades que celebram convênios com municípios fora de infraestrutura, saúde, educação e assistência (esporte, turismo, cultura, agricultura, meio ambiente, DER e outras): "
                f"os instrumentos que terminam até {prox} têm {mi(dem['saldo_instrumentos_ate_prox'])} a liberar, enquanto a PLOA {prox} propõe {mi(dem['ploa'])} para essas unidades, "
                f"{brl(dem['ploa'] / dem['saldo_instrumentos_ate_prox'] * 100, 0)}% do saldo. ")
    if inf:
        txt += (f"Em infraestrutura, habitação e Rio Doce a dotação proposta é {mi(inf['ploa'])}, acima da inicial de {ano} ({mi(inf['loa_inicial'])}) e abaixo da atualizada ({mi(inf['loa_atualizada'])}); "
                f"o saldo de instrumentos que terminam até {prox} é {mi(inf['saldo_instrumentos_ate_prox'])}, e o saldo total, {mi(inf['saldo_instrumentos'])}. ")
    h.append(Paragraph(txt, ST["p"]))
    rows = [[g["unidade"], g["acao"], brl(g["loa_inicial"]), brl(g["loa_atualizada"]), brl(g["empenhado"]), brl(g["ploa"])] for g in pe["principais_acoes"]]
    tab = tabela(["Unidade", "Ação", f"LOA {ano} inicial (R$)", f"LOA {ano} atualizada (R$)", f"Empenhado {ano} (R$)", f"PLOA {prox} (R$)"], rows,
                 [62 * mm, 100 * mm, 25 * mm, 25 * mm, 25 * mm, 25 * mm], direita=(2, 3, 4, 5))
    h.extend(tabela_abnt(f"Principais ações da PLOA {prox} nas modalidades 40, 41 e 42, com a execução de {ano}", tab,
                         "Orçamento da despesa " + str(ano) + " (SIGEFES); PLOA " + str(prox) + " (PL 525/2026, dados de 25/09/2026). Elaboração própria.",
                         ["Ordenadas pela dotação proposta na PLOA."]))
    h.append(Spacer(1, 2 * mm))
    h.append(Paragraph(
        f"Emendas parlamentares. As {em['n']} emendas individuais de {ano} somam {mi(em['previsto'])} previstos, dos quais só {mi(em['previsto_municipios'])} "
        f"({pct(em['previsto_municipios'], em['previsto'])}) vão a municípios nas modalidades de transferência; {mi(em['previsto_entidades_privadas'])} vão a entidades privadas e o restante é execução direta do Estado. "
        f"Entre os instrumentos vigentes com municípios, apenas {mi(t['emenda_pactuado_vigentes'])} vêm de emenda. Assim, as emendas de {prox} (limite de 1,55% da receita corrente líquida de 2025, LDO 2027, art. 24) "
        "tendem a alterar pouco o quadro municipal se mantido o padrão de {0}; a LDO exige plano de trabalho e conta específica por emenda nas transferências a municípios (art. 26).".format(ano), ST["p"]))
    h.append(Paragraph(
        "Regras da LDO 2027 (Lei 12.967/2026) que condicionam a liberação: transferência voluntária a município exige comprovação, na assinatura, de regularidade com o art. 25 da Lei de Responsabilidade Fiscal (art. 48), "
        "e transferências por meio de fundos municipais, quando autorizadas por lei específica, dispensam convênio (art. 49), o que explica o peso do bloco B.", ST["p"]))
    return h


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    so = sys.argv[sys.argv.index("--so") + 1] if "--so" in sys.argv else None
    idx = json.load(open(os.path.join(DADOS, "index.json"), encoding="utf-8"))
    est = idx["estado"]
    saida = args[0] if args and args[0] != so else os.path.join(RAIZ, "relatorios", "transferencias", est["gerado_em"])
    os.makedirs(saida, exist_ok=True)
    if not so:
        relatorio_estado(idx, os.path.join(saida, "00-estado-consolidado.pdf"))
        data_base = f"{est['gerado_em'][8:]}/{est['gerado_em'][5:7]}/{est['gerado_em'][:4]}"
        d = doc_base(os.path.join(saida, "00-escopo-modalidades.pdf"), "Escopo do levantamento por modalidade de aplicação",
                     f"Escopo do levantamento de transferências aos municípios · posição em {data_base} · fonte: Portal de Dados Abertos do ES (SIGEFES)")
        reinicia_tabelas()
        d.build(pagina_escopo(est))
    for r in idx["municipios"]:
        if so and r["nome"] != so:
            continue
        m = json.load(open(os.path.join(DADOS, "m", f"{r['ibge']}.json"), encoding="utf-8"))
        relatorio_municipio(m, est, os.path.join(saida, f"{slug(m['nome'])}.pdf"))
    print("PDFs em", saida)


if __name__ == "__main__":
    main()
