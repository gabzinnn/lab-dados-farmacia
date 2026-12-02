# Kit da etapa 0: "Estou mais caro que o concorrente?"

Dados fictícios de uma rede de farmácias (a "Farmácia Aurora") e de dois concorrentes
(FarmaVértice e Drogaria Quintal), de 01/09/2026 a 29/11/2026. Os dados têm
problemas de propósito, como os que aparecem num projeto real.

## Arquivos

```
dados/
  produtos.csv              catálogo da Farmácia Aurora (20 produtos)
  vendas_aurora.csv      cada linha é uma venda no caixa
  precos_concorrentes.csv   preços coletados dos sites, dia sim, dia não, ao meio-dia
solucoes/01.sql ... 11.sql  suas respostas (um arquivo por exercício)
exercicios.md               os enunciados
setup.sql                   cria as tabelas cruas para você explorar
check.py                    o corretor
.gabarito/                  respostas esperadas (não abra; estão codificadas de propósito)
```

## Preparar

Para explorar os dados com SQL, instale o
[DuckDB CLI](https://duckdb.org/docs/installation/) e, **de dentro desta pasta**:

```bash
duckdb -init setup.sql
```

Isso cria três tabelas, com **todas as colunas como texto**:

| Tabela | Colunas |
|---|---|
| `vendas_raw` | `id_venda, data_venda, ean, nome_produto, quantidade, preco_unitario` |
| `precos_raw` | `data_coleta, farmacia, ean, nome_produto, marca, preco_cheio, preco_com_desconto` |
| `produtos` | `ean, nome, marca, categoria` |

Tudo vem como texto porque é assim que um CSV costuma chegar num data lake: transformar
tipos faz parte do trabalho. O SQL do DuckDB é muito parecido com o do Athena, então o
que você escrever aqui vai servir quase igual na etapa 3.

## Corrigir

```bash
python etapa0/check.py 04     # um exercício (da raiz do repositório)
python etapa0/check.py        # todos
```

O corretor compara o resultado do **último comando** de cada arquivo com o gabarito:
mesmas colunas, na mesma ordem, mesmas linhas e mesma ordenação, com tolerância de 0,01
nos números. Os nomes das colunas precisam ser exatamente os pedidos.

Os exercícios 03 e 06 criam as views `vendas` e `precos`, que os seguintes usam.
O corretor roda esses dois arquivos antes dos exercícios que vêm depois deles.
