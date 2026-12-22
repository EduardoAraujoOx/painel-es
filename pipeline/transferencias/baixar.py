#!/usr/bin/env python3
"""Baixa as bases de transferências voluntárias do Estado aos municípios (Portal de Dados Abertos do ES).

Fontes (todas SIGEFES/SEFAZ, exceto o cofinanciamento, que é da SETADES):
  - Convênios do Estado: Convenios-AAAA (cadastro do instrumento), AditivosConvenios-AAAA e
    ConveniosExecucaoOrcamentaria-AAAA (cada pagamento ligado ao convênio);
  - Emendas parlamentares estaduais: Emendas-Estaduais-Convenios (instrumentos que vieram de emenda);
  - Despesas-AAAA (execução geral), lida em fluxo (1,4 GB por ano) e reduzida às linhas de transferência a
    municípios (modalidades 40, 41 e 42), que trazem o empenhado, o liquidado e o pago por fundo e por programa;
  - Cofinanciamento estadual da assistência social (fundo a fundo, SETADES);
  - Transferências constitucionais (ICMS, IPVA, IPI, Fundo de Redução das Desigualdades), só como referência de escala;
  - Receitas dos municípios declaradas ao TCE-ES (CidadES), o lado do município das transferências recebidas do Estado;
  - Índice de Vulnerabilidade Fiscal do TCE-ES (só a receita corrente líquida, usada como denominador);
  - Orçamento da despesa do exercício (OrcamentosDespesa-AAAA): dotação por ação e município localizado.

Resultado em .cache/transferencias/. Uso: python3 -I pipeline/transferencias/baixar.py [--sem-despesas] [--historico]
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(RAIZ, ".cache", "transferencias")
API = "https://dados.es.gov.br/api/3/action/package_show?id="
PACOTES = {
    "convenios": "portal-da-transparencia-convenios-do-estado",
    "emendas": "portal-da-transparencia-emendas-parlamentares-do-estado",
    "cofin": "cofinanciamento-estadual",
    "despesas": "portal-da-transparencia-despesas-execucao-orcamentaria-e-financeira",
    "constitucionais": "portal-da-transparencia-transferencias-para-municipios",
    "receitas_municipios": "receitas-municipios",
    "ivf": "indice-vulnerabilidade-fiscal",
    "contratos_siga": "portal-da-transparencia-contratos",
}
ANOS = range(2013, 2027)
ANO_CORRENTE = 2026


def curl(url, destino=None, extra=()):
    cmd = ["curl", "-sSL", "--fail", "-m", "900", "--retry", "4", "--retry-delay", "3", *extra, url]
    if destino:
        cmd += ["-o", destino]
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode:
        raise RuntimeError(f"{url}: {p.stderr.decode()[:200]}")
    return p.stdout


def recursos(chave):
    d = json.loads(curl(API + PACOTES[chave]))["result"]
    return {r["name"]: r["url"] for r in d["resources"]}


def baixar_simples(par):
    nome, url = par
    destino = os.path.join(CACHE, nome if nome.endswith((".csv", ".zip")) else nome + ".csv")
    curl(url, destino)
    if destino.endswith(".zip"):
        import zipfile
        with zipfile.ZipFile(destino) as z:
            z.extractall(CACHE)
        os.remove(destino)
    return nome, os.path.getsize(destino) if os.path.exists(destino) else 0


def despesas_municipais(ano, url):
    """Lê Despesas-AAAA em fluxo e guarda só as linhas de transferência a municípios (modalidades 40, 41 e 42)."""
    destino = os.path.join(CACHE, f"despesas-municipios-{ano}.csv")
    cab = None
    n = 0
    p = subprocess.Popen(["curl", "-sSL", "--fail", "--retry", "4", url], stdout=subprocess.PIPE, bufsize=1 << 22)
    with open(destino, "wb") as out:
        for i, linha in enumerate(p.stdout):
            if i == 0:
                cab = linha
                out.write(linha)
                continue
            if b"TRANSFER\xc3\x8aNCIAS A MUNIC\xc3\x8dPIOS" in linha or b"DELEGADA A MUNIC\xc3\x8dPIOS" in linha:
                out.write(linha)
                n += 1
    if p.wait():
        raise RuntimeError(f"fluxo interrompido em {url}")
    return ano, n


def despesas_investimentos(ano, url):
    """Lê Despesas-AAAA em fluxo e guarda só as linhas de aplicação direta (modalidade 90) em investimentos (grupo de despesa 4),
    que trazem empenho, histórico do pagamento e município do localizador (Subtitulo), para localizar pelo contrato do SIGA."""
    import csv
    destino = os.path.join(CACHE, f"despesas-investimentos-{ano}.csv")
    p = subprocess.Popen(["curl", "-sSL", "--fail", "--retry", "4", url], stdout=subprocess.PIPE, bufsize=1 << 22)
    n = 0
    with open(destino, "w", encoding="utf-8-sig", newline="") as out:
        w = csv.writer(out, delimiter=";")
        cab = None
        for i, linha in enumerate(p.stdout):
            if i == 0:
                cab = next(csv.reader([linha.decode("utf-8-sig")], delimiter=";"))
                w.writerow(cab)
                ig, im = cab.index("CodigoGrupoDespesa"), cab.index("CodigoModalidade")
                continue
            if b";90;" not in linha:
                continue
            try:
                c = next(csv.reader([linha.decode("utf-8", "replace")], delimiter=";"))
            except csv.Error:
                continue
            if len(c) == len(cab) and c[im] == "90" and c[ig] == "4":
                w.writerow(c)
                n += 1
    if p.wait():
        raise RuntimeError(f"fluxo interrompido em {url}")
    return ano, n


def siga(anos=range(2020, 2027)):
    """Contratos e empenhos do SIGA (objeto do contrato e número do empenho), para ligar pagamento e objeto."""
    rs = recursos("contratos_siga")
    for a in anos:
        for pref in ("Contratos", "Empenhos"):
            k = f"{pref}-{a}.csv"
            if k in rs:
                curl(rs[k], os.path.join(CACHE, f"siga-{pref.lower()}-{a}.csv"))


def historico(anos=range(2019, 2025)):
    """Série de 2019 a 2024 para o relatório de oportunidades: transferências a municípios (Despesas) e orçamento da despesa por ano."""
    rd = recursos("despesas")
    for a in range(2019, 2026):
        destino = os.path.join(CACHE, f"orcamento-despesa-{a}.csv")
        if not os.path.exists(destino):
            curl(rd[f"OrcamentosDespesa-{a}.csv"], destino)
    with ThreadPoolExecutor(3) as ex:
        for ano, n in ex.map(lambda a: despesas_municipais(a, rd[f"Despesas-{a}.csv"]), anos):
            print(f"despesas {ano}: {n} linhas de transferência a municípios", flush=True)


def main():
    os.makedirs(CACHE, exist_ok=True)
    tarefas = []
    r = recursos("convenios")
    for ano in ANOS:
        for pref, nome in (("Convenios-", "convenios"), ("AditivosConvenios-", "aditivos"), ("ConveniosExecucaoOrcamentaria-", "exec")):
            k = f"{pref}{ano}.csv"
            if k in r:
                tarefas.append((f"{nome}-{ano}", r[k]))
    re_ = recursos("emendas")
    tarefas.append(("emendas-convenios", re_["Emendas-Estaduais-Convenios.csv"]))
    tarefas.append(("emendas-2026", re_["Emendas-Estaduais-2026.csv"]))
    rc = recursos("cofin")
    for k, u in rc.items():
        tarefas.append(("cofinanciamento-" + k.split("_")[-1].replace(".csv", ""), u))
    with ThreadPoolExecutor(6) as ex:
        for nome, tam in ex.map(baixar_simples, tarefas):
            print(f"{nome}: {tam} bytes", flush=True)
    rk = recursos("constitucionais")
    for ano in (2025, 2026):
        tarefas.append((f"constitucionais-{ano}", rk[f"TransfEstadoMunicipios-{ano}.csv"]))
    for ano in (2025, 2026):
        tarefas.append((f"tce-receitas-{ano}.zip", recursos("receitas_municipios")[f"municipios-receitas-{ano}.zip"]))
    tarefas.append(("tce-ivf", next(iter(recursos("ivf").values()))))
    ro = recursos("despesas")
    tarefas.append(("orcamento-despesa-2026", ro["OrcamentosDespesa-2026.csv"]))
    siga()
    if "--historico" in sys.argv:
        historico()
    if "--sem-despesas" not in sys.argv:
        rd = recursos("despesas")
        despesas_investimentos(ANO_CORRENTE, rd[f"Despesas-{ANO_CORRENTE}.csv"])
        anos = [a for a in (2025, 2026) if f"Despesas-{a}.csv" in rd]
        with ThreadPoolExecutor(2) as ex:
            for ano, n in ex.map(lambda a: despesas_municipais(a, rd[f"Despesas-{a}.csv"]), anos):
                print(f"despesas {ano}: {n} linhas de transferência a municípios", flush=True)


if __name__ == "__main__":
    main()
