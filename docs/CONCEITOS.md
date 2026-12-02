# Conceitos de engenharia de dados por trás do laboratório

Cada seção começa com uma pergunta, resolve um exemplo pequeno com os dados do
laboratório e só depois generaliza.

---

## 1. Ciclo de vida: de onde o dado vem e para onde vai

**Pergunta:** o cliente pediu "um chatbot". Por que a maior parte do trabalho é outra coisa?

**Exemplo:** para o chatbot responder "estou mais caro no Ômega 3?", alguém precisou, antes:

1. **gerar** o dado: o site da FarmaVértice mostra R$ 54,52;
2. **ingerir:** um robô leu a página e trouxe esse número;
3. **armazenar:** o número foi salvo com o dia e a farmácia;
4. **transformar:** o preço foi limpo e casado com o produto certo;
5. **servir:** uma consulta SQL compara esse preço com o seu.

**Generalização:** geração → ingestão → armazenamento → transformação → disponibilização.
O chatbot fica só no último passo. Se um passo anterior falhar, ele responde errado
com toda a confiança.

| Passo | Etapa do laboratório |
|---|---|
| Ingestão | 1 (coletor) |
| Armazenamento | 2 e 3 (lake local e S3) |
| Transformação | 0 e 2 (limpeza, camada clean) |
| Disponibilização | 3 e 5 (Athena, chatbot) |

---

## 2. Grão: o que uma linha significa

**Pergunta:** juntei vendas com preços e a receita dobrou. O que aconteceu?

**Exemplo:** `vendas` tem uma linha por venda no caixa. `precos` tem uma linha por
**(dia, farmácia, produto)**. Junte as duas só pelo EAN: uma venda de 2 unidades encontra
dois preços (um de cada farmácia) e vira duas linhas. Somando `quantidade`, você conta 4.

**Generalização:** o **grão** de uma tabela é o conjunto de colunas que identifica uma
linha. Ao juntar $A$ e $B$ pela chave $k$, cada linha $a$ de $A$ vira

$$|\{\, b \in B : b.k = a.k \,\}| \text{ linhas.}$$

Se esse número pode passar de 1, as somas inflam. Antes de juntar, leve as duas
tabelas ao mesmo grão.

---

## 3. Identidade: quando duas linhas falam da mesma coisa?

**Pergunta:** "DIPIRONA 500MG 10 CP" na Quintal e "Dipirona Sódica 500mg 10 comprimidos"
no catálogo são o mesmo produto?

**Exemplo:** pelo nome, você adivinha, e o produto de 20 comprimidos mostra que a
adivinhação erra. Pelo EAN, a resposta é exata.

**Generalização:** isso é **resolução de entidades**. Use uma **chave natural**
confiável (EAN, CPF, CNPJ) sempre que existir. Sem ela, casar por nome exige regras ou
um modelo, nunca acerta 100% e precisa de revisão. Por isso, num projeto real, saber se
os sites mostram o EAN é o que decide se o projeto é fácil ou difícil.

---

## 4. Tipos e esquema: quem decide o que é número?

**Pergunta:** por que o EAN dos produtos importados perdeu o zero à esquerda?

**Exemplo:** `0012345600024` é um código, não uma quantidade. Alguém abriu o arquivo
numa planilha, a coluna foi lida como número e o arquivo foi salvo como `12345600024`,
sem nenhum erro aparecer.

**Generalização:** há duas filosofias.

- **Esquema na escrita** (PostgreSQL): o banco recusa o dado errado na entrada.
- **Esquema na leitura** (data lake + Athena): o arquivo é guardado como chegou e o
  esquema é aplicado na hora de ler. Quem guarda esse esquema é o **Glue Data Catalog**.

O data lake prefere a segunda porque guardar o bruto intacto permite reinterpretá-lo
depois. O custo é que erros de tipo só aparecem quando alguém lê. Por isso, converter
tipos é uma etapa explícita do pipeline.

---

## 5. Camadas: nunca apague o bruto

**Pergunta:** descobri um bug na limpeza do mês passado. Consigo corrigir?

**Exemplo:** na etapa 0, `vendas_raw` nunca é alterada; a view `vendas` é uma receita
aplicada sobre ela. Se a regra do preço zerado estiver errada, você muda a receita e
tudo é recalculado.

**Generalização:**

| Camada | O que é | No laboratório |
|---|---|---|
| raw (bruta) | Exatamente o que chegou, nunca alterado | `lake/raw/` |
| clean (tratada) | Tipada, sem duplicatas, chaves corrigidas | `lake/clean/` |
| pronta para uso | Respostas a perguntas de negócio | consultas da etapa 3, chatbot |

Se o bruto é imutável e a transformação é determinística, qualquer erro pode ser
corrigido refazendo o processamento.

"Raw" não é um serviço da AWS. É uma **convenção**: um prefixo no S3 onde os arquivos
entram e nunca são alterados. Ela serve para reprocessar, para auditar ("de onde veio
este número?") e **não** é lida pelo chatbot.

---

## 6. Qualidade: o dado errado não avisa

**Pergunta:** como saber se posso confiar no número antes de mostrá-lo ao cliente?

| Problema | Dimensão | Teste |
|---|---|---|
| EAN vazio | completude | contar nulos |
| Venda importada duas vezes | unicidade | `count(*) - count(DISTINCT id)` |
| Preço 0 | validade | `preco > 0` |
| Desconto maior que o preço cheio | consistência | `desconto <= cheio` |
| EAN com 11 dígitos | conformidade | `length(ean) = 13` |
| Coleta faltando num dia | pontualidade | linhas do dia ≈ média |

**Generalização:** um pipeline profissional não só descarta as linhas ruins: ele
**conta** quantas descartou e **alerta** quando a proporção foge do normal. Se 100% dos
preços de uma loja vierem vazios, o mais provável é que o site mudou e o robô quebrou.
Você quer saber disso antes do cliente.

---

## 7. Idempotência: rodar duas vezes não pode estragar nada

**Pergunta:** o robô rodou duas vezes no mesmo dia. O pipeline aguenta?

**Exemplo:** se cada execução **acrescenta** linhas, rodar duas vezes duplica o dia. Se
cada execução **substitui** a partição do dia, rodar uma ou dez vezes dá o mesmo resultado.

**Generalização:** uma carga $L$ é **idempotente** quando $L(L(\text{estado})) = L(\text{estado})$.
Na nuvem tudo falha e é refeito: uma Lambda roda de novo depois de um erro, e você vai
reprocessar dias à mão. As técnicas comuns são sobrescrever por partição ou
deduplicar pela chave do grão.

---

## 8. S3, Glue e Athena: arquivos, mapa e motor

**Pergunta:** o S3 só guarda arquivos. Como um `SELECT` funciona em cima dele?

| No seu PC (etapas 0 a 2) | Na AWS | Papel |
|---|---|---|
| a pasta `lake/` | **S3** | onde os arquivos ficam |
| `CREATE VIEW ... read_parquet(...)` | **Glue Data Catalog** | o mapa: "a tabela X são estes arquivos, com estas colunas" |
| o DuckDB | **Athena** | o motor que lê os arquivos e executa o SQL |

**Exemplo:** `SELECT ... FROM precos WHERE dia = '2026-11-09'`

1. O Athena pergunta ao Glue onde está `precos`, quais são as colunas e quais partições existem.
2. Vê o filtro em `dia` e **descarta as outras pastas sem abri-las** (*partition pruning*).
3. Lê os arquivos daquele dia em paralelo.
4. Executa o SQL e grava o resultado num bucket de resultados.
5. Cobra pelos bytes que leu.

**Generalização:** é a **separação entre armazenamento e processamento**.

| | PostgreSQL | S3 + Glue + Athena |
|---|---|---|
| Dados | no disco do banco | arquivos no S3 |
| Esquema | no banco | no Glue Catalog |
| Quem executa | o banco, sempre ligado | o Athena, só durante a consulta |
| Custo | servidor 24 horas | bytes lidos por consulta |
| Bom para | app, escritas pequenas, milissegundos | análises sobre histórico, de vez em quando |

O Glue é uma família: o *Data Catalog* é o mapa; o *Crawler* tenta adivinhar o esquema
sozinho; os *Jobs* rodam transformações com Spark. O laboratório usa só o catálogo.

---

## 9. Custo: ler menos é pagar menos

Como o Athena cobra por bytes lidos:

$$\text{bytes lidos} \approx \text{tamanho total} \times \frac{\text{partições usadas}}{\text{partições totais}} \times \frac{\text{colunas usadas}}{\text{colunas totais}} \times \frac{1}{\text{taxa de compressão}}$$

Cada fator é uma decisão de projeto:

- **particionar** pelo filtro mais comum (aqui, a data);
- usar formato **colunar** (Parquet), que lê só as colunas pedidas;
- **comprimir**.

No volume do laboratório o custo é irrisório de qualquer jeito, mas é o mesmo
raciocínio que separa um projeto de R$ 5 de um de R$ 5.000 por mês.

---

## 10. Modelagem: dois tipos de fato

**Pergunta:** vendas e preços parecem parecidos. Por que não somar preços?

- `vendas` é uma **tabela de fatos transacional**: cada linha é algo que aconteceu; as
  medidas podem ser somadas.
- `precos` é um **snapshot periódico**: cada linha é o estado de algo num momento; somar
  preços de dias diferentes não significa nada. O que faz sentido é o último, a média ou
  a variação.
- `produtos` é uma **dimensão**: liga as duas pelo EAN.

---

## 11. Disponibilizar para um LLM: o chatbot também é um consumidor de dados

**Pergunta:** se o modelo sabe SQL, por que precisa de validação e metadados?

**Exemplo:** "qual o preço do Ômega na FarmaVértice?". O modelo pode gerar uma média de
três meses quando o certo era o preço mais recente. A consulta roda e não dá erro; só
responde à pergunta errada.

**Generalização:** text-to-SQL depende de **metadados** (descrição das tabelas, das
colunas, do grão e exemplos), e as responsabilidades ficam separadas:

- o LLM **propõe** o SQL;
- código comum **valida** (só leitura, só tabelas permitidas, limite de linhas e de custo);
- o motor **executa**.
