#!/usr/bin/env python3
"""Assunto e resumo, pela consulta pública do e-Docs, dos processos que aparecem no detalhamento dos investimentos por município.

Mesmo critério do módulo de contratos (pipeline/contratos/edocs.py): consulta pública, só leitura, no máximo uma consulta por segundo no total (seis em andamento ao mesmo tempo, porque cada uma demora), cache
que nunca repete uma consulta feita, nenhuma peça do processo é lida. O protocolo (ex.: 2026-041B5) vem do campo de processo da
despesa ou do histórico do pagamento; só entram os de maior valor, porque os demais não aparecem individualmente nas tabelas.

Resultado em .cache/transferencias/edocs.json. Uso: python3 -I pipeline/transferencias/edocs.py [--minimo 150000] [--max 1500]
"""
import json
import os
import re
import subprocess
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(RAIZ, ".cache", "transferencias")
URL = "https://api.es.gov.br/sep/"
AGENTE = "painel-es/1.0 (consulta publica de protocolos; somente leitura)"
PROTOCOLO = re.compile(r"\b(20\d{2}-[0-9A-Z]{5})\b")


def protocolo_da_linha(processo, historico):
    for t in (processo, historico):
        m = PROTOCOLO.search(str(t))
        if m:
            return m.group(1)
    return ""


def consultar(protocolo):
    p = subprocess.run(["curl", "-sS", "-m", "40", "-A", AGENTE, "-w", "\n%{http_code}", URL + protocolo], capture_output=True, text=True)
    corpo, _, codigo = p.stdout.rpartition("\n")
    if p.returncode != 0:
        return None
    if codigo.strip() in ("404", "204"):
        return {"naoEncontrado": True}
    if codigo.strip() != "200":
        return None
    try:
        j = json.loads(corpo)
    except ValueError:
        return None
    return {"assunto": (j.get("subject") or "").strip(), "resumo": " ".join((j.get("summary") or "").split())}


def main():
    minimo = int(sys.argv[sys.argv.index("--minimo") + 1]) if "--minimo" in sys.argv else 150000
    limite = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 1500
    import csv
    valores = {}
    with open(os.path.join(CACHE, "despesas-investimentos-2026.csv"), encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            pr = protocolo_da_linha(r["CodigoProcesso"], r["HistoricoDocumento"])
            if pr:
                v = float(r["ValorPago"].replace(",", ".") or 0) + float(r["ValorRap"].replace(",", ".") or 0)
                valores[pr] = valores.get(pr, 0.0) + v
    alvo = [p for p, v in sorted(valores.items(), key=lambda kv: -kv[1]) if v >= minimo][:limite]
    destino = os.path.join(CACHE, "edocs.json")
    cache = json.load(open(destino, encoding="utf-8")) if os.path.exists(destino) else {}
    falta = [p for p in alvo if p not in cache]
    print(f"{len(alvo)} protocolos de interesse, {len(falta)} a consultar", flush=True)
    import threading
    from concurrent.futures import ThreadPoolExecutor
    trava, ultimo = threading.Lock(), [0.0]

    def uma(p):
        with trava:                                   # no máximo uma consulta por segundo no total, mesmo com várias em andamento
            espera = ultimo[0] + 1.0 - time.time()
            if espera > 0:
                time.sleep(espera)
            ultimo[0] = time.time()
        return p, consultar(p)

    feitas = 0
    with ThreadPoolExecutor(6) as ex:
        for p, r in ex.map(uma, falta):
            feitas += 1
            if r is not None:
                cache[p] = r
            if feitas % 25 == 0:
                json.dump(cache, open(destino, "w", encoding="utf-8"), ensure_ascii=False)
                print(f"{feitas}/{len(falta)}", flush=True)
    json.dump(cache, open(destino, "w", encoding="utf-8"), ensure_ascii=False)
    print("pronto", len(cache), flush=True)


if __name__ == "__main__":
    main()
