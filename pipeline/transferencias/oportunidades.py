#!/usr/bin/env python3
"""Relatório de oportunidades para um município (Vitória): quanto recebeu do Estado nos últimos anos frente aos outros 77, quanto pleitear e em que frentes,
com os precedentes do que o Estado financiou nos outros municípios. Este módulo só calcula (JSON em data/transferencias/oportunidades-<slug>.json);
o PDF sai de relatorio_oportunidades.py.

Escopo da medida principal, "transferência voluntária à prefeitura" (o dinheiro que o prefeito negocia e que entra no orçamento da cidade):
  A/B convênios e auxílios do cadastro (SIGEFES), pagamentos de 2021 a 2026 (antes de 2021 o pagamento por convênio não é rastreável nos dados abertos);
  C   repasses a município sem convênio, só os de natureza discricionária (cofinanciamento, atenção básica, SAMU, contratualização e transporte
      escolar ficam fora, pela mesma regra do levantamento), de 2021 a 2026;
  fora: emendas parlamentares, entidades privadas, estrutura administrativa do Estado.
O investimento direto do Estado no território (D) entra só como segunda medida e só de 2024 em diante, porque o orçamento passou a informar o município de
forma gradual (3% do investimento em 2021 e 2022, 11% em 2023, 27% em 2024, 30% em 2025 e 39% em 2026): a série longa não é comparável entre anos.

Uso: python3 -I pipeline/transferencias/oportunidades.py [Município]    (padrão: Vitória; requer baixar.py --historico)
"""
import glob
import json
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("GERADO_EM", "2026-12-02")
import comum as c            # noqa: E402
import montar as m           # noqa: E402

ANOS = list(range(2021, 2027))
ULTIMOS = [2024, 2025, 2026]
MESES_JANELA = 18             # janeiro de 2027 a junho de 2028: a vedação eleitoral começa em 1º de julho de 2028
RM = ["Cariacica", "Fundão", "Guarapari", "Serra", "Viana", "Vila Velha"]
SAIDA = os.path.join(c.RAIZ, "data", "transferencias")


def slug(nome):
    return re.sub(r"[^a-z0-9]+", "-", c.norm(nome).lower()).strip("-")


def populacao():
    p = json.load(open(os.path.join(c.AQUI, "populacao-es.json"), encoding="utf-8"))["pop_media"]
    return {x["nome"]: int(p[str(x["ibge"])]) for x in c.municipios()}


# ---------------------------------------------------------------- séries
def convenios_pagos(cv, ex):
    """Pagamentos anuais de convênios e auxílios a prefeituras e fundos municipais, sem emendas, por município e ano."""
    x = ex.merge(cv[["municipio", "tipo_conv", "emenda"]], left_on="CodigoConvenioConcedido", right_index=True, how="left")
    x = x[(x.tipo_conv == "municipal") & x.municipio.notna() & ~x.emenda.fillna(False).astype(bool)]
    return x.pivot_table(index="municipio", columns="ano_pg", values="pago", aggfunc="sum").reindex(columns=ANOS).fillna(0.0)


def repasses(cv):
    """Repasses sem convênio por município e ano, separados em discricionários e regulares (a natureza vale para o Estado todo, por unidade e ação)."""
    d = m.carregar_despesas(cv, anos=range(2019, 2027))
    r = d[d.sem_convenio & d.municipio.notna()].copy()
    r["acao"] = r.Acao.str.replace(r"^PPA DE RAP - ", "", regex=True).str.strip()
    r["ug"] = r.UnidadeGestora.str.replace(r"\s+", " ", regex=True).str.strip()
    m.NATUREZA_ESTADO.clear()
    # a natureza de cada ação é a do levantamento principal (decidida com os pagamentos de 2026); ações que não existem em 2026 são decididas com todos os anos
    for base in (r[r.ano == 2026], r):
        for (ug, acao), g in base.groupby(["ug", "acao"]):
            m.NATUREZA_ESTADO.setdefault((ug, acao), m.natureza_grupo(acao, g))
    r["nat"] = [m.NATUREZA_ESTADO[(u, a)][0] for u, a in zip(r.ug, r.acao)]
    r.attrs["emenda_2026_disc"] = float(r[(r.nat == "disc") & r.emenda & (r.ano == 2026)].pago_total.sum())
    r = r[~r.emenda]
    disc = r[r.nat == "disc"].pivot_table(index="municipio", columns="ano", values="pago_total", aggfunc="sum").reindex(columns=ANOS).fillna(0.0)
    reg = r[r.nat == "reg"].pivot_table(index="municipio", columns="ano", values="pago_total", aggfunc="sum").reindex(columns=ANOS).fillna(0.0)
    return disc, reg, r


def investimento_localizado():
    """Investimento direto do Estado localizado no município pelo orçamento (modalidade 90, grupo 4), 2024 a 2026, sem emendas nem estrutura administrativa."""
    fr = []
    for a in ULTIMOS:
        o = c.ler(f"{c.CACHE}/orcamento-despesa-{a}.csv")
        for k in ("DotacaoAtualizada", "DespesaEmpenhada", "DespesaPaga"):
            o[k] = c.numero(o[k])
        x = m.localizados(o)
        fr.append(x[x.categoria == "investimento"].assign(ano=a))
    f = pd.concat(fr)
    f["ug"] = f.UnidadeGestora.map(m.ug_curta)
    return f


def rank_menor(s, nome):
    """Posição de `nome` contando do menor para o maior (1 = o que menos recebe)."""
    s = s.dropna().sort_values(kind="stable")
    return list(s.index).index(nome) + 1


# ---------------------------------------------------------------- precedentes
CONCEDENTE_TEMA = [          # trecho do nome da unidade gestora, sem acento e em maiúsculas; sigla; tema
    ("SANEAMENTO, HABITACAO E DESENVOLVIMENTO URBANO", "SEDURB", "Obras urbanas (drenagem, pavimentação, orla, ciclovia, contenção)"),
    ("ESPORTES E LAZER", "SESPORT", "Esporte e lazer"),
    ("SECRETARIA DE ESTADO DA EDUCACAO", "SEDU", "Educação"),
    ("AGRICULTURA", "SEAG", "Agricultura e estradas rurais"),
    ("DEPARTAMENTO DE EDIFICACOES E DE RODOVIAS", "DER-ES", "Vias e edificações (DER-ES)"),
    ("SECRETARIA DE ESTADO DO TURISMO", "SETUR", "Turismo"),
    ("HABITACAO DE INTERESSE SOCIAL", "FEHIS", "Habitação de interesse social"),
    ("FUNDO ESTADUAL DE SAUDE", "FES", "Saúde"),
    ("SECRETARIA DE ESTADO DA CULTURA", "SECULT", "Cultura"),
    ("MEIO AMBIENTE", "SEAMA", "Meio ambiente"),
    ("ASSISTENCIA SOCIAL", "SETADES/FEAS", "Assistência social"),
]

SUBTEMAS_SEDURB = [
    ("Ciclovia, mobilidade e sinalização", "CICLOVIA|CICLOFAIXA|MOBILIDADE|TERMINAL|PONTE |VIADUTO|SINALIZ|ACESSO"),
    ("Orla, praças e urbanização", "ORLA|PRACA|URBANIZ|REQUALIFIC|REVITALIZ|PAISAGISM|LAGOA|PARQUE|CALCADA"),
    ("Contenção de encostas e áreas de risco", "CONTENCAO|ENCOSTA|AREA DE RISCO|DESLIZ|MURO DE ARRIMO"),
    ("Drenagem", "DRENAGEM|MACRODRENAGEM|GALERIA|CANAL"),
    ("Pavimentação", "PAVIMENT|ASFALT|RECAPEAMENTO|BLOQUETE|RODOVIA|ESTRADA"),
    ("Saneamento e esgoto", "ESGOTO|SANEAMENTO|AGUA"),
]


def sigla_concedente(ug):
    u = c.norm(ug)
    for chave, sigla, _ in CONCEDENTE_TEMA:
        if chave in u:
            return sigla
    return "Outros"


def catalogo_convenios(cv):
    """Convênios e auxílios com prefeituras e fundos municipais celebrados de 2021 em diante, sem emendas, com concedente, subtema, prazo e execução."""
    x = cv[(cv.tipo_conv == "municipal") & ~cv.emenda.astype(bool) & (cv.celebracao >= "2021-01-01") & (cv.pactuado > 0)].copy()
    x["obj"] = x.apply(m._objeto_instrumento, axis=1).map(lambda t: re.sub(r"\s+", " ", str(t)).strip())
    x["N"] = x.obj.map(c.norm)
    x["ug"] = x.ugNome.map(m.ug_curta)
    x["sigla"] = x.ugNome.map(sigla_concedente)
    x["meses"] = ((x.fim - x.inicio).dt.days / 30.4).round()
    x["pct_pago"] = (x.pago_acum / x.pactuado).clip(upper=1.0)

    def sub(r):
        if r.sigla != "SEDURB":
            return ""
        for k, p in SUBTEMAS_SEDURB:
            if re.search(p, r.N):
                return k
        return "Outras obras urbanas"
    x["subtema"] = x.apply(sub, axis=1)
    return x


def resumo_grupo(g, corte_execucao="2025-06-30"):
    """Estatísticas de um grupo de convênios: quantidade, municípios, valores, vigência e execução dos que começaram há mais de 18 meses."""
    ant = g[g.inicio <= corte_execucao]
    rap = ant[ant.meses <= MESES_JANELA]
    return {"rapidos": {"n": int(len(rap)), "mediana": float(rap.pactuado.median()) if len(rap) else None, "p75": float(rap.pactuado.quantile(.75)) if len(rap) else None,
                        "pct_90": float((rap.pct_pago >= 0.9).mean()) if len(rap) else None}, **{"n": int(len(g)), "municipios": int(g.municipio.nunique()), "pactuado": float(g.pactuado.sum()),
            "mediana": float(g.pactuado.median()), "p25": float(g.pactuado.quantile(.25)), "p75": float(g.pactuado.quantile(.75)),
            "maximo": float(g.pactuado.max()), "meses_vigencia": float(g.meses.median()) if g.meses.notna().any() else None,
            "n_antigos": int(len(ant)), "pct_pago_mediano": float(ant.pct_pago.median()) if len(ant) else None,
            "pct_90": float((ant.pct_pago >= 0.9).mean()) if len(ant) else None}}


def exemplo(r):
    return {"cod": int(r.name), "municipio": r.municipio, "ano": int(r.celebracao.year), "concedente": r.ug, "valor": float(r.pactuado),
            "pago": float(r.pago_acum), "situacao": r.situacao, "inicio": str(r.inicio)[:10], "fim": str(r.fim)[:10],
            "objeto": m.corta(m.limpa_objeto(r.obj), 230)}


def busca(x, regex, sigla=None, n=3, valor_max=None):
    """Precedentes que casam com `regex` no objeto: os de maior valor, um por município, para mostrar variedade."""
    t = x[x.N.str.contains(regex, regex=True)]
    if sigla:
        t = t[t.sigla.isin(sigla if isinstance(sigla, (list, tuple, set)) else [sigla])]
    if valor_max:
        t = t[t.pactuado <= valor_max]
    t = t.sort_values("pactuado", ascending=False).drop_duplicates("municipio")
    return t, [exemplo(r) for _, r in t.head(n).iterrows()]


def convenios_outros_convenentes(cv, regex, ug_regex=None, desde="2021-01-01", n=6):
    """Convênios com entidades (OSC, institutos) e cadastro sem município, para temas em que o Estado financia a execução e não a prefeitura."""
    t = cv[(cv.celebracao >= desde) & (cv.pactuado > 0)].copy()
    t["obj"] = t.apply(m._objeto_instrumento, axis=1).map(lambda s: re.sub(r"\s+", " ", str(s)).strip())
    t = t[t.obj.map(c.norm).str.contains(regex, regex=True)]
    if ug_regex:
        t = t[t.ugNome.map(c.norm).str.contains(ug_regex, regex=True)]
    return [{"convenente": m.titulo(re.sub(r"\s+", " ", r.nomeConcedenteConvenente).strip()), "concedente": m.ug_curta(r.ugNome), "valor": float(r.pactuado),
             "ano": int(r.celebracao.year), "emenda": bool(r.emenda), "objeto": m.corta(m.limpa_objeto(r.obj), 200)}
            for _, r in t.sort_values("celebracao", ascending=False).head(n).iterrows()], int(len(t))


# ---------------------------------------------------------------- cálculo principal
def principal(alvo="Vitória"):
    pop = populacao()
    cv, ex = m.montar_convenios()
    conv = convenios_pagos(cv, ex)
    disc, reg, r = repasses(cv)
    nomes = [x["nome"] for x in c.municipios()]
    conv, disc, reg = (t.reindex(nomes).fillna(0.0) for t in (conv, disc, reg))
    vol = conv + disc
    P = pd.Series(pop).reindex(nomes)
    micro = {x["nome"]: x["micro"] for x in c.municipios()}

    ctx = {}
    for f in glob.glob(os.path.join(SAIDA, "m", "*.json")):
        d = json.load(open(f, encoding="utf-8"))
        ctx[d["nome"]] = {"rcl": d["contexto"]["rcl"], "constitucionais": d["constitucionais"]["total"]}
    rcl = pd.Series({k: v["rcl"] for k, v in ctx.items()}).reindex(nomes)
    cons = pd.Series({k: v["constitucionais"] for k, v in ctx.items()}).reindex(nomes)

    inv = investimento_localizado()
    inv_mun = inv.groupby(["municipio", "ano"]).DespesaPaga.sum().unstack().reindex(index=nomes, columns=ULTIMOS).fillna(0.0)
    cais = inv[(inv.municipio == alvo) & inv.Acao.str.contains("CAIS DAS ARTES", case=False)].groupby("ano").DespesaPaga.sum().reindex(ULTIMOS).fillna(0.0)

    outros = [n for n in nomes if n != alvo]
    tot = vol[ANOS].sum(axis=1)
    pc = tot / P
    pc_ano = vol.div(P, axis=0)
    pc_medio_ult = vol[ULTIMOS].sum(axis=1) / P / len(ULTIMOS)         # média anual por habitante nos três últimos anos

    # ------------------------------------------------ lentes
    def lente(chave, titulo, serie, formato, nota):
        s = serie.dropna()
        return {"chave": chave, "titulo": titulo, "valor": float(s[alvo]), "posicao": rank_menor(s, alvo), "de": int(len(s)), "mediana": float(s.median()),
                "media": float(s.mean()), "formato": formato, "nota": nota,
                "menores": [[k, float(v)] for k, v in s.sort_values().head(4).items()]}
    inv_pc = inv_mun.sum(axis=1) / P
    inv_sem_cais = (inv_mun.sum(axis=1) - pd.Series({alvo: cais.sum()}).reindex(nomes).fillna(0.0)) / P
    lentes = [
        lente("pc_6", "Transferências voluntárias por habitante, 2021 a 2026", pc, "reais", "Convênios, auxílios e repasses discricionários pagos à prefeitura."),
        lente("pc_4", "Transferências voluntárias por habitante, 2023 a 2026", vol[[2023, 2024, 2025, 2026]].sum(axis=1) / P, "reais", "Só os quatro últimos exercícios."),
        lente("pc_26", "Transferências voluntárias por habitante, 2026", vol[2026] / P, "reais", "Pago até 02/12/2026."),
        lente("rcl", "Transferências voluntárias em relação à receita corrente líquida (média anual, 2021 a 2026)", (tot / 6) / rcl * 100, "pct",
              "Mede o peso da transferência no orçamento da prefeitura; Vitória tem receita alta, o que reduz a razão."),
        lente("icms", "Transferências voluntárias de 2026 em relação ao que o município recebe do Estado por repasse constitucional", vol[2026] / cons * 100, "pct",
              "Quanto o Estado devolve em convênios e repasses discricionários para cada R$ 100 de repasse constitucional (ICMS, IPVA, IPI, FUNDEB e outros)."),
        lente("vol_inv", "Voluntárias mais investimento direto localizado por habitante, 2024 a 2026", (vol[ULTIMOS].sum(axis=1) + inv_mun.sum(axis=1)) / P, "reais",
              "Inclui obras do Estado no território; o orçamento só localiza parte delas (30% em 2025, 39% em 2026)."),
        lente("inv", "Investimento direto do Estado localizado, por habitante, 2024 a 2026", inv_pc, "reais", "Inclui o Cais das Artes (R$ 137,7 milhões), obra do Estado."),
        lente("inv_sem", "Investimento direto localizado, por habitante, sem o Cais das Artes", inv_sem_cais, "reais", "O Cais das Artes é equipamento cultural do próprio Estado, não obra para a prefeitura."),
        lente("reg", "Repasses regulares e vinculados por habitante, 2021 a 2026 (fora do total do levantamento)", reg[ANOS].sum(axis=1) / P, "reais",
              "Cofinanciamento, atenção básica, SAMU, contratualização: critério legal, não negociação."),
    ]
    rcl_pc = (rcl / P)

    # ------------------------------------------------ série do município e do Estado
    serie = []
    for a in ANOS:
        s = vol[a]
        serie.append({"ano": a, "estado": float(s.sum()), "alvo": float(s[alvo]), "conv": float(conv.loc[alvo, a]), "rep": float(disc.loc[alvo, a]),
                      "pc_alvo": float(s[alvo] / P[alvo]), "pc_mediana": float((s / P).median()), "pc_p25": float((s / P).quantile(.25)),
                      "pc_media_outros": float(s[outros].sum() / P[outros].sum()), "reg_alvo": float(reg.loc[alvo, a]),
                      "participacao_alvo": float(s[alvo] / s.sum()), "posicao_alvo": int(rank_menor(s / P, alvo))})
    pop_share = float(P[alvo] / P.sum())
    cons_share = float(cons[alvo] / cons.sum())
    rcl_share = float(rcl[alvo] / rcl.sum())

    # ------------------------------------------------ cenários: estoque acumulado e fluxo dos 18 meses
    grandes = [n for n in outros if P[n] >= 100000]
    refs = [
        ("mediana", "Mediana dos outros 77 municípios", float(pc[outros].median())),
        ("media", "Média dos outros 77, ponderada pela população", float(tot[outros].sum() / P[outros].sum())),
        ("p25", "Primeiro quartil dos outros 77 (os 25% que menos recebem)", float(pc[outros].quantile(.25))),
        ("grandes", f"Mediana das {len(grandes)} outras cidades com 100 mil habitantes ou mais", float(pc[grandes].median())),
        ("rm", "Mediana dos seis outros municípios da Região Metropolitana", float(pc[RM].median())),
    ]
    estoque = [{"chave": k, "titulo": t, "pc": v, "devido": max(0.0, v * P[alvo] - tot[alvo])} for k, t, v in refs]
    for k, t, share in (("pop", "Paridade populacional: o município recebe a sua parcela da população do Estado", pop_share),
                        ("icms", "Paridade pelo peso nos repasses constitucionais (proxy do peso econômico)", cons_share)):
        estoque.append({"chave": k, "titulo": t, "pc": float(share * tot.sum() / P[alvo]), "devido": max(0.0, share * float(tot.sum()) - float(tot[alvo])), "parcela": share})
    fluxo_estado_ano = float(vol[2026].sum())
    fluxo_estado_janela = fluxo_estado_ano * MESES_JANELA / 12
    paridade = pop_share * fluxo_estado_janela
    fluxo_ref = [
        ("grandes", f"Piso: igualar a mediana das {len(grandes)} outras cidades com 100 mil habitantes ou mais", float(pc_medio_ult[grandes].median())),
        ("pop", "Central: receber a parcela da população no fluxo anual do Estado", float(paridade / P[alvo] / (MESES_JANELA / 12))),
        ("mediana", "Alto: igualar a mediana dos outros 77 municípios", float(pc_medio_ult[outros].median())),
    ]
    fluxo = []
    for k, t, v in fluxo_ref:
        pedido = v * P[alvo] * MESES_JANELA / 12
        fluxo.append({"chave": k, "titulo": t, "pc_ano": v, "pedido": float(pedido), "sobre_fluxo_estado": float(pedido / fluxo_estado_janela)})
    cenarios = {"estoque": estoque, "fluxo": fluxo, "paridade_populacional_18m": float(paridade), "fluxo_estado_ano": fluxo_estado_ano,
                "recebido_6_anos": float(tot[alvo]), "estado_6_anos": float(tot.sum()), "pop_share": pop_share, "cons_share": cons_share, "rcl_share": rcl_share,
                "janela_meses": MESES_JANELA, "grandes": grandes}

    # entre os municípios de receita por habitante alta, a posição de quem recebe menos
    ricos_n = [n for n in rcl_pc.sort_values(ascending=False).index[:12]]
    ricos = [{"nome": n, "rcl_pc": float(rcl_pc[n]), "pc": float(pc[n]), "pop": int(P[n])} for n in sorted(ricos_n, key=lambda k: pc[k])]

    # ------------------------------------------------ ranking completo
    ranking = []
    for n in sorted(nomes, key=lambda k: pc[k]):
        ranking.append({"nome": n, "micro": micro[n], "pop": int(P[n]), "total": float(tot[n]), "conv": float(conv.loc[n, ANOS].sum()), "rep": float(disc.loc[n, ANOS].sum()),
                        "pc": float(pc[n]), "pc_26": float(vol.loc[n, 2026] / P[n]), "rcl_pc": float(rcl_pc[n])})
    pares = [n for n in ["Vitória", "Serra", "Vila Velha", "Cariacica", "Guarapari", "Viana", "Fundão", "Cachoeiro de Itapemirim", "Linhares", "Colatina", "São Mateus", "Aracruz"]]
    pares_ano = {n: {"pop": int(P[n]), "anos": [float(vol.loc[n, a]) for a in ANOS], "pc": float(pc[n])} for n in pares}

    # ------------------------------------------------ precedentes
    x = catalogo_convenios(cv)
    por_concedente = []
    for _, sigla, tema in CONCEDENTE_TEMA:
        g = x[x.sigla == sigla]
        if len(g):
            por_concedente.append({"sigla": sigla, "tema": tema, **resumo_grupo(g), "alvo": int((g.municipio == alvo).sum())})
    por_concedente.sort(key=lambda k: -k["pactuado"])
    sed = x[x.sigla == "SEDURB"]
    por_subtema = [{"subtema": k, **resumo_grupo(g)} for k, g in sed.groupby("subtema")]
    por_subtema.sort(key=lambda k: -k["pactuado"])
    maiores = [exemplo(r) | {"sigla": r.sigla} for _, r in x.sort_values("pactuado", ascending=False).head(18).iterrows()]

    sem_alvo = x[x.municipio != alvo]
    precedentes = {}
    def ficha(chave, regex, sigla=None, valor_max=None, n=3, base=None):
        t, ex_ = busca(sem_alvo if base is None else base, regex, sigla, n, valor_max)
        precedentes[chave] = {"resumo": resumo_grupo(t) if len(t) else None, "exemplos": ex_}
    ficha("drenagem_pavimentacao", "DRENAGEM|PAVIMENT|RECAPEAMENTO|ASFALT", "SEDURB")
    ficha("orla_urbanizacao", "ORLA|REQUALIFIC|REVITALIZ|URBANIZ|PRACA|PAISAGISM", "SEDURB")
    ficha("mobilidade", "CICLOVIA|CICLOFAIXA", None, n=5)
    ficha("encostas", "CONTENCAO|ENCOSTA|AREA DE RISCO|DESLIZ|MURO DE ARRIMO", None)
    ficha("esporte", "QUADRA|GINASIO|ESPORT|ARENA|CAMPO|PISTA|ACADEMIA|COMPLEXO", "SESPORT")
    ficha("educacao", "ESCOLA|CMEI|CRECHE|EDUCACAO|REFORMA|CONSTRUCAO|AMPLIACAO", "SEDU")
    ficha("saude", "UPA|UBS|UNIDADE|HOSPITAL|AMBULANCIA|EQUIPAMENTO|SAUDE", "FES")
    ficha("turismo_cultura", "TURIS|CULTUR|TEATRO|MUSEU|EVENTO|FESTA|ORLA|PRACA|ESPACO", ["SETUR", "SECULT"])
    ficha("habitacao", "HABITA|REURB|REGULARIZACAO FUNDIARIA|MORADIA|UNIDADES HABITACIONAIS", "FEHIS")
    ficha("der", "ACESSO|VIA URBANA|RODOVIA|PONTE|VIADUTO|AVENIDA|ESTRADA", "DER-ES")
    rua, n_rua = convenios_outros_convenentes(cv, "SITUACAO DE RUA|POPULACAO DE RUA|MORADORES? DE RUA|CENTRO POP|ABRIGO INSTITUCIONAL|ACOLHIMENTO INSTITUCIONAL PROVISORIO|ALBERGUE", "ASSISTENCIA SOCIAL|TRABALHO|COMBATE E ERRADICACAO", n=8)
    transito, n_transito = convenios_outros_convenentes(cv, "TRANSITO|SEGURANCA VIARIA|SINALIZACAO|SEMAFOR", "TRANSITO|DETRAN", desde="2014-01-01", n=8)
    precedentes["situacao_rua"] = {"exemplos": rua, "n": n_rua}
    precedentes["transito"] = {"exemplos": transito, "n": n_transito}

    # repasses a prefeituras cujo histórico de pagamento cita a população em situação de rua (qualquer natureza)
    rr = r[r.HistoricoDocumento.map(c.norm).str.contains("SITUACAO DE RUA|POPULACAO DE RUA|CENTRO POP|MORADORES DE RUA")]
    rua_rep = []
    for (ano, mun_, acao, nat), g in rr.groupby(["ano", "municipio", "acao", "nat"]):
        if g.pago_total.sum() > 0:
            rua_rep.append({"ano": int(ano), "municipio": mun_, "acao": m.titulo(acao) if acao.isupper() else acao, "natureza": "regular" if nat == "reg" else "discricionária",
                            "valor": float(g.pago_total.sum()), "historico": m.corta(re.sub(r"\s+", " ", str(g.HistoricoDocumento.iloc[0])), 170)})
    rua_rep.sort(key=lambda k: -k["valor"])
    precedentes["situacao_rua"]["repasses"] = rua_rep[:10]

    # repasses sem convênio discricionários: programas e valor para quem recebeu (2024 a 2026), com o que Vitória recebeu
    rd = r[(r.nat == "disc") & r.ano.isin(ULTIMOS)]
    programas = []
    for (ug, acao), g in rd.groupby(["ug", "acao"]):
        programas.append({"ug": m.ug_curta(ug), "acao": m.titulo(acao) if acao.isupper() else acao, "pago": float(g.pago_total.sum()), "municipios": int(g.municipio.nunique()),
                          "alvo": float(g[g.municipio == alvo].pago_total.sum())})
    programas.sort(key=lambda k: -k["pago"])

    # Fundo Cidades (Fundo Estadual de Apoio ao Desenvolvimento Municipal): o repasse discricionário mais amplo, com a posição do município
    fc = r[r.ug.str.contains("APOIO AO DESENVOLVIMENTO MUNICIPAL", case=False) & r.ano.between(2022, 2026)]
    fc_mun = fc.groupby("municipio").pago_total.sum().reindex(nomes).fillna(0.0)
    fundo_cidades = {"total": float(fc_mun.sum()), "municipios": int((fc_mun > 0).sum()), "alvo": float(fc_mun[alvo]), "alvo_pc": float(fc_mun[alvo] / P[alvo]),
                     "por_ano": {str(a): float(fc[fc.ano == a].pago_total.sum()) for a in range(2022, 2027)},
                     "mediana_pc": float((fc_mun / P).median()), "posicao_menor": rank_menor(fc_mun / P, alvo),
                     "pares": {n: {"total": float(fc_mun[n]), "pc": float(fc_mun[n] / P[n])} for n in ["Serra", "Vila Velha", "Cariacica", "Guarapari", "Viana"]},
                     "sem_recurso": [n for n in nomes if fc_mun[n] == 0]}

    # investimento direto: ações com maior valor localizado (2024 a 2026) e o que o município tem
    dir_ = []
    for (ug, acao), g in inv.groupby(["ug", "Acao"]):
        dir_.append({"ug": ug, "acao": m.titulo(acao) if acao.isupper() else acao, "pago": float(g.DespesaPaga.sum()), "municipios": int(g.municipio.nunique()),
                     "alvo": float(g[g.municipio == alvo].DespesaPaga.sum())})
    dir_.sort(key=lambda k: -k["pago"])

    # convênios que o município já tem (para mostrar o que existe)
    ja = x[x.municipio == alvo]
    ja_conv = [exemplo(r) for _, r in ja.sort_values("pactuado", ascending=False).iterrows()]

    est = json.load(open(os.path.join(SAIDA, "index.json"), encoding="utf-8"))
    saida = {
        "alvo": alvo, "gerado_em": est["estado"]["gerado_em"], "janela": [ANOS[0], ANOS[-1]], "populacao": int(P[alvo]), "populacao_total": int(P.sum()),
        "pop_share": pop_share, "rcl_pc_alvo": float(rcl_pc[alvo]), "rcl_pc_mediana": float(rcl_pc.median()), "rcl_pc_posicao_menor": rank_menor(rcl_pc, alvo), "ricos": ricos,
        "serie": serie, "lentes": lentes, "cenarios": cenarios, "ranking": ranking, "pares": pares_ano, "por_concedente": por_concedente, "por_subtema": por_subtema,
        "maiores": maiores, "precedentes": precedentes, "programas_rep": programas[:12], "investimento_direto": dir_[:14], "convenios_do_alvo": ja_conv, "fundo_cidades": fundo_cidades,
        "cais_das_artes": {"2024": float(cais[2024]), "2025": float(cais[2025]), "2026": float(cais[2026])},
        "cobertura_localizacao": {"2021": 0.03, "2022": 0.03, "2023": 0.11, "2024": 0.27, "2025": 0.30, "2026": 0.39},
        "taxa_execucao_2026": float(est["estado"]["projecao_2027"]["taxa_execucao_2026"]), "n_convenios_catalogo": int(len(x)), "pactuado_catalogo": float(x.pactuado.sum()),
    }
    os.makedirs(SAIDA, exist_ok=True)
    caminho = os.path.join(SAIDA, f"oportunidades-{slug(alvo)}.json")
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=1)
    print("gravado", caminho)
    return saida


if __name__ == "__main__":
    principal(sys.argv[1] if len(sys.argv) > 1 else "Vitória")
