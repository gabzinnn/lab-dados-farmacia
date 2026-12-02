# Laboratório de dados: preços de farmácia

Um projeto de engenharia de dados de ponta a ponta, em etapas com corretor, no estilo
das listas do CS50. Ele reconstrói um projeto que dá para vender a uma rede de
farmácias:

> coletar automaticamente os preços dos concorrentes, juntar com o histórico de vendas
> num data lake na AWS e deixar o dono perguntar em português o que está acontecendo.

**Não há soluções neste repositório.** Cada etapa tem enunciado, dados ou sites de
treino e um corretor. O código é seu.

Todos os nomes (Farmácia Aurora, FarmaVértice, Drogaria Quintal, marcas, produtos) e
todos os dados são fictícios.

## As etapas

| Etapa | Pergunta do cliente | O que você aprende | Onde roda |
|---|---|---|---|
| [0](etapa0/README.md) | "Estou mais caro que o concorrente?" | SQL, grão, chave, limpeza e qualidade de dados | seu PC (DuckDB) |
| [1](etapa1/README.md) | "Dá para um robô coletar os preços?" | Web scraping: HTML, APIs, paginação, boas maneiras | seu PC |
| [2](etapa2/README.md) | "Quero o histórico organizado e confiável" | Data lake, raw/clean, Parquet, partições, idempotência, alertas | seu PC |
| [3](etapa3/README.md) | "Quero consultar sem servidor ligado" | S3, Glue Data Catalog, Athena, custo por consulta | AWS |
| [4](etapa4/README.md) | "Quero que rode sozinho e me avise se quebrar" | Lambda, EventBridge Scheduler, SNS, CloudWatch, partition projection | AWS |
| [5](etapa5/README.md) | "Quero perguntar em português" | Bedrock, text-to-SQL, validação, avaliação de LLM | AWS + seu PC |

Faça em ordem: cada etapa usa o que a anterior produziu. Os conceitos por trás de tudo
estão em [docs/CONCEITOS.md](docs/CONCEITOS.md).

## Preparar o ambiente

```bash
git clone <este repositório> && cd lab-dados-farmacia
python -m venv .venv
source .venv/bin/activate            # no Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Python 3.11 ou mais novo. Para explorar dados com SQL, instale também o
[DuckDB de linha de comando](https://duckdb.org/docs/installation/).

## Corretores

| Etapa | Comando |
|---|---|
| 0 | `python etapa0/check.py` (rodar de dentro de `etapa0/` funciona também) |
| 1 | `python etapa1/check.py` |
| 2 | `python etapa2/check.py` e, depois do backfill, `python etapa2/check.py --backfill lake` |
| 3 | `python etapa3/check_aws.py --bucket SEU-BUCKET --lake lake` |
| 4 | `python etapa4/check_aws.py --bucket SEU-BUCKET` |
| 5 | `pytest etapa5/testes` e `python etapa5/avaliar.py` |

Rode tudo **da raiz do repositório**. As pastas `.gabarito/` guardam as respostas
esperadas codificadas, só para você não ver sem querer; não é proteção de verdade.

## Sites de treino

As etapas 1, 2 e 4 coletam preços de dois sites falsos que rodam no seu computador
(`python sites/servidor.py`). Eles se comportam como sites reais, com paginação,
limite de requisições, falhas e mudança de layout, mas o conteúdo é determinístico.
É isso que permite ao corretor saber o que você deveria ter coletado.

## Custos na AWS

As etapas 3 a 5 usam a sua conta AWS. O volume é minúsculo e o custo esperado é de
centavos, mas **crie um alerta de orçamento antes de começar** (o passo a passo está no
README da etapa 3) e siga a seção "Quando terminar" da etapa 4.

## Estrutura

```
docs/CONCEITOS.md   os conceitos de engenharia de dados por trás das etapas
sites/              os sites de treino (não precisa mexer)
etapa0/ … etapa5/   enunciado (README.md), corretor e esqueletos vazios
lake/               criado por você na etapa 2 (fica fora do git)
```
