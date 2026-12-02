"""Corretor do kit da etapa 0 (estilo check50).

Uso:
    python check.py 05      # corrige o exercício 05
    python check.py         # corrige todos

Antes do exercício N, o corretor roda solucoes/03.sql e solucoes/06.sql
(quando vêm antes de N), para que as views vendas e precos existam e compara o resultado do ÚLTIMO comando de N.sql
com o gabarito. Números são comparados com tolerância de 0,01.
"""
import base64, datetime, decimal, json, pathlib, sys

try:
    import duckdb
except ImportError:
    sys.exit("Instale o DuckDB primeiro:  pip install duckdb")

BASE = pathlib.Path(__file__).resolve().parent
DADOS = BASE / "dados"
SOL = BASE / "solucoes"
GAB = BASE / ".gabarito"
TOTAL = 11
VIEWS = [3, 6]  # exercícios que criam as views vendas e precos


def conectar():
    con = duckdb.connect()
    for view, arq in [("vendas_raw", "vendas_aurora.csv"),
                      ("precos_raw", "precos_concorrentes.csv"),
                      ("produtos", "produtos.csv")]:
        caminho = (DADOS / arq).as_posix()
        con.execute(f"CREATE VIEW {view} AS SELECT * FROM "
                    f"read_csv('{caminho}', header=true, all_varchar=true)")
    return con


def normalizar(v):
    if isinstance(v, (decimal.Decimal, float)):
        return round(float(v), 2)
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()
    return v


def rodar_arquivo(con, caminho):
    """Executa todos os comandos do arquivo e devolve o resultado do último."""
    sql = caminho.read_text(encoding="utf-8")
    comandos = con.extract_statements(sql)
    if not comandos:
        raise ValueError("o arquivo ainda não tem nenhum comando SQL")
    resultado = None
    for cmd in comandos:
        rel = con.execute(cmd)
        try:
            resultado = (rel.fetchall(), [d[0] for d in rel.description or []])
        except Exception:
            resultado = ([], [])
    linhas, colunas = resultado
    return [[normalizar(v) for v in l] for l in linhas], colunas


def iguais(a, b):
    if isinstance(a, float) or isinstance(b, float):
        try:
            return abs(float(a) - float(b)) <= 0.011
        except (TypeError, ValueError):
            return False
    return a == b


def corrigir(n):
    nome = f"{n:02d}"
    alvo = SOL / f"{nome}.sql"
    if not alvo.exists():
        return f"[ ] {nome}: crie solucoes/{nome}.sql"
    con = conectar()
    for k in [p for p in VIEWS if p < n]:
        anterior = SOL / f"{k:02d}.sql"
        if anterior.exists():
            try:
                rodar_arquivo(con, anterior)
            except Exception as e:
                return f"[x] {nome}: o arquivo {k:02d}.sql (pré-requisito) dá erro: {e}"
    try:
        linhas, colunas = rodar_arquivo(con, alvo)
    except Exception as e:
        return f"[x] {nome}: erro ao executar: {e}"

    esperado = json.loads(base64.b64decode((GAB / f"{nome}.b64").read_bytes()))
    exp_linhas, exp_cols = esperado["linhas"], esperado["colunas"]

    if len(colunas) != len(exp_cols):
        return (f"[x] {nome}: você devolveu {len(colunas)} coluna(s) {colunas}; "
                f"esperado {len(exp_cols)}: {exp_cols}")
    if [x.lower() for x in colunas] != [x.lower() for x in exp_cols]:
        return f"[x] {nome}: nomes das colunas {colunas}; esperado {exp_cols}"
    if len(linhas) != len(exp_linhas):
        return f"[x] {nome}: você devolveu {len(linhas)} linha(s); esperado {len(exp_linhas)}"
    for i, (l, e) in enumerate(zip(linhas, exp_linhas), start=1):
        for j, (a, b) in enumerate(zip(l, e)):
            if not iguais(a, b):
                return (f"[x] {nome}: linha {i}, coluna '{exp_cols[j]}' diferente "
                        f"(você: {a!r}). Confira as regras e a ordenação.")
    return f"[ok] {nome}"


if __name__ == "__main__":
    alvos = [int(sys.argv[1])] if len(sys.argv) > 1 else range(1, TOTAL + 1)
    for n in alvos:
        print(corrigir(n))
