"""Etapa 1: coletor de preços dos concorrentes.

Contrato (o corretor e a etapa 2 dependem dele; detalhes em etapa1/README.md):

    python etapa1/coletor.py --loja farmavertice \
        --base-url http://localhost:8000/farmavertice \
        --data 2026-11-09 --saida precos.csv

e, para a etapa 2 importar:

    coletar(loja: str, base_url: str, data: str) -> list[dict]

Escreva tudo a partir daqui.
"""


def coletar(loja: str, base_url: str, data: str) -> list[dict]:
    raise NotImplementedError


if __name__ == "__main__":
    raise NotImplementedError
