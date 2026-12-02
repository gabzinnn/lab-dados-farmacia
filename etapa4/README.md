# Etapa 4: rodar sozinho (Lambda + EventBridge Scheduler)

> *"Não quero depender de alguém lembrar de rodar o script. Quero acordar e os preços já estarem lá, e ser avisado se algo quebrar."*

Até aqui, quem rodava o pipeline era você. Agora ele roda sozinho na AWS, a cada dois
dias ao meio-dia, grava direto no S3 e avisa por e-mail quando algo sai errado. É a
"Atualização automática" e a parte de EventBridge + Lambda da proposta original.

**Pré-requisito:** etapa 3 passando no verificador.

## 4.0 Publicar o site de treino na AWS

A sua Lambda precisa de um site para coletar, e ela não enxerga o `localhost` do seu
computador. Por isso o site de treino precisa estar na internet. Esta parte é
infraestrutura pronta, não exercício:

1. Crie uma função Lambda Python 3.12 chamada `lab-farmacia-site`.
2. Envie um zip com `sites/servidor.py` e `sites/catalogo.py` na raiz do zip.
3. Handler: `servidor.lambda_handler`.
4. Em *Configuration → Function URL*, crie uma URL com autenticação `NONE`.
5. Abra `SUA-URL/farmavertice/` no navegador para conferir.

A URL fica pública: qualquer pessoa que a tiver pode acessar o site de treino. Ele não
tem dados reais, mas apague a URL ao terminar o laboratório.

## 4.1 A função de coleta

Crie a função `lab-farmacia-coletor`, que faz o mesmo que o comando `precos` da
etapa 2, mas lendo do site publicado e gravando no S3.

**Entrada (evento):** `{"data": "AAAA-MM-DD"}`. Se não houver `data` (é o caso quando o
agendamento chama), use o dia de hoje no horário de Brasília.

**Variáveis de ambiente:**

| Variável | Valor |
|---|---|
| `BUCKET` | o bucket da etapa 3 |
| `SITE_URL` | a URL da função do site (4.0), sem barra no final |
| `TOPICO_ALERTAS` | o ARN do tópico SNS do item 4.4 |

**Saída no S3:** exatamente os mesmos caminhos e formatos do lake local da etapa 2
(`raw/precos/dia=D/...`, `clean/precos/dia=D/precos.parquet` e
`qualidade/precos/dia=D/relatorio.json`).

**Comportamento:**

- Se o relatório tiver `alerta: true`, publique uma mensagem no tópico SNS **e termine
  com sucesso**: o pipeline fez o trabalho dele, quem precisa agir é uma pessoa.
- Se as **duas** lojas falharem, lance uma exceção (a invocação deve terminar em erro).
- Timeout de pelo menos 60 segundos.

**Permissões:** dê ao papel (IAM role) da função **só** o que ela precisa: ler, gravar,
listar e apagar objetos naquele bucket, publicar naquele tópico e gravar logs. Nada de
`AmazonS3FullAccess`.

**Pacote:** suas dependências (`requests`, `beautifulsoup4`, a biblioteca que você usou
para gravar Parquet) precisam ir junto com o código. Bibliotecas com partes compiladas
(DuckDB, PyArrow) precisam ser da versão para Linux e da mesma arquitetura da função,
não a do seu computador. Pesquise as duas saídas mais comuns: empacotar com `pip install
--platform ...` ou usar uma *Lambda layer* pronta (a AWS mantém uma, a "AWS SDK for
pandas", que já inclui o PyArrow).

**Reaproveite código:** a lógica de coleta e de limpeza é a mesma da etapa 2. A forma
como você separa "o que fazer" de "onde gravar" (pasta local ou S3) é a principal
decisão de projeto desta etapa.

## 4.2 Agendamento

No **EventBridge Scheduler**, crie o agendamento `lab-farmacia-coleta`, que chama a
função **a cada dois dias, ao meio-dia de Brasília**, com janela flexível desligada.

Antes de escolher a expressão, pense no que acontece na virada de um mês com 31 dias.
O verificador aceita mais de uma forma, mas avisa se encontrar o problema clássico.

## 4.3 Idempotência na nuvem

Invocar a função duas vezes para o mesmo dia deve deixar no bucket os mesmos arquivos,
com o mesmo conteúdo tratado. Na etapa 2 você resolveu isso em pastas locais. No S3 não
existem "pastas" de verdade, só chaves com prefixo: confira se a sua solução ainda vale.

## 4.4 Alertas por e-mail

Crie um tópico SNS (por exemplo `lab-farmacia-alertas`), inscreva o seu e-mail e
**confirme a inscrição** pelo link que chega na sua caixa de entrada.

A mensagem de alerta deve dizer o dia e os motivos (os textos de `motivos` do relatório).

## 4.5 Dias novos aparecem sozinhos no Athena

Na etapa 3 você registrou as partições à mão. Com coleta automática, isso não escala.
Configure a tabela `precos` para que um dia novo gravado no S3 apareça no Athena sem
nenhum comando extra. O nome do recurso é **partition projection**. Faça o mesmo na
`precos_raw`.

## 4.6 Alarme quando a função quebra

Crie um alarme no CloudWatch sobre a métrica `Errors` da função `lab-farmacia-coletor`
que notifique o mesmo tópico SNS.

Pense na diferença entre os dois avisos: o **alerta de qualidade** (4.4) diz "rodou,
mas o dado veio estranho"; o **alarme** (4.6) diz "nem rodou". Num projeto real, os dois
são necessários.

## Verificar

```bash
python etapa4/check_aws.py --bucket SEU-BUCKET
```

**O verificador invoca a sua função quatro vezes:** 2026-11-09 duas vezes (idempotência),
2026-11-15 (deve gerar alerta, então chega um e-mail) e 2026-11-30 (um dia que não
estava no backfill, para conferir se ele aparece no Athena sozinho).

## Quando terminar o laboratório

- Desative o agendamento (ou ele vai coletar a cada dois dias para sempre).
- Apague a Function URL do site de treino.
- O resto (S3, Glue, Lambda parada) custa praticamente zero, mas apague se não for usar mais.
