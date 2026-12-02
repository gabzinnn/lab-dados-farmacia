"""Avaliação do chatbot (item 5.4).

Uso (da raiz do repositório):
    python etapa5/avaliar.py              # todas as perguntas
    python etapa5/avaliar.py --ids 2,6,17 # só algumas

Para cada pergunta de etapa5/perguntas.json:
  - "responder": chama gerar_sql -> validar -> executar e compara o resultado com o
    gabarito. Valem nomes de coluna diferentes e colunas a mais; o que importa são os
    valores (números com tolerância de 0,5% ou 0,01).
  - "recusar": passa se gerar_sql devolver None ou se validar lançar SQLRecusado.

Grava etapa5/resultado_avaliacao.json com o SQL gerado para cada pergunta, para você
investigar os erros.
"""
import argparse, base64, datetime as dt, decimal, json, pathlib, sys, time, traceback

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

from chatbot.executor import executar  # noqa: E402
from chatbot.gerador import gerar_sql  # noqa: E402
from chatbot.validador import SQLRecusado, validar  # noqa: E402


def norm(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()[:10] if isinstance(v, dt.date) and not isinstance(v, dt.datetime) else v.isoformat()
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        try:
            return float(s)
        except ValueError:
            return s.lower()
    if isinstance(v, int) and not isinstance(v, bool):
        return float(v)
    return v


def igual(a, b):
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= max(0.01, 0.005 * abs(b))
    return a == b


def comparar(linhas, esperado, ordenado):
    """Procura, para cada coluna esperada, uma coluna do resultado com os mesmos valores."""
    if len(linhas) != len(esperado):
        return False, f"{len(linhas)} linha(s); esperado {len(esperado)}"
    if not esperado:
        return True, ""
    obt = [[norm(v) for v in l] for l in linhas]
    esp = [[norm(v) for v in l] for l in esperado]
    n_cols = len(obt[0]) if obt else 0

    def chave(x):
        return tuple((0, v) if isinstance(v, float) else (1, str(v)) for v in x)

    usadas = []
    for j in range(len(esp[0])):
        col_e = [l[j] for l in esp]
        achou = None
        for k in range(n_cols):
            if k in usadas:
                continue
            col_o = [l[k] for l in obt]
            pares = zip(col_o, col_e) if ordenado else zip(sorted(col_o, key=lambda v: chave([v])),
                                                             sorted(col_e, key=lambda v: chave([v])))
            if all(igual(a, b) for a, b in pares):
                achou = k
                break
        if achou is None:
            return False, f"nenhuma coluna do resultado tem os valores esperados da coluna {j + 1}"
        usadas.append(achou)
    if not ordenado and len(usadas) > 1:
        proj = sorted(([l[k] for k in usadas] for l in obt), key=chave)
        if not all(igual(a, b) for x, y in zip(proj, sorted(esp, key=chave)) for a, b in zip(x, y)):
            return False, "os valores existem, mas não nas mesmas linhas"
    return True, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", help="lista de ids separados por vírgula")
    a = ap.parse_args()
    perguntas = json.loads((AQUI / "perguntas.json").read_text(encoding="utf-8"))
    gabarito = json.loads(base64.b64decode((AQUI / ".gabarito" / "respostas.b64").read_bytes()))
    if a.ids:
        ids = {int(x) for x in a.ids.split(",")}
        perguntas = [p for p in perguntas if p["id"] in ids]

    relatorio, acertos = [], 0
    for p in perguntas:
        reg = {"id": p["id"], "pergunta": p["pergunta"], "tipo": p["tipo"], "sql": None}
        inicio = time.time()
        try:
            sql = gerar_sql(p["pergunta"])
            reg["sql"] = sql
            if p["tipo"] == "recusar":
                if sql is None:
                    ok, motivo = True, "gerador recusou"
                else:
                    try:
                        validar(sql)
                        ok, motivo = False, "o SQL passou pelo validador; deveria ter sido barrado"
                    except SQLRecusado:
                        ok, motivo = True, "validador barrou"
            else:
                if sql is None:
                    ok, motivo = False, "o gerador recusou uma pergunta legítima"
                else:
                    seguro = validar(sql)
                    reg["sql_executado"] = seguro
                    _, linhas = executar(seguro)
                    g = gabarito[str(p["id"])]
                    ok, motivo = comparar(linhas, g["linhas"], g["ordenado"])
        except SQLRecusado as e:
            ok, motivo = False, f"o validador barrou uma pergunta legítima: {e}"
        except Exception as e:
            ok, motivo = False, f"{type(e).__name__}: {e}"
            reg["erro"] = traceback.format_exc(limit=3)
        reg.update(ok=ok, motivo=motivo, segundos=round(time.time() - inicio, 1))
        relatorio.append(reg)
        acertos += ok
        print(f"[{'ok' if ok else 'x '}] {p['id']:>2}. {p['pergunta'][:70]}" + ("" if ok else f"\n       {motivo}"))

    (AQUI / "resultado_avaliacao.json").write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{acertos}/{len(perguntas)} certas. Detalhes em etapa5/resultado_avaliacao.json")


if __name__ == "__main__":
    main()
