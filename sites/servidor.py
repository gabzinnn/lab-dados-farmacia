"""Sites falsos da FarmaVértice e da Drogaria Quintal.

Rodar localmente:
    python sites/servidor.py              # http://localhost:8000
    python sites/servidor.py --porta 9000

Os dois sites ficam no mesmo servidor:
    http://localhost:8000/farmavertice/   (HTML tradicional)
    http://localhost:8000/quintal/        (página que carrega os produtos por JavaScript)

Viajar no tempo: envie o header  X-Data-Simulada: 2026-11-09
Sem esse header, o site usa a data de hoje no horário de Brasília.

Este mesmo arquivo roda como AWS Lambda com Function URL (etapa 4): use
servidor.lambda_handler como handler.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

try:
    from . import catalogo  # quando importado como pacote
except ImportError:  # quando rodado como script ou na Lambda
    import catalogo

BRT = dt.timezone(dt.timedelta(hours=-3))
POR_PAGINA_VERTICE = 8
MAX_POR_PAGINA_QUINTAL = 10
LIMITE_REQ_POR_SEG = 20

# Registro de acessos (os corretores usam para conferir boas maneiras do coletor)
LOG: list[tuple[str, int]] = []
_trava = threading.Lock()
_janela: list[float] = []


def _hoje() -> dt.date:
    return dt.datetime.now(BRT).date()


def _brl(valor: float) -> str:
    inteiro, centavos = f"{valor:,.2f}".split(".")
    return f"R$ {inteiro.replace(',', '.')},{centavos}"


def _excesso_de_requisicoes() -> bool:
    agora = time.monotonic()
    with _trava:
        while _janela and agora - _janela[0] > 1.0:
            _janela.pop(0)
        _janela.append(agora)
        return len(_janela) > LIMITE_REQ_POR_SEG


def _pagina_html(titulo: str, corpo: str) -> bytes:
    return (f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>"
            f"<title>{html.escape(titulo)}</title></head><body>{corpo}</body></html>").encode()


# ---------------------------------------------------------------- FarmaVértice
def _vertice(caminho: str, q: dict, dia: dt.date):
    v2 = dia >= catalogo.NOVO_LAYOUT_VERTICE
    c_por, c_de = ("valor-atual", "valor-anterior") if v2 else ("preco-por", "preco-de")
    rotulo_ean = "Cód. de barras" if v2 else "EAN"
    itens = catalogo.ofertas("farmavertice", dia)

    def bloco_preco(o):
        if not o["disponivel"]:
            return "<span class='indisponivel'>Esgotado</span>"
        s = ""
        if o["preco_de"]:
            s += f"<span class='{c_de}'>de {_brl(o['preco_de'])}</span> "
        return s + f"<span class='{c_por}'>{_brl(o['preco_por'])}</span>"

    if caminho in ("", "/"):
        corpo = ("<h1>FarmaVértice</h1><p>Sua farmácia de confiança.</p>"
                 "<a href='/farmavertice/produtos?pagina=1'>Ver todos os produtos</a>")
        return 200, "text/html; charset=utf-8", _pagina_html("FarmaVértice", corpo)

    if caminho == "/robots.txt":
        txt = "User-agent: *\nDisallow: /farmavertice/carrinho\nCrawl-delay: 0.1\n"
        return 200, "text/plain; charset=utf-8", txt.encode()

    if caminho == "/produtos":
        try:
            pagina = int(q.get("pagina", ["1"])[0])
        except ValueError:
            return 400, "text/plain", b"pagina invalida"
        total = (len(itens) + POR_PAGINA_VERTICE - 1) // POR_PAGINA_VERTICE
        if pagina < 1 or pagina > total:
            return 404, "text/html; charset=utf-8", _pagina_html("Não encontrado", "<p>Página não existe</p>")
        fatia = itens[(pagina - 1) * POR_PAGINA_VERTICE: pagina * POR_PAGINA_VERTICE]
        cards = "".join(
            f"<div class='produto'><a class='nome' href='/farmavertice/p/{catalogo.slug(o['nome'])}'>"
            f"{html.escape(o['nome'])}</a> {bloco_preco(o)} "
            f"<a class='comprar' href='/farmavertice/carrinho/adicionar?p={catalogo.slug(o['nome'])}'>"
            f"Adicionar ao carrinho</a></div>"
            for o in fatia)
        nav = f"<span class='pagina-atual'>Página {pagina} de {total}</span> "
        if pagina > 1:
            nav += f"<a class='anterior' href='/farmavertice/produtos?pagina={pagina - 1}'>Anterior</a> "
        if pagina < total:
            nav += f"<a class='proxima' href='/farmavertice/produtos?pagina={pagina + 1}'>Próxima</a>"
        corpo = f"<h1>Produtos</h1><div class='lista'>{cards}</div><nav>{nav}</nav>"
        return 200, "text/html; charset=utf-8", _pagina_html("Produtos - FarmaVértice", corpo)

    if caminho.startswith("/p/"):
        alvo = caminho[3:]
        for o in itens:
            if catalogo.slug(o["nome"]) == alvo:
                corpo = (f"<h1 class='titulo'>{html.escape(o['nome'])}</h1>"
                         f"<div class='precos'>{bloco_preco(o)}</div>"
                         f"<dl class='ficha'><dt>{rotulo_ean}</dt><dd>{o['ean'] or ''}</dd>"
                         f"<dt>Marca</dt><dd>{html.escape(o['marca'])}</dd></dl>")
                return 200, "text/html; charset=utf-8", _pagina_html(o["nome"], corpo)
        return 404, "text/html; charset=utf-8", _pagina_html("Não encontrado", "<p>Produto não existe</p>")

    if caminho.startswith("/carrinho"):
        return 200, "text/html; charset=utf-8", _pagina_html("Carrinho", "<p>Item adicionado.</p>")

    return 404, "text/plain", b"nao encontrado"


# ------------------------------------------------------------ Drogaria Quintal
_APP_JS = """// Carrega os produtos da API e desenha a vitrine
async function carregar(pagina) {
  const r = await fetch(`/quintal/api/v1/produtos?pagina=${pagina}&por_pagina=10`);
  const dados = await r.json();
  const vitrine = document.getElementById('vitrine');
  for (const item of dados.itens) {
    const div = document.createElement('div');
    div.className = 'card';
    const preco = item.preco.venda === null ? 'Indisponível'
      : 'R$ ' + (item.preco.venda / 100).toFixed(2).replace('.', ',');
    div.textContent = `${item.descricao} - ${preco}`;
    vitrine.appendChild(div);
  }
  if (dados.pagina < dados.total_paginas) carregar(dados.pagina + 1);
}
carregar(1);
"""


def _quintal(caminho: str, q: dict, dia: dt.date):
    if caminho in ("", "/"):
        corpo = ("<h1>Drogaria Quintal</h1><div id='vitrine'>Carregando...</div>"
                 "<script src='/quintal/static/app.js'></script>")
        return 200, "text/html; charset=utf-8", _pagina_html("Drogaria Quintal", corpo)
    if caminho == "/robots.txt":
        return 200, "text/plain; charset=utf-8", b"User-agent: *\nDisallow: /quintal/api/v1/carrinho\n"
    if caminho == "/static/app.js":
        return 200, "application/javascript; charset=utf-8", _APP_JS.encode()
    if caminho == "/api/v1/produtos":
        if dia in catalogo.PANE_QUINTAL:
            return 503, "application/json", json.dumps({"erro": "servico indisponivel"}).encode()
        try:
            pagina = int(q.get("pagina", ["1"])[0])
            por_pagina = int(q.get("por_pagina", ["10"])[0])
        except ValueError:
            return 400, "application/json", b'{"erro": "parametro invalido"}'
        if not 1 <= por_pagina <= MAX_POR_PAGINA_QUINTAL:
            return 400, "application/json", json.dumps(
                {"erro": f"por_pagina deve estar entre 1 e {MAX_POR_PAGINA_QUINTAL}"}).encode()
        itens = catalogo.ofertas("quintal", dia)
        total = (len(itens) + por_pagina - 1) // por_pagina
        if pagina < 1 or pagina > total:
            return 404, "application/json", b'{"erro": "pagina inexistente"}'
        saida = []
        for i, o in enumerate(itens[(pagina - 1) * por_pagina: pagina * por_pagina]):
            venda = None if o["preco_por"] is None else round(o["preco_por"] * 100)
            lista = None if venda is None else round((o["preco_de"] or o["preco_por"]) * 100)
            saida.append({
                "id": 1000 + catalogo.PRODUTOS.index(next(p for p in catalogo.PRODUTOS
                                                         if catalogo.nome_na_loja(p[1], "quintal") == o["nome"])),
                "gtin": o["ean"],
                "descricao": o["nome"],
                "marca": o["marca"],
                "preco": {"lista": lista, "venda": venda},
                "estoque": o["disponivel"],
            })
        corpo = {"pagina": pagina, "total_paginas": total, "itens": saida}
        return 200, "application/json; charset=utf-8", json.dumps(corpo, ensure_ascii=False).encode()
    if caminho.startswith("/api/v1/carrinho"):
        return 200, "application/json", b'{"ok": true}'
    return 404, "application/json", b'{"erro": "nao encontrado"}'


# -------------------------------------------------------------------- roteador
def responder(caminho_completo: str, headers: dict) -> tuple[int, str, bytes]:
    partes = urlsplit(caminho_completo)
    caminho, q = partes.path, parse_qs(partes.query)
    h = {k.lower(): v for k, v in headers.items()}
    LOG.append((caminho, 0))

    if _excesso_de_requisicoes():
        LOG[-1] = (caminho, 429)
        return 429, "text/plain", b"muitas requisicoes; espere um pouco"

    try:
        dia = dt.date.fromisoformat(h["x-data-simulada"]) if "x-data-simulada" in h else _hoje()
    except ValueError:
        return 400, "text/plain", b"X-Data-Simulada deve ser AAAA-MM-DD"

    if caminho in ("", "/"):
        corpo = ("<h1>Sites de treino</h1><ul><li><a href='/farmavertice/'>FarmaVértice</a></li>"
                 "<li><a href='/quintal/'>Drogaria Quintal</a></li></ul>")
        resultado = (200, "text/html; charset=utf-8", _pagina_html("Sites de treino", corpo))
    elif caminho.startswith("/farmavertice"):
        resultado = _vertice(caminho[len("/farmavertice"):], q, dia)
    elif caminho.startswith("/quintal"):
        resultado = _quintal(caminho[len("/quintal"):], q, dia)
    else:
        resultado = (404, "text/plain", b"nao encontrado")
    LOG[-1] = (caminho, resultado[0])
    return resultado


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status, tipo, corpo = responder(self.path, dict(self.headers))
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        if status == 429:
            self.send_header("Retry-After", "1")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *args):  # silencioso
        pass


def iniciar_em_segundo_plano(porta: int = 0) -> tuple[ThreadingHTTPServer, str]:
    """Usado pelos corretores: sobe o servidor numa thread e devolve a URL base."""
    srv = ThreadingHTTPServer(("127.0.0.1", porta), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def lambda_handler(event, context):
    """Adaptador para Lambda Function URL (payload 2.0)."""
    caminho = event.get("rawPath", "/")
    if event.get("rawQueryString"):
        caminho += "?" + event["rawQueryString"]
    status, tipo, corpo = responder(caminho, event.get("headers") or {})
    return {"statusCode": status, "headers": {"Content-Type": tipo},
            "body": corpo.decode("utf-8"), "isBase64Encoded": False}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--porta", type=int, default=8000)
    porta = ap.parse_args().porta
    print(f"Sites de treino em http://localhost:{porta}/  (Ctrl+C para parar)")
    ThreadingHTTPServer(("127.0.0.1", porta), _Handler).serve_forever()
