#!/usr/bin/env python3
"""Reduz o detalhamento por elemento da PLOA 2027 às dotações de transferência a municípios (modalidades 40, 41 e 42) e de investimento direto (modalidade 90, grupo 4) e guarda o total de todas as modalidades, para a tabela de escopo.

A fonte é o arquivo `data/ploa2027-elementos.json` do repositório `tesouro` (PL 525/2026, Detalhamento das Dotações por Elemento
de Despesa, dados de 25/09/2026, lido por OCR e conferido por soma lá). A modalidade de aplicação são o 3º e o 4º dígitos da
natureza (339040 -> 40). Grava `ploa2027-transferencias.json` ao lado deste script, para o módulo não depender do outro repositório.

Uso: python3 pipeline/transferencias/extrair_ploa.py [caminho/ploa2027-elementos.json]
"""
import collections
import hashlib
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
PADRAO = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(AQUI))), "Tesouro", "data", "ploa2027-elementos.json")


def main():
    origem = sys.argv[1] if len(sys.argv) > 1 else PADRAO
    raw = open(origem, "rb").read()
    d = json.loads(raw)
    col = {c: i for i, c in enumerate(d["colunas"])}
    soma = collections.defaultdict(int)
    por_modalidade = collections.defaultdict(int)
    for l in d["linhas"]:
        mod = l[col["natureza"]][2:4]
        por_modalidade[mod] += l[col["valor"]]
        if mod in ("40", "41", "42") or (mod == "90" and l[col["natureza"]][:2] == "44"):          # transferências a municípios e investimentos diretos (modalidade 90, grupo 4)
            soma[(l[col["uo"]], l[col["acao"]].zfill(4), mod)] += l[col["valor"]]
    saida = {"fonte": d["fonte"], "sha256_origem": hashlib.sha256(raw).hexdigest(), "extraido_em": d["extraido_em"],
             "total_geral_ploa": d["conferencia"]["total"], "total_por_modalidade": dict(sorted(por_modalidade.items())),
             "colunas": ["uo", "acao", "modalidade", "valor"],
             "linhas": [[u, a, m, v] for (u, a, m), v in sorted(soma.items())]}
    json.dump(saida, open(os.path.join(AQUI, "ploa2027-transferencias.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(len(saida["linhas"]), "linhas;", round(sum(v for _, _, m, v in saida["linhas"] if m != "90") / 1e6, 1), "milhões nas modalidades 40, 41 e 42;", round(sum(v for _, _, m, v in saida["linhas"] if m == "90") / 1e6, 1), "milhões em investimento direto")


if __name__ == "__main__":
    main()
