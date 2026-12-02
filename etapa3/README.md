# Etapa 3: o lake na AWS (S3 + Glue + Athena)

> *"Os dados estão no meu notebook. Quero que fiquem num lugar seguro e que dê para consultar sem servidor ligado."*

Você vai subir o lake da etapa 2 para o S3, descrevê-lo no Glue Data Catalog e
consultá-lo com SQL no Athena. Não há código Python novo para escrever, só
infraestrutura e SQL. É aqui que os conceitos de raw/clean, esquema na leitura e
partição viram coisa concreta.

**Pré-requisito:** o lake completo da etapa 2, com o item 2.5 passando no corretor.

## Antes de tudo: custo e segurança

Faça isto **antes** de criar qualquer recurso:

1. **Alerta de orçamento:** em *Billing → Budgets*, crie um orçamento mensal de US$ 5
   com alerta por e-mail.
2. **Usuário IAM:** não use a conta root. Crie um usuário para o laboratório e configure
   a AWS CLI com ele (`aws configure`).
3. **Região:** escolha uma e use sempre a mesma em todas as etapas. `us-east-1` é a mais
   simples para a etapa 5 (Bedrock).

O volume deste laboratório é minúsculo; o custo esperado das etapas 3 e 4 juntas é de
centavos. O alerta existe para o caso de algo ficar ligado por engano.

## 3.1 Subir o lake para o S3

Crie um bucket (o nome precisa ser único no mundo) e copie a pasta `lake/` inteira,
**mantendo a mesma estrutura de pastas a partir da raiz do bucket**:

```
s3://SEU-BUCKET/raw/precos/dia=2026-11-01/farmavertice.csv
s3://SEU-BUCKET/clean/precos/dia=2026-11-01/precos.parquet
...
```

Bloqueie o acesso público ao bucket (é o padrão; não desligue).

## 3.2 Descrever os dados no Glue Data Catalog

Crie o banco `lab_farmacia` e estas tabelas. Você pode usar o console do Glue, mas
recomendo escrever o `CREATE EXTERNAL TABLE` no editor do Athena: é o jeito que se
versiona em projetos reais. Guarde os comandos que você usou em `etapa3/ddl/`.

| Tabela | Aponta para | Formato | Partição |
|---|---|---|---|
| `precos_raw` | `s3://SEU-BUCKET/raw/precos/` | CSV com cabeçalho, **todas as colunas como `string`** | `dia` (string) |
| `precos` | `s3://SEU-BUCKET/clean/precos/` | Parquet | `dia` (string) |
| `vendas` | `s3://SEU-BUCKET/clean/vendas/` | Parquet | `mes` (string) |
| `produtos` | `s3://SEU-BUCKET/clean/produtos/` | Parquet | nenhuma |

As colunas de cada tabela são as que você gravou na etapa 2. A coluna de partição
**não** entra na lista de colunas comuns (ela vem do nome da pasta).

Depois de criar uma tabela particionada, ela ainda não "vê" as pastas que já existem.
Descubra como registrar as partições e confirme com um `SELECT` que os dados aparecem.

## 3.3 Workgroup com limite de custo

Crie o workgroup `lab-farmacia` no Athena com:

- um local de resultados no S3 (por exemplo `s3://SEU-BUCKET/athena-resultados/`);
- um **limite de dados lidos por consulta** de no máximo 1 GB. Assim, uma consulta errada
  é cancelada antes de custar caro.

Rode todas as consultas deste laboratório nesse workgroup.

## 3.4 Consultas no Athena

Escreva cada consulta num arquivo em `etapa3/sql/` (um comando por arquivo, sem `;` no
final). O verificador roda o arquivo no Athena e compara o resultado. Os nomes das
colunas precisam ser exatamente os pedidos.

### a.sql: o lake está completo?

> *"Quantos preços eu tenho por dia e por farmácia?"*

Para cada dia de coleta **até 2026-11-29** e cada farmácia, a quantidade de linhas na
tabela `precos`. Colunas: `dia`, `farmacia`, `linhas`. Ordene por `dia` e depois por
`farmacia`.

### b.sql: estou mais caro?

> *"No dia 29 de novembro, em quais produtos algum concorrente estava mais barato que eu, e por quanto?"*

- **Preço da Aurora:** o maior `preco_unitario` nas vendas do mês `2026-11`.
- **Menor preço do concorrente:** o menor `preco_com_desconto` entre as farmácias no dia
  `2026-11-29`.

Só os produtos em que o preço da Aurora é **maior**. Colunas: `nome` (do catálogo),
`preco_aurora`, `menor_concorrente`, `diferenca_pct`
$= 100 \cdot (\text{preco\_aurora} / \text{menor\_concorrente} - 1)$, arredondada para
**1** casa. Ordene por `diferenca_pct` decrescente e, em caso de empate, por `nome`.

### c.sql: quanto pesa o Ômega 3?

> *"O Ômega 3 é importante para a loja? O que aconteceu com ele?"*

Uma linha por mês (a partição `mes` de `vendas`) com: `mes`, `receita_omega` (receita
do EAN `0012345600024`, 2 casas), `receita_total` (receita de todos os produtos, 2 casas)
e `participacao_pct` $= 100 \cdot \text{receita\_omega} / \text{receita\_total}$
(1 casa). Ordene por `mes`.

### Cuidado: o Athena não é o DuckDB

O Athena usa o motor Trino. Coisas que funcionavam na etapa 0 podem não funcionar ou
dar resultado diferente aqui. Teste cada consulta no console antes de rodar o verificador e
desconfie especialmente de três coisas: funções de data, divisão entre números decimais
e comparações com a coluna de partição (que é texto).

## Verificar

```bash
pip install boto3
python etapa3/check_aws.py --bucket SEU-BUCKET --lake lake
```

O verificador só faz leituras e `SELECT`s, usando as suas credenciais da AWS CLI. Ele confere:

1. se todos os arquivos do lake local estão no bucket, na mesma estrutura;
2. se as 4 tabelas existem, apontam para o lugar certo, têm o formato certo e a partição certa;
3. se o workgroup tem local de resultados e limite de custo;
4. se as contagens no Athena batem com o lake local (ou seja, se as partições foram registradas);
5. se filtrar por um dia faz o Athena ler bem menos do que ler todos os dias;
6. as consultas a, b e c.

## Para pensar

- Rode a mesma consulta filtrando por um dia na tabela `precos_raw` (CSV) e na `precos`
  (Parquet). Compare os bytes lidos que o console mostra. Por que a diferença?
- Se amanhã o pipeline gravar um dia novo no S3, ele aparece no Athena sozinho? Essa
  pergunta é o ponto de partida da etapa 4.
