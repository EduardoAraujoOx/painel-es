#!/usr/bin/env python3
"""Auditoria de consistência dos dados consolidados de transferências aos municípios (data/transferencias).

Confere, de forma independente das rotinas de montagem: (1) detalhe = tipo de instrumento em cada município; (2) municípios somam a visão
geral; (3) investimento localizado e inferido batem com o orçamento e com a inferência; (4) quantidade e pactuado dos convênios e auxílios
batem com as linhas vigentes; (5) visão geral mais o que ficou de fora fecha com o orçamento pago; (6) a estimativa de 2027 por município fecha com o resumo do Estado e com a proposta; (7) sinais de problema: valores negativos,
datas invertidas, "null" em texto, linhas sem valor e instrumentos repetidos. Sai com código 1 se houver erro (aviso não derruba).

Uso: python3 pipeline/transferencias/auditoria.py
"""
import collections
import json
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DADOS = os.path.join(RAIZ, "data", "transferencias")
TOL = 2.0


def main():
    idx = json.load(open(os.path.join(DADOS, "index.json"), encoding="utf-8"))
    est, resumo = idx["estado"], idx["municipios"]
    ms = [json.load(open(os.path.join(DADOS, "m", f"{r['ibge']}.json"), encoding="utf-8")) for r in resumo]
    erros, avisos = [], []
    v = est["visao_geral"]

    if len(ms) != 78:
        erros.append(f"{len(ms)} municípios em vez de 78")
    # 1 detalhe = canal
    for m in ms:
        for k, c in m["canais"].items():
            its = [i for i in m["detalhe"] if i["tipo"] == k]
            for campo in ("pago", "a_liberar"):
                if abs(sum((i.get(campo) or 0) for i in its) - (c[campo] or 0)) > TOL:
                    erros.append(f"{m['nome']}, tipo {k}: soma do detalhe de {campo} difere do resumo")
    # 2 municípios = visão geral
    for l in v["linhas"]:
        k = l["tipo"]
        for campo in ("pago", "a_liberar", "pactuado"):
            soma = sum((m["canais"][k][campo] or 0) for m in ms)
            if abs(soma - (l[campo] or 0)) > TOL:
                erros.append(f"visão geral, tipo {k}: {campo} da visão geral difere da soma dos municípios")
        if (l["qtd"] or 0) != sum((m["canais"][k]["qtd"] or 0) for m in ms):
            erros.append(f"visão geral, tipo {k}: quantidade difere")
    # 3 investimento localizado e inferido contra as fontes
    loc = est["localizados"]["por_categoria"]
    for tipo, cat in (("inv", "investimento"), ("ppp", "ppp")):
        soma = sum((m["canais"][tipo]["pago"] or 0) for m in ms)
        if abs(soma - loc[cat]["pago"]) > TOL:
            erros.append(f"tipo {tipo}: {soma:,.2f} nos municípios contra {loc[cat]['pago']:,.2f} no orçamento localizado")
    inf = est.get("inferidos") or {}
    soma_inf = sum((m["canais"]["inf"]["pago"] or 0) for m in ms)
    if abs(soma_inf - (inf.get("atribuido") or 0)) > TOL:
        erros.append(f"tipo inf: {soma_inf:,.2f} nos municípios contra {inf.get('atribuido', 0):,.2f} atribuídos pela inferência")
    # 4 convênios e auxílios: quantidade e pactuado = linhas vigentes
    for m in ms:
        for k in ("conv", "aux"):
            vig = [i for i in m["detalhe"] if i["tipo"] == k and i.get("situacao") in ("Vigente", "A iniciar")]
            if len(vig) != (m["canais"][k]["qtd"] or 0):
                erros.append(f"{m['nome']}, tipo {k}: {len(vig)} vigentes no detalhe e {m['canais'][k]['qtd']} no resumo")
            if abs(sum((i.get("pactuado") or 0) for i in vig) - (m["canais"][k]["pactuado"] or 0)) > TOL:
                erros.append(f"{m['nome']}, tipo {k}: pactuado difere")
    # 5 fecha com o orçamento
    dentro = sum(l["pago"] for l in v["linhas"])
    fora = sum(f["pago"] for f in v["fora"])
    resid = v["total_orcamento"] - dentro - fora - v["diferenca_fontes"]
    if abs(resid) > TOL:
        erros.append(f"visão geral mais o que ficou de fora não fecha com o orçamento: resíduo de {resid:,.2f}")
    # 6 sinais de problema
    contagem = collections.Counter()
    repetidos = collections.Counter()
    for m in ms:
        for i in m["detalhe"]:
            if (i.get("pago") or 0) < -TOL or (i.get("a_liberar") or 0) < -TOL:
                contagem["valor negativo"] += 1
            if i.get("inicio") and i.get("fim") and i["fim"] < i["inicio"]:
                contagem["data final antes da inicial"] += 1
            if str(i.get("titulo", "")).strip().lower() in ("", "null", "none", "nan"):
                contagem["título vazio ou null"] += 1
            if "em nome de" in (str(i.get("titulo", "")) + " " + str(i.get("detalhe", ""))).lower():
                contagem["nome de proprietário (pessoa física) no texto"] += 1
            if not any([i.get("pactuado") or 0, i.get("pago") or 0, i.get("a_liberar") or 0]) and i.get("situacao") not in ("Vigente", "A iniciar"):
                contagem["linha sem valor"] += 1
            if i["tipo"] in ("conv", "aux") and i.get("ref"):
                repetidos[(m["nome"], i["ref"], i.get("pactuado"))] += 1
    for motivo, n in contagem.items():
        erros.append(f"{n} ocorrências de: {motivo}")
    for (nome, ref, pact), n in repetidos.items():
        if n > 1 and pact:
            avisos.append(f"{nome}: instrumento {ref} aparece {n} vezes com o mesmo valor pactuado ({pact:,.2f}); verificar duplicidade")
    # 7 estimativa para o ano seguinte: soma dos municípios fecha com o resumo do Estado, sem valores negativos e sem passar da proposta nas ações com base
    pj = est.get("projecao_2027")
    if pj:
        soma_pj = sum((m.get("projecao_2027") or {}).get("total_2027", 0.0) for m in ms)
        if abs(soma_pj - pj["estimativa_2027"]) > TOL * 80:
            erros.append(f"estimativa 2027: {soma_pj:,.2f} nos municípios contra {pj['estimativa_2027']:,.2f} no resumo do Estado")
        if pj["estimativa_2027"] > pj["ploa_nas_acoes_com_base"] + TOL:
            erros.append("estimativa 2027 passa da dotação proposta nas ações com base")
        for m in ms:
            for i in (m.get("projecao_2027") or {}).get("itens", []):
                if i["proj_2027"] < 0 or i["pago_2026"] < 0:
                    erros.append(f"{m['nome']}: valor negativo na estimativa 2027")
    print(f"{len(ms)} municípios, {sum(len(m['detalhe']) for m in ms)} linhas de detalhe, resíduo {resid:,.2f}")
    for a in avisos:
        print("AVISO:", a)
    for e in erros:
        print("ERRO:", e)
    print("auditoria:", "FALHOU" if erros else "ok")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
