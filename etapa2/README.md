# Etapa 2: um data lake no seu computador

> *"Coletar uma vez é fácil. Quero o histórico organizado, confiável e que não quebre quando alguém rodar duas vezes."*

Aqui você junta o coletor da etapa 1 com as regras de limpeza da etapa 0 num
**pipeline**: um programa que, para um dia, coleta, guarda o bruto, gera a versão
tratada e escreve um relatório de qualidade.

Tudo roda localmente, em pastas e arquivos Parquet, **com a mesma estrutura que vai
para o S3 na etapa 3**. Se funcionar aqui, a ida para a AWS vira só "trocar a pasta
pelo bucket".

## Estrutura do lake

```
lake/
  raw/
    vendas/vendas.csv                        cópia exata da origem
    produtos/produtos.csv                    cópia exata da origem
    precos/dia=2026-11-09/farmavertice.csv   o CSV do coletor, como saiu
    precos/dia=2026-11-09/quintal.csv
  clean/
    vendas/mes=2026-09/vendas.parquet
    vendas/mes=2026-10/vendas.parquet
    vendas/mes=2026-11/vendas.parquet
    produtos/produtos.parquet
    precos/dia=2026-11-09/precos.parquet     as duas lojas juntas
  qualidade/
    precos/dia=2026-11-09/relatorio.json
```

Os nomes `dia=...` e `mes=...` são **partições no formato Hive**: o valor da coluna
fica no nome da pasta, **não** dentro do arquivo. Se esse ponto não estiver claro, revise as
seções 5, 8 e 9 de [docs/CONCEITOS.md](../docs/CONCEITOS.md).

## 2.1 Cadastros: vendas e produtos

```bash
python etapa2/pipeline.py cadastros --origem etapa0/dados --lake lake
```

- Copia `vendas_aurora.csv` para `raw/vendas/vendas.csv` e `produtos.csv` para
  `raw/produtos/produtos.csv`, sem alterar nada.
- Gera `clean/vendas/mes=AAAA-MM/vendas.parquet` com as **mesmas regras da view
  `vendas` do exercício 03 da etapa 0**, separado por mês da venda. Colunas, nesta ordem:
  `id_venda` (inteiro), `data_venda` (data), `ean` (texto), `quantidade` (inteiro),
  `preco_unitario` (decimal com 2 casas), `receita` (decimal com 2 casas).
- Gera `clean/produtos/produtos.parquet` com `ean`, `nome`, `marca`, `categoria`, todos texto.

## 2.2 Preços de um dia

```bash
python etapa2/pipeline.py precos --data 2026-11-09 --base-url http://localhost:8000 --lake lake
```

`--base-url` é a raiz do servidor; o pipeline coleta as duas lojas
(`{base-url}/farmavertice` e `{base-url}/quintal`) usando a sua função `coletar()`.

1. **raw:** grava o CSV de cada loja em `raw/precos/dia=D/<loja>.csv`, no formato da etapa 1.
2. **clean:** junta as duas lojas em `clean/precos/dia=D/precos.parquet`, com as regras
   da view `precos` do exercício 06 da etapa 0 (sem EAN ou sem preço sai; preço com
   desconto é o menor dos dois, cheio é o maior; sem duplicatas). Colunas, nesta ordem:
   `farmacia`, `ean`, `nome_produto`, `marca` (texto), `preco_com_desconto`,
   `preco_cheio` (decimal com 2 casas). Sem coluna de data: ela está no nome da pasta.
3. **qualidade:** grava `qualidade/precos/dia=D/relatorio.json`:

```json
{
  "dia": "2026-11-09",
  "lojas": {
    "farmavertice": {"status": "ok", "linhas_coletadas": 0, "sem_ean": 0, "sem_preco": 0, "linhas_validas": 0},
    "quintal":      {"status": "ok", "linhas_coletadas": 0, "sem_ean": 0, "sem_preco": 0, "linhas_validas": 0}
  },
  "alerta": false,
  "motivos": []
}
```

(Os zeros são só para mostrar o formato.)

| Campo | Significado |
|---|---|
| `status` | `"ok"` ou `"falha"` (a coleta daquela loja deu erro) |
| `linhas_coletadas` | linhas que o coletor devolveu |
| `sem_ean` | dessas, quantas vieram sem EAN |
| `sem_preco` | dessas, quantas vieram sem preço |
| `linhas_validas` | quantas têm EAN **e** preço |
| `alerta` | `true` se alguma loja falhou **ou** se, em alguma loja, mais de 30% das linhas coletadas vieram sem preço |
| `motivos` | lista de textos explicando cada alerta; vazia se não houver alerta |

Numa loja com `"falha"`, os quatro contadores são 0.

## 2.3 Quando algo dá errado

Num dos dias de novembro, a API da Drogaria Quintal ficou fora do ar o dia inteiro.
O pipeline precisa:

- **não** quebrar: grava o que conseguiu da outra loja e termina com código de saída 0;
- **não** criar `raw/precos/dia=D/quintal.csv` para a loja que falhou;
- registrar a falha no relatório, com `alerta: true`.

Se **as duas** lojas falharem, não crie a partição `clean` daquele dia e termine com
código de saída 1.

Lembra da pergunta do fim da etapa 1, sobre perceber sozinho que o site mudou? Pense
em qual campo do relatório teria disparado.

## 2.4 Rodar duas vezes não pode estragar nada

Rodar `precos` de novo para o mesmo dia deve deixar o lake **exatamente** com os
mesmos arquivos e o mesmo conteúdo tratado. Nada de arquivos acumulando, nada de
linhas duplicadas. O mesmo vale para `cadastros`.

## 2.5 Backfill de novembro

Com o pipeline passando no corretor, preencha o lake `lake/` (na raiz do repositório)
com os cadastros e com **um dia sim, um dia não**, de 2026-11-01 a 2026-11-29 (15 dias).
Como fazer isso é com você: um script, um laço no terminal, um parâmetro novo.

Esse lake é a matéria-prima da etapa 3. A pasta `lake/` está no `.gitignore`.

## Corrigir

```bash
python etapa2/check.py                  # 2.1 a 2.4, num lake temporário
python etapa2/check.py --backfill lake  # também confere o seu lake/ completo (2.5)
```

## Bibliotecas sugeridas

`duckdb` resolve leitura de CSV, as transformações em SQL e a escrita em Parquet
(`COPY ... TO ... (FORMAT parquet)`). `pyarrow` ou `pandas` também servem.
