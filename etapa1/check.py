"""Corretor da etapa 1.

Uso (da raiz do repositório):
    python etapa1/check.py

Sobe os sites de treino numa porta livre, roda o seu etapa1/coletor.py
para três casos e compara a saída com o que os sites realmente exibiam.
"""
import collections, csv, datetime as dt, pathlib, subprocess, sys, tempfile, time

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "sites"))
import catalogo, servidor  # noqa: E402

COLUNAS = ["data_coleta", "farmacia", "ean", "nome_produto", "marca", "preco_cheio", "preco_com_desconto"]
CASOS = [
    ("farmavertice", "2026-11-09"),
    ("quintal", "2026-11-09"),
    ("farmavertice", "2026-11-23"),
]


def normalizar_preco(v):
    v = (v or "").strip()
    if not v:
        return ""
    try:
        return f"{float(v):.2f}"
    except ValueError:
        return v  # deixa como veio, para aparecer na mensagem de erro


def chave(l):
    return (l["farmacia"], l["ean"].strip(), l["nome_produto"].strip(), l["marca"].strip(),
            normalizar_preco(l["preco_cheio"]), normalizar_preco(l["preco_com_desconto"]))


def corrigir(base, loja, dia):
    titulo = f"{loja} em {dia}"
    with tempfile.TemporaryDirectory() as tmp:
        saida = pathlib.Path(tmp) / "saida.csv"
        cmd = [sys.executable, str(RAIZ / "etapa1" / "coletor.py"), "--loja", loja,
               "--base-url", f"{base}/{loja}", "--data", dia, "--saida", str(saida)]
        inicio = len(servidor.LOG)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            return False, f"[x] {titulo}: passou de 3 minutos"
        acessos = servidor.LOG[inicio:]
        if proc.returncode != 0:
            erro = (proc.stderr or proc.stdout).strip().splitlines()[-5:]
            return False, f"[x] {titulo}: o coletor terminou com erro:\n      " + "\n      ".join(erro)
        if not saida.exists():
            return False, f"[x] {titulo}: o arquivo --saida não foi criado"
        with open(saida, encoding="utf-8", newline="") as f:
            leitor = csv.DictReader(f)
            if leitor.fieldnames != COLUNAS:
                return False, f"[x] {titulo}: cabeçalho {leitor.fieldnames}; esperado {COLUNAS}"
            linhas = list(leitor)

    avisos = []
    carrinho = sum(1 for c, _ in acessos if "carrinho" in c)
    if carrinho:
        return False, f"[x] {titulo}: o coletor acessou o carrinho {carrinho} vez(es). Leia o robots.txt."
    n429 = sum(1 for _, s in acessos if s == 429)
    if n429:
        avisos.append(f"recebeu {n429} resposta(s) 429 (muitas requisições). Respeite o Crawl-delay.")

    for l in linhas:
        try:
            dt.datetime.fromisoformat(l["data_coleta"])
        except ValueError:
            return False, f"[x] {titulo}: data_coleta '{l['data_coleta']}' não está em formato ISO"

    esperado = collections.Counter(chave(l) for l in catalogo.esperado_coleta(loja, dt.date.fromisoformat(dia)))
    obtido = collections.Counter(chave(l) for l in linhas)
    if obtido != esperado:
        faltando = list((esperado - obtido).elements())[:3]
        sobrando = list((obtido - esperado).elements())[:3]
        msg = [f"[x] {titulo}: {sum(obtido.values())} linha(s); esperado {sum(esperado.values())}."]
        if faltando:
            msg.append("    Faltou, por exemplo: " + "; ".join(map(str, faltando)))
        if sobrando:
            msg.append("    Veio a mais ou diferente: " + "; ".join(map(str, sobrando)))
        if not any(s == 200 for _, s in acessos):
            msg.append("    Nenhuma página respondeu 200. O servidor estava acessível?")
        msg.append("    Dica: você enviou o header X-Data-Simulada? Os preços mudam todo dia.")
        return False, "\n".join(msg + [f"    Aviso: {a}" for a in avisos])
    return True, f"[ok] {titulo}" + "".join(f"\n    Aviso: {a}" for a in avisos)


if __name__ == "__main__":
    if not (RAIZ / "etapa1" / "coletor.py").exists():
        sys.exit("Crie etapa1/coletor.py primeiro (veja etapa1/README.md).")
    srv, base = servidor.iniciar_em_segundo_plano()
    resultados = []
    for loja, dia in CASOS:
        time.sleep(1.1)  # zera a janela do limite de requisições entre os casos
        resultados.append(corrigir(base, loja, dia))
    for _, msg in resultados:
        print(msg)
    srv.shutdown()
    sys.exit(0 if all(ok for ok, _ in resultados) else 1)
