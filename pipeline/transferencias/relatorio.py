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
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, PageBreak, PageTemplate, Paragraph, Spacer, Table,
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
    "cab": ParagraphStyle("cab", fontName=NEGRITO, fontSize=7.4, leading=9, textColor=colors.white),
    "cabd": ParagraphStyle("cabd", fontName=NEGRITO, fontSize=7.4, leading=9, textColor=colors.white, alignment=TA_RIGHT),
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


def tabela(cabecalho, linhas, larguras, direita=(), rodape=None, zebra=True):
    dados = [[Paragraph(esc(h), ST["cabd"] if i in direita else ST["cab"]) for i, h in enumerate(cabecalho)]]
    for l in linhas:
        dados.append([Paragraph(esc(x) if not isinstance(x, Paragraph) else x, ST["celd"] if i in direita else ST["cel"]) if not isinstance(x, Paragraph) else x
                      for i, x in enumerate(l)])
    if rodape:
        dados.append([Paragraph(esc(x), ParagraphStyle("rb", parent=ST["celd"] if i in direita else ST["cel"], fontName=NEGRITO)) for i, x in enumerate(rodape)])
    t = Table(dados, colWidths=larguras, repeatRows=1)
    est = [("BACKGROUND", (0, 0), (-1, 0), AZUL), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 1), (-1, -1), 0.3, LINHA),
           ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 2.2),
           ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2)]
    if zebra:
        for r in range(2, len(dados), 2):
            est.append(("BACKGROUND", (0, r), (-1, r), CINZA_CLARO))
    if rodape:
        est += [("BACKGROUND", (0, -1), (-1, -1), AZUL_CLARO), ("LINEABOVE", (0, -1), (-1, -1), 0.8, AZUL)]
    t.setStyle(TableStyle(est))
    return t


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
                     f"{mi(t[str(ano + 1)])} em instrumentos que terminam em {ano + 1} e {mi(t['depois'])} em instrumentos com prazo mais longo. ")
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
    pago_ano = (a["pago_ano"] or 0) + reg
    partes = []
    if a["pago_ano"]:
        partes.append(f"{mi(a['pago_ano'])} por meio de instrumentos formais")
    if reg:
        partes.append(f"{mi(reg)} em repasses sem instrumento no cadastro, entre eles os de fundo a fundo"
                      + (f" (valor que inclui {mi(b['pago_rap'])} de restos a pagar de exercícios anteriores)" if b["pago_rap"] else ""))
    if not partes:
        ps.append(f"Em {ano}, até a data da base, o Estado não registrou pagamentos a esse município nas modalidades de transferência a municípios ou fundo a fundo.")
    else:
        ps.append(f"Em {ano}, até a data da base, o Estado pagou ao município " + " e ".join(partes) + f". Isso soma {mi(pago_ano)}"
                  + (f", o equivalente a {pct(pago_ano, k['total'])} das transferências constitucionais do mesmo período (ICMS, IPVA, IPI e Fundo de Redução das Desigualdades), que somaram {mi(k['total'])} de janeiro a {MESES[k['ate_mes'] - 1]}." if k["total"] else "."))
    return ps


MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def relatorio_municipio(m, est, caminho):
    ano = est["ano"]
    data_base = f"{est['gerado_em'][8:]}/{est['gerado_em'][5:7]}/{est['gerado_em'][:4]}"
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
        h.append(Paragraph(
            "Ordenados pelo saldo a liberar. Vigência é a efetiva, com os aditivos de prazo; “fim original” aparece quando houve prorrogação. "
            "Pactuado é o valor original mais os aditivos de valor. O pago acumulado e o saldo só são calculados para instrumentos celebrados desde 2021 (antes disso o pagamento não consta dos dados abertos). "
            "O sinal † marca instrumentos originados de emenda parlamentar estadual.", ST["nota"]))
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
        h.append(tabela(["Nº", "Concedente", "Objeto", "Vigência", "Pactuado (R$)", "Pago acum. (R$)", f"Pago {ano} (R$)", "Saldo (R$)"], linhas,
                        [22 * mm, 38 * mm, 80 * mm, 30 * mm, 23 * mm, 23 * mm, 21 * mm, 23 * mm], direita=(4, 5, 6, 7), rodape=tot))
    else:
        h.append(Paragraph("Nenhum instrumento vigente ou a iniciar.", ST["p"]))

    enc = [i for i in m["instrumentos"] if i["situacao"] == "Vigência encerrada"]
    enc.sort(key=lambda i: -(i["pago_ano"] or 0))
    if enc:
        h.append(Spacer(1, 4 * mm))
        h.append(KeepTogether([Paragraph(f"Instrumentos com vigência encerrada em {ano} ou com pagamento em {ano}", ST["h2"]),
                               Paragraph("Instrumentos que já não estão vigentes, mas terminaram neste ano ou receberam pagamento nele (inclusive restos a pagar). O saldo é o pactuado não pago; não conta como saldo a liberar.", ST["nota"])]))
        linhas = [[Paragraph(esc(i["numero"]) + (" †" if i["emenda"] else ""), ST["cel"]), Paragraph(esc(i["concedente"]), ST["cel"]), Paragraph(esc(i["objeto"]), ST["cel"]),
                   f"{dt(i['inicio'])} a {dt(i['fim'])}", brl(i["pactuado"]), brl(i["pago_ano"]), brl(i["saldo"]) if i["rastreavel"] else "n/d"] for i in enc[:40]]
        h.append(tabela(["Nº", "Concedente", "Objeto", "Vigência", "Pactuado (R$)", f"Pago {ano} (R$)", "Saldo não pago (R$)"], linhas,
                        [22 * mm, 38 * mm, 88 * mm, 32 * mm, 24 * mm, 24 * mm, 26 * mm], direita=(4, 5, 6)))
        if len(enc) > 40:
            h.append(Paragraph(f"Mostrados os 40 de maior pagamento em {ano}; há {len(enc) - 40} outros.", ST["nota"]))

    # --- B. repasses sem instrumento
    h.append(PageBreak())
    h.append(Paragraph(f"B. Repasses sem instrumento no cadastro ({ano})", ST["h2"]))
    h.append(Paragraph(
        "Pagamentos classificados no orçamento como Transferências a Municípios ou Fundo a Fundo e que não estão ligados a um convênio no SIGEFES. "
        "Reúnem os repasses regulares dos fundos estaduais (saúde, assistência social, educação, defesa civil, apoio ao desenvolvimento municipal) e repasses por ação orçamentária. "
        "“Empenhado a pagar” é o valor empenhado em " + str(ano) + " e ainda não pago. Os valores do bloco B não se somam aos do bloco A. "
        "Algumas ações, como a contratualização de serviços de saúde complementar e o cofinanciamento do SAMU, remuneram serviços prestados; a coluna de ação permite separar o que se queira tratar como discricionário.", ST["nota"]))
    if b["linhas"]:
        linhas = [[Paragraph(esc(l["ug"]), ST["cel"]), Paragraph(esc(l["acao"]), ST["cel"]), l["modalidade"], brl(l["empenhado"]), brl(l["pago"]), brl(l["pago_rap"]), brl(l["a_pagar"])] for l in b["linhas"]]
        tot = ["", "Total", "", brl(b["empenhado"]), brl(b["pago"]), brl(b["pago_rap"]), brl(b["a_pagar"])]
        h.append(tabela(["Fundo ou unidade", "Ação orçamentária", "Modalidade", f"Empenhado {ano} (R$)", f"Pago {ano} (R$)", "Restos a pagar pagos (R$)", "Empenhado a pagar (R$)"], linhas,
                        [58 * mm, 82 * mm, 28 * mm, 24 * mm, 22 * mm, 24 * mm, 24 * mm], direita=(3, 4, 5, 6), rodape=tot))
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

    # --- notas
    h.append(Spacer(1, 4 * mm))
    h.append(KeepTogether([Paragraph("Como ler os números", ST["h2"])] + [Paragraph(t, ST["nota"]) for t in NOTAS]))
    doc.build(h)


NOTAS = [
    "<b>Fonte e data.</b> Portal de Dados Abertos do Governo do ES (SEFAZ): Convênios do Estado (cadastro, aditivos e execução por convênio), Despesas (execução orçamentária e financeira, modalidades 40 e 41), "
    "Emendas parlamentares estaduais, cofinanciamento da assistência social (SETADES) e transferências constitucionais. A base de despesas é atualizada diariamente; a posição é a da data indicada no rodapé.",
    "<b>Quem é “município”.</b> O cadastro de convênios não informa o município do convenente. Foram tratados como municipais os convenentes cujos pagamentos o Estado classificou como Transferências a Municípios ou Fundo a Fundo, "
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

    h.append(Paragraph("Ranking por saldo a liberar", ST["h2"]))
    h.append(Paragraph("Instrumentos vigentes ou a iniciar (bloco A) e repasses sem instrumento (bloco B). Valores em R$. Os blocos não se somam.", ST["nota"]))
    linhas = []
    for x in top:
        linhas.append([x["nome"], str(x["n_vigentes"]), brl(x["pactuado_vigentes"]), brl(x["pago_acum_vigentes"]), brl(x["saldo_a_liberar"]), brl(x["pago_ano"]),
                       brl((x["b_pago"] or 0) + (x["b_pago_rap"] or 0)), brl(x["b_a_pagar"])])
    tot = ["Estado", str(est["n_vigentes"]), brl(t["pactuado_vigentes"]), brl(t["pago_acum_vigentes"]), brl(t["saldo_a_liberar"]), brl(t["pago_ano"]), brl(t["b_pago"] + t["b_pago_rap"]), brl(t["b_a_pagar"])]
    h.append(tabela(["Município", "Instr. vigentes", "Pactuado (R$)", "Pago acum. (R$)", "Saldo a liberar (R$)", f"A: pago {ano} (R$)", f"B: pago {ano} (R$)", "B: empenhado a pagar (R$)"], linhas,
                    [52 * mm, 20 * mm, 32 * mm, 32 * mm, 32 * mm, 30 * mm, 30 * mm, 30 * mm], direita=(1, 2, 3, 4, 5, 6, 7), rodape=tot))
    h.append(Spacer(1, 4 * mm))
    h.append(KeepTogether([Paragraph("Como ler os números", ST["h2"])] + [Paragraph(tx, ST["nota"]) for tx in NOTAS]))
    doc.build(h)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    so = sys.argv[sys.argv.index("--so") + 1] if "--so" in sys.argv else None
    idx = json.load(open(os.path.join(DADOS, "index.json"), encoding="utf-8"))
    est = idx["estado"]
    saida = args[0] if args and args[0] != so else os.path.join(RAIZ, "relatorios", "transferencias", est["gerado_em"])
    os.makedirs(saida, exist_ok=True)
    if not so:
        relatorio_estado(idx, os.path.join(saida, "00-estado-consolidado.pdf"))
    for r in idx["municipios"]:
        if so and r["nome"] != so:
            continue
        m = json.load(open(os.path.join(DADOS, "m", f"{r['ibge']}.json"), encoding="utf-8"))
        relatorio_municipio(m, est, os.path.join(saida, f"{slug(m['nome'])}.pdf"))
    print("PDFs em", saida)


if __name__ == "__main__":
    main()
