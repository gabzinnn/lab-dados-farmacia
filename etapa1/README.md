# Etapa 1: coletar os preços dos concorrentes

> *"Toda semana alguém da equipe abre o site dos concorrentes e copia os preços numa planilha. Dá para um robô fazer isso?"*

Na etapa 0 os preços já vinham num CSV. Aqui você escreve o robô que gera esse CSV.

Em vez de sites reais, você usa dois **sites de treino** que rodam no seu computador.
Eles imitam o que se encontra de verdade: paginação, preços em formatos diferentes,
produtos esgotados, códigos ausentes, um limite de requisições e uma mudança de
layout sem aviso.

## Subir os sites

```bash
python sites/servidor.py        # deixe rodando num terminal
```

Abra http://localhost:8000 no navegador.

| Site | Endereço | Como mostra os produtos |
|---|---|---|
| FarmaVértice | `/farmavertice/` | HTML montado no servidor |
| Drogaria Quintal | `/quintal/` | Uma página quase vazia que busca os dados por JavaScript |

**Viagem no tempo:** os preços mudam todo dia. Para ver o site como estava num dia
específico, envie o header HTTP `X-Data-Simulada: AAAA-MM-DD` em **todas** as
requisições. Sem ele, o site mostra o dia de hoje.

## 1.0 Explorar antes de programar (não vale nota, mas faça)

Use o navegador e as ferramentas de desenvolvedor (F12, abas *Elements* e *Network*).
Responda num arquivo `etapa1/NOTAS.md`:

1. O que o `robots.txt` de cada site pede?
2. Na FarmaVértice: como se chega a todos os produtos? Onde está o EAN?
3. Na Drogaria Quintal: de onde vêm os dados que aparecem na tela? Em que formato
   estão os preços?
4. Como cada site mostra um produto esgotado? E um produto com desconto?
5. O que acontece se você fizer muitas requisições seguidas, muito rápido?

## 1.1 a 1.3 O coletor

Escreva `etapa1/coletor.py`, que funcione para as duas lojas.

### Contrato de linha de comando

```bash
python etapa1/coletor.py --loja LOJA --base-url URL --data AAAA-MM-DD --saida ARQUIVO.csv
```

- `--loja`: `farmavertice` ou `quintal`
- `--base-url`: endereço do site da loja, por exemplo `http://localhost:8000/farmavertice`
- `--data`: o dia a coletar (vai no header `X-Data-Simulada`)
- `--saida`: o CSV a gravar

### Contrato da função

O mesmo arquivo precisa ter uma função que a etapa 2 vai importar:

```python
coletar(loja: str, base_url: str, data: str) -> list[dict]
```

Ela devolve uma lista de dicionários com as colunas abaixo, exceto `data_coleta`.

### O CSV

Uma linha por produto exibido no site, com exatamente estas colunas, nesta ordem
(é o mesmo formato do `precos_concorrentes.csv` da etapa 0):

| Coluna | Regra |
|---|---|
| `data_coleta` | Data e hora da coleta, em ISO 8601 (ex.: `2026-12-02 14:03:51`) |
| `farmacia` | `FarmaVértice` ou `Drogaria Quintal`, exatamente assim |
| `ean` | O código de barras como o site mostra. Texto vazio se o site não mostrar |
| `nome_produto` | O nome como aparece no site, sem espaços nas pontas |
| `marca` | A marca como aparece no site |
| `preco_cheio` | O preço "de" (antes do desconto). Se não houver desconto, o mesmo valor do preço atual |
| `preco_com_desconto` | O preço que o cliente paga agora |

Preços com ponto decimal e duas casas (`1234.50`). Se o produto estiver esgotado, os
dois preços ficam vazios.

### Boas maneiras (o corretor confere)

- Não acesse nada que o `robots.txt` proíbe.
- Não sobrecarregue o site. Se receber `429`, espere e tente de novo.
- Use timeout nas requisições.

## Corrigir

```bash
python etapa1/check.py
```

O corretor sobe os sites sozinho (não precisa deixar o servidor rodando) e testa três
casos:

1. FarmaVértice em 2026-11-09
2. Drogaria Quintal em 2026-11-09
3. FarmaVértice numa data mais recente

Se os dois primeiros passarem e o terceiro não, não é bug do corretor: abra o site
naquela data e descubra o que mudou. Pense também em como você teria percebido isso
se ninguém tivesse avisado. Essa pergunta volta na etapa 2.

## Bibliotecas sugeridas

`requests` para HTTP e `beautifulsoup4` para HTML. Não precisa de navegador
automatizado (Selenium, Playwright): descubra por quê na pergunta 3 do item 1.0.
