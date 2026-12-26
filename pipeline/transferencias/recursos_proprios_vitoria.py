#!/usr/bin/env python3
"""Investimentos da Prefeitura de Vitória pagos com recursos próprios, por ação, a partir dos dados abertos do TCE-ES.

Fonte: Portal de Dados Abertos do Espírito Santo, "Despesas dos municípios capixabas" (municipios-despesas-AAAA.zip), prestação de contas
mensal dos municípios ao TCE-ES (CidadES). Os dados são declaratórios. A linha traz a ação orçamentária e a fonte de recursos, mas não
traz o contrato nem o nome da obra: o nível mais fino disponível é a ação.

Recurso próprio livre: fontes 500 (sem detalhamento de MDE ou saúde), 501 e 502, isto é, impostos e transferências de impostos sem vinculação.
Recurso próprio vinculado: fonte 500 com detalhamento de manutenção e desenvolvimento do ensino (MDE) ou de saúde.
Operação de crédito: fonte 754. Transferências e demais vinculados: o restante.

Uso: python3 -I pipeline/transferencias/recursos_proprios_vitoria.py [Município] [pasta-do-cache]
Grava data/transferencias/recursos-proprios-<slug>.json. Só biblioteca padrão e `curl`.
"""
import csv
import io
import json
import os
import subprocess
import sys
import zipfile
from collections import defaultdict
from datetime import date

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CKAN = "https://dados.es.gov.br/api/3/action/package_show?id=despesas-municipios"
ANOS = (2025, 2026)
LIVRES = ("500", "501", "502")

# Frentes candidatas à substituição de fonte: grupos de ações orçamentárias (código da ação) que o Estado já financia em outros municípios.
FRENTES = {
    "drenagem": ("Drenagem e macrodrenagem", ("20092",)),
    "vias": ("Qualificação urbana e sistema viário", ("20085", "20082")),
    "orla": ("Orla (Vitória de Frente para o Mar)", ("10016", "10087", "10088")),
    "escolas": ("Construção e reforma de unidades de ensino", ("10001", "10007", "10017", "20003")),
    "encostas": ("Contenção de encostas e áreas de risco", ("20091",)),
}


def slug(nome):
    import unicodedata
    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    return "".join(c if c.isalnum() else "-" for c in s).strip("-")


def numero(s):
    s = (s or "").strip()
    if not s:
        return 0.0
    return float(s.replace(".", "").replace(",", ".")) if "," in s else float(s)


def baixar(pasta):
    os.makedirs(pasta, exist_ok=True)
    pacote = json.loads(subprocess.run(["curl", "-sS", "-L", "--fail", "-m", "120", CKAN], capture_output=True, check=True).stdout)
    url = {r["name"]: r["url"] for r in pacote["result"]["resources"]}
    for ano in ANOS:
        nome = f"municipios-despesas-{ano}.zip"
        destino = os.path.join(pasta, nome)
        if not os.path.exists(destino):
            print("baixando", nome, flush=True)
            subprocess.run(["curl", "-sS", "-L", "--fail", "-m", "600", "-o", destino, url[nome]], check=True)


def grupo_fonte(x):
    f, det = x["CodigoFonteReduzida"].strip(), x["NomeDetalhamento"].upper()
    if f in LIVRES:
        return "vinculado_mde_saude" if ("MDE" in det or "SAÚDE" in det or "SAUDE" in det) else "livre"
    if f == "754":
        return "credito"
    return "transferencias_e_outros"


def ler(pasta, ano, alvo):
    csv.field_size_limit(10 ** 9)
    with zipfile.ZipFile(os.path.join(pasta, f"municipios-despesas-{ano}.zip")) as z:
        nome = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(nome) as bruto:
            for x in csv.DictReader(io.TextIOWrapper(bruto, encoding="latin-1", newline=""), delimiter=";"):
                if x["EsferaAdministrativa"].strip() == alvo:
                    yield x


def main():
    alvo = next((a for a in sys.argv[1:] if os.path.sep not in a), "Vitória")
    pasta = next((a for a in sys.argv[1:] if os.path.sep in a), os.path.join(RAIZ, ".cache", "despesas-municipios"))
    baixar(pasta)
    por_ano, acoes = {}, {}
    for ano in ANOS:
        tot = defaultdict(lambda: [0.0, 0.0])        # grupo de fonte -> empenhada, paga (só investimentos)
        todas = defaultdict(float)                   # categoria de despesa -> empenhada
        ac = defaultdict(lambda: {"dotacao": 0.0, "livre": [0.0, 0.0], "vinculado_mde_saude": [0.0, 0.0], "credito": [0.0, 0.0], "transferencias_e_outros": [0.0, 0.0]})
        meses = 0
        for x in ler(pasta, ano, alvo):
            meses = max(meses, int(x["Mes"]))
            todas[x["DescricaoGrupoNatureza"].strip()] += numero(x["Empenhada"])
            if x["CodigoGrupoNatureza"] != "4":      # investimentos
                continue
            g, e, p = grupo_fonte(x), numero(x["Empenhada"]), numero(x["Paga"])
            tot[g][0] += e
            tot[g][1] += p
            chave = (x["CodigoPrograma"].strip(), x["CodigoAcao"].strip(), x["CodigoUnidadeOrcamentaria"].strip())
            a = ac[chave]
            a.update(funcao=x["DescricaoFuncao"].strip().title(), programa=x["NomePrograma"].strip().title(), acao=x["NomeAcao"].strip().capitalize(),
                     unidade=x["NomeUnidadeOrcamentaria"].strip(), codigo_acao=x["CodigoAcao"].strip())
            a["dotacao"] += numero(x["PrevisaoAtualizada"])
            a[g][0] += e
            a[g][1] += p
        por_ano[ano] = {"meses": meses, "investimento_por_fonte": {g: {"empenhada": round(v[0], 2), "paga": round(v[1], 2)} for g, v in tot.items()},
                        "investimento_total": {"empenhada": round(sum(v[0] for v in tot.values()), 2), "paga": round(sum(v[1] for v in tot.values()), 2)},
                        "despesa_empenhada_por_grupo": {k: round(v, 2) for k, v in todas.items()}}
        acoes[ano] = ac
    # Ações: soma por (programa, ação, unidade) e ano; ranking pelo recurso próprio livre empenhado em 2026
    ranking = []
    for chave in set(acoes[2026]) | set(acoes[2025]):
        d = {}
        for ano in ANOS:
            a = acoes[ano].get(chave)
            d[ano] = a
        ref = d[2026] or d[2025]
        linha = {"programa": ref["programa"], "acao": ref["acao"], "codigo_acao": ref["codigo_acao"], "unidade": ref["unidade"], "funcao": ref["funcao"]}
        for ano in ANOS:
            a = d[ano]
            for g in ("livre", "vinculado_mde_saude", "credito", "transferencias_e_outros"):
                linha[f"{g}_empenhada_{ano}"] = round(a[g][0], 2) if a else 0.0
                linha[f"{g}_paga_{ano}"] = round(a[g][1], 2) if a else 0.0
            linha[f"dotacao_{ano}"] = round(a["dotacao"], 2) if a else 0.0
        linha["livre_empenhada_2anos"] = round(linha["livre_empenhada_2025"] + linha["livre_empenhada_2026"], 2)
        ranking.append(linha)
    ranking.sort(key=lambda r: -r["livre_empenhada_2anos"])
    frentes = {}
    for k, (titulo, codigos) in FRENTES.items():
        itens = [r for r in ranking if r["codigo_acao"] in codigos]
        soma = lambda campo: round(sum(r[campo] for r in itens), 2)          # noqa: E731
        frentes[k] = {"titulo": titulo, "acoes": [{"codigo": r["codigo_acao"], "acao": r["acao"], "programa": r["programa"], "unidade": r["unidade"]} for r in itens],
                      **{f"{g}_{m}_{ano}": soma(f"{g}_{m}_{ano}") for g in ("livre", "vinculado_mde_saude", "credito", "transferencias_e_outros") for m in ("empenhada", "paga") for ano in ANOS}}
    saida = {"alvo": alvo, "gerado_em": date.today().isoformat(), "anos": list(ANOS),
             "fonte": "Portal de Dados Abertos do ES, Despesas dos municípios (TCE-ES, CidadES); dados declaratórios",
             "criterio": "Investimentos (grupo de natureza 4). Livre = fontes 500 sem detalhamento de MDE ou saúde, 501 e 502.",
             "por_ano": {str(a): v for a, v in por_ano.items()}, "frentes": frentes, "ranking": ranking[:40]}
    destino = os.path.join(RAIZ, "data", "transferencias", f"recursos-proprios-{slug(alvo)}.json")
    json.dump(saida, open(destino, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("gravado em", destino)
    for ano in ANOS:
        t = por_ano[ano]
        print(ano, "meses", t["meses"], "investimento empenhado", round(t["investimento_total"]["empenhada"] / 1e6, 1), "mi;",
              {g: round(v["empenhada"] / 1e6, 1) for g, v in t["investimento_por_fonte"].items()})


if __name__ == "__main__":
    main()
