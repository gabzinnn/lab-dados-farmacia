"""Verificador da etapa 4 (roda contra a SUA conta AWS).

Uso (da raiz do repositório):
    python etapa4/check_aws.py --bucket SEU-BUCKET

Opções: --funcao (padrão lab-farmacia-coletor), --agendamento (padrão lab-farmacia-coleta),
--banco, --workgroup, --regiao.

ATENÇÃO: ao contrário do verificador da etapa 3, este INVOCA a sua Lambda de coleta
quatro vezes (dias 2026-11-09 duas vezes, 2026-11-15 e 2026-11-30). Isso grava esses
dias no bucket e dispara um alerta por e-mail para o dia 2026-11-15.
"""
import argparse, datetime as dt, importlib.util, io, json, pathlib, sys

try:
    import boto3
    import pyarrow.parquet as pq
    import requests
except ImportError:
    sys.exit("Instale as dependências:  pip install -r requirements.txt")

RAIZ = pathlib.Path(__file__).resolve().parent.parent


def _importar(nome, caminho):
    spec = importlib.util.spec_from_file_location(nome, caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


etapa2 = _importar("check_etapa2", RAIZ / "etapa2" / "check.py")
etapa3 = _importar("check_etapa3", RAIZ / "etapa3" / "check_aws.py")
Falha, exigir = etapa3.Falha, etapa3.exigir


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", required=True)
    ap.add_argument("--funcao", default="lab-farmacia-coletor")
    ap.add_argument("--agendamento", default="lab-farmacia-coleta")
    ap.add_argument("--banco", default="lab_farmacia")
    ap.add_argument("--workgroup", default="lab-farmacia")
    ap.add_argument("--regiao")
    a = ap.parse_args()

    sessao = boto3.Session(region_name=a.regiao)
    lam, s3 = sessao.client("lambda"), sessao.client("s3")
    sched, cw, sns, glue = (sessao.client(n) for n in ("scheduler", "cloudwatch", "sns", "glue"))
    athena = etapa3.Athena(sessao, a.banco, a.workgroup)
    resultados, avisos, estado = [], [], {}

    def caso(nome, fn):
        try:
            extra = fn()
            resultados.append(f"[ok] {nome}" + (f"  ({extra})" if extra else ""))
        except Falha as e:
            resultados.append(f"[x] {nome}: {e}")
        except Exception as e:
            resultados.append(f"[x] {nome}: {type(e).__name__}: {e}")

    def funcao():
        cfg = lam.get_function_configuration(FunctionName=a.funcao)
        estado["arn"] = cfg["FunctionArn"]
        env = cfg.get("Environment", {}).get("Variables", {})
        for v in ("BUCKET", "SITE_URL"):
            exigir(v in env, f"a função não tem a variável de ambiente {v}")
        exigir(env["BUCKET"] == a.bucket, f"BUCKET = {env['BUCKET']}; esperado {a.bucket}")
        exigir(cfg.get("Timeout", 3) >= 60, f"timeout de {cfg.get('Timeout')} s; use pelo menos 60")
        estado["site"] = env["SITE_URL"].rstrip("/")

    def site():
        exigir("site" in estado, "configure a função primeiro")
        r = requests.get(f"{estado['site']}/farmavertice/robots.txt", timeout=15)
        exigir(r.status_code == 200 and "Disallow" in r.text,
               f"{estado['site']}/farmavertice/robots.txt respondeu {r.status_code}. O site de treino está publicado?")

    def agendamento():
        s = sched.get_schedule(Name=a.agendamento)
        exigir(s["State"] == "ENABLED", "o agendamento está desativado")
        exigir(s["FlexibleTimeWindow"]["Mode"] == "OFF", "use janela flexível desligada (OFF): a coleta tem hora marcada")
        alvo = s["Target"]["Arn"]
        exigir("arn" in estado and alvo.startswith(estado["arn"].split(":function:")[0])
               and f":function:{a.funcao}" in alvo, f"o alvo do agendamento é {alvo}, não a função {a.funcao}")
        expr, fuso = s["ScheduleExpression"], s.get("ScheduleExpressionTimezone", "UTC")
        if expr.startswith("cron("):
            campos = expr[5:-1].split()
            exigir(fuso == "America/Sao_Paulo", f"fuso {fuso}; a coleta é ao meio-dia de Brasília")
            exigir(campos[0] == "0" and campos[1] == "12", f"{expr} não roda às 12:00")
            if "/2" in campos[2]:
                avisos.append(f"{expr}: o que acontece na virada de um mês de 31 dias? Confira se ainda é dia sim, dia não.")
        elif expr.replace(" ", "") == "rate(2days)":
            inicio = s.get("StartDate")
            exigir(inicio is not None, "rate(2 days) sem StartDate começa na hora em que foi criado, não ao meio-dia")
            brt = inicio.astimezone(dt.timezone(dt.timedelta(hours=-3)))
            exigir((brt.hour, brt.minute) == (12, 0), f"StartDate {brt:%Y-%m-%d %H:%M} (Brasília) não é ao meio-dia")
        else:
            raise Falha(f"expressão {expr}: a coleta deve ser a cada 2 dias, ao meio-dia de Brasília")
        return expr

    def invocar(dia):
        r = lam.invoke(FunctionName=a.funcao, InvocationType="RequestResponse",
                       Payload=json.dumps({"data": dia}).encode())
        corpo = r["Payload"].read().decode(errors="replace")
        exigir("FunctionError" not in r, f"a função falhou para {dia}: {corpo[:300]}")

    def chaves(dia):
        pag = s3.get_paginator("list_objects_v2")
        out = []
        for pref in ("raw/precos", "clean/precos", "qualidade/precos"):
            for p in pag.paginate(Bucket=a.bucket, Prefix=f"{pref}/dia={dia}/"):
                out += [o["Key"] for o in p.get("Contents", [])]
        return sorted(out)

    def ler_parquet(chave):
        corpo = s3.get_object(Bucket=a.bucket, Key=chave)["Body"].read()
        return pq.read_table(io.BytesIO(corpo)).to_pylist()

    def ler_json(chave):
        return json.loads(s3.get_object(Bucket=a.bucket, Key=chave)["Body"].read())

    def coleta_e_idempotencia():
        dia = "2026-11-09"
        invocar(dia)
        k1 = chaves(dia)
        esperado_k = sorted([f"raw/precos/dia={dia}/farmavertice.csv", f"raw/precos/dia={dia}/quintal.csv",
                             f"clean/precos/dia={dia}/precos.parquet", f"qualidade/precos/dia={dia}/relatorio.json"])
        exigir(k1 == esperado_k, f"arquivos de {dia} no bucket: {k1}; esperado {esperado_k}")
        c1 = sorted(map(lambda d: tuple(sorted(d.items())), ler_parquet(f"clean/precos/dia={dia}/precos.parquet")))
        invocar(dia)
        exigir(chaves(dia) == k1, "invocar de novo para o mesmo dia mudou os arquivos do bucket")
        c2 = sorted(map(lambda d: tuple(sorted(d.items())), ler_parquet(f"clean/precos/dia={dia}/precos.parquet")))
        exigir(c1 == c2, "invocar de novo para o mesmo dia mudou o conteúdo tratado")
        esperado, _ = etapa2.esperado_precos(dt.date.fromisoformat(dia))
        obtido = {}
        for d in ler_parquet(f"clean/precos/dia={dia}/precos.parquet"):
            t = (d["farmacia"], d["ean"], d["nome_produto"], d["marca"],
                 round(float(d["preco_com_desconto"]), 2), round(float(d["preco_cheio"]), 2))
            obtido[t] = obtido.get(t, 0) + 1
        exigir(obtido == dict(esperado), f"clean de {dia} no bucket tem {sum(obtido.values())} linha(s); "
                                         f"esperado {sum(esperado.values())}, com os mesmos valores da etapa 2")

    def falha_parcial():
        dia = "2026-11-15"
        invocar(dia)
        rel = ler_json(f"qualidade/precos/dia={dia}/relatorio.json")
        exigir(rel.get("alerta") is True, f"o relatório de {dia} deveria ter alerta = true")
        avisos.append("confira se chegou um e-mail de alerta para 2026-11-15")

    def dia_novo_aparece():
        dia = "2026-11-30"
        invocar(dia)
        t = glue.get_table(DatabaseName=a.banco, Name="precos")["Table"].get("Parameters", {})
        exigir(t.get("projection.enabled", "").lower() == "true",
               "a tabela precos não usa partition projection; dias novos não aparecem sozinhos no Athena")
        _, linhas, _ = athena.rodar(f"SELECT count(*) FROM precos WHERE dia = '{dia}'")
        exigir(int(linhas[0][0]) > 0, f"o Athena não enxerga o dia {dia} recém-coletado")

    def alarme():
        pag = cw.get_paginator("describe_alarms")
        achados = [al for p in pag.paginate(AlarmTypes=["MetricAlarm"]) for al in p["MetricAlarms"]
                   if al.get("Namespace") == "AWS/Lambda" and al.get("MetricName") == "Errors"
                   and {"Name": "FunctionName", "Value": a.funcao} in al.get("Dimensions", [])]
        exigir(achados, f"não há alarme do CloudWatch na métrica Errors da função {a.funcao}")
        topicos = [x for al in achados for x in al.get("AlarmActions", []) if ":sns:" in x]
        exigir(topicos, "o alarme não tem ação de envio para um tópico SNS")
        subs = sns.list_subscriptions_by_topic(TopicArn=topicos[0])["Subscriptions"]
        exigir(any(s["SubscriptionArn"].startswith("arn:") for s in subs),
               "o tópico do alarme não tem nenhuma inscrição confirmada (confirme o e-mail)")

    caso("4.1 função de coleta configurada", funcao)
    caso("4.1 site de treino publicado", site)
    caso("4.2 agendamento a cada 2 dias, ao meio-dia", agendamento)
    caso("4.3 coleta no S3 + idempotência (2026-11-09)", coleta_e_idempotencia)
    caso("4.4 falha parcial gera alerta (2026-11-15)", falha_parcial)
    caso("4.5 dia novo aparece no Athena sozinho (2026-11-30)", dia_novo_aparece)
    caso("4.6 alarme de erro com notificação", alarme)
    print("\n".join(resultados + [f"Aviso: {x}" for x in avisos]))
    sys.exit(0 if all(r.startswith("[ok]") for r in resultados) else 1)


if __name__ == "__main__":
    main()
