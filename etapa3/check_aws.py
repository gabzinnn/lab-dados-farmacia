"""Verificador da etapa 3 (roda contra a SUA conta AWS).

Uso (da raiz do repositório, com credenciais AWS configuradas):
    python etapa3/check_aws.py --bucket MEU-BUCKET --lake lake

Opções: --banco (padrão lab_farmacia), --workgroup (padrão lab-farmacia),
--regiao (padrão: a da sua configuração da AWS CLI).

Só faz leituras e consultas SELECT. O custo esperado é de centavos.
"""
import argparse, base64, json, pathlib, sys, time

try:
    import boto3
except ImportError:
    sys.exit("Instale o boto3:  pip install boto3")
import duckdb

RAIZ = pathlib.Path(__file__).resolve().parent.parent
LIMITE_SCAN = 1024 ** 3  # 1 GB


class Falha(Exception):
    pass


def exigir(cond, msg):
    if not cond:
        raise Falha(msg)


class Athena:
    def __init__(self, sessao, banco, workgroup):
        self.cli = sessao.client("athena")
        self.banco, self.wg = banco, workgroup

    def rodar(self, sql):
        qid = self.cli.start_query_execution(
            QueryString=sql, QueryExecutionContext={"Database": self.banco}, WorkGroup=self.wg)["QueryExecutionId"]
        while True:
            ex = self.cli.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
            estado = ex["Status"]["State"]
            if estado in ("SUCCEEDED", "FAILED", "CANCELLED"):
                break
            time.sleep(0.7)
        if estado != "SUCCEEDED":
            raise Falha(f"a consulta falhou no Athena: {ex['Status'].get('StateChangeReason', estado)}")
        linhas, colunas, token = [], None, None
        while True:
            kw = {"QueryExecutionId": qid, "MaxResults": 1000}
            if token:
                kw["NextToken"] = token
            r = self.cli.get_query_results(**kw)
            if colunas is None:
                colunas = [c["Name"] for c in r["ResultSet"]["ResultSetMetadata"]["ColumnInfo"]]
                bruto = r["ResultSet"]["Rows"][1:]  # a primeira linha repete o cabeçalho
            else:
                bruto = r["ResultSet"]["Rows"]
            linhas += [[d.get("VarCharValue") for d in l["Data"]] for l in bruto]
            token = r.get("NextToken")
            if not token:
                break
        return colunas, linhas, ex["Statistics"].get("DataScannedInBytes", 0)


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return v


def iguais(a, b):
    a, b = num(a), num(b)
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, float) and isinstance(b, float) and abs(a - b) <= 0.011
    return a == b


def lake_local(lake):
    con = duckdb.connect()
    p = con.execute(f"SELECT CAST(dia AS VARCHAR), count(*) FROM read_parquet('{lake}/clean/precos/*/*.parquet', "
                    f"hive_partitioning=true) GROUP BY 1").fetchall()
    v = con.execute(f"SELECT mes, count(*) FROM read_parquet('{lake}/clean/vendas/*/*.parquet', "
                    f"hive_partitioning=true) GROUP BY 1").fetchall()
    return dict(p), {str(k): n for k, n in v}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", required=True)
    ap.add_argument("--lake", default="lake")
    ap.add_argument("--banco", default="lab_farmacia")
    ap.add_argument("--workgroup", default="lab-farmacia")
    ap.add_argument("--regiao")
    a = ap.parse_args()
    lake = pathlib.Path(a.lake).resolve()
    if not (lake / "clean").exists():
        sys.exit(f"Não achei {lake}/clean. Rode o backfill da etapa 2 (item 2.5) antes.")

    sessao = boto3.Session(region_name=a.regiao)
    s3, glue = sessao.client("s3"), sessao.client("glue")
    athena = Athena(sessao, a.banco, a.workgroup)
    precos_local, vendas_local = lake_local(lake)
    resultados = []

    def caso(nome, fn):
        try:
            extra = fn()
            resultados.append(f"[ok] {nome}" + (f"  ({extra})" if extra else ""))
        except Falha as e:
            resultados.append(f"[x] {nome}: {e}")
        except Exception as e:  # erro de permissão, recurso inexistente etc.
            resultados.append(f"[x] {nome}: {type(e).__name__}: {e}")

    def s3_ok():
        pag = s3.get_paginator("list_objects_v2")
        chaves = {o["Key"] for p in pag.paginate(Bucket=a.bucket) for o in p.get("Contents", [])}
        locais = {str(f.relative_to(lake)).replace("\\", "/") for f in lake.rglob("*") if f.is_file()}
        faltando = sorted(locais - chaves)
        exigir(not faltando, f"{len(faltando)} arquivo(s) do lake local não estão no bucket, ex.: {faltando[:3]}. "
                             f"A estrutura de pastas deve ser a mesma, a partir da raiz do bucket.")
        return f"{len(locais)} arquivos"

    def tabela(nome, local, formato, particao):
        t = glue.get_table(DatabaseName=a.banco, Name=nome)["Table"]
        sd = t["StorageDescriptor"]
        loc = sd["Location"].rstrip("/")
        exigir(loc == f"s3://{a.bucket}/{local}", f"Location = {sd['Location']}; esperado s3://{a.bucket}/{local}/")
        exigir(formato.lower() in sd.get("InputFormat", "").lower() or formato.lower() in
               sd.get("SerdeInfo", {}).get("SerializationLibrary", "").lower(),
               f"formato não parece {formato} (InputFormat = {sd.get('InputFormat')})")
        chaves = [k["Name"] for k in t.get("PartitionKeys", [])]
        exigir(chaves == particao, f"partições {chaves}; esperado {particao}")
        return t

    def tabelas():
        glue.get_database(Name=a.banco)
        tabela("precos_raw", "raw/precos", "text", ["dia"])
        tabela("precos", "clean/precos", "parquet", ["dia"])
        tabela("vendas", "clean/vendas", "parquet", ["mes"])
        tabela("produtos", "clean/produtos", "parquet", [])

    def workgroup():
        wg = sessao.client("athena").get_work_group(WorkGroup=a.workgroup)["WorkGroup"]["Configuration"]
        exigir(wg.get("ResultConfiguration", {}).get("OutputLocation"), "o workgroup não tem local de resultados")
        lim = wg.get("BytesScannedCutoffPerQuery")
        exigir(lim and lim <= LIMITE_SCAN, f"limite de dados por consulta = {lim}; configure até 1 GB")
        return f"limite de {lim / 1024 ** 2:.0f} MB por consulta"

    def contagens():
        _, linhas, _ = athena.rodar("SELECT dia, count(*) FROM precos GROUP BY dia")
        remoto = {d: int(n) for d, n in linhas}
        for d, n in precos_local.items():
            exigir(remoto.get(d) == n, f"precos, dia {d}: {remoto.get(d)} linha(s) no Athena e {n} no lake local. "
                                       f"As partições foram registradas?")
        _, linhas, _ = athena.rodar("SELECT mes, count(*) FROM vendas GROUP BY mes")
        remoto = {m: int(n) for m, n in linhas}
        exigir(remoto == vendas_local, f"vendas por mês no Athena {remoto}; no lake local {vendas_local}")
        _, linhas, _ = athena.rodar("SELECT count(*) FROM produtos")
        exigir(int(linhas[0][0]) == 20, f"produtos tem {linhas[0][0]} linhas no Athena; esperado 20")
        _, linhas, _ = athena.rodar("SELECT count(*) FROM precos_raw WHERE dia = '2026-11-09'")
        exigir(int(linhas[0][0]) > 0, "precos_raw não devolve linhas para 2026-11-09")

    def poda():
        _, _, um = athena.rodar("SELECT sum(preco_cheio) FROM precos WHERE dia = '2026-11-09'")
        _, _, todos = athena.rodar("SELECT sum(preco_cheio) FROM precos")
        exigir(todos > 0, "a consulta sobre todos os dias não leu nada")
        exigir(um <= 0.25 * todos, f"filtrar um dia leu {um} bytes e todos os dias leram {todos}. "
                                   f"O filtro por partição não está evitando a leitura dos outros dias.")
        return f"1 dia: {um} bytes; todos: {todos} bytes"

    def consulta(letra):
        def fn():
            arq = RAIZ / "etapa3" / "sql" / f"{letra}.sql"
            exigir(arq.exists() and arq.read_text(encoding="utf-8").strip(), f"escreva etapa3/sql/{letra}.sql")
            cols, linhas, _ = athena.rodar(arq.read_text(encoding="utf-8").strip().rstrip(";"))
            gab = json.loads(base64.b64decode((RAIZ / "etapa3" / ".gabarito" / f"{letra}.b64").read_bytes()))
            exigir([c.lower() for c in cols] == gab["colunas"], f"colunas {cols}; esperado {gab['colunas']}")
            exigir(len(linhas) == len(gab["linhas"]), f"{len(linhas)} linha(s); esperado {len(gab['linhas'])}")
            for i, (l, e) in enumerate(zip(linhas, gab["linhas"]), start=1):
                for j, (x, y) in enumerate(zip(l, e)):
                    exigir(iguais(x, y), f"linha {i}, coluna '{gab['colunas'][j]}' diferente (você: {x!r}). "
                                         f"Confira as regras, a ordenação e as casas decimais.")
        return fn

    caso("3.1 arquivos no S3", s3_ok)
    caso("3.2 tabelas no Glue Data Catalog", tabelas)
    caso("3.3 workgroup com limite de custo", workgroup)
    caso("3.3 contagens no Athena batem com o lake local", contagens)
    caso("3.3 filtro por partição reduz a leitura", poda)
    for letra in "abc":
        caso(f"3.4 consulta {letra}", consulta(letra))
    print("\n".join(resultados))
    sys.exit(0 if all(r.startswith("[ok]") for r in resultados) else 1)


if __name__ == "__main__":
    main()
