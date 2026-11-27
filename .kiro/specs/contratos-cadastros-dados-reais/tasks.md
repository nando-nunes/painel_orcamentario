# Implementation Plan: Contratos e Cadastros com dados reais

## Overview

Linguagem: TypeScript (Next 16 / React 19), no diretório `front-end-next/`. Todos os caminhos abaixo são relativos a esse diretório. A ordem é: funções puras, hooks, tela Contratos, tela Cadastros e verificação final. Não há back-end novo; toda chamada usa `listarView` de `lib/api.ts`. Nesta etapa não há testes automatizados (vitest, fast-check e testing-library não são instalados); a verificação é `npx tsc --noEmit`, `npm run lint`, `npm run build` e conferência manual. `data/mock.ts` não é apagado: as telas só deixam de importá-lo.

## Tasks

- [x] 1. Implementar funções puras (sem dependência de React, `fetch` ou DOM)
  - [x] 1.1 Criar `lib/paginacao.ts`
    - Implementar `EstadoPagina`, `deslocamentoDaPagina`, `paginaDoDeslocamento`, `formatarIntervalo`, `podeVoltarPagina` e `podeAvancarPagina`
    - _Requirements: 1.2, 1.3, 8.1, 8.2, 8.3, 8.5, 8.6_

  - [x] 1.2 Criar `lib/buscaLocal.ts`
    - Implementar `textoBuscavel(contrato)` e `filtrarPorBusca(itens, termo, textoDe)` com comparação sem diferenciar caixa (pt-BR)
    - _Requirements: 3.1, 3.4, 3.5, 3.6_

  - [x] 1.3 Criar `lib/filtrosView.ts`
    - Implementar `SelecaoFiltro`, `filtroDeSelecao` e `combinarFiltros`; "Todos" e `null` não geram chave
    - _Requirements: 2.2, 2.3, 2.4, 9.5, 9.6_

  - [x] 1.4 Criar `lib/opcoesFiltro.ts`
    - Implementar `OpcaoOrgao` e `agruparOrgaos`: uma opção por `cod_orgao`, `desc_orgao` do primeiro registro não nulo, linhas sem `cod_orgao` ignoradas, ordenação por `desc_orgao` (pt-BR)
    - _Requirements: 2.1, 2.5_

  - [x] 1.5 Implementar as funções puras de opções de ano
    - Exportar `JANELA_ANOS_EXERCICIO = 5` e `gerarAnosDisponiveis(anoMaisRecente)` (ano mais recente e anteriores, em ordem decrescente) em módulo próprio importável pelo hook de ano, sem depender de React
    - _Requirements: 9.3, 9.4_

- [x] 2. Verificação intermediária das funções puras
  - Rodar `npx tsc --noEmit` em `front-end-next/` e corrigir erros; perguntar ao usuário se surgirem dúvidas.

- [x] 3. Implementar hooks de dados
  - [x] 3.1 Criar `hooks/useContratos.ts`
    - Chamar `listarView('contrato_atual', filtros, { limite: 100, deslocamento, incluir_total: true })` via `useApi`, com `deslocamento` vindo de `deslocamentoDaPagina`
    - _Requirements: 1.1, 1.2, 1.4, 1.5, 2.2, 2.3, 2.4, 10.1_

  - [x] 3.2 Criar `hooks/useContratoEventos.ts`
    - Chamar `listarView('contrato_evento', { nk_contrato })` somente quando houver contrato aberto
    - _Requirements: 5.1, 5.2, 5.5, 10.1_

  - [x] 3.3 Criar `hooks/useCatalogo.ts`
    - Hook genérico por recurso `catalogo_*` com filtros, página, `limite`, `incluir_total` e a opção `habilitado`
    - Com `habilitado === false`, não emitir requisição e manter `loading` verdadeiro para não exibir "Nenhum registro encontrado" prematuramente
    - _Requirements: 7.2, 7.5, 7.6, 8.1, 8.2, 9.3, 10.2_

  - [x] 3.4 Criar `hooks/useAnoExercicioDisponivel.ts`
    - Implementar `buscarAnoMaisRecente(recurso, coluna)` com `ordenar_por: ['-<coluna>']` e `limite: 1`, aceitando `ano_exercicio` e `ano_contrato`
    - Expor `{ anoMaisRecente, anos, pronto }`; `pronto` vira `true` também em falha ou resposta vazia, e nesse caso `anos` fica só com "Todos"
    - Reiniciar `pronto` quando o recurso mudar
    - _Requirements: 9.1, 9.3, 9.4_

  - [x] 3.5 Criar `hooks/useOrgaosContrato.ts`
    - Chamar `listarView('catalogo_orgao_unidade', {}, { limite: 1000, deslocamento: 0, incluir_total: true, ordenar_por: ['desc_orgao'] })`
    - Se `total` exceder o obtido, buscar páginas adicionais (`deslocamento` += 1000) com teto de 5 páginas
    - Agrupar com `agruparOrgaos`; em falha ou resposta vazia, devolver lista vazia sem bloquear a tela
    - Expor `{ orgaos, pronto }`
    - _Requirements: 2.1, 2.5, 10.1_

- [x] 4. Verificação intermediária dos hooks
  - Rodar `npx tsc --noEmit` em `front-end-next/` e corrigir erros; perguntar ao usuário se surgirem dúvidas.

- [x] 5. Reescrever `features/Contratos.tsx` com dados reais
  - [x] 5.1 Implementar listagem, paginação, filtros e busca local
    - Remover apenas o import de `data/mock.ts` (incluindo `CONTRATO_COORDENACOES`) e o filtro por coordenação; não apagar `data/mock.ts`
    - Estados `ano` (inicial "Todos"), `orgao` (inicial "Todos"), `pagina`, `busca`, `contratoAbertoNk`
    - `Filtro_Ano` com "Todos" inicial: a primeira carga não envia `ano_contrato` e não espera a descoberta do ano; opções via `useAnoExercicioDisponivel` com `contrato_atual` e `ano_contrato`
    - `Filtro_Orgao` via `useOrgaosContrato`, uma opção por `cod_orgao` com rótulo `desc_orgao`, mais "Todos"
    - Trocar ano ou órgão volta à página 1; filtros combinados via `combinarFiltros`
    - Busca local com `filtrarPorBusca` sobre a página carregada, mantida entre trocas de página e filtro, com aviso de que vale só para a página atual e contagem de correspondências; o termo nunca entra nos parâmetros da API
    - Exibir total, intervalo, indicador de carregamento, `ErroApi` e "Nenhum contrato encontrado"
    - _Requirements: 1.1–1.6, 2.1–2.6, 3.1–3.6, 10.1_

  - [x] 5.2 Implementar campos do contrato, eventos e modo somente leitura
    - Exibir os campos de 4.1; `formatBRL` nos `valor_*`; "—" para `null`; `Selo_Origem` com `cod_origem_dado`; `credores_pessoa_juridica` sem transformação; sem somar valores no navegador
    - Detalhe do contrato com `useContratoEventos`: carregamento, "Nenhum evento carregado", lista e `ErroApi` isolado, mantendo os dados do contrato visíveis
    - "Novo contrato" e "Salvar" desabilitados com o `Aviso_Somente_Leitura`; remover botões de excluir contrato e de remover aditamento; não importar nem chamar `createContrato`, `updateContrato`, `deleteContrato`
    - _Requirements: 4.1–4.6, 5.1–5.5, 6.1–6.5, 10.1_

- [x] 6. Reescrever `features/Cadastros.tsx` com dados reais
  - [x] 6.1 Implementar abas, paginação e filtro de exercício
    - Remover o import de `data/mock.ts`, o array fictício `dimensions` e o estado local; não apagar `data/mock.ts`
    - Definir `AbaCatalogoConfig` para as seis views (`recurso`, `label`, `temAnoExercicio`, `colunas`)
    - Estados `abaSelecionada`, `anoExercicio`, `pagina`; ao trocar de aba ou de filtro, voltar a `deslocamento=0`
    - Em abas com `ano_exercicio`, chamar `useAnoExercicioDisponivel` e passar `habilitado: pronto` a `useCatalogo`, de modo que a primeira requisição só saia depois do ano resolvido e já com `ano_exercicio` correto; ao trocar de aba, reiniciar `anoExercicio` e `pronto` para não reutilizar o ano da aba anterior
    - Em `catalogo_credor`, `habilitado` é sempre `true` e o `Filtro_Exercicio` fica oculto
    - `Filtro_Exercicio` com "Todos" (sem enviar `ano_exercicio`) e ano inicial igual ao mais recente
    - Paginação com `podeVoltarPagina`/`podeAvancarPagina`, total e intervalo; carregamento, `ErroApi` na aba ativa e "Nenhum registro encontrado"
    - _Requirements: 7.1, 7.2, 7.4, 7.5, 7.6, 7.7, 8.1–8.6, 9.1–9.6, 10.2_

  - [x] 6.2 Aplicar modo somente leitura e regra de credor
    - Remover botões de criar, editar e excluir e o `ProcessSlideOver` de edição
    - Em `catalogo_credor`, exibir só `credor_exibicao` e `cnpj_credor`, sem CPF; "—" para `null`
    - _Requirements: 7.3, 10.3_

- [x] 7. Verificação final
  - [x] 7.1 Executar tipagem, lint e build
    - Rodar `npx tsc --noEmit`, `npm run lint` e `npm run build` em `front-end-next/` e corrigir os problemas encontrados
    - Confirmar que não há erro de lint novo nos arquivos alterados
    - _Requirements: 10.4, 10.5, 10.6_

  - [x] 7.2 Conferência manual com API e Next no ar
    - Com a API FastAPI e o Next (`npm run dev`) iniciados pelo usuário, abrir `/contratos` e `/admin/cadastros`
    - Conferir: total de 4.964 contratos, paginação, filtros de ano e órgão (uma opção por órgão), busca local, eventos, as seis abas, filtro de exercício sem requisição dupla, fallbacks de ano e órgão, ausência de CPF e de chamadas que não sejam GET em `/api/smdhc/*`
    - Registrar o resultado e os desvios encontrados
    - _Requirements: 1.1–1.6, 2.1–2.5, 3.1–3.6, 5.1–5.5, 6.5, 7.1–7.7, 8.1–8.6, 9.1–9.6, 10.1–10.3_

## Notes

- Não há testes automatizados nesta etapa; as funções puras ficam sem dependência de React, `fetch` ou DOM para permitir testes futuros
- Cada tarefa referencia requisitos específicos para rastreabilidade
- As verificações intermediárias com `npx tsc --noEmit` substituem os checkpoints de testes
- A tarefa 7.2 depende de a API e o Next estarem em execução, iniciados manualmente pelo usuário

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2", "1.3", "1.4", "1.5"] },
    { "id": 1, "tasks": ["2"] },
    { "id": 2, "tasks": ["3.1", "3.2", "3.3", "3.4", "3.5"] },
    { "id": 3, "tasks": ["4"] },
    { "id": 4, "tasks": ["5.1", "6.1"] },
    { "id": 5, "tasks": ["5.2", "6.2"] },
    { "id": 6, "tasks": ["7.1"] },
    { "id": 7, "tasks": ["7.2"] }
  ]
}
```
