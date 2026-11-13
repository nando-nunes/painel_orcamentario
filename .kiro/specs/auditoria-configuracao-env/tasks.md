# Implementation Plan:

## Overview

Este plano executa a auditoria somente leitura descrita em `bugfix.md` e `design.md`. A ordem é obrigatória: explorar a condição do bug, registrar preservação, implementar a auditoria isolada, gerar o relatório e validar que nenhuma configuração ou código de produção foi alterado.

## Tasks

- [ ] 1. Escrever teste exploratório da condição do bug
  - **Property 1: Bug Condition** - Diagnóstico seguro e contextual da configuração
  - **CRÍTICO**: escrever e executar este teste antes da auditoria corrigida; a falha esperada confirma a ausência do diagnóstico adequado ou o risco de exposição.
  - **GOAL**: produzir contraexemplos reproduzíveis para as condições `C(X)` definidas em `design.md`.
  - **Abordagem PBT delimitada**: usar cópias temporárias do `.env` com host/porta divergentes do túnel documentado, segredos sentinela, variáveis da API HTTP comentadas, valores inválidos e dependências externas não verificadas.
  - Verificar que o comportamento defeituoso pode aceitar a porta/host apenas por sintaxe, omitir a origem de defaults e ausências, misturar validação estática com disponibilidade externa ou incluir segredo literal/derivado no relatório.
  - O teste deve exigir o comportamento descrito em `expectedBehavior(report)`: classificação explícita, evidência não sensível, distinção entre estático e externo, nenhum segredo e nenhum efeito sobre arquivos de entrada.
  - Executar sobre o comportamento não corrigido ou sobre um stub mínimo que represente a ausência do auditor; registrar os contraexemplos sem usar os segredos reais do `.env`.
  - Documentar os contraexemplos encontrados, incluindo a divergência esperada do endpoint local `127.0.0.1:54321` sem reproduzir valores sensíveis.
  - **RESULTADO ESPERADO ANTES DA IMPLEMENTAÇÃO**: falha do teste, demonstrando a condição do bug; após a auditoria, o mesmo teste deverá passar.
  - _Bug_Condition: `isBugCondition(input)` de `design.md`._
  - _Expected_Behavior: `expectedBehavior(report)` de `design.md`._
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6_

- [ ] 2. Escrever testes de preservação antes da auditoria
  - **Property 2: Preservation** - Configuração e escopo operacional inalterados
  - **IMPORTANTE**: seguir a metodologia de observação primeiro e verificar o comportamento existente antes de criar as expectativas.
  - Observar, em cópias temporárias e sem o `.env` real quando o conteúdo não for necessário, a precedência de variáveis de ambiente sobre `.env`, os defaults da API HTTP, a aceitação de segredos vazios e a exigência tardia de credenciais.
  - Registrar que `Configuracao` mantém prefixo `SMDHC_`, ignora nomes desconhecidos e aplica as validações atuais de portas, timeouts, concorrência, taxa, pool, URL, fuso, códigos, JSON, unicidade e caminhos.
  - Escrever testes property-based e de snapshot de bytes/metadados que verifiquem que a auditoria não altera `.env`, `.env.example`, código, ambiente ou valores efetivos.
  - Instrumentar ou monkeypatchar rede, SSH, PostgreSQL e cliente HTTP para confirmar que a execução estática padrão não abre conexão, não autentica e não faz chamadas externas.
  - Verificar que um endpoint de túnel configurado corretamente continua representado como `127.0.0.1:54321` e que defaults da API HTTP não são transformados em alterações de configuração.
  - **RESULTADO ESPERADO ANTES DA IMPLEMENTAÇÃO**: os testes passam no comportamento existente e estabelecem a linha de base a preservar.
  - _Preservation: Unchanged Behaviors e Scope de `design.md`._
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

- [ ] 3. Implementar a auditoria estática isolada e a geração do relatório
  - Manter a implementação fora do código de produção e sem alterar `.env`, `.env.example`, documentação de contrato existente ou valores configurados.
  - Usar apenas entradas explícitas e somente leitura; gerar o relatório em arquivo separado, sem sobrescrever nenhuma fonte.
  - _Bug_Condition: aplicar `isBugCondition(input)` para divergência contextual, ausência/default, invalidade, limitação externa e exposição de segredo._
  - _Expected_Behavior: aplicar `expectedBehavior(report)` e produzir saída Markdown determinística e segura._
  - _Preservation: manter precedência, defaults, validações, exigência tardia de credenciais e ausência de operações externas da execução padrão._
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

  - [ ] 3.1 Descobrir contratos e fontes de evidência
    - Ler em UTF-8, somente para diagnóstico, `.env`, `.env.example`, `src/smdhc_etl/config.py`, `README.md` e, quando existentes, `docs/arquitetura.md` e `docs/contratos.md`.
    - Registrar caminhos, linhas/regras relevantes e arquivos ausentes como limitações, sem incluir linhas brutas do `.env` na saída.
    - Comparar o catálogo de variáveis do auditor com os campos de `Configuracao` e com as chaves de `.env.example`, incluindo defaults da API HTTP.
    - _Requirements: 2.1, 2.2, 2.6, 2.7_

  - [ ] 3.2 Criar parser seguro e separar fontes de valor
    - Reconhecer apenas atribuições de ambiente não comentadas, linhas vazias e comentários sem executar shell, expansão, expressões ou conteúdo do arquivo.
    - Preservar presença, ausência, vazio, origem e linha apenas em estruturas internas seguras.
    - Separar snapshot bruto do `.env`, variáveis do ambiente do processo e defaults de `Configuracao`; tratar vazio como não informado para o valor efetivo conforme `env_ignore_empty=True`.
    - Listar nomes desconhecidos como `IGNORADA_PELO_CODIGO`, sem tentar validá-los como campos de configuração.
    - Testar aspas, valores contendo `=`, duplicatas e comentários sem expor valores sensíveis.
    - _Requirements: 2.2, 2.4, 2.7, 3.1_

  - [ ] 3.3 Aplicar catálogo, mascaramento e validações estáticas
    - Definir função, tipo, default, obrigatoriedade operacional, sensibilidade, evidência e regra contextual para cada variável relevante.
    - Classificar o nome como sensível antes de interpolar qualquer valor em mensagens, logs, exceções ou Markdown.
    - Para senha/token, emitir somente `informado`, `ausente` ou `vazio`; não emitir literal, trecho, prefixo, comprimento, hash, URL com credencial ou derivação reversível.
    - Validar tipos e limites observáveis em `Configuracao`: portas, números positivos, timeouts, concorrência, taxa, limites `pool_min <= pool_max`, URL HTTP(S), fuso IANA, códigos de dois dígitos, JSON, órgãos sem repetição e caminho não vazio.
    - Verificar precedência ambiente/.env/default e reportar a origem sem revelar valores sensíveis.
    - _Requirements: 2.2, 2.3, 2.4, 2.5, 3.2, 3.3, 3.6_

  - [ ] 3.4 Classificar cada variável e registrar a divergência endpoint/túnel
    - Atribuir uma classificação principal entre `CONFORME`, `DEFAULT_APLICADO`, `AUSENTE`, `INVÁLIDO`, `DIVERGENTE`, `DEPENDENTE_DE_AMBIENTE`, `NÃO_VERIFICÁVEL` e `IGNORADA_PELO_CODIGO`.
    - Registrar host e porta do `.env` como divergentes do endpoint local documentado pelo túnel quando aplicável, mostrando somente valores não sensíveis e explicando que a conectividade não foi testada.
    - Separar formato sintático válido de compatibilidade contextual e disponibilidade operacional; uma classificação não deve substituir a outra.
    - Distinguir variáveis comentadas da API HTTP de defaults efetivos (`127.0.0.1`, `8000`, CORS vazio e operador local).
    - Classificar diretório, túnel, banco, API-SOF, credenciais e presença de CSVs como dependências externas ou não verificáveis quando não houver evidência local suficiente.
    - _Requirements: 2.1, 2.2, 2.4, 2.5, 2.6, 3.4, 3.5_

  - [ ] 3.5 Limitar e documentar verificações dinâmicas
    - Manter o modo padrão estritamente estático, sem abrir túnel SSH, pool PostgreSQL, autenticação, API-SOF ou chamadas de rede.
    - Se houver suporte explícito a modo dinâmico, mantê-lo separado e limitado a verificações locais de leitura previamente autorizadas, sem credenciais e sem concluir saúde do serviço por socket aberto.
    - Registrar modo de execução, escopo, resultado, data e limitações de qualquer verificação dinâmica, sem dados sensíveis.
    - _Requirements: 2.6, 2.7, 3.2, 3.6_

  - [ ] 3.6 Gerar o relatório Markdown seguro e determinístico
    - Produzir cabeçalho com título, data/hora, fontes, modo estático e aviso de omissão de segredos.
    - Produzir resumo executivo com contagens por classificação e destaque da divergência endpoint/túnel, sem afirmar falha de conectividade.
    - Produzir tabela ordenada por catálogo ou nome com variável, função, origem, presença/estado seguro, formato, classificação, evidência e limitação.
    - Incluir seções separadas para defaults/comentadas, dependências externas não verificadas, ações recomendadas e limitações/evidências.
    - Recomendar rotação e armazenamento seguro para segredos em texto claro, sem reproduzi-los nem aplicar mudanças automaticamente.
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.6, 2.7, 3.6_

  - [ ] 3.7 Verificar o mesmo teste da condição do bug
    - **Property 1: Expected Behavior** - Diagnóstico seguro e contextual da configuração
    - Reexecutar o teste da tarefa 1, sem criar um teste substituto.
    - Confirmar classificação e evidência para divergência, ausência/default, invalidade e dependência externa.
    - Confirmar que nenhum segredo real ou sentinela, literal ou derivado reversível, aparece no relatório.
    - Confirmar que os arquivos de entrada permanecem byte a byte inalterados.
    - **RESULTADO ESPERADO**: o teste passa e demonstra que a condição do bug foi corrigida.
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7_

  - [ ] 3.8 Verificar os mesmos testes de preservação
    - **Property 2: Preservation** - Configuração e escopo operacional inalterados
    - Reexecutar os testes da tarefa 2, sem criar testes substitutos.
    - Comparar `Configuracao` antes e depois, snapshots de arquivos e ambiente, e contagem de operações externas.
    - Confirmar que defaults, precedência, validações, exigência tardia de credenciais e comportamento do endpoint local permanecem inalterados.
    - **RESULTADO ESPERADO**: todos os testes passam e não há regressão nem efeito externo não autorizado.
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

- [ ] 4. Validar o relatório final e o escopo do diagnóstico
  - Executar a auditoria no cenário atual usando cópia controlada quando necessário, sem imprimir ou registrar segredos reais.
  - Confirmar que o relatório destaca a divergência de host/porta em relação ao túnel documentado e mantém a ressalva de que conectividade não foi testada.
  - Confirmar cobertura de todas as variáveis relevantes, defaults, comentadas, desconhecidas, inválidas, ausentes e dependências externas.
  - Confirmar formato Markdown UTF-8, ordenação determinística, seções obrigatórias e ausência de linhas brutas, tokens, senhas, hashes, comprimentos e stack traces.
  - Confirmar por comparação de bytes/metadados que `.env` e `.env.example` não foram modificados e que nenhum código de produção foi alterado.
  - Confirmar que a saída contém somente diagnóstico, evidências e recomendações manuais, sem correção automática ou alteração de configuração.
  - _Requirements: 2.1, 2.2, 2.3, 2.6, 2.7, 3.6_

- [ ] 5. Checkpoint - Garantir que todos os testes e validações passam
  - Executar os testes unitários, property-based e de integração da auditoria em modo de execução única, sem modo watch.
  - Confirmar que a exploração da condição do bug passa após a implementação e que a preservação continua passando.
  - Confirmar que o relatório final é o único artefato de diagnóstico gerado e que nenhum arquivo de configuração ou código de produção foi alterado.
  - Registrar no relatório ou na entrega final quaisquer limitações que permaneçam não verificáveis sem túnel, banco, API, credenciais ou permissões externas.
  - _Requirements: 2.6, 2.7, 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

## Notes

- O plano não autoriza alterações em `.env`, `.env.example`, `src/` ou demais arquivos de produção.
- Testes devem usar fixtures temporárias e sentinelas, nunca os segredos reais do `.env`.
- A execução padrão é estática e não testa túnel, banco, API, credenciais, permissões ou existência de CSVs sem autorização explícita.
- A divergência do endpoint do banco deve ser documentada como contextual e dependente do ambiente, nunca como prova de falha de conectividade.
