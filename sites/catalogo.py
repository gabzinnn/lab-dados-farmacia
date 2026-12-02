"""Banco de dados dos sites falsos.

Tudo é determinístico: o preço de um produto numa loja num dia é sempre o mesmo,
não importa quantas vezes você pergunte. É isso que permite aos corretores
saberem o que o seu coletor deveria ter encontrado.

Você não precisa ler este arquivo para fazer as etapas; ele é "o banco do site".
"""
from __future__ import annotations

import datetime as dt
import random
import re
import unicodedata

LOJAS = {
    "farmavertice": "FarmaVértice",
    "quintal": "Drogaria Quintal",
}

# ean, nome no catálogo, marca, preço-base da Farmácia Aurora
PRODUTOS = [
    ("7891000100011", "Dipirona Sódica 500mg 10 comprimidos", "Medfarma", 8.90),
    ("7891000100028", "Paracetamol 750mg 20 comprimidos", "Medfarma", 12.50),
    ("7891000100035", "Ibuprofeno 400mg 10 cápsulas", "Vitalis", 15.90),
    ("7891000100042", "Loratadina 10mg 12 comprimidos", "Vitalis", 18.40),
    ("7891000100059", "Omeprazol 20mg 28 cápsulas", "Gastrum", 24.90),
    ("7891000100066", "Losartana Potássica 50mg 30 comprimidos", "CardioLab", 16.70),
    ("7891000100073", "Sinvastatina 20mg 30 comprimidos", "CardioLab", 21.30),
    ("7891000100080", "Metformina 850mg 30 comprimidos", "Glicomed", 13.80),
    ("7891000100097", "Vitamina C 1g 10 efervescentes", "NutriMax", 19.90),
    ("7891000100103", "Vitamina D3 2000UI 30 cápsulas", "NutriMax", 34.90),
    ("7891000100110", "Protetor Solar FPS50 200ml", "DermaSol", 59.90),
    ("7891000100127", "Hidratante Corporal 400ml", "DermaSol", 32.50),
    ("7891000100134", "Shampoo Anticaspa 200ml", "Capilar+", 27.90),
    ("7891000100141", "Escova Dental Macia", "Sorriso", 9.90),
    ("7891000100158", "Creme Dental 90g", "Sorriso", 6.50),
    ("7891000100165", "Fralda Infantil G 34 unidades", "Bebê Feliz", 54.90),
    ("7891000100172", "Soro Fisiológico 500ml", "Medfarma", 7.90),
    ("0012345600017", "Melatonina 3mg 60 cápsulas", "SleepWell", 49.90),
    ("0012345600024", "Ômega 3 1000mg 60 cápsulas", "OceanLife", 69.90),
    ("0012345600031", "Colágeno Hidrolisado 300g", "OceanLife", 89.90),
    # Só os concorrentes vendem:
    ("7891000100189", "Dipirona Sódica 500mg 20 comprimidos", "Medfarma", 15.90),
    ("7891000100196", "Termômetro Digital", "MedTech", 29.90),
    ("7891000100202", "Álcool em Gel 70% 500ml", "Higimax", 14.90),
]
OMEGA = "0012345600024"

# Datas especiais (a "história" dos sites)
CORTE_OMEGA = dt.date(2026, 11, 1)        # FarmaVértice derruba o preço do Ômega 3
NOVO_LAYOUT_VERTICE = dt.date(2026, 11, 21)  # FarmaVértice muda o HTML
PANE_QUINTAL = {dt.date(2026, 11, 15)}     # API da Quintal fora do ar o dia inteiro


def _rng(*partes) -> random.Random:
    return random.Random("|".join(str(p) for p in partes))


def nome_na_loja(nome: str, loja: str) -> str:
    n = (nome.replace("comprimidos", "cp").replace("cápsulas", "caps")
             .replace("Sódica ", "").replace("Potássica ", ""))
    return n.upper() if loja == "quintal" else n


def slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


def vende(loja: str, ean: str) -> bool:
    # Cada loja não vende 1 ou 2 itens do catálogo
    if loja == "farmavertice":
        return ean not in {"7891000100141"}
    return ean not in {"7891000100196", "7891000100158"}


def ofertas(loja: str, dia: dt.date) -> list[dict]:
    """O que a loja exibe no dia, na ordem em que aparece no site.

    Cada item: ean (str ou None), nome, marca, disponivel (bool),
    preco_por (float ou None), preco_de (float ou None, só se houver desconto).
    """
    itens = []
    for ean, nome, marca, base in PRODUTOS:
        if not vende(loja, ean):
            continue
        fixo = _rng("fator", loja, ean)
        fator = fixo.choice([0.88, 0.92, 0.95, 0.98, 1.02, 1.05, 1.09])
        if ean == OMEGA:
            fator = 1.05 if (loja == "quintal" or dia < CORTE_OMEGA) else 0.78
        if ean == "7891000100110":
            fator = 0.86 if loja == "farmavertice" else 0.90

        d = _rng("dia", loja, ean, dia.isoformat())
        ruido = d.uniform(-0.02, 0.02)
        por = round(base * fator * (1 + ruido), 2)
        tem_desconto = d.random() < 0.4
        de = round(por / 0.9, 2) if tem_desconto else None
        disponivel = d.random() >= 0.06
        ean_exibido = ean
        if loja == "quintal" and d.random() < 0.08:
            ean_exibido = None  # a API às vezes não manda o GTIN
        itens.append({
            "ean": ean_exibido,
            "nome": nome_na_loja(nome, loja),
            "marca": marca,
            "disponivel": disponivel,
            "preco_por": por if disponivel else None,
            "preco_de": de if disponivel else None,
        })
    # Ordem de exibição muda a cada dia (como num site de verdade)
    _rng("ordem", loja, dia.isoformat()).shuffle(itens)
    return itens


def esperado_coleta(loja: str, dia: dt.date) -> list[dict]:
    """Linhas que um coletor correto deve produzir (contrato da etapa 1)."""
    linhas = []
    for o in ofertas(loja, dia):
        por, de = o["preco_por"], o["preco_de"]
        linhas.append({
            "farmacia": LOJAS[loja],
            "ean": o["ean"] or "",
            "nome_produto": o["nome"],
            "marca": o["marca"],
            "preco_cheio": "" if por is None else f"{(de or por):.2f}",
            "preco_com_desconto": "" if por is None else f"{por:.2f}",
        })
    return linhas
