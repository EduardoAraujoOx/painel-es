"""Funções comuns do módulo `transferencias`: leitura dos CSV do SIGEFES e identificação do município.

A identificação do município é a parte delicada: o campo `nomeMunicipio` do cadastro de convênios não é usado pelo
SIGEFES (vem sempre "SEM MUNICÍPIO INFORMADO") e muitas entidades privadas levam o nome da cidade (APAE de Colatina,
Santa Casa de Vitória). Por isso um convenente só é tratado como município quando:
  (a) algum pagamento a ele foi classificado pelo Estado na modalidade de aplicação 40 (Transferências a Municípios)
      ou 41 (Fundo a Fundo), que é a classificação oficial do orçamento; ou
  (b) o nome do convenente tem a forma de ente da administração municipal (prefeitura, fundo municipal, secretaria
      municipal, câmara, serviço autônomo de água e esgoto etc.).
O nome da cidade vem do texto do convenente (ou do favorecido do pagamento), casado contra a lista do IBGE.
"""
import json
import os
import re
import unicodedata

import pandas as pd

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(RAIZ, ".cache", "transferencias")
AQUI = os.path.dirname(os.path.abspath(__file__))


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", s).strip()


def ler(caminho):
    return pd.read_csv(caminho, sep=";", encoding="utf-8-sig", dtype=str, keep_default_na=False)


def numero(serie):
    """Converte '1.234,56' ou '1234,5600' em float."""
    t = serie.astype(str)
    com_ponto_milhar = t.str.contains(r"\d\.\d{3},")
    t = t.where(~com_ponto_milhar, t.str.replace(".", "", regex=False))
    return pd.to_numeric(t.str.replace(",", ".", regex=False), errors="coerce").fillna(0.0)


def data(serie):
    return pd.to_datetime(serie, format="%d/%m/%Y %H:%M:%S", errors="coerce")


def municipios():
    with open(os.path.join(AQUI, "municipios.json"), encoding="utf-8") as f:
        return json.load(f)


# grafias do SIGEFES que não casam com o nome oficial do IBGE
APELIDOS = {
    "GOVERNADOR LINDEMBERG": "Governador Lindenberg",
    "DIVINO SAO LOURENCO": "Divino de São Lourenço",
    "DIVINO DE S LOURENCO": "Divino de São Lourenço",
    "CONCEICAO DO CASTELO": "Conceição do Castelo",
    "S GABRIEL DA PALHA": "São Gabriel da Palha",
    "SAO JOSE CALCADO": "São José do Calçado",
    "BOM JESUS NORTE": "Bom Jesus do Norte",
    "PRES KENNEDY": "Presidente Kennedy",
    "PRESIDENTE KENEDY": "Presidente Kennedy",
    "BARRA SAO FRANCISCO": "Barra de São Francisco",
    "ITAPEMIRIM": "Itapemirim",
    "CACH ITAPEMIRIM": "Cachoeiro de Itapemirim",
    "CACHOEIRO ITAPEMIRIM": "Cachoeiro de Itapemirim",
}

_MUN = None


def _tabela_nomes():
    global _MUN
    if _MUN is None:
        t = {norm(m["nome"]): m["nome"] for m in municipios()}
        t.update({k: v for k, v in APELIDOS.items()})
        # nomes maiores primeiro, para "Cachoeiro de Itapemirim" vencer "Itapemirim"
        _MUN = sorted(t.items(), key=lambda kv: -len(kv[0]))
    return _MUN


def casa_municipio(texto):
    n = " " + norm(texto) + " "
    for chave, nome in _tabela_nomes():
        if re.search(r"(?<![A-Z])" + re.escape(chave) + r"(?![A-Z])", n):
            return nome
    return None


# entes da administração municipal (nome normalizado)
ENTE_MUNICIPAL = re.compile(
    r"PREFEITURA|MUNICIPIO DE|MUNICIPIO DO|^FMS\b|^FMAS\b|^FMDCA\b|^FME\b|FUNDO MUNICIPAL|FUNDO MUNIC|FUNDO DE SAUDE DE|"
    r"SECRETARIA MUN|SECRETARIA MUNCIPAL|CAMARA MUNICIPAL|SERVICO AUTONOMO|\bSAAE\b|\bSAMAE\b|\bSEMAE\b|"
    r"FUNDACAO MUNICIPAL|INSTITUTO DE PREVIDENCIA DOS SERVIDORES|\bIPASM\b|FUNDO DE PREVIDENCIA DO MUNICIPIO")
CONSORCIO = re.compile(r"CONSORCIO|\bCIM\b|CONDOESTE|PRODNORTE|CAPARAO")
# o que parece municipal mas é entidade privada, associação ou conselho
NAO_MUNICIPAL = re.compile(r"ASSOCIACAO|ASSOC\.|FEDERACAO|SINDICATO|AMUNES|COSEMS|COGEMASES|COLEGIADO|CONSELHO MUNICIPAL")


def tipo_convenente(nome):
    n = norm(nome)
    if CONSORCIO.search(n):
        return "consorcio"
    if NAO_MUNICIPAL.search(n):
        return "outro"
    if ENTE_MUNICIPAL.search(n):
        return "municipal"
    return "outro"


# ---------------------------------------------------------------------------------------------------------------
# Favorecidos com nome abreviado ("FUNDO MUNICIPAL ASSIST.SOCIAL-P.CANARIO", "FMAS STA.MRIA JETIBA")
# ---------------------------------------------------------------------------------------------------------------
_LIGACAO = {"DE", "DO", "DA", "DOS", "DAS", "E"}
_ABREV = None


def _tokens(texto):
    return [t for t in re.split(r"[^A-Z]+", norm(texto)) if t]


def _subsequencia(curto, longo):
    """O token abreviado começa pela mesma letra e suas letras aparecem em ordem no nome inteiro (MRIA em MARIA)."""
    if not curto or curto[0] != longo[0] or len(curto) > len(longo):
        return False
    it = iter(longo)
    return all(ch in it for ch in curto)


def _nomes_significativos():
    global _ABREV
    if _ABREV is None:
        _ABREV = []
        for m in municipios():
            toks = [t for t in _tokens(m["nome"]) if t not in _LIGACAO]
            _ABREV.append((m["nome"], toks))
    return _ABREV


def casa_municipio_abreviado(texto):
    """Casa nome abreviado com o município, exigindo que cada palavra significativa do município tenha uma
    correspondente (inteira, prefixo ou abreviatura por letras) no texto, na mesma ordem. Só devolve se houver um
    único município candidato; em empate, vence o de nome mais longo (Cachoeiro de Itapemirim sobre Itapemirim)."""
    tk = [t for t in _tokens(texto) if t not in _LIGACAO]
    achados = []
    for nome, toks in _nomes_significativos():
        i = 0
        pontos = 0
        for alvo in toks:
            while i < len(tk) and not _subsequencia(tk[i], alvo):
                i += 1
            if i == len(tk):
                break
            pontos += 2 if tk[i] == alvo else 1
            i += 1
        else:
            # várias palavras: exige ao menos uma palavra inteira; uma palavra só: exige a palavra inteira
            if pontos >= 2 * (1 if len(toks) > 1 else 1):
                achados.append((len(toks), pontos, nome))
    if not achados:
        return None
    achados.sort(reverse=True)
    if len(achados) > 1 and achados[0][:2] == achados[1][:2]:
        return None
    return achados[0][2]


def _palavras(nome):
    return len([t for t in _tokens(nome) if t not in _LIGACAO])


def identifica_municipio(texto):
    """Nome inteiro primeiro; se o abreviado achar um município de nome composto mais longo (C.ITAPEMIRIM), ele vence."""
    a, b = casa_municipio(texto), casa_municipio_abreviado(texto)
    if a and b and a != b:
        return b if _palavras(b) > _palavras(a) else a
    return a or b


# ---------------------------------------------------------------------------------------------------------------
# Municípios citados em texto livre (objeto de contrato, histórico de pagamento)
# ---------------------------------------------------------------------------------------------------------------
# Em texto livre só vale o nome inteiro. Nomes que também são palavra comum, bairro, rua ou região exigem contexto
# ("município de", "cidade de", "sede de", ou seguido de /ES), e "Grande Vitória" e "barragem de Fundão" são descartados.
ESTRITO = {"SERRA", "VITORIA", "FUNDAO", "ALEGRE", "CASTELO", "VIANA", "MONTANHA", "PINHEIROS"}      # palavra comum: exige contexto
RISCO_RUA = {"SAO MATEUS", "SANTA TERESA", "ANCHIETA", "PRESIDENTE KENNEDY", "MARECHAL FLORIANO", "SANTA LEOPOLDINA", "SAO GABRIEL DA PALHA"}  # também nome de rua ou bairro
CONTEXTO_ANTES = re.compile(r"(MUNICIPIO|CIDADE|PREFEITURA|SEDE|DISTRITO|REGIONAL|MUNICIPIOS)\s*(DE|DO|DA|DOS|DAS)?\s*$")
CONTEXTO_DEPOIS = re.compile(r"^\s*[/(,\-]\s*ES\b|^\s*/\s*ES\b|^\s*\(ES\)")
VIA_ANTES = re.compile(r"(RUA|AVENIDA|AV|BAIRRO|PRACA|TRAVESSA|ALAMEDA|PARQUE|LOTEAMENTO|CONJUNTO|ESTRADA|LARGO|VILA)\.?\s*(DR|DOUTOR|PRESIDENTE|PROFESSOR|PROF)?\.?\s*$")
DESCARTAR = re.compile(r"GRANDE VITORIA|BARRAGEM (DE|DO) FUNDAO|REGIAO (METROPOLITANA|SERRANA)|RODOVIA DO SOL")


def municipios_no_texto(texto, incertos=False):
    """Municípios do ES citados pelo nome inteiro no texto. Vazio se nenhum; mais de um indica texto intermunicipal.
    Com `incertos=True` devolve também os nomes que apareceram sem o contexto exigido (palavra comum, rua, bairro), para
    que o chamador não tome por único um município quando o texto cita outro que a regra não aceitou."""
    n = " " + norm(texto) + " "
    n = DESCARTAR.sub(lambda m: " " * len(m.group(0)), n)
    achados, duvida = set(), set()
    for chave, nome in _tabela_nomes():
        for m in re.finditer(r"(?<![A-Z])" + re.escape(chave) + r"(?![A-Z])", n):
            antes, depois = n[max(0, m.start() - 28):m.start()], n[m.end():m.end() + 8]
            if chave in ESTRITO:
                if not (CONTEXTO_ANTES.search(antes) or CONTEXTO_DEPOIS.search(depois)):
                    duvida.add(nome)
                    continue
            elif chave in RISCO_RUA and VIA_ANTES.search(antes):
                continue
            achados.add(nome)
            n = n[:m.start()] + " " * (m.end() - m.start()) + n[m.end():]   # o nome já contado não vale de novo (Itapemirim em Cachoeiro de Itapemirim)
    return (achados, duvida) if incertos else achados
