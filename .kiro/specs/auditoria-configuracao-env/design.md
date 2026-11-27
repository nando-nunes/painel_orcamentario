# Auditoria de Configuração do `.env` Bugfix Design

## Overview

Este design define uma auditoria somente leitura do `.env` do projeto. A auditoria compara as variáveis efetivamente escritas no `.env` com `.env.example`, `smdhc_etl.config.Configuracao`, `README.md` e, quando necessário, `docs/arquitetura.md` e `docs/contratos.md`. O resultado será um relatório Markdown simples, com uma linha por variável relevante, evidência da regra aplicada, classificação e limitação de verificação.

A implementação deverá separar três perguntas que hoje podem ser confundidas: se o texto tem formato aceito pelo código, se o valor coincide com o padrão/documentação e se o ambiente externo realmente está disponível. A análise padrão será estática e não abrirá túnel, banco ou API. Nenhum segredo será impresso, persistido ou enviado pela auditoria. O `.env`, o `.env.example`, o código e os valores configurados não serão alterados.

O caso concreto esperado neste repositório é destacar que o `.env` usa um endpoint de banco diferente do endpoint local documentado pelo túnel SSH. Isso será classificado como divergência contextual, não como prova de falha de conectividade: a compatibilidade final depende do ambiente em que o processo é executado.

## Glossary

- **Bug_Condition (C)**: uma configuração ou comparação que produz um diagnóstico ausente, incorreto ou inseguro, especialmente quando uma divergência do túnel não é identificada ou um segredo aparece no relatório.
- **Property (P)**: o comportamento esperado do auditor para entradas que satisfazem `C`, incluindo diagnóstico explícito, evidência rastreável e mascaramento seguro.
- **Preservation**: manutenção do comportamento atual de `Configuracao`, incluindo precedência do ambiente sobre `.env`, defaults, validações Pydantic e exigência tardia de credenciais.
- **Valor efetivo**: valor que a aplicação usaria após considerar precedência do ambiente, `.env` e default. O relatório deve indicar a origem: `ambiente`, `.env`, `default` ou `ausente`.
- **Valor literal**: texto encontrado no `.env`. O relatório nunca deve reproduzi-lo para variáveis sensíveis.
- **Regra estática**: verificação que usa apenas texto, metadados locais, código e documentação, sem conexão externa ou autenticação.
- **Verificação dinâmica**: teste opcional de disponibilidade ou existência fora do conteúdo da configuração, como caminho local, porta ou serviço. Não faz parte da execução padrão.
- **Segredo**: senha, token, chave, credencial ou qualquer valor cujo conteúdo possa autorizar acesso. Neste projeto inclui `SMDHC_DB_ESCRITA_SENHA`, `SMDHC_DB_LEITURA_SENHA` e `SMDHC_SOF_API_TOKEN`.
- **Classificação**: estado normalizado atribuído a cada item auditado, descrito na seção de implementação.
- **Configuracao**: modelo em `src/smdhc_etl/config.py` que lê o prefixo `SMDHC_`, aplica defaults e valida tipos, limites e relações entre campos.

## Bug Details

### Bug Condition

O bug ocorre quando a auditoria não distingue uma divergência de configuração de uma falha operacional, não identifica defaults e ausências separadamente, ou expõe o conteúdo de um segredo ao produzir o relatório. Também ocorre quando uma variável é considerada conforme apenas por ter sintaxe válida, embora contradiga o endpoint do túnel ou uma regra documentada.

**Formal Specification:**

```text
FUNCTION isBugCondition(input)
  INPUT: input contendo .env, fontes de referência, regras de Configuracao e política de segredos
  OUTPUT: boolean

  RETURN (
    existe divergência entre .env e regra do túnel/documentação
    AND a divergência não é identificada com evidência e dependência de ambiente
  ) OR (
    existe variável ausente, comentada ou default aplicável
    AND a origem e o requisito operacional não são distinguidos
  ) OR (
    existe valor inválido ou não verificável
    AND a classificação não separa formato estático de disponibilidade externa
  ) OR (
    existe segredo presente
    AND o relatório contém seu valor literal, valor completo ou uma forma reversível
  )
END FUNCTION
```

### Examples

- **Banco local documentado:** `.env.example`, `Configuracao` e o README apontam para `127.0.0.1:54321`, enquanto o `.env` contém outro host e a porta padrão do PostgreSQL. O relatório deve marcar `SMDHC_DB_HOST` e `SMDHC_DB_PORTA` como `DIVERGENTE`/`DEPENDENTE_DE_AMBIENTE`, explicar o cenário do túnel SSH e não afirmar que a conexão falha sem teste autorizado.
- **API HTTP comentada:** as variáveis `SMDHC_API_HOST`, `SMDHC_API_PORTA`, `SMDHC_API_CORS_ORIGENS` e `SMDHC_OPERADOR_LOCAL` estão comentadas no `.env`. O relatório deve informar `ausente no arquivo`, `default aplicado` e, se aplicável, que o default é `127.0.0.1`, `8000`, lista vazia e operador local, sem tratar isso como alteração.
- **Segredo preenchido:** uma senha de banco ou token presente deve aparecer somente como `informado (mascarado)`. O relatório pode dizer que a presença foi detectada e alertar sobre rotação porque o segredo está em texto claro no arquivo, mas nunca deve mostrar comprimento, prefixo, hash ou trecho que facilite recuperação.
- **Lista JSON válida:** `SMDHC_ESCOPO_ORGAOS=["08","34","78","90"]` deve ser validada como JSON, como tupla de códigos de dois dígitos e sem repetição. JSON inválido, código fora do padrão ou repetição deve ser `INVÁLIDO`, sem depender de uma chamada ao banco.
- **Diretório:** `SMDHC_PAINEL_DIRETORIO=/home/ubuntu` tem formato de caminho válido, mas a existência, permissão e presença de CSVs só podem ser informadas se uma verificação local explícita for habilitada. Sem isso, a compatibilidade é `NÃO_VERIFICÁVEL` ou `DEPENDENTE_DE_AMBIENTE`.

## Expected Behavior

### Preservation Requirements

**Unchanged Behaviors:**

- `Configuracao` continuará usando o prefixo `SMDHC_`, dando precedência às variáveis do ambiente sobre `.env` e ignorando variáveis desconhecidas.
- Defaults continuarão sendo aplicados como hoje, incluindo banco `127.0.0.1:54321`, API HTTP local em `127.0.0.1:8000`, CORS vazio e operador local.
- Segredos vazios continuarão equivalendo a não informados. A criação do modelo não exigirá credenciais; os acessores continuarão exigindo senha/token somente ao abrir pool ou chamar a API-SOF.
- As validações existentes continuarão valendo para porta, timeout, concorrência, taxa, limites do pool, URL HTTP(S), fuso IANA, códigos de dois dígitos, JSON, unicidade de órgãos e caminho.
- A auditoria não fará escrita, não normalizará o `.env`, não corrigirá valores e não alterará código, documentação ou configuração.
- A auditoria não fará chamadas de rede na execução padrão, não abrirá túnel SSH, não abrirá pool, não chamará a API-SOF e não tentará autenticar com os segredos.
- O relatório compartilhável continuará sem senhas, tokens, chaves, valores completos ou derivados reversíveis.

**Scope:**

Todos os comportamentos fora da geração do relatório devem permanecer inalterados. Isso inclui a execução normal do ETL e da API, leitura de CSVs, conexão com o banco quando iniciada pelo aplicativo e chamadas autenticadas à API-SOF. Uma verificação dinâmica opcional só poderá ser executada mediante solicitação explícita e deverá ser separada do diagnóstico estático.

## Hypothesized Root Cause

1. **Ausência de uma camada de auditoria:** o repositório possui `Configuracao` e testes de contrato, mas não um relatório que confronte a configuração carregada com o contrato operacional do túnel e a documentação.
2. **Mistura entre sintaxe e contexto:** Pydantic consegue aceitar um host e uma porta válidos sem saber se eles correspondem ao túnel SSH em uso. A porta `5432` pode ser sintaticamente válida e ainda incompatível com o endpoint local esperado.
3. **Defaults e fontes não explicitados:** a configuração comentada da API HTTP depende dos defaults de `Configuracao`, mas uma leitura apenas do texto do `.env` pode classificá-la como ausente sem explicar o valor efetivo.
4. **Validação operacional confundida com validação estática:** existência de túnel, porta escutando, banco, credencial, permissões de diretório e disponibilidade da API não podem ser inferidos de texto nem devem ser testados silenciosamente.
5. **Risco de vazamento na serialização:** o `.env` contém credenciais em claro e a auditoria poderia copiar linhas ou valores para o relatório. A política precisa classificar nomes sensíveis antes de montar qualquer saída.

## Correctness Properties

Property 1: Bug Condition - Diagnóstico seguro e contextual da configuração

_For any_ entrada em que `isBugCondition` retorna verdadeiro, o auditor SHALL produzir um relatório que identifique a divergência, ausência, invalidade ou limitação com uma classificação explícita, mostre a origem e a evidência não sensível, preserve a distinção entre validação estática e dependência externa e não contenha o valor literal nem derivado reversível de qualquer segredo.

**Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.5, 2.6**

Property 2: Preservation - Configuração e escopo operacional inalterados

_For any_ entrada em que `isBugCondition` retorna falso, a auditoria SHALL deixar intactos o `.env`, o `.env.example`, o código, os valores efetivos e o comportamento de `Configuracao`, preservando precedência, defaults, validações e exigência tardia de credenciais; a execução padrão SHALL permanecer sem rede, autenticação e efeitos externos.

**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5, 3.6**

## Fix Implementation

### Changes Required

Assumindo a hipótese acima, a implementação deverá ser isolada e somente adicionar o mecanismo de auditoria e seu relatório, sem modificar os arquivos de configuração ou as regras existentes.

**Artefatos previstos:**

- Um módulo de auditoria de configuração em `src/smdhc_etl/` ou em um subpacote dedicado, responsável por parsing seguro, coleta de evidências e classificação.
- Um comando explícito da CLI ou uma função de serviço que receba caminhos de entrada e saída. O relatório deverá ser gerado em arquivo separado, nunca sobrescrevendo `.env`.
- Testes unitários, property-based e de integração para o parser, classificações, mascaramento e contrato do relatório.

**Pipeline lógico:**

1. **Descoberta controlada:** ler `.env`, `.env.example`, `config.py`, `README.md` e documentação relevante em UTF-8, registrando ausência de arquivo como evidência de limitação. Não usar `repr` ou `model_dump` de uma estrutura que contenha segredos como saída.
2. **Parsing seguro:** reconhecer somente linhas não comentadas no formato de variável de ambiente, preservando presença, ausência, linha e origem. Tratar valor vazio como presente-vazio no arquivo, mas como ausente para o valor efetivo conforme `env_ignore_empty=True`. Não executar expressões, expansões shell ou conteúdo do arquivo.
3. **Catálogo de regras:** manter um catálogo explícito por variável com função, tipo, default, obrigatoriedade operacional, sensibilidade, regra de formato, fonte de evidência e regra contextual. O catálogo deve cobrir todos os campos de `Configuracao`, inclusive os defaults da API HTTP.
4. **Precedência:** separar o snapshot bruto do `.env` do valor efetivo. Se a auditoria consultar o processo, registrar que uma variável de ambiente tem precedência, sem imprimir seu conteúdo quando sensível. Variáveis desconhecidas devem ser listadas como `IGNORADA_PELO_CODIGO`, sem serem tratadas como campos válidos.
5. **Validação estática:** aplicar as mesmas restrições observáveis em `Configuracao`: inteiros e limites de portas, números positivos, `pool_min <= pool_max`, URL `http://`/`https://`, fuso IANA, códigos de dois dígitos, JSON de listas, órgãos sem duplicidade e caminho não vazio. Validar também a coerência documentada do endpoint local do túnel.
6. **Mascaramento antes da saída:** decidir sensibilidade pelo nome e pelo catálogo antes de qualquer interpolação em mensagem, tabela, exceção ou log. Para segredos, usar somente `informado`, `ausente` ou `vazio`; não registrar comprimento, prefixo, hash, URL com credencial, valor normalizado ou trecho. Para identificadores não secretos, exibir um valor seguro e limitado conforme a política do relatório.
7. **Classificação:** atribuir uma única classificação principal por item e, quando necessário, uma ressalva contextual. A prioridade será `INVÁLIDO` para falha de formato, `AUSENTE` para campo sem valor efetivo quando necessário, `DEFAULT_APLICADO` para campo ausente com default, `DIVERGENTE` para conflito com documentação/padrão, `CONFORME` para regra satisfeita, `DEPENDENTE_DE_AMBIENTE` para compatibilidade que exige contexto e `NÃO_VERIFICÁVEL` quando a evidência não estiver disponível. `IGNORADA_PELO_CODIGO` será reservada a nomes desconhecidos.
8. **Verificações dinâmicas limitadas:** por padrão, não executar nenhuma. Se futuramente houver opção explícita, permitir apenas checagens locais e de leitura, como existência/permissão do diretório ou conexão TCP sem autenticação a `127.0.0.1` e porta indicada. Não enviar senha/token, não abrir SSH, não conectar ao PostgreSQL com credenciais, não chamar API externa e não declarar sucesso de aplicação a partir de um socket aberto. Toda checagem deve registrar data, escopo, resultado e limitações, sem dados sensíveis.
9. **Saída determinística:** gerar Markdown UTF-8, com ordenação estável pelo catálogo ou nome da variável e sem incluir dumps da configuração. Falhas de leitura ou parsing devem virar itens de diagnóstico seguros, não traceback contendo entradas.

### Estratégia de classificação

| Classificação | Uso | Ação no relatório |
| --- | --- | --- |
| `CONFORME` | Texto e regra estática são compatíveis com o contrato | Informar evidência e origem |
| `DEFAULT_APLICADO` | Campo não está definido efetivamente e `Configuracao` fornece default | Mostrar apenas o default não sensível ou sua descrição |
| `AUSENTE` | Campo sem valor efetivo e sem default suficiente para a operação | Indicar o nome e o momento em que será exigido |
| `INVÁLIDO` | Tipo, formato, limite ou relação entre campos falha | Explicar a regra, sem repetir o valor sensível |
| `DIVERGENTE` | Valor é válido, mas difere do padrão ou contexto documentado | Mostrar esperado versus observado somente quando seguro |
| `DEPENDENTE_DE_AMBIENTE` | A validade depende de túnel, rede, arquivo, banco ou serviço externo | Separar fato estático de teste não realizado |
| `NÃO_VERIFICÁVEL` | Não há evidência local suficiente para concluir | Descrever o que seria necessário verificar |
| `IGNORADA_PELO_CODIGO` | Nome desconhecido ou não modelado por `Configuracao` | Informar que não altera o modelo atual |

A classificação deve permitir, por exemplo, que uma URL esteja `CONFORME` estaticamente e `DEPENDENTE_DE_AMBIENTE` operacionalmente, sem transformar uma dessas conclusões na outra.

### Formato do relatório

O arquivo Markdown deverá conter:

1. **Cabeçalho:** título, data/hora da auditoria, caminhos das fontes, modo (`estático` ou dinâmico explicitamente solicitado) e aviso de que segredos foram omitidos.
2. **Resumo executivo:** quantidade de itens por classificação e destaque do endpoint de banco divergente do túnel documentado, com a ressalva de que conectividade não foi testada.
3. **Tabela por variável:** nome, função, origem, presença/estado seguro, tipo/formato, classificação, regra/evidência e limitação. Para segredo, o campo de estado será apenas `informado`, `ausente` ou `vazio`.
4. **Defaults e comentadas:** seção separada para valores não escritos no `.env` que vêm de `Configuracao`, incluindo a API HTTP local.
5. **Dependências externas não verificadas:** túnel SSH, porta, banco, credenciais, API-SOF, existência/permissão de diretório e presença de CSVs.
6. **Ações recomendadas:** correções manuais ou testes autorizados, sem aplicar nenhuma alteração automaticamente. Quando houver segredo em texto claro no `.env`, recomendar rotação e armazenamento seguro sem reproduzir o segredo.
7. **Limitações e evidências:** lista de arquivos consultados, linhas ou regra de código relevantes e qualquer arquivo ausente ou dúvida que impeça conclusão.

O relatório não deverá conter linhas brutas do `.env`, comandos com segredos, valores de `SecretStr`, tokens parcialmente mascarados, hashes, comprimentos, stack traces ou conteúdo de variáveis desconhecidas quando houver risco de sensibilidade.

## Testing Strategy

### Validation Approach

A validação seguirá a metodologia de duas fases: primeiro, testes exploratórios devem demonstrar as falhas do auditor inexistente ou de uma implementação insegura; depois, os testes devem verificar o diagnóstico correto para `C` e a preservação para `¬C`. Os testes usarão arquivos temporários e valores sentinela, nunca o segredo real do `.env` em fixtures ou snapshots.

### Exploratory Bug Condition Checking

**Goal**: demonstrar contraexemplos concretos antes da implementação completa e confirmar as hipóteses de causa.

**Test Plan**: construir cópias temporárias do `.env` com divergência de host/porta, segredo sentinela, variável comentada, JSON inválido, duplicidade de órgão e caminho não verificável. Comparar a saída esperada com a ausência atual de relatório ou com qualquer implementação que copie valores.

**Test Cases**:

1. **Divergência do túnel**: usar host/porta não locais e confirmar que o diagnóstico explica a diferença sem declarar falha de rede.
2. **Vazamento de segredo**: inserir senhas e token sentinela e confirmar que nenhum texto literal, prefixo, hash ou comprimento aparece na saída.
3. **Default comentado**: comentar variáveis da API HTTP e confirmar a distinção entre ausente no arquivo e default efetivo.
4. **Valor inválido**: fornecer porta fora do intervalo, URL não HTTP(S), JSON inválido e órgãos repetidos; cada caso deve apontar a regra sem realizar chamadas externas.
5. **Dependência externa**: apontar para túnel, banco ou diretório não testado e confirmar classificação de limitação, não de sucesso ou falha inventada.

**Expected Counterexamples**:

- A tabela pode chamar `172.31.41.47:5432` de conforme por validar apenas tipos, ignorando o túnel documentado.
- Uma serialização ingênua pode inserir senha/token no Markdown.
- Um parser pode chamar segredo vazio de presente ou confundir default com valor explícito.
- Um teste de conectividade pode criar efeito externo ou sugerir que um socket aberto prova credencial e saúde do banco.

### Fix Checking

**Goal**: verificar que toda entrada que satisfaz a condição de bug recebe diagnóstico seguro e útil.

**Pseudocode:**

```text
FOR ALL input WHERE isBugCondition(input) DO
  report := audit_fixed(input)
  ASSERT expectedBehavior(report)
END FOR
```

```text
FUNCTION expectedBehavior(report)
  RETURN report.has_explicit_classification
         AND report.has_source_and_evidence
         AND report.distinguishes_static_from_external_checks
         AND report.contains_no_secret_literal_or_reversible_derivative
         AND report.does_not_modify_any_input_file
END FUNCTION
```

### Preservation Checking

**Goal**: verificar que entradas fora da condição de bug não alteram a configuração ou introduzem operações externas.

**Pseudocode:**

```text
FOR ALL input WHERE NOT isBugCondition(input) DO
  before := snapshot(input.files, input.environment)
  original := Configuracao(_env_file=input.env_file)
  report := audit_fixed(input)
  after := snapshot(input.files, input.environment)
  fixed := Configuracao(_env_file=input.env_file)

  ASSERT original == fixed
  ASSERT before == after
  ASSERT report.network_operations == 0
END FOR
```

**Testing Approach**: usar comparação de bytes e metadados dos arquivos, monkeypatch de rede/psycopg/httpx, e testes da configuração com `_env_file=None` ou diretório temporário. A auditoria deve ser testada sem carregar o `.env` real quando o conteúdo não for necessário.

### Unit Tests

- Testar parsing de linhas comentadas, vazias, duplicadas, aspas e valores que contêm `=` sem executar shell.
- Testar catálogo completo contra `Configuracao.model_fields` e contra as chaves não comentadas de `.env.example`.
- Testar cada regra de tipo, limite, URL, fuso, JSON, códigos e relação de pool.
- Testar precedência ambiente/.env/default e distinção entre ausente, vazio, default e valor explícito.
- Testar classificação da divergência `127.0.0.1:54321` versus endpoint configurado.
- Testar que nomes de segredo nunca fazem o valor chegar a Markdown, logs, exceções ou snapshots.
- Testar formato determinístico, seções obrigatórias, ordenação e mensagens para arquivos ausentes.

### Property-Based Tests

- Gerar nomes e valores de variáveis, inclusive caracteres de separação, e verificar que o parser não executa conteúdo nem vaza valores sensíveis.
- Gerar portas, limites, timeouts e números para confirmar que a classificação respeita os mesmos limites de `Configuracao`.
- Gerar listas de órgãos para verificar que somente códigos ASCII de dois dígitos sem repetição são classificados como válidos.
- Gerar combinações de fonte `.env`, ambiente e default para verificar a precedência e a origem reportada.
- Gerar segredos arbitrários e verificar a propriedade de que nenhum valor literal, prefixo, hash ou comprimento aparece na saída.

### Integration Tests

- Executar a auditoria sobre cópias temporárias de `.env` e `.env.example` junto com o código/documentação reais, verificando o relatório completo.
- Confirmar que a auditoria do cenário atual destaca host/porta do banco e mantém a limitação de não testar túnel, banco ou API.
- Confirmar que o comando/função não escreve em `.env`, `.env.example` ou código e não realiza chamadas a rede, banco ou API no modo padrão.
- Executar com variáveis de ambiente sobrepostas e confirmar que a saída identifica a precedência sem exibir valores sensíveis.
- Executar o modo dinâmico explicitamente, se implementado, em fixtures locais controladas e verificar que ele não usa credenciais nem confunde disponibilidade de porta com autenticação.
