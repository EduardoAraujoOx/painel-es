#!/usr/bin/env python3
"""Monta, por município capixaba, o diagnóstico das transferências do Estado (convênios, auxílios, emendas e
repasses sem convênio, entre eles os de fundo a fundo), a partir de .cache/transferencias/ (ver baixar.py).

Dois blocos, que não se somam por construção:
  A. Instrumentos formais (convênios, termos de fomento/colaboração, auxílios e subvenções) cadastrados no SIGEFES,
     com objeto, vigência (já com os aditivos de prazo), valor pactuado (concessão + aditivos), pago acumulado,
     pago em 2026 e saldo a liberar.
  B. Repasses sem instrumento no cadastro (CodigoConvenioConcedido = 0) classificados pelo orçamento como
     Transferências a Municípios (modalidade 40), Fundo a Fundo (41) ou Execução Delegada a Municípios (42, o transporte
     escolar): empenhado e pago em 2026 por
     fundo e ação, mais o cofinanciamento da assistência social (SETADES) e os restos a pagar.

Regras que importam para ler os números (conferidas nos dados, ver README):
  - valorConcessao é o valor original; valorTotalAditivos é acréscimo. Pactuado = concessão + aditivos.
  - dataFimVigencia do cadastro é a data original; os aditivos de prazo a prorrogam. Vigência efetiva = a maior data.
  - O saldo a liberar só conta instrumentos vigentes ou a iniciar. Instrumento com vigência encerrada e saldo
    positivo é mostrado à parte, como "saldo sem vigência" (pode ter sido executado por outra via ou não executado).
  - Rescindido ou cancelado: saldo zero.

Uso: GERADO_EM=2026-12-02 python3 pipeline/transferencias/montar.py
"""
import collections
import glob
import re
import unicodedata
import json
import os
import sys
from datetime import date, datetime

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comum as c  # noqa: E402

SAIDA = os.path.join(c.RAIZ, "data", "transferencias")
HOJE = pd.Timestamp(os.environ.get("GERADO_EM") or date.today().isoformat())
ANO = HOJE.year
C = c.CACHE + "/"


def carregar_convenios():
    cv = pd.concat([c.ler(f) for f in sorted(glob.glob(C + "convenios-20*.csv"))]).drop_duplicates("cod").set_index("cod")
    ad = pd.concat([c.ler(f) for f in sorted(glob.glob(C + "aditivos-20*.csv"))])
    ad["v"] = c.numero(ad.valorConcessao)
    ad["cp"] = c.numero(ad.valorContrapartida)
    ad["fim"] = c.data(ad.datafimvigencia)
    por_conv = ad.groupby("codConvenio").agg(ad_valor=("v", "sum"), ad_cp=("cp", "sum"), ad_fim=("fim", "max"), n_ad=("v", "size"))
    cv = cv.join(por_conv)
    cv["n_ad"] = cv.n_ad.fillna(0).astype(int)
    cv["valor_orig"] = c.numero(cv.valorConcessao)
    cv["aditivos"] = pd.concat([c.numero(cv.valorTotalAditivos), cv.ad_valor.fillna(0)], axis=1).max(axis=1)
    cv["pactuado"] = cv.valor_orig + cv.aditivos
    cv["contrapartida"] = c.numero(cv.valorContrapartida)
    cv["inicio"] = c.data(cv.dataInicioVigencia).fillna(c.data(cv.dataCelebracao))
    cv["fim_orig"] = c.data(cv.dataFimVigencia)
    cv["fim"] = cv[["fim_orig", "ad_fim"]].max(axis=1)
    cv["celebracao"] = c.data(cv.dataCelebracao)
    for k, col in (("rescisao", "dataRescisao"), ("cancelamento", "dataCancelamento"), ("conclusao", "dataConclusao")):
        cv[k] = c.data(cv[col])
    emendas = set(c.ler(C + "emendas-convenios.csv").cod)
    cv["emenda"] = cv.index.isin(emendas)
    return cv


def carregar_pagamentos():
    ex = pd.concat([c.ler(f).assign(arq=os.path.basename(f)) for f in sorted(glob.glob(C + "exec-20*.csv")) if os.path.getsize(f) > 10])
    ex["pago"] = c.numero(ex.ValorPago) + c.numero(ex.ValorRap)
    ex["data_pg"] = c.data(ex.DataPagamento)
    ex["ano_pg"] = ex.data_pg.dt.year.fillna(ex.Ano.astype(float)).astype(int)
    ex["mun_oficial"] = ex.Modalidade.str.contains("MUNIC")
    ex["favn"] = ex.Favorecido.map(c.norm)
    return ex


def mapa_cnpj_raiz(cv):
    """Raiz do CNPJ (8 dígitos) -> município, aprendida dos convenentes que trazem o nome da cidade."""
    t = {}
    for cnpj, nome in zip(cv.codConcedenteConvenente, cv.nomeConcedenteConvenente):
        if c.tipo_convenente(nome) == "municipal":
            m = c.identifica_municipio(nome)
            d = "".join(ch for ch in str(cnpj) if ch.isdigit())
            if m and len(d) == 14:
                t.setdefault(d[:8], m)
    return t


def situacao(r):
    if pd.notna(r.cancelamento):
        return "Cancelado"
    if pd.notna(r.rescisao):
        return "Rescindido"
    if pd.notna(r.conclusao) and r.conclusao <= HOJE:
        return "Concluído"
    if r.inicio > HOJE:
        return "A iniciar"
    if r.fim >= HOJE:
        return "Vigente"
    return "Vigência encerrada"


def tira_duplicados(cv):
    """O mesmo ajuste às vezes é cadastrado duas vezes (por exemplo, na Secretaria de Governo e no Fundo sobre Drogas), com o mesmo processo estadual, o
    mesmo município e o mesmo valor; só um dos cadastros recebe os pagamentos e o outro fica com saldo fantasma. Dentro do grupo (município, processo, valor)
    fica o cadastro com pagamentos (ou, sem pagamentos, o vigente e mais recente); os demais são descartados se não têm pagamento algum."""
    proc = cv.numProcessoEstadual.astype(str).str.strip()
    chave = cv.municipio.astype(str) + "|" + proc + "|" + cv.pactuado.round(2).astype(str)
    valido = cv.municipio.notna() & proc.ne("") & (cv.pactuado > 0)
    descartar = []
    for _, g in cv[valido].groupby(chave[valido]):
        if len(g) < 2:
            continue
        g = g.assign(_p=g.pago_acum > 0, _v=g.situacao.eq("Vigente"), _i=g.inicio).sort_values(["_p", "_v", "_i"], ascending=False)
        descartar += [i for i, r in g.iloc[1:].iterrows() if r.pago_acum == 0 and r.pago_ano == 0]
    cv.attrs["duplicados_descartados"] = len(descartar)
    return cv.drop(index=descartar)


def montar_convenios():
    cv = carregar_convenios()
    ex = carregar_pagamentos()
    g = ex.groupby("CodigoConvenioConcedido")
    cv["pago_acum"] = g.pago.sum().reindex(cv.index).fillna(0.0)
    cv["pago_ano"] = ex[ex.ano_pg == ANO].groupby("CodigoConvenioConcedido").pago.sum().reindex(cv.index).fillna(0.0)
    cv["m_oficial"] = g.mun_oficial.max().reindex(cv.index)
    cv["tipo_conv"] = cv.nomeConcedenteConvenente.map(c.tipo_convenente)
    # entidades de modalidade 40/41 cujo nome não parece ente municipal entram como municipais pelo critério (a)
    cv.loc[(cv.m_oficial == True) & (cv.tipo_conv == "outro"), "tipo_conv"] = "municipal"  # noqa: E712
    cv.loc[(cv.m_oficial == False) & (cv.tipo_conv == "municipal"), "tipo_conv"] = "outro"  # noqa: E712
    raiz = mapa_cnpj_raiz(cv)
    # município: nome do convenente; senão favorecido do pagamento; senão raiz do CNPJ
    fav_mun = ex[ex.mun_oficial].assign(m=lambda d: d.Favorecido.map(c.identifica_municipio)).dropna(subset=["m"]).groupby("CodigoConvenioConcedido").m.first()
    cv["municipio"] = cv.nomeConcedenteConvenente.map(c.identifica_municipio)
    cv["municipio"] = cv.municipio.fillna(pd.Series(fav_mun)).fillna(
        cv.codConcedenteConvenente.map(lambda d: raiz.get("".join(ch for ch in str(d) if ch.isdigit())[:8])))
    # critério (a) só vale quando se consegue dizer de que município é; senão é entidade privada paga por engano na modalidade 40
    cv.loc[(cv.tipo_conv == "municipal") & cv.municipio.isna(), "tipo_conv"] = "outro"
    cv["situacao"] = cv.apply(situacao, axis=1)
    # Os pagamentos por convênio só existem de forma contínua nos dados abertos a partir de 2021 (2013-2015 vazios,
    # 2016-2020 com poucos registros). Antes disso o pago acumulado é desconhecido, não zero.
    cv["rastreavel"] = cv.celebracao >= pd.Timestamp("2021-01-01")
    cv["saldo"] = (cv.pactuado - cv.pago_acum).clip(lower=0).where(cv.rastreavel, float("nan"))
    cv["saldo_a_liberar"] = cv.saldo.where(cv.situacao.isin(["Vigente", "A iniciar"]), 0.0)
    cv["saldo_sem_vigencia"] = cv.saldo.where(cv.situacao == "Vigência encerrada", 0.0)
    return tira_duplicados(cv), ex



# ---------------------------------------------------------------------------------------------------------------
# Bloco B: repasses sem instrumento no cadastro
# ---------------------------------------------------------------------------------------------------------------
def carregar_despesas(cv, anos=(2025, 2026)):
    d = pd.concat([c.ler(C + f"despesas-municipios-{a}.csv") for a in anos], ignore_index=True)
    for k in ("ValorEmpenho", "ValorPago", "ValorRap"):
        d[k] = c.numero(d[k])
    d["ano"] = d.Ano.astype(int)
    d["cnpj"] = d.CpfCnpjNis.str.replace(r"\D", "", regex=True)
    d["municipio"] = d.Favorecido.map(c.identifica_municipio)
    # favorecido sem a cidade no nome (ex.: FUNMPDEC): CNPJ já visto com a cidade, ou raiz do CNPJ
    exato = d.dropna(subset=["municipio"]).groupby("cnpj").municipio.first()
    raiz = mapa_cnpj_raiz(cv)
    d["municipio"] = d.municipio.fillna(d.cnpj.map(exato)).fillna(d.cnpj.map(lambda x: raiz.get(x[:8])))
    # último recurso: a cidade citada no histórico do documento de pagamento (poucas linhas, valores pequenos)
    # só vale quando o CNPJ aponta para uma única cidade em todos os seus históricos; se divergir, fica sem município
    falta = d.municipio.isna()
    hist = d[falta].assign(h=d[falta].HistoricoDocumento.map(c.identifica_municipio)).dropna(subset=["h"]).groupby("cnpj").h.agg(lambda s: set(s))
    unico = {k: next(iter(v)) for k, v in hist.items() if len(v) == 1}
    d.loc[falta, "municipio"] = d.loc[falta, "cnpj"].map(unico)
    d["sem_convenio"] = d.CodigoConvenioConcedido.isin(["0", ""])
    marca = d[d.Emenda.str.strip().ne("")].drop_duplicates("DocumentoEmpenho").set_index("DocumentoEmpenho").Emenda.str.strip()
    d["emenda_cod"] = d.DocumentoEmpenho.map(marca).fillna("")
    d["emenda"] = d.emenda_cod.ne("")
    d["pago_total"] = d.ValorPago + d.ValorRap
    return d


def empenho_a_pagar(d):
    """Por empenho do ano corrente: empenhado menos pago no próprio ano (sem restos a pagar). Nunca negativo."""
    x = d[(d.ano == ANO) & d.DocumentoEmpenho.str.startswith(str(ANO))]
    g = x.groupby(["DocumentoEmpenho"]).agg(emp=("ValorEmpenho", "sum"), pg=("ValorPago", "sum"))
    return (g.emp - g.pg).clip(lower=0)


def montar_regulares(d):
    """Bloco B do ano corrente, por município e linha de repasse (unidade gestora + ação)."""
    x = d[(d.ano == ANO) & d.sem_convenio].copy()
    ne = empenho_a_pagar(d[d.sem_convenio])
    x["a_pagar_ne"] = x.DocumentoEmpenho.map(ne)
    # cada empenho entra uma vez: atribui o saldo à primeira linha do empenho que traga ValorEmpenho
    primeira = x[x.ValorEmpenho != 0].drop_duplicates("DocumentoEmpenho").index
    x["a_pagar"] = 0.0
    x.loc[primeira, "a_pagar"] = x.loc[primeira, "a_pagar_ne"].fillna(0.0)
    x["acao"] = x.Acao.str.replace(r"^PPA DE RAP - ", "", regex=True).str.strip()
    x["ug"] = x.UnidadeGestora.str.replace(r"\s+", " ", regex=True).str.strip()
    return x


def constitucionais():
    d = c.ler(C + f"constitucionais-{ANO}.csv")
    cols = ["IcmsTotal", "Ipi", "Ipva", "FundoReducaoDesigualdades", "CotaParteCide", "CompensacaoFinanceira"]
    for k in cols:
        d[k] = c.numero(d[k])
    d["total"] = d[cols].sum(axis=1)
    d["CodMunicipio"] = d.CodMunicipio.astype(int)
    return d.groupby("CodMunicipio").agg(total=("total", "sum"), mes=("Mes", lambda s: int(s.astype(int).max())))


def cofinanciamento():
    f = glob.glob(C + "cofinanciamento-*.csv")[0]
    d = c.ler(f)
    d["v"] = c.numero(d.valor)
    d["municipio"] = d.municipio.map(c.identifica_municipio)
    return d[d.ano == str(ANO)].groupby("municipio").v.sum()


# ---------------------------------------------------------------------------------------------------------------
# Bloco C: o que o município declarou ao TCE-ES (CidadES) e perspectivas
# ---------------------------------------------------------------------------------------------------------------
def _tce_receitas(ano):
    r = pd.read_csv(C + f"municipios-receitas-{ano}.csv", sep=";", encoding="latin1", dtype=str)
    for k in ("PrevisaoInicial", "PrevisaoAtualizada", "Arrecadada"):
        r[k] = pd.to_numeric(r[k].str.replace(",", "."), errors="coerce").fillna(0.0)
    r["mes"] = r.Mes.astype(int)
    r["municipio"] = r.EsferaAdministrativa.map(c.identifica_municipio)
    est = r.CodigoEspecie.eq("2")
    corr = r.CodigoCategoria.eq("1") & r.CodigoOrigem.eq("7") & est
    cap = r.CodigoCategoria.eq("2") & r.CodigoOrigem.eq("4") & est
    n1 = r.CodigoDetalhamentoNivel1
    r["grupo"] = None
    r.loc[corr & n1.eq("4") | cap & n1.eq("2"), "grupo"] = "convenios"       # convênios dos Estados (corrente e capital)
    r.loc[corr & n1.eq("9") | cap & n1.eq("9"), "grupo"] = "outras"          # outras transferências dos Estados
    r.loc[corr & n1.eq("3") | cap & n1.eq("1"), "grupo"] = "sus_estado"      # SUS: repasses dos Estados
    r.loc[corr & n1.eq("1"), "grupo"] = "participacao"                       # ICMS, IPVA... (constitucional, só referência)
    return r.dropna(subset=["grupo", "municipio"])


def receitas_tce():
    """Por município: o que declarou receber do Estado em ANO (até o último mês enviado) e no mesmo período de ANO-1."""
    atual, anterior = _tce_receitas(ANO), _tce_receitas(ANO - 1)
    ate = int(atual.mes.max())
    anterior = anterior[anterior.mes <= ate]
    out = {}
    for nome, g in atual.groupby("municipio"):
        ga = anterior[anterior.municipio == nome]
        arr = g.groupby("grupo").Arrecadada.sum()
        ant = ga.groupby("grupo").Arrecadada.sum()
        prev = g[g.grupo == "convenios"].PrevisaoAtualizada.sum()
        out[nome] = {"ate_mes": ate, "convenios": float(arr.get("convenios", 0.0)), "convenios_prev": float(prev),
                     "convenios_ant": float(ant.get("convenios", 0.0)),
                     "outras": float(arr.get("outras", 0.0) + arr.get("sus_estado", 0.0)),
                     "outras_ant": float(ant.get("outras", 0.0) + ant.get("sus_estado", 0.0)),
                     "participacao": float(arr.get("participacao", 0.0))}
    return out


def rcl_municipios():
    iv = pd.read_csv(C + "tce-ivf.csv", sep=";", encoding="latin1", dtype=str)
    iv["municipio"] = iv.Municipio.map(c.identifica_municipio)
    iv["ano"], iv["mes"] = iv.AnoReferencia.astype(int), iv.MesReferencia.astype(int)
    iv["rcl"] = c.numero(iv.ReceitaCorrenteLiquida)
    ult = iv.sort_values(["ano", "mes"]).groupby("municipio").tail(1)
    return {r.municipio: {"rcl": float(r.rcl), "ano": int(r.ano), "mes": int(r.mes)} for r in ult.itertuples()}


def dotacao_nao_empenhada():
    """Dotação do exercício, localizada em município, nas modalidades 40, 41 e 42, ainda não empenhada."""
    o = c.ler(C + f"orcamento-despesa-{ANO}.csv")
    for k in ("DotacaoInicial", "DotacaoAtualizada", "DespesaEmpenhada"):
        o[k] = c.numero(o[k])
    todas = o
    o = o[o.CodigoModalidade.isin(["40", "41", "42"])]
    loc = o[o.Municipio != "999999"].copy()
    loc["municipio"] = loc.NomeMunicipio.map(c.identifica_municipio)
    loc["livre"] = (loc.DotacaoAtualizada - loc.DespesaEmpenhada).clip(lower=0)
    por_mun = loc.groupby("municipio").livre.sum().to_dict()
    return o, por_mun, todas


def emendas_ano():
    """Emendas individuais do exercício: previsto no total e o que vai para município (modalidades 40, 41 e 42)."""
    e = c.ler(C + f"emendas-{ANO}.csv")
    for k in ("ValorPrevisto", "ValorEmpenho", "ValorPago"):
        e[k] = c.numero(e[k])
    mun = e[e.CodigoModalidade.isin(["40", "41", "42"])]
    priv = e[e.CodigoModalidade.eq("50")]
    return {"n": int(len(e)), "previsto": r2(e.ValorPrevisto.sum()), "previsto_municipios": r2(mun.ValorPrevisto.sum()),
            "previsto_entidades_privadas": r2(priv.ValorPrevisto.sum()), "empenhado": r2(e.ValorEmpenho.sum()), "pago": r2(e.ValorPago.sum())}



# nome curto, o que é, e se o levantamento cobre (e em qual bloco)
MODALIDADES = {
    "20": ("Transferências à União", "Repasse à União.", "Fora", "Destinatário não é município."),
    "22": ("Execução orçamentária delegada à União", "Delegação de execução à União.", "Fora", "Destinatário não é município."),
    "30": ("Transferências a Estados e ao DF", "Repasse a outros entes estaduais.", "Fora", "Destinatário não é município."),
    "40": ("Transferências a Municípios", "Prefeituras e fundos municipais: convênios, auxílios e repasses por ação.", "Dentro", "Bloco A (com convênio) e bloco B (sem convênio)."),
    "41": ("Transferências a Municípios, fundo a fundo", "Fundo estadual a fundo municipal (saúde, assistência social e outros).", "Dentro", "Bloco B."),
    "42": ("Execução orçamentária delegada a Municípios", "Estado delega a execução ao município; hoje, o transporte escolar.", "Dentro", "Bloco B, rotulado à parte."),
    "50": ("Transferências a instituições privadas sem fins lucrativos", "APAEs, santas casas, ligas e federações (subvenções, contribuições, fomento).", "Em parte", "Só o localizado em município, sem a manutenção da rede hospitalar (bloco D)."),
    "60": ("Transferências a instituições privadas com fins lucrativos", "Repasse a empresas.", "Fora", "Destinatário privado."),
    "67": ("Execução de contrato de PPP", "Parcerias público-privadas.", "Em parte", "Só o localizado em município (bloco D); contrato rescindível, com custos."),
    "71": ("Transferências a consórcios públicos (contrato de rateio)", "Repasse a consórcios intermunicipais.", "Fora", "Não é de um só município; valor pequeno."),
    "80": ("Transferências ao exterior", "Organismos e governos estrangeiros.", "Fora", "Não é município."),
    "90": ("Aplicações diretas", "O próprio Estado gasta (pessoal, contratos, obras).", "Em parte", "Só investimentos (grupo 4) localizados em município (bloco D)."),
    "91": ("Aplicação direta entre órgãos, fundos e entidades do orçamento", "Movimentação interna do orçamento.", "Fora", "Não é repasse a município."),
    "92": ("Aplicação direta de recursos recebidos de outros entes", "Gasto direto com recurso de outro ente.", "Fora", "Não é repasse."),
    "99": ("A definir", "Reservas sem destino definido.", "Fora", "Sem destinatário."),
}


def escopo_modalidades(o, d):
    """Tabela de escopo: todas as modalidades de aplicação da despesa de ANO (dotação e execução) e da PLOA do ano seguinte."""
    p = json.load(open(os.path.join(c.AQUI, "ploa2027-transferencias.json"), encoding="utf-8"))
    for k in ("DotacaoInicial", "DotacaoAtualizada", "DespesaEmpenhada", "DespesaPaga"):
        if o[k].dtype == object or str(o[k].dtype).startswith("str"):
            o[k] = c.numero(o[k])
    g = o.groupby("CodigoModalidade")[["DotacaoInicial", "DotacaoAtualizada", "DespesaEmpenhada", "DespesaPaga"]].sum()
    dd = d[d.ano == ANO]
    linhas = []
    for cod, (nome, oque, cobre, onde) in MODALIDADES.items():
        r = g.loc[cod] if cod in g.index else None
        item = {"codigo": cod, "modalidade": nome, "o_que_e": oque, "cobertura": cobre, "onde": onde,
                "loa_inicial": r2(r.DotacaoInicial) if r is not None else 0.0, "loa_atualizada": r2(r.DotacaoAtualizada) if r is not None else 0.0,
                "empenhado": r2(r.DespesaEmpenhada) if r is not None else 0.0, "pago": r2(r.DespesaPaga) if r is not None else 0.0,
                "ploa": r2(p["total_por_modalidade"].get(cod, 0))}
        if cod in ("40", "41", "42"):
            x = dd[dd.CodigoModalidade == cod]
            item["pago_com_convenio"] = r2(x[~x.sem_convenio].pago_total.sum())
            item["pago_sem_convenio"] = r2(x[x.sem_convenio].pago_total.sum())
        linhas.append(item)
    dentro = [l for l in linhas if l["cobertura"] == "Dentro"]
    tot = {k: r2(sum(l[k] for l in linhas)) for k in ("loa_inicial", "loa_atualizada", "empenhado", "pago", "ploa")}
    cob = {k: r2(sum(l[k] for l in dentro)) for k in ("loa_inicial", "loa_atualizada", "empenhado", "pago", "ploa")}
    return {"linhas": linhas, "total": tot, "coberto": cob}


GRUPOS_UO = {"44901": "Saúde (Fundo Estadual de Saúde)", "47901": "Assistência social (Fundo Estadual)",
             "42901": "Educação (cooperação com municípios e transporte escolar)", "42101": "Educação (cooperação com municípios e transporte escolar)",
             "10906": "Apoio ao desenvolvimento municipal", "45905": "Defesa civil",
             "36101": "Infraestrutura, habitação e Rio Doce", "36901": "Infraestrutura, habitação e Rio Doce",
             "51101": "Infraestrutura, habitação e Rio Doce"}


def grupo_do_concedente(nome):
    """Associa o concedente do instrumento ao grupo de unidades orçamentárias da PLOA, pelo nome (aproximação)."""
    n = c.norm(nome)
    if re.search(r"SANEAMENTO|HABITACAO|RIO DOCE", n):
        return "Infraestrutura, habitação e Rio Doce"
    if "SAUDE" in n:
        return "Saúde (Fundo Estadual de Saúde)"
    if "ASSISTENCIA SOCIAL" in n:
        return "Assistência social (Fundo Estadual)"
    if re.search(r"EDUCACAO|MANUT", n):
        return "Educação (cooperação com municípios e transporte escolar)"
    if "DESENVOLVIMENTO MUNICIPAL" in n:
        return "Apoio ao desenvolvimento municipal"
    if "DEFESA CIVIL" in n:
        return "Defesa civil"
    return GRUPO_DEMAIS


GRUPO_DEMAIS = "Demais unidades (esporte, turismo, cultura, agricultura, meio ambiente e outras)"


def radar_2027(o_todas, n_transf=6, n_inv=8):
    """Ações que mais pagaram nos municípios em 2026 (repasses discricionários e investimento direto), com a LOA inicial de 2026 e a PLOA de 2027.
    A PLOA não localiza município, então o radar é do Estado; compara-se dotação inicial com inicial, porque a de 2026 cresce com créditos ao longo do ano."""
    p = json.load(open(os.path.join(c.AQUI, "ploa2027-transferencias.json"), encoding="utf-8"))
    pl = pd.DataFrame(p["linhas"], columns=p["colunas"])
    o = o_todas.copy()
    for k in ("DotacaoInicial", "DespesaPaga"):
        if not pd.api.types.is_numeric_dtype(o[k]):
            o[k] = c.numero(o[k])
    o["uo"], o["ac"], o["mod"] = o.UnidadeOrcamentaria.astype(str).str.zfill(5), o.CodigoAcao.astype(str).str.zfill(4), o.CodigoModalidade.astype(str)
    transf = o[o["mod"].isin(["40", "41", "42"])]
    inv = o[(o["mod"] == "90") & (o.CodigoGrupoDespesa.astype(str) == "4") & ~mascara_estrutura(o) & ~mascara_emenda(o)]

    def bloco(df, mods, tipo, n, filtro=None):
        g = df.groupby(["uo", "ac"]).agg(pago=("DespesaPaga", "sum"), loa=("DotacaoInicial", "sum"), acao=("Acao", "first"), unidade=("NomeUnidadeOrcamentaria", "first")).reset_index()
        if filtro is not None:
            g = g[g.acao.map(filtro)]
        g = g.sort_values("pago", ascending=False).head(n)
        out = []
        for r in g.itertuples():
            ploa = pl[(pl.uo == r.uo) & (pl.acao == r.ac) & pl.modalidade.isin(mods)].valor.sum()
            out.append({"tipo": tipo, "acao": titulo(r.acao) if r.acao.isupper() else r.acao, "unidade": ug_curta(r.unidade), "pago": r2(float(r.pago)),
                        "loa_2026": r2(float(r.loa)), "ploa_2027": r2(float(ploa))})
        return out
    linhas = bloco(transf, ["40", "41", "42"], "C", n_transf, lambda a: natureza_acao(a)[0] == "disc") + bloco(inv, ["90"], "D", n_inv)
    tot = lambda df, mods: {"pago": r2(float(df.DespesaPaga.sum())), "loa_2026": r2(float(df.DotacaoInicial.sum())), "ploa_2027": r2(float(pl[pl.modalidade.isin(mods)].valor.sum()))}
    return {"linhas": linhas, "total_transferencias": tot(transf, ["40", "41", "42"]), "total_investimento_direto": tot(o[(o["mod"] == "90") & (o.CodigoGrupoDespesa.astype(str) == "4")], ["90"])}


def projecao_2027(reg, loc, o_todas):
    """Estimativa da dotação de 2027 que cada município receberia, pela distribuição de 2026. A PLOA não informa município; por isso, em cada ação
    (unidade orçamentária e código da ação), o peso do município é o que ele recebeu em 2026 sobre o total pago na ação, e esse peso é aplicado à
    dotação proposta para 2027. Vale para os repasses sem convênio discricionários (C) e para o investimento localizado pelo orçamento (D), únicos
    tipos em que o pagamento traz a unidade e a ação. Convênios e auxílios (A, B) e o investimento inferido (E) ficam de fora. A soma dos municípios
    em uma ação nunca passa da dotação proposta para ela. Resultado: ({município: {total, itens}}, resumo do Estado)."""
    p = json.load(open(os.path.join(c.AQUI, "ploa2027-transferencias.json"), encoding="utf-8"))
    pl = pd.DataFrame(p["linhas"], columns=p["colunas"])
    o = o_todas.copy()
    if not pd.api.types.is_numeric_dtype(o.DespesaPaga):
        o["DespesaPaga"] = c.numero(o.DespesaPaga)
    o["uo"], o["ac"], o["mod"] = o.UnidadeOrcamentaria.astype(str).str.zfill(5), o.CodigoAcao.astype(str).str.zfill(4), o.CodigoModalidade.astype(str)
    den = {"rep": o[o["mod"].isin(["40", "41", "42"])].groupby(["uo", "ac"]).DespesaPaga.sum(),
           "inv": o[(o["mod"] == "90") & (o.CodigoGrupoDespesa.astype(str) == "4") & ~mascara_estrutura(o) & ~mascara_emenda(o)].groupby(["uo", "ac"]).DespesaPaga.sum()}
    ploa = {"rep": pl[pl.modalidade.isin(["40", "41", "42"])].groupby(["uo", "acao"]).valor.sum(), "inv": pl[pl.modalidade == "90"].groupby(["uo", "acao"]).valor.sum()}
    linhas = []
    x = reg[reg.municipio.notna()]
    for (mun, ug, acao), g in x.groupby(["municipio", "ug", "acao"]):         # a natureza é decidida por município e ação, como no detalhamento da página
        nat, _ = NATUREZA_ESTADO.get((ug, acao)) or natureza_grupo(acao, g)
        if nat == "reg":
            continue
        gg = g.assign(uo=g.CodigoGestaoEmitente.astype(str).str.zfill(5), ac=g.CodigoAcao.astype(str).str.zfill(4))
        for (uo, ac), h in gg.groupby(["uo", "ac"]):
            linhas.append(("rep", uo, ac, mun, titulo(acao) if acao.isupper() else acao, ug_curta(ug), float(h.ValorPago.sum())))
    li = loc[loc.categoria == "investimento"]
    li = li.assign(uo=li.UnidadeOrcamentaria.astype(str).str.zfill(5), ac=li.CodigoAcao.astype(str).str.zfill(4))
    for (uo, ac, mun), h in li.groupby(["uo", "ac", "municipio"]):
        acao = h.Acao.iloc[0]
        linhas.append(("inv", uo, ac, mun, titulo(acao) if acao.isupper() else acao, ug_curta(h.UnidadeGestora.iloc[0]), float(h.DespesaPaga.sum())))
    df = pd.DataFrame(linhas, columns=["tipo", "uo", "ac", "municipio", "acao", "unidade", "pago"])
    df = df[df.pago > 0].copy()
    soma = df.groupby(["tipo", "uo", "ac"]).pago.transform("sum")
    base = df.apply(lambda r: max(float(den[r.tipo].get((r.uo, r.ac), 0.0)), 0.0), axis=1)
    denom = pd.concat([soma, base], axis=1).max(axis=1)                     # o total da ação nunca é menor que a soma dos municípios
    df["ploa"] = df.apply(lambda r: float(ploa[r.tipo].get((r.uo, r.ac), 0.0)), axis=1)
    df["proj"] = df.ploa * df.pago / denom
    por_mun = {}
    for nome, g in df.groupby("municipio"):
        its = g.groupby(["tipo", "uo", "ac"]).agg(acao=("acao", "first"), unidade=("unidade", "first"), pago=("pago", "sum"), proj=("proj", "sum")).reset_index()
        its = its[(its.pago > 0) | (its.proj > 0)].sort_values("proj", ascending=False)
        itens = [{"tipo": r.tipo, "acao": r.acao, "unidade": r.unidade, "pago_2026": r2(float(r.pago)), "proj_2027": r2(float(r.proj))} for r in its.itertuples()]
        por_mun[nome] = {"total_pago_2026": r2(float(g.pago.sum())), "total_2027": r2(float(g.proj.sum())), "itens": itens}
    chaves = df.drop_duplicates(["tipo", "uo", "ac"])
    loa_ini = {"rep": o[o["mod"].isin(["40", "41", "42"])].groupby(["uo", "ac"]).DotacaoInicial.sum(), "inv": None}
    inv_o = o[(o["mod"] == "90") & (o.CodigoGrupoDespesa.astype(str) == "4") & ~mascara_estrutura(o) & ~mascara_emenda(o)]
    if not pd.api.types.is_numeric_dtype(inv_o.DotacaoInicial):
        inv_o = inv_o.assign(DotacaoInicial=c.numero(inv_o.DotacaoInicial))
    loa_ini["inv"] = inv_o.groupby(["uo", "ac"]).DotacaoInicial.sum()
    if not pd.api.types.is_numeric_dtype(o.DotacaoInicial):
        loa_ini["rep"] = o.assign(DotacaoInicial=c.numero(o.DotacaoInicial))[o["mod"].isin(["40", "41", "42"])].groupby(["uo", "ac"]).DotacaoInicial.sum()
    pago_acoes = sum(float(den[r.tipo].get((r.uo, r.ac), 0.0)) for r in chaves.itertuples())
    loa_acoes = sum(float(loa_ini[r.tipo].get((r.uo, r.ac), 0.0)) for r in chaves.itertuples())
    est = {"pago_2026_base": r2(float(df.pago.sum())), "estimativa_2027": r2(float(df.proj.sum())), "ploa_nas_acoes_com_base": r2(float(chaves.ploa.sum())),
           "acoes_com_base": int(len(chaves)), "acoes_sem_proposta_2027": int((chaves.ploa == 0).sum()),
           "taxa_execucao_2026": round(pago_acoes / loa_acoes, 3) if loa_acoes else None, "ploa_transferencias_total": r2(float(pl[pl.modalidade.isin(["40", "41", "42"])].valor.sum())), "ploa_investimento_total": r2(float(pl[pl.modalidade == "90"].valor.sum()))}
    return por_mun, est


def perspectivas(o26, saldo_total, vig):
    """PLOA 2027 contra a LOA 2026 nas modalidades 40, 41 e 42, por ação e por grupo de unidade orçamentária."""
    p = json.load(open(os.path.join(c.AQUI, "ploa2027-transferencias.json"), encoding="utf-8"))
    pl = pd.DataFrame(p["linhas"], columns=p["colunas"])
    pl = pl[pl.modalidade.isin(["40", "41", "42"])]                      # o arquivo também traz o investimento direto (modalidade 90), usado no radar
    o = o26.assign(uo=o26.UnidadeOrcamentaria.str.zfill(5), acaoc=o26.CodigoAcao.str.zfill(4))
    b = o.groupby(["uo", "acaoc"]).agg(loa_inicial=("DotacaoInicial", "sum"), loa_atualizada=("DotacaoAtualizada", "sum"),
                                       empenhado=("DespesaEmpenhada", "sum"), acao=("Acao", "first"), unidade=("NomeUnidadeOrcamentaria", "first"))
    a = pl.groupby(["uo", "acao"]).valor.sum().rename("ploa").rename_axis(["uo", "acaoc"])
    j = pd.concat([a, b], axis=1)
    for k in ("ploa", "loa_inicial", "loa_atualizada", "empenhado"):
        j[k] = j[k].fillna(0.0)
    j = j.reset_index()
    nomes_uo = dict(zip(o.uo, o.NomeUnidadeOrcamentaria))
    j["unidade"] = j.unidade.fillna(j.uo.map(nomes_uo)).fillna("UO " + j.uo)
    j["acao"] = j.acao.fillna("Ação " + j.acaoc)
    j["grupo"] = j.uo.map(GRUPOS_UO).fillna(GRUPO_DEMAIS)
    g = j.groupby("grupo")[["loa_inicial", "loa_atualizada", "empenhado", "ploa"]].sum().sort_values("ploa", ascending=False)
    vg = vig[vig.rastreavel].assign(grupo=lambda d: d.ugNome.map(grupo_do_concedente))
    g["saldo_instrumentos"] = vg.groupby("grupo").saldo_a_liberar.sum().reindex(g.index).fillna(0.0)
    g["saldo_instrumentos_ate_prox"] = vg[vg.fim.dt.year <= ANO + 1].groupby("grupo").saldo_a_liberar.sum().reindex(g.index).fillna(0.0)
    tot = j[["loa_inicial", "loa_atualizada", "empenhado", "ploa"]].sum()
    top = j.sort_values("ploa", ascending=False).head(12)
    return {
        "fonte_ploa": p["fonte"], "total": {k: r2(v) for k, v in tot.items()},
        "por_grupo": [{"grupo": k, **{kk: r2(vv) for kk, vv in row.items()}} for k, row in g.iterrows()],
        "principais_acoes": [{"unidade": ug_curta(r.unidade), "acao": titulo(r.acao) if r.acao.isupper() else r.acao,
                              **{k: r2(getattr(r, k)) for k in ("loa_inicial", "loa_atualizada", "empenhado", "ploa")}} for r in top.itertuples()],
        "saldo_a_liberar_instrumentos": r2(saldo_total), "emendas": emendas_ano(),
    }



# ---------------------------------------------------------------------------------------------------------------
# Bloco D: gasto do Estado localizado no município pelo orçamento (investimentos diretos, PPP e apoio a entidades)
# ---------------------------------------------------------------------------------------------------------------
# Critério: a ação orçamentária está localizada em um município (campo Municipio do orçamento, diferente de 999999).
#   - modalidade 90 (aplicação direta), só grupo 4 (investimentos): obras e equipamentos do Estado no território;
#   - modalidade 67 (contrato de PPP): o contrato pode ser rescindido, com custos, e beneficia o município;
#   - modalidade 50 (entidades privadas sem fins lucrativos), menos a manutenção da rede hospitalar, que é contratual.
# Ficam fora o custeio das unidades do próprio Estado e o que o orçamento não localiza em município.
CONTRATUAL_50 = re.compile(r"REDE HOSPITALAR|CONTRATUALIZA", re.I)
CATEGORIAS_D = {"investimento": "Investimento direto do Estado (obras e equipamentos)", "ppp": "Contrato de PPP",
                "entidades": "Apoio a entidades privadas sem fins lucrativos"}


# Fora do levantamento, por não serem o que o prefeito pode cobrar ou por não terem futuro: emendas parlamentares (executadas em um só ano) e obras em sedes e
# estrutura administrativa do próprio Estado e de outros Poderes. As duas regras valem para o orçamento (linha a linha) e para a despesa.
ADMIN_UG = re.compile(r"PODER JUDICIARIO|TRIBUNAL|ASSEMBLEIA|MINISTERIO PUBLICO|DEFENSORIA|PROCURADORIA|CONTROLADORIA|PREVIDENCIA|DIRETORIA DE SAUDE DA POLICIA|SECRETARIA DE ESTADO DE GESTAO|SECRETARIA DE ESTADO DA FAZENDA|CASA CIVIL")
ADMIN_ACAO = re.compile(r"UNIDADES? ADMINISTRATIVAS?|ADMINISTRACAO DA UNIDADE|IMOVEIS PUBLICOS|NOVA SEDE|EFETIVIDADE NA PRESTACAO JURISDICIONAL|SISTEMAS? DE INFORMACAO")


def _por_valor_unico(serie, fn):
    cache = {v: fn(v) for v in serie.unique()}
    return serie.map(cache)


def mascara_estrutura(df):
    """Linhas de obra em sede, unidade administrativa, imóvel público ou sistema do Estado e de outros Poderes (pela unidade gestora e pela ação)."""
    return _por_valor_unico(df.UnidadeGestora, lambda v: bool(ADMIN_UG.search(c.norm(v)))) | _por_valor_unico(df.Acao, lambda v: bool(ADMIN_ACAO.search(c.norm(v))))


def mascara_emenda(df):
    e = df.Emenda.astype(str).str.strip()
    return e.ne("") & e.ne("0")


def localizados(o):
    x = o[o.Municipio != "999999"].copy()
    x["municipio"] = x.NomeMunicipio.map(c.identifica_municipio)
    for k in ("DotacaoAtualizada", "DespesaEmpenhada", "DespesaPaga"):
        if not pd.api.types.is_numeric_dtype(x[k]):
            x[k] = c.numero(x[k])
    cat = pd.Series(None, index=x.index, dtype=object)
    cat[(x.CodigoModalidade == "90") & (x.CodigoGrupoDespesa == "4")] = "investimento"
    cat[x.CodigoModalidade == "67"] = "ppp"
    cat[(x.CodigoModalidade == "50") & ~x.Acao.str.contains(CONTRATUAL_50)] = None     # apoio a entidades privadas não é recurso para a prefeitura: fora do levantamento
    cat[cat.notna() & mascara_emenda(x)] = None                                    # emenda parlamentar: executada em um só ano
    cat[(cat == "investimento") & mascara_estrutura(x)] = None                     # sede e estrutura administrativa do Estado
    x["categoria"] = cat
    return x.dropna(subset=["categoria", "municipio"])


def localizados_do_municipio(x, nome):
    g = x[x.municipio == nome]
    out = {"itens": [], "totais": {}}
    # a liberar: o que já foi empenhado em ano e ainda não foi pago (compromisso a desembolsar), e não a dotação sem empenho, que em dezembro não é compromisso
    g = g.assign(livre=(g.DespesaEmpenhada - g.DespesaPaga).clip(lower=0))
    for cat, gg in g.groupby("categoria"):
        chaves = ["Favorecido", "Acao"] if cat == "entidades" else ["Acao"]       # apoio a entidade: a entidade é o que identifica a iniciativa
        for ch, ga in gg.groupby(chaves):
            acao = ch[-1] if isinstance(ch, tuple) else ch
            item = {"categoria": cat, "unidade": ug_curta(ga.UnidadeGestora.iloc[0]), "acao": titulo(acao) if acao.isupper() else acao,
                    "dotacao": r2(ga.DotacaoAtualizada.sum()), "empenhado": r2(ga.DespesaEmpenhada.sum()), "pago": r2(ga.DespesaPaga.sum()), "a_liberar": r2(ga.livre.sum())}
            if cat in ("investimento", "ppp"):
                pf = ga[ga.livre > 0].groupby("Favorecido").livre.sum().sort_values(ascending=False)
                item["a_pagar"] = [(re.sub(r"\s+", " ", str(f)).strip(), float(v)) for f, v in pf.items()]
            if cat == "entidades" and isinstance(ch, tuple):
                fav = re.sub(r"\s+", " ", str(ch[0])).strip()
                if fav and fav.lower() not in ("null", "none", "nan") and not fav.isdigit():     # favorecido ainda não definido: o título é a própria ação
                    item["titulo"] = titulo(fav) if fav.isupper() else fav
                    item["detalhe"] = item["acao"]
            out["itens"].append(item)
        out["totais"][cat] = {"dotacao": r2(gg.DotacaoAtualizada.sum()), "empenhado": r2(gg.DespesaEmpenhada.sum()), "pago": r2(gg.DespesaPaga.sum()),
                              "a_liberar": r2(gg.livre.sum())}
    out["itens"].sort(key=lambda i: (i["categoria"], -(i["pago"] or 0)))
    out["pago_total"] = r2(g.DespesaPaga.sum())
    return out


def resumo_localizados(x):
    """Total por categoria e, do universo da mesma natureza que o orçamento não localiza, o que fica de fora."""
    return {k: {"dotacao": r2(g.DotacaoAtualizada.sum()), "empenhado": r2(g.DespesaEmpenhada.sum()), "pago": r2(g.DespesaPaga.sum()),
                "municipios": int(g.municipio.nunique())} for k, g in x.groupby("categoria")}


def nao_localizado(o):
    """Investimentos diretos (90, grupo 4), PPP e apoio a entidades que o orçamento marca como Estado, sem município."""
    if not pd.api.types.is_numeric_dtype(o.DespesaPaga):
        o = o.assign(DespesaPaga=c.numero(o.DespesaPaga), DespesaEmpenhada=c.numero(o.DespesaEmpenhada))
    sem = o[o.Municipio == "999999"]
    out = {}
    out["investimento"] = r2(sem[(sem.CodigoModalidade == "90") & (sem.CodigoGrupoDespesa == "4")].DespesaPaga.sum())
    out["ppp"] = r2(sem[sem.CodigoModalidade == "67"].DespesaPaga.sum())
    out["entidades"] = r2(sem[(sem.CodigoModalidade == "50") & ~sem.Acao.str.contains(CONTRATUAL_50)].DespesaPaga.sum())
    return out



# ---------------------------------------------------------------------------------------------------------------
# Localização inferida: investimentos diretos que o orçamento marca como Estado, ligados ao contrato do SIGA
# ---------------------------------------------------------------------------------------------------------------
ELEMENTOS_TERRITORIAIS = {"51", "61"}     # obras e instalações; aquisição de imóveis


def _digitos(s):
    return re.sub(r"\D", "", str(s)).lstrip("0")


TEXTO_EMENDA = re.compile(r"EMENDA\s+PARLAMENTAR|\(EMENDA|EMENDA\s+IMPOSITIVA", re.I)


def investimentos_inferidos(o_todas):
    """Atribui a município os pagamentos de investimento direto (modalidade 90, grupo 4) que o orçamento não localiza em município, pelo município
    citado no objeto do contrato do SIGA a que o empenho pertence ou, na falta, no histórico do pagamento. Só vale o nome inteiro do município;
    texto com mais de um município é intermunicipal; texto sem município, ou com nome ambíguo, fica sem identificação. A inferência fica restrita
    a obras e instalações e a aquisição de imóveis, em que o objeto indica o lugar; equipamentos, serviços e bens para distribuição ficam de fora.
    A despesa não diz que linha do orçamento está localizada; a ligação é por unidade, ação, elemento, fonte e favorecido, e as linhas em que a
    mesma chave aparece localizada e não localizada não são inferidas."""
    d = c.ler(C + f"despesas-investimentos-{ANO}.csv")
    d["pago"] = c.numero(d.ValorPago) + c.numero(d.ValorRap)
    o = o_todas[(o_todas.CodigoModalidade == "90") & (o_todas.CodigoGrupoDespesa == "4")].copy()
    o["pago"] = o.DespesaPaga if pd.api.types.is_numeric_dtype(o.DespesaPaga) else c.numero(o.DespesaPaga)
    o["loc"] = o.Municipio != "999999"
    cols = ["CodigoUnidadeGestora", "CodigoAcao", "CodigoElementoDespesa", "CodigoFonte"]
    chave = lambda df: df[cols].astype(str).agg("|".join, axis=1) + "|" + df.CpfCnpjNis.map(_digitos)
    o["k"], d["k"] = chave(o), chave(d)
    g = o.groupby("k").agg(loc=("loc", "max"), nao=("loc", lambda s: (~s).any()))
    d = d.merge(g, left_on="k", right_index=True, how="left")
    d["pode"] = (d.nao.fillna(True)) & ~(d["loc"].fillna(False))            # só linhas não localizadas (ou sem chave) e nunca localizadas
    pot = d[d.pode & d.CodigoElementoDespesa.isin(ELEMENTOS_TERRITORIAIS)].copy()
    m_em, m_es = mascara_emenda(pot), mascara_estrutura(pot)
    excl_emenda, excl_estrutura = float(pot[m_em].pago.sum()), float(pot[m_es & ~m_em].pago.sum())
    pot = pot[~m_em & ~m_es].copy()                                                # sedes administrativas e emendas ficam fora também da inferência
    emp = pd.concat([c.ler(f) for f in sorted(glob.glob(C + "siga-empenhos-*.csv"))])
    con = pd.concat([c.ler(f) for f in sorted(glob.glob(C + "siga-contratos-*.csv"))])
    con = con[con.Objeto.str.strip().ne("")].drop_duplicates(["NumeroProcesso", "NumeroDocumento"])
    obj = dict(zip(zip(con.NumeroProcesso, con.NumeroDocumento), con.Objeto))
    emp = emp[emp.NumeroEmpenho.str.contains("NE", na=False)]
    # o número do empenho se repete entre unidades gestoras; a chave é o processo mais o empenho
    ne2obj = {}
    for ne, pr, doc in zip(emp.NumeroEmpenho, emp.NumeroProcesso, emp.NumeroDocumento):
        ob = obj.get((pr, doc))
        if ob and (pr, ne) not in ne2obj:
            ne2obj[(pr, ne)] = ob
    pot["objeto"] = [ne2obj.get((pr, ne), "") for pr, ne in zip(pot.CodigoProcesso, pot.DocumentoEmpenho)]
    ed_ = _edocs()
    cita_emenda = [bool(TEXTO_EMENDA.search(" ".join([o_, h_, (ed_.get(_protocolo(p_, h_)) or {}).get("resumo", "")]))) for o_, h_, p_ in zip(pot.objeto, pot.HistoricoDocumento, pot.CodigoProcesso)]
    cita_emenda = pd.Series(cita_emenda, index=pot.index)
    excl_emenda += float(pot[cita_emenda].pago.sum())
    pot = pot[~cita_emenda].copy()
    res = []
    for objeto, hist in zip(pot.objeto, pot.HistoricoDocumento):
        certos, duvida = c.municipios_no_texto(objeto, True) if objeto else (set(), set())
        fonte = "contrato"
        if not certos and not duvida:
            certos, duvida = c.municipios_no_texto(hist, True)
            fonte = "histórico"
        if len(certos) == 1 and not duvida:
            res.append(("unico", next(iter(certos)), fonte))
        elif len(certos) >= 2:
            res.append(("inter", None, fonte))
        else:
            res.append(("nao", None, fonte))
    pot["cls"], pot["municipio"], pot["fonte_texto"] = zip(*res) if res else ([], [], [])
    por_mun = construir_itens(pot[pot.cls == "unico"], ne2obj)
    # linhas localizadas pelo orçamento, ligadas a município por chave única (para detalhar o investimento localizado)
    om = o.assign(mun=o.NomeMunicipio.map(c.identifica_municipio))
    # uma chave (unidade, ação, elemento, fonte, favorecido) pode ter linhas de vários municípios e linhas sem município; a despesa fica com o município
    # que concentra pelo menos 90% do que o orçamento pagou na chave (nas chaves sem pagamento, só vale o município único e sem linha avulsa)
    pm = om[om.mun.notna()].groupby(["k", "mun"]).pago.sum().reset_index().sort_values("pago", ascending=False).drop_duplicates("k").set_index("k")
    g2 = om.groupby("k").agg(muns=("mun", lambda s: {x for x in s if isinstance(x, str)}), nao=("loc", lambda s: (~s).any()), p_tot=("pago", "sum"))
    g2 = g2.join(pm.rename(columns={"mun": "top", "pago": "p_top"}))
    com_pago = g2.p_tot > 0
    g2["unico"] = None
    g2.loc[com_pago & (g2.p_top >= 0.9 * g2.p_tot), "unico"] = g2.top
    sem_pago = ~com_pago & (g2.muns.map(len) == 1) & ~g2.nao
    g2.loc[sem_pago, "unico"] = g2.muns[sem_pago].map(lambda m: next(iter(m)))
    g2["ok"] = g2.unico.notna()
    dl = d.drop(columns=[c_ for c_ in ("unico", "ok_l") if c_ in d.columns]).merge(g2[["unico", "ok"]].rename(columns={"ok": "ok_l"}), left_on="k", right_index=True, how="left")
    dl = dl[dl.unico.notna() & dl.ok_l.fillna(False).astype(bool)].assign(municipio=lambda x: x.unico)
    loc_mun = construir_itens(dl, ne2obj)
    # chaves compartilhadas entre municípios (ou com parte sem município): o valor de cada município vem do orçamento e a descrição, do contrato da chave,
    # só quando o texto do contrato cita o município ou quando a chave tem um único processo
    ed = _edocs()
    resto = om[om["loc"] & (om.pago > 0) & om.mun.notna()].copy()
    resto["atribuida"] = resto.k.map(g2.unico)
    resto = resto[resto.atribuida.ne(resto.mun)]
    desp_k = dict(tuple(d.groupby("k")))
    cache_k = {}
    for (mun, k), pg in resto.groupby(["mun", "k"]).pago.sum().items():
        g = desp_k.get(k)
        if g is None or len(g) == 0:
            continue
        prot = [_protocolo(a, b) for a, b in zip(g.CodigoProcesso, g.HistoricoDocumento)]
        textos = [" ".join([ne2obj.get((a, e), ""), h, (ed.get(p) or {}).get("resumo", "") if p else ""]) for a, e, h, p in zip(g.CodigoProcesso, g.DocumentoEmpenho, g.HistoricoDocumento, prot)]
        cita = [(p > 0) and (mun in c.municipios_no_texto(t)) for t, p in zip(textos, g.pago)]      # só linhas com pagamento no ano
        if any(cita):
            sel = g[pd.Series(cita, index=g.index)]
        elif g.CodigoProcesso.nunique() == 1:
            sel = g
        else:
            # contratado para mais de uma obra, sem texto que diga qual é a do município: o valor é do orçamento; o contratado e os contratos identificam a iniciativa
            fav = re.sub(r"\s+", " ", str(g.Favorecido.iloc[0])).strip()
            fav = "Pessoa física" if str(g.TipoFavorecido.iloc[0]) == "1" else (titulo(fav) if fav.isupper() else fav)
            ctrs = sorted({m.group(1) for m in (CONTRATO_NUM.search(h) for h in g.HistoricoDocumento.unique()) if m})
            acao = re.sub(r"^PPA DE RAP - ", "", str(g.Acao.iloc[0]).strip())
            obras = [corta(i["titulo"], 85) for i in sorted(construir_itens(g.assign(municipio="_"), ne2obj).get("_", []), key=lambda i: -i["pago"]) if i["fonte_titulo"] != "orçamento"][:2]
            partes = [titulo(acao) if acao.isupper() else acao, (f"contratos {', '.join(ctrs[:4])}" + (" e outros" if len(ctrs) > 4 else "")) if ctrs else "",
                      ("obras do contratado nesta ação: " + "; ".join(obras)) if obras else "", _rotulo_processos([p for p in prot if p])]
            loc_mun.setdefault(mun, []).append({"titulo": f"Pagamentos a {fav}, contratado para mais de uma obra", "detalhe": " · ".join(x for x in partes if x),
                                                "origem": ug_curta(g.UnidadeGestora.iloc[0]), "pago": float(pg), "fonte_titulo": "orçamento"})
            continue
        itens_k = construir_itens(sel.assign(municipio=mun), ne2obj).get(mun, [])
        itens_k = [i for i in itens_k if i["pago"] > 0]
        if not itens_k:
            continue
        tot_i = sum(i["pago"] for i in itens_k)
        for i in itens_k:
            loc_mun.setdefault(mun, []).append({**i, "pago": pg * i["pago"] / tot_i, "origem_valor": "orçamento"})
    est = {"total_sem_municipio": float(o[~o["loc"]].pago.sum()), "potencial": float(pot.pago.sum()), "atribuido": float(pot[pot.cls == "unico"].pago.sum()),
           "intermunicipal": float(pot[pot.cls == "inter"].pago.sum()), "excl_emenda": excl_emenda, "excl_estrutura": excl_estrutura,
           "por_contrato": float(pot[(pot.cls == "unico") & (pot.fonte_texto == "contrato")].pago.sum())}
    return por_mun, est, loc_mun



# ---------------------------------------------------------------------------------------------------------------
# Iniciativas: o que é cada obra ou projeto do detalhamento (processo, contrato, favorecido e objeto)
# ---------------------------------------------------------------------------------------------------------------
PROTOCOLO = re.compile(r"\b(20\d{2}-[0-9A-Z]{5})\b")
CONTRATO_NUM = re.compile(r"CONTRATO\s*(?:N[ºO°.]*\s*)?(\d{1,4}[/.-]\d{4}|20\d{2}\.\d{4,6}\.\d{4,5}\.\d{2}(?:/\d{4})?)", re.I)


def _edocs():
    p = os.path.join(C, "edocs.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def _protocolo(processo, historico):
    for t in (processo, historico):
        m = PROTOCOLO.search(str(t))
        if m:
            return m.group(1)
    return ""


EMPRESA = re.compile(r"^(cons[oó]rcio\b|[A-Z0-9][\w .&'/-]*\b(LTDA|S/A|S\.A\.|EIRELI|EPP|ME)\b)", re.I)


def objeto_do_resumo(resumo):
    """Parte descritiva do resumo de um processo do e-Docs, sem o ruído de medição, período, número de contrato, sigla de secretaria e nome da
    empresa; "" se não sobrar descrição."""
    t = tira_prefixos_pagamento(" ".join(str(resumo).split()))
    # desapropriação: o nome do proprietário (pessoa física) não entra no documento
    t = re.sub(r"^cadastro\s*(?:n[º°o.]*\s*)?([\w.]+)\s*,?\s*em nome de\s+.+?(?=,?\s+(?:obra\b|na\s+rod|da\s+rodovia|na\s+av))", r"Desapropriação, cadastro nº \1", t, flags=re.I)
    m = re.search(r"\bOBJETO\s*[:\-]\s*(.+)$", t, re.I)
    if m:
        t = m.group(1)
    else:
        t = re.sub(r"^abertura de processo (para|de) [^–\-]*?(?=contrato|cnt|medi)", "", t, flags=re.I)
        for _ in range(8):
            antes = t
            t = re.sub(r"^\s*(empenho(\s*\d{4})?|liquida[cç][aã]o( d[ao])?|processo( de)?( medi[cç][aã]o)?( d[oa])?|pagamento( d[ao])?)\s*[-–:]?\s*(?=\d+\s*[ªºa]?\s*(medi|m\.?p)|medi[cç]|contrato\b|cnt\b)", "", t, flags=re.I)
            t = re.sub(r"^\s*[A-Za-z0-9]{1,6}\s*[-–]\s*(?=(\d+\s*[ªºa]?\s*(medi[cç]|mp\b)|medi[cç]|contrato\b|cnt\b))", "", t, flags=re.I)      # código ou palavra solta antes da medição
            t = re.sub(r"^\s*\d*\s*[ªºa]?\s*(medi[cç][aã]o( provis[oó]ria)?|medi[cç][oõ]es|m\.?p\.?)(?=\W|$)\s*((n[º°o.]*\s*)?\d+)?\s*(\([^)]*\))?\s*[–\-:]?\s*", "", t, flags=re.I)
            t = re.sub(r"^\s*(do\s+)?(contrato|cnt)\s*(n[º°o.]*\s*)?[\d./-]+\s*[–\-]?\s*", "", t, flags=re.I)
            t = re.sub(r"^\s*\(?(per[ií]odo:?\s*)?\d{1,2}[\d/ ]*([aà–-]\s*[\d/]+)?\s*\)?\s*[–\-]?\s*(?=[A-Za-zÀ-ú])", "", t, flags=re.I)
            t = re.sub(r"^\s*(SESA|SEDU|SESP|SEDURB|SEINFRA|SEAG|SECULT|SESPORT|SEAMA|DER|DER-ES|IOPES)\s*[–\-]\s*", "", t)
            if t == antes:
                break
    m = re.match(r"^(?:cons[oó]rcio\s+)?[^–-]{3,70}?\b(?:LTDA|S/A|S\.A\.|EIRELI|EPP|ME)\b\.?\s*[-–]\s*(.{18,})$", t, flags=re.I)      # "Empresa X Ltda - objeto": fica o objeto
    if m:
        t = m.group(1)
    t = re.sub(r"[\s,;-]*\b(NFS?-?e?|N\.?F\.?|NOTA FISCAL)\b[\s.:º°]*\d.*$", "", t, flags=re.I).strip(" -–:.)")     # sufixo de nota fiscal
    t = re.sub(r"^empresas?\s+(especializada|contratada)\w*\s+(na|em|para|no|de)\s+(execu[cç][aã]o|presta[cç][aã]o)?\s*(d[eao]s?\s+)?", "", t, flags=re.I)
    if re.search(r"pagamento d[ao]s? (medi|nota)|processo exclusivo|^pd\b|^despesas? com contrata", t[:100], re.I):      # texto de pagamento, não de objeto
        return ""
    if re.match(r"(liquida|pagto|encaminha|cancelamento|ateste|2026OB)", t, re.I) or re.search(r"\bCNPJ\b", t, re.I):          # texto de pagamento, não de objeto
        return ""
    if re.match(r"(reten[cç][aã]o|iss\b|(\d+[ºª]?\s*)?termo aditivo|aditivo|prorroga)", t, re.I):          # retenção de imposto e aditivo de prazo não descrevem a obra
        return ""
    if re.match(r"(empresa|contratada|construtora|consórcio|consorcio)\b", t, re.I) and not re.search(r"\b(obra|constru[cç][aã]o|reforma|pavimenta|ampliação|ampliacao|implanta)", t[:60], re.I):
        return ""
    if len(t) < 18 or (len(t) < 80 and EMPRESA.match(t)):
        return ""
    return t


def tira_prefixos_pagamento(t):
    """Tira do começo do texto os prefixos de ato de pagamento ("Empenho para cobrir despesa com", "NL Complementar.", "Liquidado nesta data, ..."), que escondem o objeto."""
    t = re.sub(r"^[^A-Za-zÀ-ú0-9]+", "", " ".join(str(t).split()))
    t = re.sub(r"^(?=[A-Za-z]*\d)[A-Za-z0-9]{2,6}\s*-\s+", "", t)                              # código do processo antes do texto (P19NB - ..., VN5 - ...)
    t = re.sub(r"^processo\s+de\s+pagamento\s*[:\-–]\s*", "", t, flags=re.I)
    t = re.sub(r"^liquidado nesta data[^.]*\.\s*", "", t, flags=re.I)                       # frase padrão de fechamento do período contábil
    t = re.sub(r"^nl\s*(complement\w*|parcial)?\.?\s*", "", t, flags=re.I)                 # "NL Complementar." (nota de lançamento)
    t = re.sub(r"^(pagamento|empenho|liquida[cç][aã]o)\s+referente\s+(a|à|ao|aos|às)\s+(?=aquisi|desapropria|obra|constru|reforma)", "", t, flags=re.I)
    t = re.sub(r"^empenho(\s+de)?(\s+\d{4})?\s*[-–:]?\s*(?=empresa|despesa|contrata)", "", t, flags=re.I)
    t = re.sub(r"^empenho\s+(destinado\s+)?(para|ao)\s+(cobrir\s+)?(a\s+)?(despesas?\s+(no exerc[ií]cio de \d{4}\s+)?(com\s+)?)?(a\s+)?", "", t, flags=re.I)
    t = re.sub(r"^cobrir\s+(a\s+)?despesas?\s+(com\s+)?(a\s+)?", "", t, flags=re.I)
    t = re.sub(r"^despesas?\s+(com\s+)?(a\s+)?", "", t, flags=re.I) if re.match(r"despesas?\s+(com\s+)?(a\s+)?contrata", t, re.I) else t
    t = re.sub(r"^contrata[cç][aã]o\s+de\s+empresa\s+especializada\s+(para|na|em)\s+(a\s+)?(realiza[cç][aã]o|execu[cç][aã]o|presta[cç][aã]o)\s+(d[eao]s?\s+)?", "", t, flags=re.I)
    t = re.sub(r"^empresa\s+especializada\s+(para|na|em)\s+(a\s+)?((realiza[cç][aã]o|execu[cç][aã]o|presta[cç][aã]o)\s+)?(d[eao]s?\s+)?", "", t, flags=re.I)
    return t


def titulo_do_historico(historico):
    """Descrição da obra no histórico do pagamento ("32ª Medição (período) - Contrato 74/2023 - Remanescente Construção do Hospital ... - NF 2069"), sem
    medição, contrato, nota fiscal e empresa; "" se o histórico é só de pagamento."""
    t = " ".join(str(historico).replace(" ? ", " – ").split())
    t = tira_prefixos_pagamento(t)
    if re.match(r"(pagamento|ref\b|referente|nf\b|nota)", t, re.I) or re.search(r"notas? fiscais?\s*[\d:]", t[:60], re.I):
        return ""
    t = objeto_do_resumo(t)
    t = re.sub(r"\s*[-–]\s*(NFS?-?e?|N\.?F\.?|NOTA FISCAL)\b.*$", "", t, flags=re.I).strip(" -–:.")
    return t if len(t) >= 25 else ""


PAGAMENTO_NO_INICIO = re.compile(r"(?:[A-Za-z0-9]{1,6}\s*[-–]\s+)?(?:despesas?\s+(?:irrf|iss|inss)|irrf|dua\b|dam\b|(?:\d{4}[.\s-]*)?(?:acerto|estorno)|liquida|pagto|encaminha|cancelamento|anula[cç][aã]o|ateste|nl\.|despesas? com contrata|empenho destinado|2026OB|2026NE)", re.I)


def texto_de_pagamento(t):
    """Texto que descreve o ato de pagamento (liquidação, nota fiscal, anulação de empenho) e não a obra."""
    return bool(PAGAMENTO_NO_INICIO.match(" ".join(str(t).split()))) or bool(re.search(r"\bCNPJ\b|\bNFS?-?e\b|Peça #\d+", str(t), re.I))


_CTR_OBJ = {}


def contratos_siga():
    """Objeto dos contratos do SIGA por (número do contrato, CNPJ do fornecedor): serve quando o empenho não casa com o contrato mas o histórico cita o número."""
    if not _CTR_OBJ:
        con = pd.concat([c.ler(f) for f in sorted(glob.glob(C + "siga-contratos-*.csv"))])
        con = con[con.Objeto.str.strip().ne("")]

        def nm(t):
            m = re.search(r"(\d{1,6})[/.-](\d{4})\s*$", str(t).strip()) or re.search(r"(\d{1,6})[/.-](\d{4})", str(t))
            return f"{int(m.group(1))}-{m.group(2)}" if m else ""
        for k, o in zip(con.NumeroDocumento.map(nm) + "|" + con.CnpjFornecedor.map(_digitos), con.Objeto):
            if not k.startswith("|") and k not in _CTR_OBJ:
                _CTR_OBJ[k] = o
        _CTR_OBJ["_"] = ""
    return _CTR_OBJ


def _titulo_iniciativa(ed, objeto_siga, acao, historicos=()):
    """Objeto da iniciativa: descrição do processo no e-Docs, senão objeto do contrato no SIGA, senão a descrição no histórico dos pagamentos,
    senão o nome da ação do orçamento."""
    desap = [t for t in (titulo_do_historico(h) for h in historicos) if t and re.search(r"desapropria", t, re.I) and not texto_de_pagamento(t)]
    if desap:                                                  # aquisição por desapropriação: o histórico diz o que foi adquirido, melhor que o resumo do processo
        return limpa_objeto(collections.Counter(desap).most_common(1)[0][0], 300), "histórico"
    if ed and not ed.get("naoEncontrado"):
        t = objeto_do_resumo(ed.get("resumo", ""))
        if t and not texto_de_pagamento(t):
            return limpa_objeto(t, 300), "e-Docs"
    objeto_siga = tira_prefixos_pagamento(objeto_siga) if objeto_siga else objeto_siga
    if objeto_siga and not texto_de_pagamento(objeto_siga):
        return limpa_objeto(objeto_siga, 300), "SIGA"
    cand = collections.Counter(t for t in (titulo_do_historico(h) for h in historicos) if t and not texto_de_pagamento(t))
    if cand:
        melhor = max(cand.items(), key=lambda kv: (kv[1], len(kv[0])))[0]
        return limpa_objeto(melhor, 300), "histórico"
    a = re.sub(r"^PPA DE RAP - ", "", acao.strip())
    return (titulo(a) if a.isupper() else a), "orçamento"


def _rotulo_processos(protocolos):
    """Processos do e-Docs citados um a um (até quatro), para o leitor consultar."""
    ps = sorted(set(protocolos))
    if not ps:
        return ""
    txt = ", ".join(ps[:4]) + (f" e outros {len(ps) - 4}" if len(ps) > 4 else "")
    return f"{'processo' if len(ps) == 1 else 'processos'} e-Docs {txt}"


FEDERAL = re.compile(r"GOVERNO FEDERAL|FUNDO NACIONAL|TRANSFERENCIA ESPECIAL DA UNIAO|TRANSFERENCIAS? DA UNIAO(?! REFERENTES A COMPENSA)")


def _ctr_norm(ctr):
    """12/2013 e 012-2013 são o mesmo contrato."""
    return "-".join(str(int(p)) for p in re.findall(r"\d+", ctr)) if ctr else ""


def construir_itens(df, ne2obj):
    """Itens por município e iniciativa a partir de linhas de despesa já atribuídas a município (coluna `municipio`)."""
    ed = _edocs()
    out = {}
    df = df.assign(prot=[_protocolo(a, b) for a, b in zip(df.CodigoProcesso, df.HistoricoDocumento)],
                   objeto=[ne2obj.get((pr, ne), "") for pr, ne in zip(df.CodigoProcesso, df.DocumentoEmpenho)])
    df["federal"] = _por_valor_unico(df.Fonte, lambda v: bool(FEDERAL.search(c.norm(v)))) if "Fonte" in df.columns else False
    df["chave"] = [p or (f"proc{cp}" if str(cp).strip() else f"{a}|{f}") for p, cp, a, f in zip(df.prot, df.CodigoProcesso, df.Acao, df.Favorecido)]
    for (mun, ch), g in df.groupby(["municipio", "chave"]):
        r = g.iloc[0]
        ctr0 = next((m.group(1) for m in (CONTRATO_NUM.search(h) for h in g.HistoricoDocumento) if m), "")
        obj0 = next((o for o in g.objeto if o), "")
        if not obj0 and ctr0 and len(re.findall(r"\d+", ctr0)) == 2:                  # empenho sem contrato no SIGA: tenta pelo número do contrato e o CNPJ
            obj0 = contratos_siga().get(f"{_ctr_norm(ctr0)}|{_digitos(r.CpfCnpjNis)}", "")
        tit, fonte = _titulo_iniciativa(ed.get(r.prot) if r.prot else None, obj0, r.Acao, g.HistoricoDocumento.unique()[:40])
        fav = re.sub(r"\s+", " ", str(r.Favorecido)).strip()
        fav = "Pessoa física" if str(r.get("TipoFavorecido", "")) == "1" else corta(titulo(fav) if fav.isupper() else fav, 60)
        if fav == "Pessoa física":                                       # desapropriações e indenizações: sem nome do proprietário, e numa só iniciativa
            tit, fonte = "Desapropriações e indenizações a proprietários (pessoas físicas)", "orçamento"
        ctr = next((m.group(1) for m in (CONTRATO_NUM.search(h) for h in g.HistoricoDocumento) if m), "")
        ctr = "" if re.fullmatch(r"\d{4}\.0+", ctr) else ctr          # número truncado no histórico (2024.0000) não identifica o contrato
        acao = re.sub(r"^PPA DE RAP - ", "", r.Acao.strip())
        partes = [fav, f"contrato {ctr}" if ctr else "", (titulo(acao) if acao.isupper() else acao) if fonte != "orçamento" else ""]
        out.setdefault(mun, []).append({"titulo": tit, "fav": fav, "ctr": ctr, "detalhe_base": " · ".join(p for p in partes if p), "prot": r.prot,
                                         "origem": ug_curta(r.UnidadeGestora), "pago": float(g.pago.sum()), "fonte_titulo": fonte, "federal": float(g[g.federal].pago.sum())})
    # o mesmo objeto, com o mesmo favorecido e contrato, aparece em vários processos (medições mensais): vira uma só iniciativa
    for mun, lista in out.items():
        jun = {}
        for i in lista:
            k = (i["fav"], _ctr_norm(i["ctr"])) if i["ctr"] else (c.norm(i["titulo"]), i["fav"], "")
            if k in jun:
                jun[k]["pago"] += i["pago"]
                jun[k]["federal"] += i["federal"]
                if i["pago"] > jun[k]["_max"]:                      # o contrato leva o título da sua maior parcela
                    jun[k].update(titulo=i["titulo"], detalhe_base=i["detalhe_base"], fonte_titulo=i["fonte_titulo"], _max=i["pago"])
            else:
                jun[k] = {**i, "protocolos": [], "_max": i["pago"]}
            j = jun[k]
            if i["prot"]:
                j["protocolos"].append(i["prot"])
        out[mun] = [{"titulo": j["titulo"], "origem": j["origem"], "pago": j["pago"], "fonte_titulo": j["fonte_titulo"],
                     "detalhe": " · ".join(p for p in (j["detalhe_base"], "recurso federal repassado ao Estado" if j["pago"] > 0 and j["federal"] >= 0.5 * j["pago"] else "", _rotulo_processos(j["protocolos"])) if p)}
                    for j in sorted(jun.values(), key=lambda x: -x["pago"])]
    return out

# ---------------------------------------------------------------------------------------------------------------
# Levantamento: canais (tipos de instrumento) por município, que fecham com o total do Estado e com o orçamento
# ---------------------------------------------------------------------------------------------------------------
TIPOS = [
    ("conv", "Convênio, acordo ou ajuste", "disc"),
    ("aux", "Auxílio ou subvenção", "disc"),
    ("rep", "Repasse a município sem convênio: apoio e programas", "disc"),
    ("inv", "Investimento direto do Estado no município", "disc"),
    ("inf", "Investimento direto localizado pelo objeto do contrato (inferido)", "disc"),
    ("ppp", "Contrato de PPP no município", "disc"),
    ("reg", "Repasses regulares e vinculados (fora do total)", "reg"),
]
NOME_TIPO = {k: n for k, n, _ in TIPOS}
NATUREZA_TIPO = {k: nat for k, _, nat in TIPOS}

# Proposta de classificação das ações de repasse sem convênio. É uma proposta para revisão: o critério é o Estado não ter
# controle sobre o valor (cofinanciamento obrigatório e regular, serviço contratado, repasse por critério legal).
REGULAR = re.compile(r"CONTRATUALIZA|SAMU|ATEN[CÇ][AÃ]O B[AÁ]SICA|PROTE[CÇ][AÃ]O SOCIAL|BENEF[IÍ]CIOS EVENTUAIS|COFINANCIAMENTO|TRA?N?SPORTE ESCOLAR|FARM[AÁ]CIAS|ADMINISTRA[CÇ][AÃ]O DA UNIDADE", re.I)
A_CONFIRMAR = re.compile(r"(?!x)x")                 # nenhuma ação a confirmar: as últimas duas foram validadas em 02/12/2026


def natureza_grupo(acao, g):
    """Natureza de um grupo de pagamentos (mesma unidade e ação): a ação diz, mas se o histórico dos pagamentos fala em cofinanciamento, o repasse é obrigatório."""
    nat, conf = natureza_acao(acao)
    if nat != "reg" and len(g) and g.HistoricoDocumento.str.contains("COFINANC", case=False).mean() >= 0.5:
        return "reg", False
    return nat, conf


def descricao_repasse(g):
    """O que é o repasse, a partir do programa e dos históricos mais frequentes dos pagamentos (sem rótulo de pagamento, código de processo nem o nome do município)."""
    prog = ""
    if "Programa" in g.columns and len(g):
        p = str(g.Programa.mode().iloc[0]).strip()
        prog = (titulo(p) if p.isupper() else p) if p and p.upper() not in ("NULL", "NAN") else ""
    cont = collections.Counter()
    for h in g.HistoricoDocumento:
        t = re.sub(r"^\d{4}[-/]\w+\s*[-–]\s*", "", " ".join(str(h).replace(" ? ", " – ").split()))
        t = re.sub(r"^[A-Za-zÀ-ú ]{3,30}:\s*", "", t)
        t = re.sub(r"^pagamento\s+para\s+cobrir\s+despesa\s+(com\s+)?(o\s+|a\s+)?(repasse\s+financeiro\s+)?(de\s+recursos\s+)?(do\s+|da\s+|para\s+)?", "", t, flags=re.I)
        t = re.sub(r"[-–]?\s*acordo\s+com\s+o\s+munic[ií]pio\s+de\s+[A-Za-zÀ-ú' ]+/[A-Z]{2},?\s*", "", t, flags=re.I)
        t = re.sub(r"\s*\d+[ªaº]?\s*parcela.*$", "", t, flags=re.I).strip(" ,.-–")
        t = re.split(r"[\s.-]*(?:\d{4}[.\s]*)?(?:acerto|estorno)\b", t.replace("*", ""), maxsplit=1, flags=re.I)[0].strip(" ,.-–")      # corta o acerto contábil que vem colado ao final
        if len(t) >= 15 and not re.match(r"(pagamento|ref\b|referente|ordem banc|anula)", t, re.I) and not texto_de_pagamento(t):
            cont[corta(t, 150)] += 1
    hist = [t for t, _ in cont.most_common(2)]
    return " · ".join(x for x in ((f"Programa {prog}" if prog else ""), "; ".join(hist)) if x)


NATUREZA_ESTADO = {}                       # (unidade, ação) -> (natureza, a confirmar), decidida com todos os pagamentos do Estado, igual em todos os municípios


def fixa_naturezas(reg):
    NATUREZA_ESTADO.clear()
    for (ug, acao), g in reg.groupby(["ug", "acao"]):
        NATUREZA_ESTADO[(ug, acao)] = natureza_grupo(acao, g)


def natureza_acao(acao):
    """('reg' ou 'disc', a_confirmar) para uma ação orçamentária de repasse sem convênio."""
    a = c.norm(acao)
    reg = bool(REGULAR.search(a))
    return ("reg" if reg else "disc"), bool(A_CONFIRMAR.search(a))


def tipo_instrumento(nome_tipo):
    return "aux" if str(nome_tipo).upper().startswith("AUXILIO") else "conv"


def enxuga_itens(itens, minimo=100000.0):
    """Tira do detalhe as linhas sem valor e junta, por tipo, as de valor muito pequeno numa linha só; a soma das linhas não muda.
    Instrumentos vigentes ou a iniciar ficam sempre, mesmo sem pagamento no ano."""
    out, pequenos = [], {}
    for it in itens:
        v = [abs(it.get(k) or 0.0) for k in ("pactuado", "pago", "a_liberar")]
        vigente = it.get("situacao") in ("Vigente", "A iniciar")
        if not any(v) and not vigente:
            continue
        if it["tipo"] in ("rep", "inv", "inf", "ppp") and 0 < (v[1] + v[2]) < minimo:
            pequenos.setdefault(it["tipo"], []).append(it)
            continue
        out.append(it)
    for tipo, lista in pequenos.items():
        if len(lista) == 1:
            out.append(lista[0])
            continue
        maiores = sorted(lista, key=lambda i: -((i.get("pago") or 0) + (i.get("a_liberar") or 0)))[:4]
        incl = "; ".join(f"{corta(re.sub(r"^(obras?|servi[cç]os?|processo)\s*:\s*", "", tira_prefixos_pagamento(i['titulo']), flags=re.I), 55)} (R$ {((i.get('pago') or 0) + (i.get('a_liberar') or 0)) / 1e3:,.0f} mil)".replace(",", ".") for i in maiores)
        out.append({"tipo": tipo, "titulo": f"Outros {len(lista)} itens, cada um com menos de R$ 100 mil",
                    "detalhe": f"Reunidos por valor pequeno, sem mudar a soma (critério nas notas). Maiores: {incl}" + (f"; e mais {len(lista) - 4}" if len(lista) > 4 else ""), "ref": "", "origem": "", "pactuado": None,
                    "pago": sum(i.get("pago") or 0.0 for i in lista), "a_liberar": (sum(i.get("a_liberar") or 0.0 for i in lista) if tipo != "inf" else None)})
    return out


EXCL_CONV_EMENDA = [0.0]                     # pago em 2026 dos convênios e auxílios financiados por emendas (soma dos municípios)


def canais_e_detalhe(nome, mm, inst, rg, loc_mun, inferidos=(), inv_ini=()):
    """Canais do município (uma linha por tipo) e o detalhamento que os compõe. Soma do detalhe = canal, por construção."""
    canais = {k: {"qtd": None, "pactuado": None, "pago": 0.0, "a_liberar": 0.0} for k, _, _ in TIPOS}
    itens = []
    EXCL_CONV_EMENDA[0] += float(mm[mm.emenda].pago_ano.sum())          # emenda parlamentar: executada em um só ano, fica fora do levantamento
    mm = mm[~mm.emenda]
    # instrumentos do cadastro
    for k in ("conv", "aux"):
        g = mm[mm.nomeTipoTransferencia.map(tipo_instrumento) == k]
        vig = g[g.situacao.isin(["Vigente", "A iniciar"])]
        canais[k].update({"qtd": int(len(vig)), "pactuado": float(vig.pactuado.sum()), "pago": float(g.pago_ano.sum()),
                          "a_liberar": float(vig[vig.rastreavel].saldo_a_liberar.sum())})
    por_cod = {i["cod"]: i for i in inst}
    for cod, r in mm.iterrows():
        i = por_cod.get(int(cod))
        if i is None:
            continue
        vig = i["situacao"] in ("Vigente", "A iniciar")
        itens.append({"tipo": tipo_instrumento(r.nomeTipoTransferencia), "titulo": i["objeto"], "ref": i["numero"], "origem": i["concedente"],
                      "inicio": i["inicio"], "fim": i["fim"], "situacao": i["situacao"], "emenda": i["emenda"],
                      "pactuado": i["pactuado"] if vig else None, "pago": i["pago_ano"] or 0.0,
                      "a_liberar": (i["saldo"] if (vig and i["rastreavel"]) else None)})
    # repasses sem convênio
    for (ug, acao), g in rg.groupby(["ug", "acao"]):
        nat, conf = NATUREZA_ESTADO.get((ug, acao)) or natureza_grupo(acao, g)
        k = "reg" if nat == "reg" else "rep"
        pago = float(g.ValorPago.sum() + g.ValorRap.sum())
        livre = float(g.a_pagar.sum())
        canais[k]["pago"] += pago
        canais[k]["a_liberar"] += livre
        itens.append({"tipo": k, "titulo": titulo(acao) if acao.isupper() else acao, "detalhe": descricao_repasse(g), "ref": "", "origem": ug_curta(ug), "pactuado": None,
                      "pago": pago, "a_liberar": livre, "a_confirmar": conf})
    # localizados no município pelo orçamento
    inv_loc = [it for it in loc_mun["itens"] if it["categoria"] == "investimento"]
    if inv_loc and inv_ini:
        # detalha o investimento localizado por iniciativa (processo, contrato, favorecido); o que não foi identificado vira linha de resíduo,
        # de modo que a soma das linhas continue igual ao valor do orçamento
        tot_pago = sum(it["pago"] or 0.0 for it in inv_loc)
        positivas = [i for i in inv_ini if i["pago"] > 0]                         # estornos e saldos negativos não formam iniciativa
        ini_total = sum(i["pago"] for i in positivas)
        fator = min(1.0, tot_pago / ini_total) if ini_total > 0 else 1.0
        canais["inv"]["pago"] += tot_pago
        canais["inv"]["a_liberar"] += sum(it["a_liberar"] or 0.0 for it in inv_loc)
        grandes = [i for i in positivas if i["pago"] * fator >= 10000.0]            # pagamentos pequenos não aparecem um a um: vão para o resíduo
        for i in sorted(grandes, key=lambda x: -x["pago"]):
            itens.append({"tipo": "inv", "titulo": i["titulo"], "detalhe": i["detalhe"], "ref": "", "origem": i["origem"], "pactuado": None, "pago": i["pago"] * fator, "a_liberar": 0.0})
        resid = tot_pago - sum(i["pago"] * fator for i in grandes)
        if resid > max(1000.0, 0.005 * tot_pago) or (resid > 1.0 and not grandes):
            acoes = ", ".join(it["acao"] for it in sorted(inv_loc, key=lambda x: -(x["pago"] or 0))[:2])
            itens.append({"tipo": "inv", "titulo": "Demais pagamentos nas ações localizadas no município (valores pequenos ou sem processo identificado)", "detalhe": acoes, "ref": "", "origem": "",
                          "pactuado": None, "pago": resid, "a_liberar": 0.0})
        elif resid > 0 and grandes:
            maior = max((it for it in itens if it["tipo"] == "inv" and it["pago"] > 0), key=lambda it: it["pago"])
            maior["pago"] += resid
        for it in inv_loc:
            if (it["a_liberar"] or 0) > 0:
                for fav, v in (it.get("a_pagar") or [(None, it["a_liberar"])]):
                    nome_fav = "Pessoa física" if fav is None else corta(titulo(fav) if fav.isupper() else fav, 60)
                    itens.append({"tipo": "inv", "titulo": f"{it['acao']}: empenhado e ainda não pago" + (f" a {nome_fav}" if fav else ""), "detalhe": "", "ref": "", "origem": it["unidade"],
                                  "pactuado": None, "pago": 0.0, "a_liberar": v})
    for it in loc_mun["itens"]:
        if inv_loc and inv_ini and it["categoria"] == "investimento":
            continue
        k = {"investimento": "inv", "ppp": "ppp"}[it["categoria"]]
        canais[k]["pago"] += it["pago"] or 0.0
        canais[k]["a_liberar"] += it["a_liberar"] or 0.0
        tit_ = it.get("titulo") or it["acao"]
        if not it.get("titulo") and not (it["pago"] or 0) and (it["a_liberar"] or 0) > 0:
            tit_ += ": empenhado e ainda não pago"
        itens.append({"tipo": k, "titulo": tit_, "detalhe": it.get("detalhe", ""), "ref": "", "origem": it["unidade"], "pactuado": None,
                      "pago": it["pago"] or 0.0, "a_liberar": it["a_liberar"] or 0.0})
    for it in inferidos:
        canais["inf"]["pago"] += it["pago"]
        itens.append({"tipo": "inf", "titulo": it["titulo"], "detalhe": it.get("detalhe", ""), "ref": "", "origem": it["origem"], "pactuado": None, "pago": it["pago"], "a_liberar": None})
    canais["inf"]["a_liberar"] = None
    itens = enxuga_itens(itens)
    out = {k: {kk: (r2(vv) if isinstance(vv, float) else vv) for kk, vv in v.items()} for k, v in canais.items()}
    for it in itens:
        for kk in ("pactuado", "pago", "a_liberar"):
            if isinstance(it.get(kk), float):
                it[kk] = r2(it[kk])
    return out, itens


# Base da classificação, por ação (conferida em fontes oficiais em 02/12/2026; ver o Anexo A)
BASE_ACAO = [
    (re.compile(r"TRA?N?SPORTE ESCOLAR"), "Obrigatório. Programa Estadual de Transporte Escolar (PETE/ES), Lei estadual 9.999/2013: o Estado repassa aos municípios o custo do transporte de alunos da rede estadual "
     "pela quilometragem e capacidade dos veículos (Portaria SEDU 43-R/2016, valores de referência), com plano de aplicação aprovado pela Sedu."),
    (re.compile(r"COOPERA[CÇ][AÃ]O ESTADO/MUNIC"), "Discricionário. Funpaes, fundo criado pela Lei estadual 10.787/2017 e reestruturado pela Lei 11.790/2023: edital de chamada pública, em que a Sedu seleciona e "
     "dimensiona os projetos dos municípios por critérios técnicos e paga fundo a fundo, com recursos do Tesouro."),
    (re.compile(r"ATENDIMENTO [AÀ] POPULA"), "Discricionário. Resposta a áreas de risco pela Defesa Civil, decidida pelo Estado caso a caso. Classificação validada em 02/12/2026."),
    (re.compile(r"REDU[CÇ][AÃ]O DA POBREZA"), "Obrigatório. O histórico dos pagamentos fala em cofinanciamento de equipes técnicas (Programa Incluir). Classificação validada em 02/12/2026."),
]


def base_da_acao(acao, nat=None):
    """Base da classificação; a de cofinanciamento só vale para o grupo de pagamentos classificado como obrigatório."""
    for rx, b in BASE_ACAO:
        if rx.search(c.norm(acao)):
            if b.startswith("Obrigatório. O histórico") and nat not in (None, "reg"):
                return ""
            return b
    return ""


def classificacao_acoes(reg):
    """Ações de repasse sem convênio do ano, com a natureza proposta (regular ou discricionária), para revisão."""
    out = []
    for (ug, acao), g in reg.groupby(["ug", "acao"]):
        nat, conf = NATUREZA_ESTADO.get((ug, acao)) or natureza_grupo(acao, g)
        out.append({"unidade": ug_curta(ug), "acao": titulo(acao) if acao.isupper() else acao, "natureza": nat, "a_confirmar": conf, "base": base_da_acao(acao, nat),
                    "pago": r2(float(g.ValorPago.sum() + g.ValorRap.sum()))})
    out.sort(key=lambda x: -x["pago"])
    return out



def visao_geral(resumo_canais, o_todas, canais_a, canais_b_total):
    """Tabela geral por tipo de instrumento, somando os municípios, e conciliação com o orçamento estadual do ano."""
    linhas = []
    for k, nome, nat in TIPOS:
        v = [rc[k] for rc in resumo_canais]
        linhas.append({"tipo": k, "nome": nome, "natureza": nat, "qtd": sum((x["qtd"] or 0) for x in v) if k in ("conv", "aux") else None,
                       "pactuado": r2(sum((x["pactuado"] or 0) for x in v)) if k in ("conv", "aux") else None,
                       "pago": r2(sum(x["pago"] or 0 for x in v)), "a_liberar": (None if k == "inf" else r2(sum(x["a_liberar"] or 0 for x in v))),
                       "municipios": int(sum(1 for x in v if (x["pago"] or 0) > 0 or (x["qtd"] or 0) > 0))})
    o = o_todas.copy()
    for k in ("DespesaPaga",):
        if not pd.api.types.is_numeric_dtype(o[k]):
            o[k] = c.numero(o[k])
    mod, gnd, loc, hosp = o.CodigoModalidade, o.CodigoGrupoDespesa, o.Municipio != "999999", o.Acao.str.contains(CONTRATUAL_50)
    em_escopo = mod.isin(["40", "41", "42"])
    emenda, estr = mascara_emenda(o), mascara_estrutura(o)
    cand_inv, cand_ppp, cand_ent = (mod == "90") & (gnd == "4") & loc, (mod == "67") & loc, (mod == "50") & ~hosp & loc
    d_inv, d_ppp, d_ent = cand_inv & ~emenda & ~estr, cand_ppp & ~emenda, pd.Series(False, index=o.index)
    resto = ~(em_escopo | d_inv | d_ppp | d_ent)
    regras = [
        ("Investimentos, PPP e apoio a entidades pagos com emendas parlamentares, localizados em município", (cand_inv | cand_ppp | cand_ent) & emenda),
        ("Investimentos em sedes e estrutura administrativa do Estado e de outros Poderes, localizados em município", cand_inv & estr & ~emenda),
        ("Apoio a entidades privadas sem fins lucrativos, localizado em município (modalidade 50)", cand_ent & ~emenda),
        ("Aplicação direta de custeio, pessoal, dívida e demais despesas do Estado (modalidade 90, exceto investimentos localizados)", (mod == "90") & ~((gnd == "4") & loc) & ~((gnd == "4") & ~loc)),
        ("Investimentos diretos que o orçamento não localiza em município (modalidade 90, grupo 4)", (mod == "90") & (gnd == "4") & ~loc),
        ("Entidades privadas: manutenção da rede hospitalar e contratos de saúde (modalidade 50)", (mod == "50") & hosp),
        ("Entidades privadas sem município no orçamento, demais ações (modalidade 50)", (mod == "50") & ~hosp & ~loc),
        ("Empresas privadas (modalidade 60) e PPP sem município (67)", mod.isin(["60"]) | ((mod == "67") & ~loc)),
        ("Consórcios públicos (modalidade 71)", mod == "71"),
        ("Transferências à União, a Estados e ao exterior (modalidades 20, 22, 30 e 80)", mod.isin(["20", "22", "30", "80"])),
        ("Aplicação entre órgãos e com recursos de outros entes (modalidades 91 e 92)", mod.isin(["91", "92"])),
        ("Reservas e dotações a definir (modalidade 99)", mod == "99"),
    ]
    fora, usado = [], pd.Series(False, index=o.index)
    for nome, filtro in regras:
        f = filtro & resto & ~usado
        usado |= f
        fora.append({"nome": nome, "pago": r2(o[f].DespesaPaga.sum())})
    # os investimentos diretos sem município são repartidos: o que foi atribuído a município (inferido) sai deste grupo;
    # o intermunicipal e o sem identificação completam o valor do orçamento (o resíduo absorve a diferença entre a despesa e o orçamento)
    inf_pago = r2(sum(l["pago"] for l in linhas if l["tipo"] == "inf"))
    for f in fora:
        if f["nome"].startswith("Investimentos diretos que o orçamento não localiza"):
            total_sem = f["pago"]
            inter = min(r2(canais_a["intermunicipal"]), max(total_sem - inf_pago, 0)) if canais_a else 0.0
            ex_em, ex_es = (r2(canais_a.get("excl_emenda", 0.0)), r2(canais_a.get("excl_estrutura", 0.0))) if canais_a else (0.0, 0.0)
            for g_ in fora:
                if g_["nome"].startswith("Investimentos, PPP e apoio a entidades pagos com emendas"):
                    g_["pago"] = r2(g_["pago"] + ex_em)
                if g_["nome"].startswith("Investimentos em sedes e estrutura administrativa"):
                    g_["pago"] = r2(g_["pago"] + ex_es)
            sem_id = r2(max(total_sem - inf_pago - inter - ex_em - ex_es, 0))
            f["nome"] = "Investimentos diretos intermunicipais, em mais de um município (modalidade 90, grupo 4)"
            f["pago"] = inter
            fora.append({"nome": "Investimentos diretos sem município identificado: equipamentos, bens, serviços e obras sem lugar no texto (modalidade 90, grupo 4)", "pago": sem_id})
            break
    ex_conv = r2(canais_a.get("excl_conv_emenda", 0.0)) if canais_a else 0.0
    fora.append({"nome": "Convênios e auxílios financiados por emendas parlamentares (modalidades 40, 41 e 42)", "pago": ex_conv})
    soma_fora = sum(x["pago"] for x in fora)
    pago_mod = float(o[em_escopo].DespesaPaga.sum())
    dentro = sum(l["pago"] for l in linhas)
    pago_inv_ent_ppp = sum(l["pago"] for l in linhas if l["tipo"] in ("inv", "ppp"))
    # diferença: o que o orçamento paga nas modalidades 40, 41 e 42 contra convênios (cadastro) mais repasses (despesa)
    dif = r2(pago_mod - sum(l["pago"] for l in linhas if l["tipo"] in ("conv", "aux", "rep", "reg")) - ex_conv)
    total = r2(float(o.DespesaPaga.sum()))
    nao_cobertos = [l for l in fora if l["pago"] is not None]
    resid = r2(total - dentro - soma_fora - dif)   # deve ser zero: partição completa
    return {"linhas": linhas, "fora": fora, "diferenca_fontes": dif, "total_orcamento": total, "residuo": resid}


# ---------------------------------------------------------------------------------------------------------------
# Saída
# ---------------------------------------------------------------------------------------------------------------
ACRONIMOS = {"SAAE", "SAMAE", "SEMAE", "ES", "APAE", "CRAS", "CREAS", "UBS", "PSF", "ESF", "CAPS", "UPA", "SAMU", "SEDURB",
             "FEHAB", "FUNDEB", "PNAE", "PAC", "IPTU", "BR", "ONG", "SUS", "EJA", "CMEI", "EMEI", "EMEF", "EEEFM", "CEIM",
             "FMS", "ETE", "ETA", "SESA", "SEDU", "SECULT", "SEAG", "SESPORT", "II", "III", "IV", "VI", "VII", "VIII", "IX",
             "LED", "CNPJ", "SESP", "DER", "IDAF", "IEMA", "PMES", "CBMES", "PCES", "FUNDAGUA", "RCC", "GPS", "CEASA",
             "MG", "RJ", "BA", "SP", "EEEM", "EEEFMTI", "CEET", "CEEMTI", "CEEFMTI", "EEEFM", "DPM", "DEIC", "DML", "ETI", "SEDESE", "IFES", "IFSP", "ARP", "RDCI", "TCE", "SEJUS", "IASES", "SEDEST"}
MINUSCULAS = {"DE", "DA", "DO", "DAS", "DOS", "E", "EM", "NA", "NO", "NAS", "NOS", "PARA", "POR", "COM", "A", "O", "AS", "OS",
              "AO", "AOS", "OU", "QUE", "SE", "SEU", "SUA", "ENTRE", "SOBRE", "PELO", "PELA"}
BOILERPLATE = [
    r"^(O )?PRESENTE (CONVENIO|TERMO( DE [A-Z ]+)?|INSTRUMENTO) (TEM|VISA)( POR| COMO| A)? (OBJETO|OBJETIVO)( (A|O|E A|E O)\b)? ?",
    r"^(CONVENIO|TERMO DE [A-Z ]+|AUXILIO)( N[^ ]* ?[\d/\-.]+)? TEM (POR|COMO) (OBJETO|OBJETIVO)( (A|O)\b)? ?",
    r"^(REGISTRO DO )?(TERMO DE [A-Z ]+|CONVENIO|AUXILIO)( N[^ ]* ?[\d/\-.]+)? (QUE ENTRE SI CELEBRAM .*?, )?TENDO COMO OBJETO( (A|O)\b)? ?",
    r"^CONVENIO COM TRANSFERENCIA DE RECURSOS (FINANCEIROS )?PARA ",
    r"^REGISTRO (DO|DA|DE) [A-Z ]*N[^ ]* ?[\d/\-.]+ TEM (POR|COMO) (OBJETO|OBJETIVO)( (A|O)\b)? ?",
    r"^(CONVENIO|TERMO DE [A-Z ]+)( N[^ ]* ?[\d/\-.]+)?,? TEM (POR|COMO) (OBJETO|OBJETIVO)( (A|O)\b)? ?",
    r"^TEM (POR|COMO) (OBJETO|OBJETIVO)( (A|O)\b)? ?",
    r"^OBJETO: ?",
]
SUFIXOS = [
    r",? ?CONFORME (DETALHADO )?(NO )?PLANO DE TRABALHO.*$",
    r",? ?(DE ACORDO COM|CONFORME) (O )?PLANO DE TRABALHO.*$",
    r"[ .-]*\(?(DATA DE REGISTRO|REGISTRADO EM)[: ]*(EM )?\d+/\d+/\d{4}.*$",
    r"[ .-]+\d{2}/\d{2}/\d{4}\)?\.?$",
    r"\.? ?PROC(ESSO)?\.? ?[A-Z0-9-]{6,}\.?$",
    r",? ?ESPECIALMENTE ELABORADO QUE FAZ PARTE INTEGRANTE.*$",
    r"\.? ?PROCESSO [A-Z0-9-]+\.?$",
]
UG_ROTULOS = [
    (r"^FUNDO EST\. DE APOIO A AMP", "Fundo de Apoio à Educação Infantil e ao Ensino Fundamental"),
    (r"^FUNDO DE MANUT\. E DESENV\. DA EDUCACAO BASICA", "Fundeb"),
]


def _palavra(p, primeira):
    base = p.strip(".,;:()")
    up = base.upper()
    if up in ACRONIMOS or re.match(r"^ES-?\d*$", up) or re.search(r"\d", base) and re.match(r"^[A-Z]{2}-?\d+", up):
        return p.upper()
    if re.search(r"\d", base):
        return p
    if up in MINUSCULAS and not primeira:
        return p.lower()
    if not p:
        return p
    i = next((k for k, ch in enumerate(p) if ch.isalpha()), None)
    return p if i is None else p[:i] + p[i].upper() + p[i + 1:].lower()


def titulo(txt):
    """Caixa de título para texto que veio todo em maiúsculas (siglas e preposições preservadas)."""
    partes = re.split(r"([ /\-.])", txt)
    out, primeira = [], True
    for p in partes:
        if p in (" ", "/", "-", ".", ""):
            out.append(p)
            continue
        out.append(_palavra(p, primeira))
        primeira = False
    return re.sub(r"\bS/a\b", "S/A", "".join(out))               # "S/A" não pode virar "S/a" pela regra de preposição


def corta(texto, n):
    """Corta no limite de palavra e marca com reticências; nunca no meio de uma palavra."""
    t = str(texto)
    if len(t) <= n:
        return t
    return t[:n].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"


def limpa_objeto(txt, limite=320):
    t = re.sub(r"\s+", " ", str(txt)).replace(" ? ", " – ").replace("*", "").strip()
    t = re.sub(r"\s*\|\s*(VIG[ÊE]NCIA|VALOR|PRAZO|PROCESSO|PRO\b|PROPOSTA|CONTRATO N).*$", "", t, flags=re.I)         # rodapé do objeto no SIGA: "| Vigência: ... | Valor global ..."
    t = re.sub(r"\?([^?]{2,90}?)\?", r"“\1”", t)    # a origem trocou as aspas por ?
    t = re.sub(r"\.?\s+Data d(o Registro.*)?$", "", t)         # sufixo do cadastro, às vezes cortado na origem
    t = re.sub(r"\s?\?(?=[A-Za-zÀ-ÿ])", " ", t).replace("?", "").strip()   # aspa aberta sem par, perdida na origem
    t = re.sub(r"^\?", "", t)
    # decide os cortes por um espelho sem acento, caractere a caractere (mesmo comprimento do original)
    n = "".join((unicodedata.normalize("NFKD", ch)[:1] or ch).upper() for ch in t)
    for rx in BOILERPLATE:
        m = re.match(rx, n)
        if m:
            t, n = t[m.end():], n[m.end():]
    for rx in SUFIXOS:
        m = re.search(rx, n)
        if m and m.start() > 8:
            t, n = t[:m.start()], n[:m.start()]
    t = re.sub(r"^[^A-Za-zÀ-ÿ0-9]+", "", t.strip(" ,.;"))
    if sum(ch.isupper() for ch in t) > 0.6 * max(1, sum(ch.isalpha() for ch in t)):
        t = titulo(t)
    if len(t) > limite:
        t = t[:limite].rsplit(" ", 1)[0] + "…"
    return t[:1].upper() + t[1:]


def ug_curta(nome):
    n = re.sub(r"\s+", " ", nome).strip()
    for rx, rotulo in UG_ROTULOS:
        if re.match(rx, c.norm(n)):
            return rotulo
    if n.upper().startswith("SECRETARIA") and re.match(r"^SECRETARIA (DE |DA |DO )?ESTADO", n, flags=re.I):
        n = re.sub(r"^SECRETARIA (DE |DA |DO )?ESTADO (DE |DA |DO )?", "Sec. ", n, flags=re.I)
    return titulo(n) if n.isupper() or n.startswith("Sec. ") is False and n.upper() == n else titulo(n)


def r2(x):
    return None if x is None or (isinstance(x, float) and pd.isna(x)) else round(float(x), 2)


def d2s(x):
    return None if pd.isna(x) else x.strftime("%Y-%m-%d")


def _objeto_instrumento(r):
    """O objetivo do cadastro; quando é só um rótulo curto ("Veículo utilitário"), acrescenta a justificativa, que costuma dizer o que se faz."""
    base = str(r.objetivo or r.objeto or "").strip()
    just = " ".join(str(r.justificativa or "").split())
    if len(base) < 30 and len(just) > len(base) + 15:
        return f"{base.rstrip('. ')}: {just}"
    return base


def instrumento(r, emp_np):
    return {
        "cod": int(r.name), "numero": re.sub(r"\s+", " ", str(r.numOriginal)).strip(),
        "processo": re.sub(r"\s+", " ", str(r.nome)).strip(), "concedente": ug_curta(r.ugNome),
        "tipo": "Auxílio ou subvenção" if r.nomeTipoTransferencia.startswith("AUXILIO") else "Convênio, termo ou acordo",
        "convenente": titulo(re.sub(r"\s+", " ", r.nomeConcedenteConvenente).strip()),
        "objeto": limpa_objeto(_objeto_instrumento(r)),
        "inicio": d2s(r.inicio), "fim": d2s(r.fim), "fim_original": d2s(r.fim_orig) if r.fim_orig != r.fim else None,
        "aditivos_n": int(r.n_ad), "celebracao": d2s(r.celebracao),
        "pactuado": r2(r.pactuado), "valor_original": r2(r.valor_orig), "aditivos": r2(r.aditivos),
        "contrapartida": r2(r.contrapartida),
        "pago_acumulado": r2(r.pago_acum) if r.rastreavel else None, "pago_ano": r2(r.pago_ano),
        "saldo": r2(r.saldo), "empenhado_a_pagar": r2(min(emp_np.get(r.name, 0.0), r.saldo) if r.rastreavel and r.saldo == r.saldo else emp_np.get(r.name, 0.0)),
        "situacao": r.situacao, "emenda": bool(r.emenda), "rastreavel": bool(r.rastreavel),
    }


def emp_nao_pago_convenios(d):
    x = d[~d.sem_convenio & (d.ano == ANO) & d.DocumentoEmpenho.str.startswith(str(ANO))].copy()
    x["cod"] = x.CodigoConvenioConcedido.str.strip()
    g = x.groupby(["cod", "DocumentoEmpenho"]).agg(emp=("ValorEmpenho", "sum"), pg=("ValorPago", "sum"))
    g["a"] = (g.emp - g.pg).clip(lower=0)
    return g.groupby("cod").a.sum().to_dict()


POPULACAO = {}


def carrega_populacao():
    """População média de 2019 a 2026 (IBGE), copiada do site-eduardo para `populacao-es.json`."""
    POPULACAO.update(json.load(open(os.path.join(c.AQUI, "populacao-es.json"), encoding="utf-8"))["pop_media"])


def principal():
    carrega_populacao()
    cv, ex = montar_convenios()
    d = carregar_despesas(cv)
    reg = montar_regulares(d)
    fixa_naturezas(reg)
    cof = cofinanciamento()
    cons = constitucionais()
    tce = receitas_tce()
    rcl = rcl_municipios()
    o26, livre, o_todas = dotacao_nao_empenhada()
    loc = localizados(o_todas)
    loc_est = resumo_localizados(loc)
    loc_fora = nao_localizado(o_todas)
    inf_mun, inf_est, inv_ini = investimentos_inferidos(o_todas)
    emp_np = emp_nao_pago_convenios(d)
    proj_mun, proj_est = projecao_2027(reg, loc, o_todas)
    os.makedirs(os.path.join(SAIDA, "m"), exist_ok=True)
    mun = c.municipios()
    m = cv[cv.tipo_conv == "municipal"]
    resumo = []
    todos_canais = []
    EXCL_CONV_EMENDA[0] = 0.0
    for info in mun:
        nome = info["nome"]
        mm = m[m.municipio == nome]
        vig = mm[mm.situacao.isin(["Vigente", "A iniciar"])]
        vig_r = vig[vig.rastreavel]
        rel = mm[mm.situacao.isin(["Vigente", "A iniciar"]) | (mm.pago_ano > 0) | ((mm.situacao == "Vigência encerrada") & (mm.fim.dt.year == ANO))]
        inst = [instrumento(r, emp_np) for _, r in rel.sort_values(["situacao", "fim"], ascending=[False, True]).iterrows()]
        a = {
            "n_vigentes": int(len(vig)), "pactuado_vigentes": r2(vig.pactuado.sum()),
            "pago_acum_vigentes": r2(vig_r.pago_acum.sum()), "saldo_a_liberar": r2(vig_r.saldo_a_liberar.sum()),
            "n_vigentes_nao_rastreaveis": int((~vig.rastreavel).sum()), "pactuado_nao_rastreavel": r2(vig[~vig.rastreavel].pactuado.sum()),
            "empenhado_a_pagar": r2(sum(min(emp_np.get(i, 0.0), s if s == s else 1e18) for i, s in zip(vig.index, vig.saldo))),
            "pago_ano": r2(mm.pago_ano.sum()), "n_novos_ano": int((mm.celebracao.dt.year == ANO).sum()),
            "pactuado_novos_ano": r2(mm[mm.celebracao.dt.year == ANO].pactuado.sum()),
            "n_sem_vigencia": int((mm.saldo_sem_vigencia > 0).sum()), "saldo_sem_vigencia": r2(mm.saldo_sem_vigencia.sum()),
            "saldo_por_termino": {
                "ate_" + str(ANO): r2(vig_r[vig_r.fim.dt.year <= ANO].saldo_a_liberar.sum()),
                str(ANO + 1): r2(vig_r[vig_r.fim.dt.year == ANO + 1].saldo_a_liberar.sum()),
                str(ANO + 2): r2(vig_r[vig_r.fim.dt.year == ANO + 2].saldo_a_liberar.sum()),
                "depois": r2(vig_r[vig_r.fim.dt.year > ANO + 2].saldo_a_liberar.sum())},
            "saldo_alem_do_exercicio": r2(vig_r[vig_r.fim.dt.year > ANO].saldo_a_liberar.sum()),
            "por_concedente": [
                {"concedente": k, "n": int(len(g)), "pactuado": r2(g.pactuado.sum()), "saldo": r2(g.saldo_a_liberar.sum())}
                for k, g in sorted(vig.assign(ug=vig.ugNome.map(ug_curta)).groupby("ug"), key=lambda kv: -kv[1].pactuado.sum())],
            "emenda_pactuado_vigentes": r2(vig[vig.emenda].pactuado.sum()), "emenda_n_vigentes": int(vig.emenda.sum()),
        }
        rg = reg[reg.municipio == nome]
        linhas = []
        for (ug, acao, mod), g in rg.groupby(["ug", "acao", "Modalidade"]):
            linhas.append({"ug": ug_curta(ug), "acao": titulo(acao) if acao.isupper() else acao,
                           "modalidade": "Fundo a fundo" if "FUNDO A FUNDO" in mod else ("Execução delegada (transporte escolar)" if "DELEGADA" in mod else "Transferência a município"),
                           "empenhado": r2(g.ValorEmpenho.sum()), "pago": r2(g.ValorPago.sum()), "pago_rap": r2(g.ValorRap.sum()),
                           "a_pagar": r2(g.a_pagar.sum())})
        linhas.sort(key=lambda x: -(x["pago"] + x["pago_rap"]))
        suas = float(cof.get(nome, 0.0))
        b = {"linhas": linhas, "empenhado": r2(rg.ValorEmpenho.sum()), "pago": r2(rg.ValorPago.sum()), "pago_rap": r2(rg.ValorRap.sum()),
             "a_pagar": r2(rg.a_pagar.sum()), "cofinanciamento_suas_plano": r2(suas),
             "pago_emendas_ano": r2(d[(d.municipio == nome) & (d.ano == ANO) & d.emenda].pago_total.sum())}
        cc = cons.loc[info["ibge"]] if info["ibge"] in cons.index else None
        t = tce.get(nome)
        pago_estado = (a["pago_ano"] or 0) + (b["pago"] or 0) + (b["pago_rap"] or 0)
        c_tce = None
        if t:
            c_tce = {k: r2(v) if isinstance(v, float) else v for k, v in t.items()}
            c_tce["convenios_nao_arrecadado"] = r2(max(t["convenios_prev"] - t["convenios"], 0.0))
            c_tce["rcl"] = r2(rcl[nome]["rcl"]) if nome in rcl else None
            c_tce["rcl_ate"] = f"{rcl[nome]['ano']}-{rcl[nome]['mes']:02d}" if nome in rcl else None
            c_tce["pago_estado_sobre_rcl"] = round(pago_estado / rcl[nome]["rcl"], 4) if nome in rcl and rcl[nome]["rcl"] else None
        loc_mun = localizados_do_municipio(loc, nome)
        canais, detalhe = canais_e_detalhe(nome, mm, inst, rg, loc_mun, inf_mun.get(nome, []), inv_ini.get(nome, []))
        todos_canais.append(canais)
        det = {"ibge": info["ibge"], "nome": nome, "micro": info["micro"], "meso": info["meso"], "convenios": a, "instrumentos": inst, "canais": canais, "detalhe": detalhe,
               "regulares": b, "constitucionais": {"total": r2(cc.total) if cc is not None else None, "ate_mes": int(cc.mes) if cc is not None else None},
               "tce": c_tce, "dotacao_nao_empenhada": r2(livre.get(nome, 0.0)), "localizados": localizados_do_municipio(loc, nome),
               "contexto": {"rcl": r2(rcl[nome]["rcl"]) if nome in rcl else None, "rcl_ate_mes": int(rcl[nome]["mes"]) if nome in rcl else None, "populacao": POPULACAO.get(str(info["ibge"]))},
               "projecao_2027": proj_mun.get(nome)}
        json.dump(det, open(os.path.join(SAIDA, "m", f"{info['ibge']}.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        resumo.append({"ibge": info["ibge"], "nome": nome, "micro": info["micro"], "canais": canais, **{k: v for k, v in a.items() if not isinstance(v, (list, dict))},
                       "saldo_por_termino": a["saldo_por_termino"], "emenda_pactuado_vigentes": a["emenda_pactuado_vigentes"], "b_pago": b["pago"], "b_pago_rap": b["pago_rap"], "b_empenhado": b["empenhado"],
                       "b_a_pagar": b["a_pagar"], "suas_plano": b["cofinanciamento_suas_plano"], "pago_emendas_ano": b["pago_emendas_ano"],
                       "constitucionais": det["constitucionais"]["total"], "dotacao_nao_empenhada": det["dotacao_nao_empenhada"],
                       "tce_convenios": c_tce["convenios"] if c_tce else None, "tce_convenios_prev": c_tce["convenios_prev"] if c_tce else None,
                       "tce_outras": c_tce["outras"] if c_tce else None, "pago_estado_sobre_rcl": c_tce["pago_estado_sobre_rcl"] if c_tce else None,
                       "saldo_alem_do_exercicio": a["saldo_alem_do_exercicio"], "localizados_pago": det["localizados"]["pago_total"]})
    sem_mun = d[(d.ano == ANO) & d.municipio.isna()]
    consorcios = cv[(cv.tipo_conv == "consorcio") & cv.situacao.isin(["Vigente", "A iniciar"])]
    estado = {
        "gerado_em": HOJE.strftime("%Y-%m-%d"), "ano": ANO,
        "fontes": ["Portal de Dados Abertos do ES: Convênios do Estado (SIGEFES): cadastro, aditivos e execução por convênio",
                   "Portal de Dados Abertos do ES: Despesas, execução orçamentária e financeira (SIGEFES), modalidades 40, 41 e 42",
                   "Portal de Dados Abertos do ES: Emendas parlamentares do Estado (convênios)",
                   "Portal de Dados Abertos do ES: Cofinanciamento estadual (SETADES)",
                   "Portal de Dados Abertos do ES: Transferências para municípios (constitucionais)"],
        "totais": {k: r2(sum((x[k] or 0) for x in resumo)) for k in
                   ("pactuado_vigentes", "pago_acum_vigentes", "saldo_a_liberar", "pactuado_nao_rastreavel", "empenhado_a_pagar", "pago_ano",
                    "saldo_sem_vigencia", "b_pago", "b_pago_rap", "b_empenhado", "b_a_pagar", "suas_plano", "pago_emendas_ano", "constitucionais",
                    "dotacao_nao_empenhada", "localizados_pago", "tce_convenios", "tce_convenios_prev", "tce_outras", "saldo_alem_do_exercicio", "emenda_pactuado_vigentes")},
        "n_vigentes": int(sum(x["n_vigentes"] for x in resumo)),
        "sem_municipio_b": {"pago": r2(sem_mun.pago_total.sum()), "linhas": int(len(sem_mun))},
        "consorcios_vigentes": {"n": int(len(consorcios)), "pactuado": r2(consorcios.pactuado.sum()), "pago_ano": r2(consorcios.pago_ano.sum())},
    }
    inf_est["excl_conv_emenda"] = EXCL_CONV_EMENDA[0]
    estado["visao_geral"] = visao_geral(todos_canais, o_todas, inf_est, None)
    estado["inferidos"] = {k: r2(v) for k, v in inf_est.items()}
    estado["classificacao_acoes"] = classificacao_acoes(reg)
    estado["escopo"] = escopo_modalidades(o_todas, d)
    estado["localizados"] = {"por_categoria": loc_est, "nao_localizado_pago": loc_fora, "categorias": CATEGORIAS_D}
    estado["radar_2027"] = radar_2027(o_todas)
    estado["projecao_2027"] = proj_est
    estado["perspectivas"] = perspectivas(o26, estado["totais"]["saldo_a_liberar"], m[m.situacao.isin(["Vigente", "A iniciar"])])
    estado["saldo_por_termino"] = {k: r2(sum((x["saldo_por_termino"][k] or 0) for x in resumo)) for k in resumo[0]["saldo_por_termino"]}
    estado["tce_ate_mes"] = next(iter(tce.values()))["ate_mes"]
    estado["fontes"] += ["Portal de Dados Abertos do ES: receitas dos municípios (TCE-ES, CidadES) e Índice de Vulnerabilidade Fiscal (receita corrente líquida)",
                         "Portal de Dados Abertos do ES: orçamento da despesa 2026 (dotação por ação e município)",
                         "PLOA 2027 (PL 525/2026), detalhamento por elemento de despesa; LDO 2027 (Lei 12.967/2026); PPA 2024-2027 (Lei 11.955/2023)"]
    json.dump({"estado": estado, "municipios": resumo}, open(os.path.join(SAIDA, "index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return cv, d, estado, resumo


if __name__ == "__main__":
    cv, d, estado, resumo = principal()
    print(json.dumps(estado["totais"], indent=1))
    print(estado["sem_municipio_b"], estado["consorcios_vigentes"], estado["n_vigentes"])
