#!/usr/bin/env python3
"""Minutas em Word dos ofícios do anexo A (ofício ao Governador e os três pleitos), para a Prefeitura editar, timbrar e assinar.

Usa o conteúdo de pleitos.py. Requer python-docx.
"""
import os

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

import pleitos as PL


def _doc():
    doc = Document()
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        s.left_margin = s.right_margin = Cm(3)
        s.top_margin = s.bottom_margin = Cm(2.5)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Arial", Pt(11)
    st.paragraph_format.space_after = Pt(8)
    return doc


def _p(doc, texto, negrito=False, alinha=WD_ALIGN_PARAGRAPH.JUSTIFY, recuo=True, depois=8):
    par = doc.add_paragraph()
    par.alignment = alinha
    if recuo:
        par.paragraph_format.first_line_indent = Cm(1.25)
    par.paragraph_format.space_after = Pt(depois)
    run = par.add_run(texto)
    run.bold = negrito
    return par


def _oficio(doc, numero, destinatario, assunto, corpo, anexos, primeira=False):
    if not primeira:
        doc.add_page_break()
    _p(doc, f"Ofício nº [NÚMERO]/2027", True, WD_ALIGN_PARAGRAPH.LEFT, False, 2)
    _p(doc, "Vitória, [DIA] de [MÊS] de 2027.", False, WD_ALIGN_PARAGRAPH.RIGHT, False, 14)
    for linha in destinatario:
        _p(doc, linha, False, WD_ALIGN_PARAGRAPH.LEFT, False, 0)
    doc.add_paragraph()
    par = _p(doc, "Assunto: " + assunto, True, WD_ALIGN_PARAGRAPH.LEFT, False, 12)
    for t in corpo:
        _p(doc, t)
    _p(doc, anexos, False, WD_ALIGN_PARAGRAPH.JUSTIFY, True)
    _p(doc, "Atenciosamente,", False, WD_ALIGN_PARAGRAPH.LEFT, False, 30)
    _p(doc, "[NOME DO PREFEITO]", True, WD_ALIGN_PARAGRAPH.CENTER, False, 0)
    _p(doc, "Prefeito Municipal de Vitória", False, WD_ALIGN_PARAGRAPH.CENTER, False, 0)


def gerar(P, d, caminho):
    doc = _doc()
    a = P["alvo"]
    _p(doc, f"Minutas de ofício: três pleitos de {a} ao Estado", True, WD_ALIGN_PARAGRAPH.LEFT, False, 10)
    _p(doc, "Este arquivo reúne o ofício de encaminhamento ao Governador e as minutas dos três pleitos do anexo A do relatório de oportunidades de apoio do Estado. "
            "Os campos entre colchetes dependem de informação da Prefeitura: " + ", ".join(P["pendencias"]) + ", além do número do ofício, da data e do nome do Prefeito. "
            "Os ofícios dos pleitos 1 e 2 supõem que a proposta de plano de trabalho já foi cadastrada no SIGA. Os números vêm do levantamento do relatório e podem ser conferidos no pacote de dados. Apague esta página antes de enviar.", False, WD_ALIGN_PARAGRAPH.JUSTIFY, False)
    _p(doc, "Duas conferências precisam preceder o envio. A primeira é ler na íntegra o Decreto estadual 2.737-R/2011, em especial o art. 33, e o decreto e a portaria do Fundo Cidades de 2027, que ainda não foram publicados nas fontes consultadas. "
            "A segunda é confirmar com a SEDURB que o programa de obras urbanas de 2027 foi disponibilizado no Portal de Convênios e quais são os critérios e o checklist da proposta.", False, WD_ALIGN_PARAGRAPH.JUSTIFY, False)
    _oficio(doc, 0, ["A Sua Excelência o Senhor", "Governador do Estado do Espírito Santo", "Palácio Anchieta, Vitória, ES"],
            f"Pleitos de apoio financeiro do Município de {a}, no valor de R$ {PL.num(P['total'], 1)} milhões", PL.oficio_governador(P, d),
            "Seguem anexos os três pleitos dirigidos à Secretaria de Estado de Saneamento, Habitação e Desenvolvimento Urbano e à Secretaria de Estado do Governo.")
    for p in P["pleitos"]:
        dest = (["A Sua Excelência o Senhor", "Secretário de Estado do Governo", "Vitória, ES"] if p["id"] == "fundo"
                else ["A Sua Excelência o Senhor", "Secretário de Estado de Saneamento, Habitação e Desenvolvimento Urbano", "Vitória, ES"])
        abre, pedido, fecho = PL.oficio_secretaria(p, P)
        _oficio(doc, p["n"], dest, f"{p['titulo'].split('. ', 1)[1]}, no valor de {p['valor_txt'].split(',')[0]},00", [abre, pedido, fecho],
                "Documentos que acompanham: " + p["docs"][0].lower() + p["docs"][1:])
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    doc.save(caminho)
    return caminho
