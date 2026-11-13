# Bugfix Requirements Document

## Introduction

Este bugfix define os requisitos para conferir o arquivo `.env` do projeto e produzir um relatório simples, seguro e verificável. O relatório deve explicar a função de cada variável, comparar nomes, formatos, obrigatoriedade e compatibilidade dos valores com `.env.example`, `src/smdhc_etl/config.py`, `README.md` e a documentação relevante, sem reproduzir senhas, tokens ou outros segredos. A análise documenta problemas de configuração sem alterar o `.env`, o código ou os valores configurados.

## Bug Analysis

### Current Behavior (Defect)

1.1 WHEN o arquivo `.env` é analisado em relação ao código, ao `.env.example` e à documentação THEN a configuração de banco apresenta host e porta diferentes do padrão de túnel SSH local documentado e esperado pela configuração tipada, sem que o relatório solicitado identifique claramente esse possível erro de conectividade e contexto de execução.

1.2 WHEN cada variável do `.env` é conferida THEN não existe ainda um relatório consolidado que explique a função da variável e classifique o valor como válido, inválido, ausente, incompatível, dependente do ambiente ou não verificável sem acesso externo.

1.3 WHEN o `.env` contém senhas de banco e token da API-SOF em texto claro THEN uma análise ingênua pode reproduzir esses valores no relatório, aumentando o risco de exposição de credenciais.

1.4 WHEN variáveis opcionais da API HTTP estão comentadas no `.env` THEN a configuração efetiva depende dos defaults de `Configuracao`, mas essa origem do valor não é distinguida de um valor explicitamente configurado no relatório.

1.5 WHEN os valores são validados THEN diferenças entre formato sintático aceito pelo código, valor padrão documentado, obrigatoriedade operacional de segredos e compatibilidade contextual com túnel, banco, API ou diretório podem ser confundidas, produzindo conclusões imprecisas.

### Expected Behavior (Correct)

2.1 WHEN o `.env` é comparado com `src/smdhc_etl/config.py`, `.env.example`, `README.md` e documentação relevante THEN o relatório SHALL identificar o desvio de host/porta do banco em relação ao túnel local documentado, explicar que a validade depende do ambiente de execução e indicar a evidência usada, sem afirmar conectividade que não foi testada.

2.2 WHEN cada variável presente no `.env`, inclusive variáveis comentadas relevantes e defaults aplicáveis, é examinada THEN o relatório SHALL informar sua função, presença ou ausência, tipo/formato esperado, valor efetivo de forma não sensível e classificação de conformidade, erro ou dependência externa.

2.3 WHEN o relatório descreve uma senha, token ou outro segredo THEN o relatório SHALL omitir o valor literal e usar apenas uma indicação segura, como “informado”, “ausente” ou “não verificável”, incluindo alerta para rotação quando houver exposição em texto claro.

2.4 WHEN uma variável não está definida no `.env` THEN o relatório SHALL distinguir entre valor ausente, default aplicado pelo código e requisito operacional que só é verificado ao abrir pool de banco ou chamar a API-SOF.

2.5 WHEN um valor é comparado com as regras do código THEN o relatório SHALL verificar, quando aplicável, tipo numérico, limites, URL HTTP(S), fuso IANA, códigos de dois dígitos, JSON, unicidade de órgãos, relação entre limites do pool e validade de caminho, sem executar alterações.

2.6 WHEN a análise depende de rede, túnel SSH, banco, existência de arquivos, credenciais ou disponibilidade da API THEN o relatório SHALL marcar a compatibilidade como dependente de verificação externa e separar essa limitação da validação estática do conteúdo.

2.7 WHEN a conferência for concluída THEN somente um documento de relatório ou especificação poderá ser criado para esta fase, e nenhum valor do `.env`, código-fonte ou configuração SHALL ser alterado como parte desta atividade.

### Unchanged Behavior (Regression Prevention)

3.1 WHEN o aplicativo carrega configurações válidas THEN o sistema SHALL CONTINUE A reconhecer o prefixo `SMDHC_`, aplicar precedência das variáveis de ambiente sobre o arquivo `.env` e ignorar variáveis desconhecidas conforme `Configuracao`.

3.2 WHEN segredos estão ausentes ou vazios THEN o sistema SHALL CONTINUE A tratá-los como não informados e exigir cada credencial somente no momento operacional definido para pool de banco ou chamada da API-SOF.

3.3 WHEN valores de configuração válidos são usados THEN o sistema SHALL CONTINUE A aplicar as validações existentes de porta, timeout, concorrência, taxa de requisições, limites de pool, URL, fuso, códigos de escopo e diretório sem que a auditoria altere esses valores.

3.4 WHEN o túnel SSH local está configurado e ativo THEN o sistema SHALL CONTINUE A usar o endpoint local documentado (`127.0.0.1:54321`) quando essa for a configuração efetiva escolhida para o ambiente.

3.5 WHEN a API HTTP é iniciada sem suas variáveis explícitas no `.env` THEN o sistema SHALL CONTINUE A usar os defaults documentados de host local, porta, CORS vazio e operador local, sem que o relatório transforme defaults em alterações de configuração.

3.6 WHEN o relatório é compartilhado ou armazenado THEN os arquivos de configuração e o comportamento do sistema SHALL CONTINUE A manter os segredos fora do conteúdo do relatório e fora de novas alterações no repositório.
