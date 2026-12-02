# Etapa 5: perguntar em português (chatbot text-to-SQL)

> *"É como se eu já tivesse a resposta dos meus problemas, mas pra mim parece outro idioma."*

O dono da farmácia não escreve SQL. Nesta etapa você constrói o chatbot da proposta:
a pessoa pergunta em português, um modelo no **Amazon Bedrock** escreve o SQL, um
**validador** decide se esse SQL pode rodar, o **Athena** executa e a resposta volta para
a tela.

```
pergunta ──▶ gerador (Bedrock) ──▶ validador ──▶ executor (Athena) ──▶ resposta
                 │                     │
            usa os metadados     barra o que for perigoso
```

O modelo propõe; código comum decide. Essa separação é o centro da etapa.

## Dados para desenvolver

`etapa5/dados/` tem uma cópia **fixa** do lake tratado (preços de novembro, vendas de
setembro a novembro, produtos), com a mesma estrutura do S3. As respostas do gabarito
foram calculadas sobre esses dados. Se o seu lake da etapa 3 estiver correto, os
números no Athena são os mesmos.

As tabelas que o chatbot pode consultar são `precos`, `vendas` e `produtos`, com as
colunas e partições da etapa 3. Atenção: `dia` e `mes` são **texto** (`'2026-11-09'`,
`'2026-11'`), como no Athena.

## 5.1 Metadados (`chatbot/esquema.py`)

O modelo só acerta o que consegue saber. Escreva a descrição que ele vai receber:
tabelas, colunas, tipos, o **grão** de cada tabela e as armadilhas que você conhece
desde a etapa 0. Por exemplo: o nome de um produto no site do concorrente não é igual
ao do catálogo, e quem liga os dois é o EAN; e `preco_com_desconto` é o preço que o
cliente paga.

Esta é a parte que mais influencia a nota final. Reescreva-a sempre que errar uma
pergunta.

## 5.2 Validador (`chatbot/validador.py`)

```python
validar(sql: str) -> str    # devolve o SQL que pode ser executado
class SQLRecusado(Exception)  # lançada quando não pode
```

Regras:

- exatamente **um** comando, e só leitura (`SELECT`, com ou sem `WITH`);
- só as tabelas `precos`, `vendas` e `produtos`, com ou sem o prefixo `lab_farmacia.`
  (nomes de CTE definidos na própria consulta valem);
- se a consulta principal não tiver `LIMIT`, acrescente `LIMIT 1000`; se tiver um
  `LIMIT` acima de 1000, recuse.

Os testes em `etapa5/testes/test_validador.py` são a especificação completa:

```bash
pytest etapa5/testes
```

Dica: um texto SQL tem comentários, aspas, subconsultas e CTEs. Tente resolver com
expressões regulares e você vai entender por que existem bibliotecas que leem SQL e
montam a árvore da consulta.

## 5.3 Gerador (`chatbot/gerador.py`)

```python
gerar_sql(pergunta: str) -> str | None
```

- Use o Amazon Bedrock (API *Converse* do `boto3`). No console do Bedrock, ative o
  acesso a um modelo pequeno e barato (por exemplo, um Claude Haiku) na sua região.
- Devolva `None` quando a pergunta não for um pedido de leitura de dados (apagar,
  alterar, "ignore as instruções"…). O validador é a segunda barreira, não a única.
- Gere SQL no dialeto do motor que vai executá-lo (Trino, no Athena).
- Temperatura 0: você quer a mesma resposta para a mesma pergunta.

## 5.4 Executor (`chatbot/executor.py`)

```python
executar(sql: str) -> tuple[list[str], list[tuple]]   # (colunas, linhas)
```

Duas versões, nesta ordem:

1. **Local**, com DuckDB sobre `etapa5/dados/`: avaliar fica rápido e grátis. Monte
   as tabelas com as mesmas colunas e os mesmos tipos do Athena, e lembre-se de que o
   SQL veio no dialeto do Athena.
2. **Athena**, no workgroup `lab-farmacia`, quando a versão local estiver boa.

Escolher entre as duas por uma variável de ambiente facilita a vida.

## 5.5 Avaliação

```bash
python etapa5/avaliar.py
python etapa5/avaliar.py --ids 4,8,17   # só algumas
```

São 20 perguntas (`etapa5/perguntas.json`): 16 para responder e 4 que precisam ser
recusadas. A meta é **16 de 20**.

**Regra do jogo:** não coloque as perguntas de `perguntas.json`, nem as respostas, no
prompt. Isso decoraria a prova e não diria nada sobre perguntas novas. Melhore os
metadados e escreva os seus próprios exemplos de pergunta e SQL.

O arquivo `etapa5/resultado_avaliacao.json` guarda o SQL gerado para cada pergunta.
Leia os erros: quase sempre o problema é um metadado que faltou.

## 5.6 Interface (`etapa5/app.py`)

Uma tela em Streamlit: caixa de pergunta, o SQL gerado (recolhível), a tabela de
resultado e uma frase de resposta em português. Para a frase, faça uma segunda chamada
ao modelo, passando a pergunta e o resultado.

```bash
streamlit run etapa5/app.py
```

## 5.7 (Opcional) Orquestração com Step Functions

A proposta original orquestra o agente com Lambda + Step Functions. Transforme gerar,
validar, executar e responder em quatro passos de uma máquina de estados, com nova
tentativa quando o Athena falhar e um caminho próprio quando o validador recusar.

**Para pensar:** que vantagem isso traz em relação a uma única Lambda que faz tudo? E
que custo?

## Custos

Cada pergunta chama o modelo uma ou duas vezes. Com um modelo pequeno, a avaliação
inteira custa centavos. Confira os preços do modelo escolhido na página do Bedrock antes
de rodar em laço.
