"""Corretor da etapa 2.

Uso (da raiz do repositório):
    python etapa2/check.py                  # testa o pipeline num lake temporário
    python etapa2/check.py --backfill lake  # confere também o seu lake completo (item 2.5)
"""
import argparse, base64, collections, datetime as dt, json, pathlib, subprocess, sys, tempfile, time

import duckdb

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "sites"))
import catalogo, servidor  # noqa: E402

PIPELINE = RAIZ / "etapa2" / "pipeline.py"
COLS_PRECOS = ["farmacia", "ean", "nome_produto", "marca", "preco_com_desconto", "preco_cheio"]
COLS_VENDAS = ["id_venda", "data_venda", "ean", "quantidade", "preco_unitario", "receita"]
COLS_PRODUTOS = ["ean", "nome", "marca", "categoria"]
LOJAS = ["farmavertice", "quintal"]


class Falha(Exception):
    pass


def rodar(*args):
    proc = subprocess.run([sys.executable, str(PIPELINE), *map(str, args)],
                          capture_output=True, text=True, timeout=300)
    return proc


def exigir(cond, msg):
    if not cond:
        raise Falha(msg)


def esquema(con, arquivo):
    return [(n, t) for n, t, *_ in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{arquivo}', hive_partitioning=false)").fetchall()]


def conferir_tipos(cols, nomes, decimais, inteiros, datas, onde):
    exigir([n for n, _ in cols] == nomes, f"{onde}: colunas {[n for n, _ in cols]}; esperado {nomes}")
    for n, t in cols:
        if n in decimais:
            exigir(t.startswith("DECIMAL") and t.endswith(",2)"), f"{onde}: '{n}' é {t}; esperado DECIMAL com 2 casas")
        elif n in inteiros:
            exigir(t in ("INTEGER", "BIGINT"), f"{onde}: '{n}' é {t}; esperado inteiro")
        elif n in datas:
            exigir(t == "DATE", f"{onde}: '{n}' é {t}; esperado DATE")
        else:
            exigir(t == "VARCHAR", f"{onde}: '{n}' é {t}; esperado texto")


def esperado_precos(dia):
    linhas, rel = [], {}
    for loja in LOJAS:
        if loja == "quintal" and dia in catalogo.PANE_QUINTAL:
            rel[loja] = {"status": "falha", "linhas_coletadas": 0, "sem_ean": 0, "sem_preco": 0, "linhas_validas": 0}
            continue
        of = catalogo.ofertas(loja, dia)
        rel[loja] = {
            "status": "ok", "linhas_coletadas": len(of),
            "sem_ean": sum(1 for o in of if not o["ean"]),
            "sem_preco": sum(1 for o in of if not o["disponivel"]),
            "linhas_validas": sum(1 for o in of if o["ean"] and o["disponivel"]),
        }
        for o in of:
            if o["ean"] and o["disponivel"]:
                por, de = o["preco_por"], o["preco_de"] or o["preco_por"]
                linhas.append((catalogo.LOJAS[loja], o["ean"], o["nome"], o["marca"], round(min(por, de), 2), round(max(por, de), 2)))
    return collections.Counter(linhas), rel


def conferir_cadastros(lake):
    con = duckdb.connect()
    vendas = sorted((lake / "clean" / "vendas").glob("mes=*/*.parquet"))
    exigir([p.parent.name for p in vendas] == ["mes=2026-09", "mes=2026-10", "mes=2026-11"],
           f"clean/vendas: partições {[p.parent.name for p in vendas]}; esperado mes=2026-09, mes=2026-10 e mes=2026-11, um arquivo em cada")
    for p in vendas:
        conferir_tipos(esquema(con, p), COLS_VENDAS, {"preco_unitario", "receita"}, {"id_venda", "quantidade"},
                       {"data_venda"}, f"clean/vendas/{p.parent.name}")
    n, receita, fora = con.execute(
        f"SELECT count(*), round(sum(receita), 2), count(*) FILTER (WHERE strftime(data_venda, '%Y-%m') <> mes) "
        f"FROM read_parquet('{lake}/clean/vendas/*/*.parquet', hive_partitioning=true)").fetchone()
    exigir(fora == 0, f"clean/vendas: {fora} venda(s) estão na partição de mês errada")
    gab = json.loads(base64.b64decode((RAIZ / "etapa0" / ".gabarito" / "03.b64").read_bytes()))["linhas"][0]
    exigir(n == gab[0] and abs(float(receita) - gab[1]) < 0.02,
           f"clean/vendas: {n} linhas e receita {receita}. Não bate com a view vendas do exercício 03 da etapa 0")
    prod = lake / "clean" / "produtos" / "produtos.parquet"
    exigir(prod.exists(), "falta clean/produtos/produtos.parquet")
    conferir_tipos(esquema(con, prod), COLS_PRODUTOS, set(), set(), set(), "clean/produtos")
    exigir(con.execute(f"SELECT count(*) FROM read_parquet('{prod}', hive_partitioning=false)").fetchone()[0] == 20, "clean/produtos deve ter 20 linhas")
    exigir((lake / "raw" / "vendas").exists() and any((lake / "raw" / "vendas").iterdir()), "raw/vendas está vazio")


def conferir_dia(lake, dia):
    d = dia.isoformat()
    con = duckdb.connect()
    esperado, rel_esp = esperado_precos(dia)

    raw = lake / "raw" / "precos" / f"dia={d}"
    esperados_raw = sorted(f"{l}.csv" for l in LOJAS if rel_esp[l]["status"] == "ok")
    achados_raw = sorted(p.name for p in raw.glob("*")) if raw.exists() else []
    exigir(achados_raw == esperados_raw, f"raw/precos/dia={d}: arquivos {achados_raw}; esperado {esperados_raw}")

    clean = lake / "clean" / "precos" / f"dia={d}"
    achados = sorted(p.name for p in clean.glob("*")) if clean.exists() else []
    exigir(achados == ["precos.parquet"], f"clean/precos/dia={d}: arquivos {achados}; esperado só precos.parquet")
    arq = clean / "precos.parquet"
    conferir_tipos(esquema(con, arq), COLS_PRECOS, {"preco_com_desconto", "preco_cheio"}, set(), set(), f"clean/precos/dia={d}")
    obtido = collections.Counter(
        (f, e, n, m, round(float(a), 2), round(float(b), 2))
        for f, e, n, m, a, b in con.execute(f"SELECT * FROM read_parquet('{arq}', hive_partitioning=false)").fetchall())
    if obtido != esperado:
        falt = list((esperado - obtido).elements())[:2]
        sobr = list((obtido - esperado).elements())[:2]
        raise Falha(f"clean/precos/dia={d}: {sum(obtido.values())} linha(s); esperado {sum(esperado.values())}."
                    + (f"\n      Faltou: {falt}" if falt else "") + (f"\n      A mais/diferente: {sobr}" if sobr else ""))

    rel_arq = lake / "qualidade" / "precos" / f"dia={d}" / "relatorio.json"
    exigir(rel_arq.exists(), f"falta qualidade/precos/dia={d}/relatorio.json")
    rel = json.loads(rel_arq.read_text(encoding="utf-8"))
    exigir(rel.get("dia") == d, f"relatório de {d}: campo 'dia' = {rel.get('dia')!r}")
    for loja in LOJAS:
        r = rel.get("lojas", {}).get(loja)
        exigir(isinstance(r, dict), f"relatório de {d}: falta lojas.{loja}")
        for campo, valor in rel_esp[loja].items():
            exigir(r.get(campo) == valor, f"relatório de {d}: lojas.{loja}.{campo} = {r.get(campo)!r}; esperado {valor!r}")
    alerta = any(v["status"] == "falha" or (v["linhas_coletadas"] and v["sem_preco"] / v["linhas_coletadas"] > 0.3)
                 for v in rel_esp.values())
    exigir(rel.get("alerta") is alerta, f"relatório de {d}: alerta = {rel.get('alerta')!r}; esperado {alerta!r}")
    exigir(isinstance(rel.get("motivos"), list) and (len(rel["motivos"]) > 0) == alerta,
           f"relatório de {d}: 'motivos' deve ser uma lista, vazia só quando não há alerta")


def foto(lake, d):
    arqs = sorted(str(p.relative_to(lake)) for p in lake.rglob("*") if p.is_file() and f"dia={d}" in str(p))
    clean = lake / "clean" / "precos" / f"dia={d}" / "precos.parquet"
    conteudo = sorted(duckdb.connect().execute(f"SELECT * FROM read_parquet('{clean}', hive_partitioning=false)").fetchall()) if clean.exists() else None
    return arqs, conteudo


def testar(lake, base):
    resultados = []

    def caso(nome, fn):
        try:
            fn()
            resultados.append(f"[ok] {nome}")
            return True
        except Falha as e:
            resultados.append(f"[x] {nome}: {e}")
            return False
        except Exception as e:
            resultados.append(f"[x] {nome}: {type(e).__name__}: {str(e).splitlines()[0]}")
            return False

    def cadastros():
        p = rodar("cadastros", "--origem", RAIZ / "etapa0" / "dados", "--lake", lake)
        exigir(p.returncode == 0, "o comando terminou com erro:\n      " + "\n      ".join((p.stderr or p.stdout).strip().splitlines()[-5:]))
        conferir_cadastros(lake)

    def dia_fn(d, codigo_esperado=0):
        def fn():
            time.sleep(1.1)
            p = rodar("precos", "--data", d.isoformat(), "--base-url", base, "--lake", lake)
            exigir(p.returncode == codigo_esperado,
                   f"código de saída {p.returncode}; esperado {codigo_esperado}\n      "
                   + "\n      ".join((p.stderr or p.stdout).strip().splitlines()[-5:]))
            conferir_dia(lake, d)
        return fn

    def idempotencia():
        d = dt.date(2026, 11, 9)
        antes = foto(lake, d.isoformat())
        dia_fn(d)()
        exigir(foto(lake, d.isoformat()) == antes, "rodar o mesmo dia de novo mudou os arquivos ou o conteúdo do lake")

    def lake_inteiro():
        con = duckdb.connect()
        dias = con.execute(f"SELECT DISTINCT dia FROM read_parquet('{lake}/clean/precos/*/*.parquet', "
                           f"hive_partitioning=true) ORDER BY 1").fetchall()
        exigir([str(x[0]) for x in dias] == ["2026-11-09", "2026-11-15", "2026-11-23"],
               f"lendo o lake com hive_partitioning, os dias foram {dias}")

    caso("2.1 vendas e produtos", cadastros)
    caso("2.2 preços de 2026-11-09", dia_fn(dt.date(2026, 11, 9)))
    caso("2.3 dia com falha numa loja (2026-11-15)", dia_fn(dt.date(2026, 11, 15)))
    caso("2.3 dia mais recente (2026-11-23)", dia_fn(dt.date(2026, 11, 23)))
    caso("2.4 idempotência (2026-11-09 de novo)", idempotencia)
    caso("2.4 lake legível com partições", lake_inteiro)
    return resultados


def conferir_backfill(lake):
    dias = [dt.date(2026, 11, 1) + dt.timedelta(days=k) for k in range(0, 29, 2)]
    erros = []
    for d in dias:
        try:
            conferir_dia(lake, d)
        except Falha as e:
            erros.append(f"    {e}")
    extras = sorted({p.name for p in (lake / "clean" / "precos").glob("dia=*")} - {f"dia={d}" for d in dias})
    if extras:
        erros.append(f"    partições que não deveriam existir: {extras}")
    try:
        conferir_cadastros(lake)
    except Falha as e:
        erros.append(f"    {e}")
    return ["[ok] 2.5 backfill completo (15 dias + cadastros)"] if not erros else ["[x] 2.5 backfill:"] + erros[:6]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill", help="pasta do seu lake completo (item 2.5)")
    args = ap.parse_args()
    if not PIPELINE.exists():
        sys.exit("Crie etapa2/pipeline.py primeiro (veja etapa2/README.md).")
    srv, base = servidor.iniciar_em_segundo_plano()
    with tempfile.TemporaryDirectory() as tmp:
        saida = testar(pathlib.Path(tmp) / "lake", base)
    if args.backfill:
        saida += conferir_backfill(pathlib.Path(args.backfill).resolve())
    srv.shutdown()
    print("\n".join(saida))
    sys.exit(0 if all(s.startswith("[ok]") for s in saida) else 1)
