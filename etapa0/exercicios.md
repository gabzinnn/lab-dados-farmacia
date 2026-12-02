# Etapa 0: exercícios

Cada exercício começa pela pergunta que o cliente faria. Escreva a resposta em
`solucoes/NN.sql` e rode `python check.py NN`. Cada arquivo pode ter vários comandos;
só o resultado do último é corrigido.

As tabelas de partida são `vendas_raw`, `precos_raw` e `produtos`, todas com colunas de
texto (veja o README).

---

## 01. Quanto dado nós temos?

> *"Antes de prometer qualquer análise, o que exatamente o cliente me mandou?"*

Escreva **uma consulta que devolva uma única linha** com estas colunas, nesta ordem:

| Coluna | Conteúdo |
|---|---|
| `linhas_vendas` | número de linhas de `vendas_raw` |
| `linhas_precos` | número de linhas de `precos_raw` |
| `produtos` | número de linhas de `produtos` |
| `primeira_venda` | menor valor de `data_venda` em `vendas_raw` |
| `ultima_venda` | maior valor de `data_venda` em `vendas_raw` |

**Dica:** dá para usar subconsultas dentro do `SELECT`, sem `FROM`.

---

## 02. Por que algumas vendas não acham o produto?

> *"Tentei juntar vendas com o catálogo e sumiram linhas. Onde elas foram?"*

Considere as linhas de `vendas_raw` cujo `ean` **está vazio ou não aparece** em
`produtos.ean`. Classifique cada uma num destes tipos:

- `'vazio'`: `ean` é nulo ou texto vazio
- `'menos de 13 digitos'`: `ean` tem menos de 13 caracteres (sem acento em "digitos")
- `'outro'`: qualquer outro caso

Devolva as colunas `tipo` e `linhas` (quantidade de linhas daquele tipo), **só para os
tipos que aparecem**, ordenadas por `tipo` em ordem alfabética.

**Depois de passar no corretor, responda para si mesmo:** abra as linhas do tipo
`'menos de 13 digitos'` e compare com os EANs de `produtos` que começam com `0`.
O que aconteceu com esses códigos? Em que momento do caminho até o CSV isso costuma
acontecer?

---

## 03. Uma tabela de vendas em que dá para confiar

> *"Quero um único lugar com as vendas certas, para não limpar tudo de novo em cada análise."*

Crie a view **`vendas`** a partir de `vendas_raw`, com as regras abaixo **todas juntas**:

1. **EAN:** complete com zeros à esquerda até ter 13 caracteres (`lpad`). Descarte as
   linhas com `ean` nulo ou vazio.
2. **Preço zerado:** descarte as linhas com `preco_unitario` igual a 0.
3. **Duplicatas:** algumas vendas foram importadas duas vezes (mesmo `id_venda`, linha
   idêntica). Mantenha só uma cópia de cada.
4. **Tipos e colunas**, nesta ordem:

| Coluna | Tipo |
|---|---|
| `id_venda` | `INTEGER` |
| `data_venda` | `DATE` |
| `ean` | texto com 13 caracteres |
| `quantidade` | `INTEGER` |
| `preco_unitario` | `DECIMAL(10,2)` |
| `receita` | `quantidade * preco_unitario` |

Termine o arquivo **exatamente** com este comando, que é o que o corretor confere:

```sql
SELECT count(*) AS linhas, round(sum(receita), 2) AS receita_total FROM vendas;
```

Use `CREATE OR REPLACE VIEW`, para poder rodar o arquivo mais de uma vez.

---

## 04. Como foi cada mês?

> *"Me mostra o faturamento mês a mês."*

Usando a view `vendas`, devolva uma linha por mês com as colunas:

| Coluna | Conteúdo |
|---|---|
| `mes` | texto no formato `AAAA-MM` (ex.: `2026-09`) |
| `receita` | soma de `receita` no mês, arredondada para 2 casas |
| `unidades` | soma de `quantidade` no mês |

Ordene por `mes`.

**Para pensar:** a receita de novembro caiu em relação a outubro. Outubro tem 31 dias
com venda e novembro só 29 nestes dados. Compare a **receita por dia** dos dois meses:
a queda some? Volte a esta pergunta depois do exercício 10.

---

## 05. O que mais vende?

> *"Quais produtos carregam a loja?"*

Junte `vendas` com `produtos` pelo `ean` e devolva os **5 produtos com maior receita
no período todo**, com as colunas `nome` (do catálogo) e `receita` (arredondada para
2 casas), em ordem decrescente de receita.

---

## 06. Uma tabela de preços dos concorrentes em que dá para confiar

> *"O robô de coleta erra às vezes. Quero só os preços válidos."*

Crie a view **`precos`** a partir de `precos_raw`, com as regras abaixo:

1. **EAN vazio:** descarte as linhas sem `ean` (às vezes o site não mostra o código).
2. **Coleta com falha:** descarte as linhas com `preco_cheio` ou `preco_com_desconto`
   vazios.
3. **Colunas trocadas:** em algumas linhas o preço com desconto veio **maior** que o
   cheio. Corrija: `preco_com_desconto` deve ser o **menor** dos dois valores e
   `preco_cheio`, o **maior**.
4. **Coleta repetida:** num dia, o robô rodou duas vezes. Mantenha uma linha por
   combinação idêntica.
5. **Colunas**, nesta ordem:

| Coluna | Conteúdo |
|---|---|
| `dia` | `DATE` (só a data de `data_coleta`) |
| `farmacia` | texto |
| `ean` | texto |
| `nome_produto` | texto, como veio do site |
| `preco_com_desconto` | `DECIMAL(10,2)` |
| `preco_cheio` | `DECIMAL(10,2)` |

Termine o arquivo **exatamente** com:

```sql
SELECT farmacia, count(*) AS linhas, round(sum(preco_com_desconto), 2) AS soma_desconto, round(sum(preco_cheio), 2) AS soma_cheio FROM precos GROUP BY 1 ORDER BY 1;
```

**Para pensar:** aqui o `DISTINCT` resolve a coleta repetida porque as duas execuções
pegaram exatamente os mesmos preços. Se o site tivesse mudado o preço entre uma
execução e outra, as linhas seriam diferentes. Que regra você usaria nesse caso?

---

## 07. Por que não juntar pelo nome?

> *"É mais fácil casar os produtos pelo nome, não é?"*

Liste os EANs que aparecem em `precos` mas **não existem** em `produtos`. Devolva as
colunas `ean` e `exemplo_nome` (o **menor** `nome_produto` em ordem alfabética para
aquele EAN, com `min`), ordenadas por `ean`.

**Depois de passar no corretor:** procure em `precos` os nomes que começam com
`Dipirona` e compare com o catálogo. Se você juntasse pelo nome com
`ILIKE 'Dipirona%500mg%'`, o que aconteceria com o preço comparado?

---

## 08. Estou mais caro?

> *"Na coleta mais recente, em quais produtos alguém vende mais barato que eu, e por quanto?"*

Definições:

- **Preço da Aurora** de um produto: o **maior** `preco_unitario` em `vendas` a partir de
  `2026-11-01`. O maior porque alguns clientes usam cupom de 10%; o maior é o preço de
  tabela.
- **Menor preço do concorrente**: o menor `preco_com_desconto` entre as duas
  farmácias, **só no dia mais recente** de `precos`.

Devolva só os produtos em que o preço da Aurora é **maior** que o do concorrente, com:

| Coluna | Conteúdo |
|---|---|
| `nome` | nome do catálogo |
| `preco_aurora` | |
| `menor_concorrente` | |
| `diferenca_pct` | $100 \cdot \left(\dfrac{\text{preco\_aurora}}{\text{menor\_concorrente}} - 1\right)$, arredondado para **1** casa |

Ordene por `diferenca_pct` decrescente e, em caso de empate, por `nome`.

**Dica:** monte duas CTEs (`WITH meu AS (...), conc AS (...)`) e junte as duas pelo `ean`.

---

## 09. Alguém mexeu no preço?

> *"Algum concorrente mudou muito o preço de algum produto nesses três meses?"*

Para cada par (farmácia, produto) em `precos`, compare o `preco_com_desconto` da
**primeira** coleta com o da **última** coleta daquele par. Devolva os pares em que

$$\left|\frac{\text{ultimo}}{\text{primeiro}} - 1\right| \ge 0{,}10$$

com as colunas `farmacia`, `nome` (do catálogo), `primeiro`, `ultimo` e
`variacao_pct` = $100 \cdot (\text{ultimo}/\text{primeiro} - 1)$, arredondada para
**1** casa. Ordene por `farmacia` e depois por `nome`.

**Dica:** funções de janela (`first_value`, `last_value` com
`PARTITION BY farmacia, ean ORDER BY dia`). Cuidado com o quadro padrão da janela no
`last_value`.

---

## 10. Algum produto parou de vender?

> *"Tem produto em que as vendas despencaram?"*

Para cada produto, calcule:

- `media_set_out`: média das unidades vendidas por mês em setembro e outubro (some as
  unidades de cada mês e tire a média dos dois totais), arredondada para **1** casa
- `unidades_nov`: total de unidades vendidas em novembro

Devolva os produtos em que `unidades_nov` é **menor que 70%** de `media_set_out` (nas contas,
use a média sem arredondar; arredonde só a coluna exibida), com as colunas `nome`, `media_set_out`,
`unidades_nov` e `variacao_pct` = $100 \cdot (\text{unidades\_nov}/\text{media\_set\_out} - 1)$,
arredondada para **1** casa. Ordene por `variacao_pct` crescente.

---

## 11. Desafio: juntar as pistas

> *"Me dá um motivo provável para a queda."*

Devolva os produtos que, **ao mesmo tempo**:

1. caíram mais de 30% nas vendas, pelo critério do exercício 10; e
2. no dia mais recente de `precos`, têm **alguma** farmácia vendendo mais de 10% mais
   barato que a Farmácia Aurora, ou seja, $\text{preco\_aurora} > 1{,}10 \cdot \text{preco\_concorrente}$
   (preço da Aurora definido como no exercício 08).

Uma linha por par (produto, farmácia) que atende às duas condições, com as colunas
`nome`, `farmacia`, `preco_aurora`, `preco_concorrente` e `diferenca_pct`
(mesma fórmula do 08, com 1 casa), ordenadas por `diferenca_pct` decrescente.

**Depois de passar:** escreva em duas frases o que você diria ao dono da farmácia.
É esse tipo de frase que o cliente compra; o pipeline das etapas seguintes só serve
para gerar essa resposta sozinho, a cada dois dias.
