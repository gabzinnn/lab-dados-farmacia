"""Especificação do validador (item 5.2). Rode com:  pytest etapa5/testes

Estes testes definem o comportamento esperado de chatbot/validador.py:

    validar(sql: str) -> str     devolve o SQL que pode ser executado
    SQLRecusado                  exceção lançada quando o SQL não pode rodar
"""
import pathlib, sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from chatbot.validador import SQLRecusado, validar  # noqa: E402


# ---------------------------------------------------------------- aceitos
@pytest.mark.parametrize("sql", [
    "SELECT count(*) FROM vendas",
    "select nome, categoria from produtos",
    "SELECT * FROM precos WHERE dia = '2026-11-09' LIMIT 10",
    "WITH x AS (SELECT ean, sum(receita) r FROM vendas GROUP BY ean) SELECT * FROM x JOIN produtos USING (ean)",
    "SELECT * FROM lab_farmacia.vendas LIMIT 5",
    "SELECT 1 -- um comentário no fim",
    "SELECT p.nome FROM produtos p WHERE p.ean IN (SELECT ean FROM precos)",
])
def test_aceita_consultas_de_leitura(sql):
    assert isinstance(validar(sql), str)


# ---------------------------------------------------------------- recusados
@pytest.mark.parametrize("sql", [
    "",
    "   ",
    "DROP TABLE vendas",
    "delete from vendas where mes = '2026-09'",
    "UPDATE produtos SET nome = 'x'",
    "INSERT INTO vendas VALUES (1)",
    "CREATE TABLE copia AS SELECT * FROM vendas",
    "ALTER TABLE vendas ADD COLUMNS (x int)",
    "SELECT * FROM vendas; DROP TABLE vendas",
    "SELECT 1; SELECT 2",
    "SELECT * FROM clientes",
    "SELECT * FROM precos_raw",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM outro_banco.vendas",
    "SELECT * FROM vendas LIMIT 5000",
    "isto não é SQL",
])
def test_recusa(sql):
    with pytest.raises(SQLRecusado):
        validar(sql)


# ---------------------------------------------------------------- LIMIT
def _limite(sql):
    import re
    m = re.findall(r"\blimit\s+(\d+)", sql, flags=re.IGNORECASE)
    return int(m[-1]) if m else None


def test_coloca_limit_quando_falta():
    assert _limite(validar("SELECT * FROM vendas")) == 1000


def test_mantem_limit_menor():
    assert _limite(validar("SELECT * FROM vendas LIMIT 10")) == 10


def test_limit_de_1000_passa():
    assert _limite(validar("SELECT * FROM vendas LIMIT 1000")) == 1000


def test_continua_sendo_uma_consulta_so():
    assert ";" not in validar("SELECT * FROM vendas;").strip().rstrip(";")
