#!/usr/bin/env python3
"""Simulação do novo teto constitucional (PEC do teto, ES, dez/2026): quem é beneficiado e quanto custa.

Hoje o teto do Poder Executivo estadual é o subsídio do governador (R$ 36.165,63 desde jul/2026). A folha do Portal da Transparência
traz a rubrica "ABATE TETO EC 41" (e "ABATE TETO EC 41 13S", no 13º) de cada vínculo: o quanto a folha retém por exceder o teto. Quem sofre
abate tem, portanto, exatamente `teto atual` de remuneração sujeita ao teto. Com um teto novo T, o abate passa a ser max(0, abate - (T - teto atual)),
e o ganho da pessoa é min(abate, T - teto atual). O custo bruto da PEC é a soma desses ganhos.

Entradas: folha mensal de nov/2025 a out/2026 (uma linha por rubrica), lida em fluxo da API CKAN do Portal de Dados Abertos do ES.
O 13º vem de dez/2025 (rubrica 13S), pois o abate do 13º só aparece na folha de dezembro (e em abril, antecipação).
Saídas: data/teto/index.json (parâmetros, série mensal, síntese por carreira, situação e órgão) e data/teto/pessoas.json (quem é beneficiado).
Uso: python3 -I pipeline/teto/montar.py [AAAA-MM último mês]
"""
import collections
import csv
import io
import json
import os
import re
import subprocess
import sys
from multiprocessing import Pool

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAIDA = os.path.join(RAIZ, "data", "teto")
CKAN = "https://dados.es.gov.br/api/3/action/package_show?id=portal-da-transparencia-pessoal"
TETO_NOVO = 41845.49          # subsídio de desembargador do TJES = 90,25% do subsídio de ministro do STF (R$ 46.366,19), segundo a imprensa
STF = 46366.19
NAO_CORRENTE = re.compile(r"(\b13\b|DECIMO|FERIAS|RESCISAO|INSUFICIENCIA|DEVOLUCAO|DEBITO EXERC|INDENIZACAO FERIAS)")


def norm(s):
    s = re.sub(r"[^A-Z ]", "", (s or "").upper().translate(str.maketrans("ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ", "AAAAAEEEEIIIIOOOOOUUUUC")))
    return re.sub(r"\s+", " ", s).strip()


def recursos():
    p = subprocess.run(["curl", "-sS", "-L", "--fail", "--retry", "4", CKAN], capture_output=True, check=True)
    saida = {}
    for r in sorted(json.loads(p.stdout)["result"]["resources"], key=lambda x: x.get("last_modified") or ""):
        m = re.fullmatch(r"Remuneracoes-(\d\d)_(\d{4})\.csv", r["name"])
        if m:
            saida[f"{m.group(2)}-{m.group(1)}"] = r["url"]
    return saida


def ler_mes(args):
    """Um mês da folha: por vínculo, o abate do teto (mês e 13º), a remuneração corrente e a situação; e o subsídio do governador (o teto do mês)."""
    mes, url = args
    p = subprocess.Popen(["curl", "-sS", "-L", "--fail", "--retry", "4", "--retry-delay", "5", url], stdout=subprocess.PIPE)
    rd = csv.reader(io.TextIOWrapper(p.stdout, encoding="utf-8-sig", newline=""), delimiter=";")
    cab = next(rd)
    ix = {c: i for i, c in enumerate(cab)}
    mes_folha = f"{mes[5:7]}/{mes[:4]}"
    pess, gov = {}, 0.0
    for r in rd:
        if len(r) < len(cab) or r[ix["MesFolha"]] != mes_folha:
            continue
        rub, vd = r[ix["Rubrica"]], r[ix["VantagemDesconto"]]
        corrente = r[ix["MesCompetencia"]] == mes_folha
        v = float(r[ix["Valor"]].replace(",", ".") or 0)
        if rub == "SUBSIDIO" and corrente and "GOVERNADOR DO ESTADO" in r[ix["Funcao"]].upper() and "VICE" not in r[ix["Funcao"]].upper() and r[ix["Situacao_Folha"]] == "ATIVO":
            gov += v
        k = (r[ix["Orgao"]], r[ix["NumFunc"]], r[ix["NumVinc"]], r[ix["NumPens"]])
        d = pess.get(k)
        if d is None:
            d = pess[k] = {"sit": r[ix["Situacao_Folha"]], "cargo": r[ix["Cargo"]], "funcao": r[ix["Funcao"]], "nome": r[ix["Nome"]], "pens": r[ix["NomePensionista"]],
                           "abate": 0.0, "abate13": 0.0, "vant": 0.0}
        if rub.startswith("ABATE TETO EC 41"):
            s = v if vd == "D" else -v
            if rub.endswith("13S"):
                d["abate13"] += s
            elif corrente:
                d["abate"] += s
        elif vd == "V" and corrente and not NAO_CORRENTE.search(rub):
            d["vant"] += v
    p.stdout.close()
    if p.wait() != 0:
        raise RuntimeError(f"falha ao ler {mes}")
    out = [[*k, d["sit"], d["cargo"], d["funcao"], d["nome"], d["pens"], round(d["abate"], 2), round(d["abate13"], 2), round(d["vant"], 2)]
           for k, d in pess.items() if d["abate"] or d["abate13"]]
    return mes, round(gov, 2), len(pess), out


# ---------- carreiras ----------
def carreira(cargo, funcao, org):
    c = norm(cargo) or norm(funcao)
    if "AUDITOR FISCAL DA RECEITA" in c:
        return "Auditor Fiscal da Receita Estadual"
    if "DELEGADO" in c:
        return "Delegado de Polícia Civil"
    if re.search(r"\bBM\b|BOMBEIR", c) or (org == "CBMES" and "CORONEL" in c):
        return "Oficiais superiores do Corpo de Bombeiros"
    if re.search(r"CORONEL|TENENTE|MAJOR|CAPITAO", c):
        return "Oficiais superiores da Polícia Militar"
    if "PROCURADOR DO ESTADO" in c or "PROCURADOR ADJUNTO" in c:
        return "Procurador do Estado"
    if re.search(r"PROCURADOR DE JUSTICA|PROMOTOR", c):
        return "Membros do Ministério Público (inativos e pensionistas)"
    if re.search(r"JUIZ|DESEMBARGADOR|ANALISTA JUD|ESCRIVAO|SEC CORREGEDORIA", c):
        return "Origem Judiciário (inativos e pensionistas)"
    if re.search(r"LEGISLATIV|PARLAMENTAR|SECRETARIO GERAL DA MESA", c):
        return "Origem Legislativo (inativos e pensionistas)"
    if re.search(r"AUDITOR DE CONTROLE EXTERNO|CONSELHEIRO", c):
        return "Origem Tribunal de Contas (inativos e pensionistas)"
    if re.search(r"TECNICO SUPERIOR|TECNICO OPERACIONAL|TECNICO DE SUPORTE", c):
        return "Técnicos do DER e afins"
    if re.search(r"AUDITOR DE FINANCAS|AUDITOR DO ESTADO|^AUDITOR$|CONSULTOR DO TESOURO", c):
        return "Auditores e consultores da área fazendária e de controle"
    if re.search(r"SECRETARIO", c):
        return "Secretários de Estado e cargos de livre nomeação"
    if re.search(r"MEDICO|CIRURGIAO|PROFESSOR|ADMINISTRADOR|PROCURADOR PREVIDENCIARIO", c):
        return "Saúde, educação e outras carreiras"
    return "Outros e sem cargo informado"


def main():
    ultimo = sys.argv[1] if len(sys.argv) > 1 else "2026-10"
    rec = recursos()
    a, m = int(ultimo[:4]), int(ultimo[5:])
    meses = []
    for _ in range(12):
        meses.append(f"{a:04d}-{m:02d}")
        m -= 1
        if m == 0:
            a, m = a - 1, 12
    meses.sort()
    with Pool(6) as pool:
        lido = {mes: (gov, n, out) for mes, gov, n, out in pool.map(ler_mes, [(x, rec[x]) for x in meses])}
    teto_atual = lido[ultimo][0]
    # meses com o teto vigente: a série mostra o abate de cada mês e a projeção só usa os meses no teto atual
    estavel = [x for x in meses if abs(lido[x][0] - teto_atual) < 0.01]
    delta = round(TETO_NOVO - teto_atual, 2)

    def agrupar(out, campo, delta_):
        """Une os vínculos da mesma pessoa (mesmo nome e situação) e devolve nome -> dados; ganho = min(abate, delta)."""
        g = {}
        for org, nf, nv, np_, sit, cargo, funcao, nome, pens, ab, ab13, vant in out:
            val = ab if campo == "abate" else ab13
            if val <= 0:
                continue
            quem = pens if sit == "PENSIONISTA" and pens else nome
            k = (norm(quem), sit, norm(nome) if sit == "PENSIONISTA" else "")
            x = g.setdefault(k, {"nome": quem, "instituidor": nome if sit == "PENSIONISTA" else "", "sit": sit, "orgs": collections.Counter(), "cargos": collections.Counter(),
                                 "abate": 0.0, "vant": 0.0, "vinculos": 0})
            x["abate"] += val
            x["vant"] += vant
            x["vinculos"] += 1
            x["orgs"][org] += val
            x["cargos"][(cargo or "").strip() or ("(" + (funcao or "").strip() + ")")] += val
        return g

    serie = []
    for x in meses:
        g = agrupar(lido[x][2], "abate", delta)
        d_x = round(TETO_NOVO - lido[x][0], 2)
        serie.append({"mes": x, "teto": lido[x][0], "pessoas": len(g), "abate": round(sum(p["abate"] for p in g.values()), 2),
                      "ganho": round(sum(min(p["abate"], d_x) for p in g.values()), 2)})
    # 13º: o abate do 13º vem em duas parcelas (abril, 1ª; dezembro, 2ª) e o teto incide sobre o 13º como um todo. Soma-se, por pessoa,
    # o abate de todas as folhas da janela e converte-se ao teto atual (o que foi abatido no teto antigo, menor, contém a diferença entre os tetos).
    base = agrupar(lido[ultimo][2], "abate", delta)
    a13 = collections.defaultdict(lambda: [0.0, 0.0, 0.0])   # [soma em teto antigo, soma em teto atual, teto antigo]
    for x in meses:
        for k, p in agrupar(lido[x][2], "abate13", None).items():
            e = a13[k]
            if abs(lido[x][0] - teto_atual) < 0.01:
                e[1] += p["abate"]
            else:
                e[0] += p["abate"]
                e[2] = lido[x][0]
    pessoas = []
    for k, p in base.items():
        org = p["orgs"].most_common(1)[0][0]
        cargo = p["cargos"].most_common(1)[0][0]
        o, n, t_old = a13.get(k, [0.0, 0.0, teto_atual])
        ab13 = n + (max(0.0, o - (teto_atual - t_old)) if o else 0.0)
        pessoas.append({"nome": p["nome"], "instituidor": p["instituidor"], "sit": p["sit"], "org": org, "cargo": cargo, "carreira": carreira(cargo, "", org),
                        "abate": round(p["abate"], 2), "abate13": round(ab13, 2), "vinculos": p["vinculos"]})
    pessoas.sort(key=lambda p: -p["abate"])
    gm = sum(min(p["abate"], delta) for p in pessoas)
    g13 = sum(min(p["abate13"], delta) for p in pessoas)
    json.dump({"ate": ultimo, "tetoAtual": teto_atual, "tetoNovo": TETO_NOVO, "stf": STF, "delta": delta, "mesesNoTetoAtual": estavel,
               "serie": serie, "pessoasTotaisFolha": lido[ultimo][1],
               "fonte": "Portal da Transparência do ES (dados abertos), Pessoal: Remuneracoes-MM_AAAA.csv, rubricas ABATE TETO EC 41 e ABATE TETO EC 41 13S; subsídio do governador na própria folha"},
              open(os.path.join(os.makedirs(SAIDA, exist_ok=True) or SAIDA, "index.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump({"ate": ultimo, "pessoas": pessoas}, open(os.path.join(SAIDA, "pessoas.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    media = sum(s["ganho"] for s in serie if s["mes"] in estavel) / len(estavel)
    print(f"teto atual {teto_atual}; novo {TETO_NOVO}; delta {delta}; meses no teto atual: {estavel}")
    print(f"{len(pessoas)} pessoas; ganho mensal em {ultimo}: R$ {gm:,.2f} (média {estavel[0]}..{estavel[-1]}: R$ {media:,.2f}); 12 meses R$ {gm * 12:,.2f}; 13º R$ {g13:,.2f}; total R$ {gm * 12 + g13:,.2f}")
    for s_ in serie:
        print(s_)


if __name__ == "__main__":
    main()
