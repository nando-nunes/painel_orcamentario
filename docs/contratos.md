# Contratos entre Camadas do `smdhc_etl`

Este documento especifica os contratos (`Protocol`s, modelos e DTOs) de cada camada do pacote `smdhc_etl`, o mapeamento completo de cada `Endpoint` para pipelines, tabelas de destino e views públicas, as chaves naturais das 30 dimensões, as regras de normalização com exemplos reais, o mapeamento campo a campo dos quatro CSVs do Painel, o planejamento das requisições da API-SOF v4 e os contratos da API HTTP e da CLI.

---

## 1. Protocols e DTOs por Camada

### 1.1 Domínio (`smdhc_etl.domain`)

- **Tipos (`domain.tipos`):**
  - `ValorMonetario`: `Annotated[Decimal, Field(strict=True, max_digits=18, decimal_places=2, allow_inf_nan=False)]`.
  - `HashSha512`: `Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9a-f]{128}$")]`.
  - `Competencia(ano: int, mes: int)`: modelo imutável (`2003 <= ano <= 2100`, `1 <= mes <= 12`) com propriedade `inicio -> date(ano, mes, 1)`.
  - `MEMBRO_DESCONHECIDO = -1` e `TEXTO_NAO_INFORMADO = "Nao Informado"`.
  - `LARGURA_CODIGO`: larguras canônicas (`empresa=2`, `orgao=2`, `unidade=2`, `funcao=2`, `subfuncao=3`, `programa=4`, `projeto_atividade=4`, `categoria=1`, `grupo=1`, `modalidade=2`, `elemento=2`, `subelemento=2`).
- **Catálogo (`domain.catalogo`) e Dimensões (`domain.dimensoes`):**
  - `Endpoint` (`StrEnum` com os 31 códigos de `dw_smdhc.cfg_endpoint`) e `ESPECIFICACOES: Mapping[Endpoint, EspecificacaoEndpoint]`.
  - `Dimensao` (`StrEnum` com as 30 tabelas de dimensão que possuem membro `-1`), `ChaveNatural(dimensao, valores)`, `MembroDimensao(chave, atributos, inferido)` e `DIMENSOES: Mapping[Dimensao, EspecDimensao]`.
- **DTOs Transversais (`domain.modelos`):**
  - `PedidoExtracao(endpoint, parametros, finalidade, arquivo)`
  - `PaginaBruta(pedido, num_pagina, metodo, url_sem_credencial, http_status, status_sof, mensagem_sof, qtd_paginas, payload, registros, iniciado_em, finalizado_em)`
  - `RegistroRejeitado(tabela_destino, ordinal_registro, chave_registro, categoria_erro, mensagem_erro, dados_rejeitados)`
  - `ContextoCarga(id_carga, codigo_execucao, origem, tipo, iniciado_em)`
  - `ReferenciaRequisicao(id_carga, id_requisicao, endpoint, num_pagina, status_sof, id_raw)`
  - `ContagensCarga(requisicoes_total, requisicoes_sucesso, requisicoes_erro, registros_recebidos, registros_inseridos, registros_atualizados, registros_rejeitados)`
  - `ResumoCarga(id_carga, status, codigos_execucao, contagens, mensagens)`
  - `ContextoTransformacao(id_carga, id_requisicao, endpoint, origem, competencia, data_extracao, parametros, extraido_em, cod_empresa_escopo="01")`

### 1.2 Extratores (`smdhc_etl.extractors`)

- **`Extrator` (`Protocol`):** `extrair(self, pedido: PedidoExtracao) -> Iterator[PaginaBruta]`.
- **`ClienteSofApi`:** implementa `Extrator` para os 24 endpoints `SOF_API` (autenticação `Bearer` apenas no header, paginação de `pagina_inicial` (1 por padrão) até `qtdPaginas`, `json.loads(..., parse_float=Decimal)`, `SMDHC_SOF_API_MAX_TENTATIVAS` tentativas com backoff exponencial de 1 s em rede/timeout/408/429/5xx). A rota segue `EspecificacaoEndpoint.caminho`, que pode diferir do código do endpoint: o gateway diferencia maiúsculas e publica `compromissosPagar` como `/CompromissosPagar` (a rota minúscula responde HTTP 404). Esgotadas as tentativas, levanta `ErroRequisicao` com `url_sem_credencial`, `http_status` (`None` em rede/timeout), `iniciado_em`, `finalizado_em` e `recuperavel` (rede, timeout, 408, 429 e 5xx).
- **`LeitorArquivoPainel`** (`extractors.painel_csv`): implementa `Extrator` para os 4 arquivos CSV do Painel (`metodo = MetodoRequisicao.FILE`, uma `PaginaBruta` a cada `LINHAS_POR_PAGINA_PAINEL` = 5.000 linhas, numeradas de 1 a `qtd_paginas`; o arquivo inteiro é validado antes da primeira página), acompanhado de `ler_csv_painel(caminho)`, `inferir_endpoint(caminho)` e `data_extracao(caminho, fuso)`. Formato: UTF-8 com ou sem BOM (`cp1252` como alternativa), separador `;`, aspas `"` com aspas internas duplicadas e cabeçalho na primeira linha. Cada célula vira o tipo que o JSON trazia: inteiro sem zeros à esquerda → `int`, número com ponto (`78.1`) → `Decimal` e o resto → `str` (inclusive `"5149154,99"` e vazio); colunas `TXT_*`, `NOM_*`, `HIST_*`, `DESC*`, `TEXTO_*`, `COD_CPF_CNPJ_SOF` e `COD_NRO_PCSS_SOF*` ficam sempre `str`. `inferir_endpoint` trata hífens como `_` e ignora sufixos de cópia (`gestao-orcamentaria-dotacoes (5).csv`).
- **`EnvelopeSof` e `MetadadosSof`:** validação da resposta da API-SOF v4 aceitando `metadados` ou `metaDados` (case-insensitive) e localizando a lista de retorno por `lista_retorno`, `lista_alternativa` ou única chave do tipo `list`.

### 1.3 Transformadores (`smdhc_etl.transformers`)

- **`Transformador[L]` (`Protocol`):** `transformar(self, registros: Sequence[Mapping[str, ValorJson]], contexto: ContextoTransformacao) -> ResultadoTransformacao[L]`.
- **`ResultadoTransformacao[L]`:** `membros: list[MembroDimensao]`, `linhas: list[L]`, `rejeitados: list[RegistroRejeitado]`.
- **`TRANSFORMADORES: Mapping[Endpoint, type[Transformador[Any]]]`:** registro das 28 classes de transformador para os endpoints em escopo da Fase 1.

### 1.4 Banco de Dados (`smdhc_etl.db`)

- **`UnidadeDeTrabalho` (`Protocol`):** contexto transacional (`with uow:`) expondo `uow.carga: RepositorioCarga`, `uow.dimensoes: RepositorioDimensoes` e `uow.fatos: RepositorioFatos`. Faz `commit` se o bloco terminar sem exceção e `rollback` em caso de exceção.
- **`RepositorioCarga` (`Protocol`):** `inserir_carga`, `inserir_requisicao`, `inserir_payload`, `inserir_rejeitados`, `atualizar_status`.
- **`RepositorioDimensoes` (`Protocol`):** `resolver(self, membros: Sequence[MembroDimensao], *, id_carga: int) -> Mapping[ChaveNatural, int]`. Resolve recursivamente pais aninhados do mesmo exercício, preserva atributos já gravados quando `inferido=True` e versiona dimensões SCD2 (`d_credor` e `d_dotacao`).
- **`RepositorioFatos` (`Protocol`):** `inserir(self, tabela: str, linhas: Sequence[Mapping[str, Any]]) -> int` (via `COPY`, convertendo `ChaveNatural | None` ausente por `schema_dw.valor_sk_ausente`).
  `sincronizar_ponte(tabela, linhas, *, id_carga, colunas_grupo, grupos=None) -> int` mantém a vigência das pontes `b_*`: fecha (`ativo = FALSE`, `valido_ate`, `id_carga_fim`) os vínculos ativos do grupo que não vieram (ou cujo percentual/valor mudou) e insere os novos.
- **`RepositorioConsultas` (`Protocol`, `db.repositorios.consultas`):** leituras do ETL em `dw_smdhc` — `caminhos_natureza` (da categoria até `d_item_despesa`), `dotacoes_do_exercicio` (11 filtros de dotação: `PAINEL_DOTACOES` quando existe no exercício, senão empenhos `SOF_API`), `empenhos_da_competencia`, `contratos_do_exercicio` e `credores_inferidos` (fonte do planejador), `consultar_status` (`vw_qualidade_carga`) e `verificar_banco`.
- **`RepositorioLeitura` (`Protocol`):** `listar(view, filtros, ordenar_por, limite, deslocamento)`, `contar(view, filtros)` e `verificar_conexao()`.

### 1.5 Auditoria (`smdhc_etl.audit`), Pipelines (`smdhc_etl.pipelines`) e Serviços (`smdhc_etl.services`)

- **`RegistradorCarga` (`Protocol`):** `abrir`, `registrar_pagina`, `registrar_rejeitados`, `finalizar`, `encerrar_orfas`. Formato de `codigo_execucao`: `"<origem>:<endpoint>:<AAAA-MM>:<uuid8>"` (ou `"SEM_COMP"` quando sem competência, máximo de 100 caracteres).
- **`Pipeline` (`Protocol`):** `endpoints: ClassVar[frozenset[Endpoint]]` e `executar(self, pedido: PedidoCarga) -> ResumoCarga`.
- **`PlanejadorRequisicoes` (`Protocol`):** `planejar(self, endpoint: Endpoint, competencia: Competencia) -> Sequence[PedidoExtracao]`.
- **`ServicoLeitura` (`Protocol`):** `listar(self, recurso: str, consulta: ConsultaView) -> PaginaView` e `descrever(self) -> list[DescricaoView]`.
- **`ServicoCadastroContratos` (`Protocol`):** `aplicar(self, comando: ComandoCadastroContrato, operador: Operador) -> ResultadoMutacao`.

---

## 2. Catálogo de Endpoints → Pipeline → Tabelas DW → Views `api_smdhc`

A tabela abaixo lista todos os **28 endpoints em escopo na Fase 1** (`escopo_fase1=True`) e os **3 endpoints fora do escopo da Fase 1** (`escopo_fase1=False`), na ordem declarada em `dw_smdhc.cfg_endpoint`:

| Código do `Endpoint` | Origem | Método | Escopo Fase 1 | Módulo Pipeline | `tabelas_destino` (DDL / Catálogo) | Dimensões Produzidas (`DIMENSOES_SAIDA`) | Views de `api_smdhc` Alimentadas |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `PAINEL_DOTACOES` | `PAINEL` | `FILE` | Sim | `pipelines.dotacoes` (`PipelineDotacoes`) | `f_dotacao_sof_snapshot` | `d_dotacao`, `d_empresa`, `d_orgao`, `d_unidade`, `d_funcao`, `d_subfuncao`, `d_programa`, `d_projeto_atividade`, `d_categoria_despesa`..`d_subelemento`, `d_natureza_despesa`, `d_fonte_recurso`, `d_tipo_credito_orcamentario` | `vw_dotacao_atual`, `vw_execucao_orgao`, `vw_reconciliacao_painel_api_sof`, `vw_catalogo_*` |
| `PAINEL_RESERVAS` | `PAINEL` | `FILE` | Sim | `pipelines.reservas` (`PipelineReservas`) | `f_reserva_snapshot` | `d_reserva`, `d_dotacao` (inferido), estrutura, funcional, natureza, `d_fonte_recurso` | `vw_reserva_atual` |
| `PAINEL_EMPENHOS` | `PAINEL` | `FILE` | Sim | `pipelines.empenhos` (`PipelineEmpenhos`) | `f_empenho_snapshot_mensal` | `d_empenho`, `d_credor` (inferido), estrutura, funcional, natureza, `d_fonte_recurso` | `vw_empenho_mensal`, `vw_empenho_atual` |
| `PAINEL_LIQUIDACOES` | `PAINEL` | `FILE` | Sim | `pipelines.liquidacoes` (`PipelineLiquidacoes`) | `f_liquidacao` | `d_empresa`, `d_empenho` (inferido), `d_credor` (inferido) | `vw_liquidacao` |
| `despesas` | `SOF_API` | `GET` | Sim | `pipelines.dotacoes` (`PipelineDotacoes`) | `f_despesa_sof_snapshot` | `d_empresa`, `d_orgao`, `d_unidade`, funcional, `d_categoria_despesa`..`d_elemento`, `d_fonte_recurso` | `vw_despesa_sof`, `vw_reconciliacao_painel_api_sof` |
| `empenhos` | `SOF_API` | `GET` | Sim | `pipelines.empenhos` (`PipelineEmpenhos`) | `f_empenho_snapshot_mensal` | `d_empenho`, `d_credor` (inferido), estrutura, funcional, natureza, `d_fonte_recurso` | `vw_empenho_mensal`, `vw_empenho_atual` |
| `contratos` | `SOF_API` | `GET` | Sim | `pipelines.contratos` (`PipelineContratos`) | `f_contrato_snapshot`, `f_contrato_evento` | `d_contrato`, `d_empresa`, `d_orgao`, `d_tipo_contrato` | `vw_contrato_atual`, `vw_contrato_evento` |
| `despesasCredor` | `SOF_API` | `GET` | Sim | `pipelines.empenhos` (`PipelineEmpenhos`) | `f_despesa_credor_sof_snapshot` | `d_credor`, estrutura, funcional, `d_categoria_despesa`..`d_item_despesa`, `d_fonte_recurso` | `vw_despesa_credor` |
| `liquidacoes` | `SOF_API` | `GET` | Sim | `pipelines.liquidacoes` (`PipelineLiquidacoes`) | `f_liquidacao` | `d_empresa`, `d_empenho` (inferido) | `vw_liquidacao` |
| `movimentosReceita` | `SOF_API` | `GET` | Sim | `pipelines.receitas` (`PipelineReceitas`) | `f_movimento_receita_snapshot` | `d_empresa`, `d_conta_receita` (inferidos) | `vw_movimento_receita` |
| `credores` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_credor` | `d_credor` (SCD2) | `vw_catalogo_credor`, `vw_empenho_*`, `vw_despesa_credor`, `vw_liquidacao`, `vw_contrato_atual`, `vw_compromisso_pagar_atual` |
| `modalidades` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_modalidade` | `d_modalidade` | `vw_catalogo_natureza_despesa` |
| `contasReceita` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_conta_receita` | `d_conta_receita` | `vw_catalogo_conta_receita`, `vw_movimento_receita` |
| `funcoes` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_funcao` | `d_funcao` | `vw_catalogo_programatico` |
| `elementos` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_elemento` | `d_elemento` | `vw_catalogo_natureza_despesa` |
| `grupos` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_grupo_despesa` | `d_grupo_despesa` | `vw_catalogo_natureza_despesa` |
| `categorias` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_categoria_despesa` | `d_categoria_despesa` | `vw_catalogo_natureza_despesa` |
| `credoresDeContrato` | `SOF_API` | `GET` | Sim | `pipelines.contratos` (`PipelineContratos`) | `d_credor`, `b_contrato_credor` | `d_credor` (inferido), `d_contrato` (inferido) | `vw_contrato_atual`, `vw_catalogo_credor` |
| `subElementos` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_subelemento` | `d_subelemento` | `vw_catalogo_natureza_despesa` |
| `programas` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_programa` | `d_programa` | `vw_catalogo_programatico` |
| `fonteRecursos` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_fonte_recurso` | `d_fonte_recurso` | `vw_catalogo_fonte_recurso` |
| `projetosAtividades` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_projeto_atividade` | `d_projeto_atividade` | `vw_catalogo_programatico` |
| `empresas` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_empresa` | `d_empresa` | `vw_catalogo_orgao_unidade` |
| `subFuncoes` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_subfuncao` | `d_subfuncao` | `vw_catalogo_programatico` |
| `orgaos` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_orgao` | `d_orgao` | `vw_catalogo_orgao_unidade`, `vw_execucao_orgao` |
| `itensDespesa` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_item_despesa` | `d_item_despesa` | `vw_catalogo_natureza_despesa`, `vw_despesa_credor` |
| `unidades` | `SOF_API` | `GET` | Sim | `pipelines.catalogos` (`PipelineCatalogos`) | `d_unidade` | `d_unidade` | `vw_catalogo_orgao_unidade` |
| `compromissosPagar` | `SOF_API` | `GET` | Sim | `pipelines.compromissos` (`PipelineCompromissos`) | `f_compromisso_pagar_snapshot` | `d_compromisso_pagar`, `d_empenho` (inferido), `d_empresa`, `d_orgao`, `d_unidade` | `vw_compromisso_pagar_atual` |
| `PAINEL_EXECUCAO` | `PAINEL` | `FILE` | **Não** | *(fora de escopo Fase 1)* | `f_execucao_painel_snapshot` | — | `vw_execucao_anual` *(vazia na Fase 1)* |
| `PAINEL_CONTRATOS` | `PAINEL` | `FILE` | **Não** | *(fora de escopo Fase 1)* | `f_contrato_snapshot`, `f_contrato_mensal`, `f_contrato_evento`, `f_contrato_indice_anual` | — | `vw_contrato_mensal`, `vw_contrato_indice_anual` *(vazias na Fase 1)* |
| `CADASTRO_CONTRATOS` | `CADASTRO` | `FILE` | **Não** | `services.cadastro_contratos` *(apenas interface)* | `f_contrato_snapshot`, `f_contrato_mensal`, `f_contrato_evento`, `f_contrato_indice_anual` | — | `vw_contrato_atual`, `vw_contrato_mensal`, `vw_contrato_evento`, `vw_contrato_indice_anual` |

---

## 3. Chaves Naturais das 30 Dimensões e `chave_comum_sof`

### 3.1 Registro das 30 Dimensões (`DIMENSOES` e `transformers/dimensions.py`)

Toda dimensão de `DIMENSOES` possui o membro `-1` (`Nao Informado`) e um construtor em `smdhc_etl.transformers.dimensions`:

| `Dimensao` (Tabela) | PK (`coluna_sk`) | Construtor | Colunas de `chave_natural` | Pai Aninhado (mesmo ano) | SCD2 |
| --- | --- | --- | --- | --- | --- |
| `d_empresa` | `sk_empresa` | `chave_empresa(ano, cod_empresa)` | `(ano_exercicio, cod_empresa)` | Nenhum | Não |
| `d_orgao` | `sk_orgao` | `chave_orgao(ano, cod_empresa, cod_orgao)` | `(ano_exercicio, sk_empresa, cod_orgao)` | `d_empresa` | Não |
| `d_unidade` | `sk_unidade` | `chave_unidade(ano, cod_empresa, cod_orgao, cod_unidade)` | `(ano_exercicio, sk_orgao, cod_unidade)` | `d_orgao` → `d_empresa` | Não |
| `d_funcao` | `sk_funcao` | `chave_funcao(ano, cod_funcao)` | `(ano_exercicio, cod_funcao)` | Nenhum | Não |
| `d_subfuncao` | `sk_subfuncao` | `chave_subfuncao(ano, cod_subfuncao)` | `(ano_exercicio, cod_subfuncao)` | Nenhum | Não |
| `d_programa` | `sk_programa` | `chave_programa(ano, cod_programa)` | `(ano_exercicio, cod_programa)` | Nenhum | Não |
| `d_projeto_atividade` | `sk_projeto_atividade` | `chave_projeto_atividade(ano, cod_projeto_atividade)` | `(ano_exercicio, cod_projeto_atividade)` | Nenhum | Não |
| `d_categoria_despesa` | `sk_categoria_despesa` | `chave_categoria_despesa(ano, cod_categoria)` | `(ano_exercicio, cod_categoria)` | Nenhum | Não |
| `d_grupo_despesa` | `sk_grupo_despesa` | `chave_grupo_despesa(ano, cod_categoria, cod_grupo)` | `(ano_exercicio, sk_categoria_despesa, cod_grupo)` | `d_categoria_despesa` | Não |
| `d_modalidade` | `sk_modalidade` | `chave_modalidade(ano, cod_categoria, cod_grupo, cod_modalidade)` | `(ano_exercicio, sk_grupo_despesa, cod_modalidade)` | `d_grupo_despesa` | Não |
| `d_elemento` | `sk_elemento` | `chave_elemento(ano, ..., cod_elemento)` | `(ano_exercicio, sk_modalidade, cod_elemento)` | `d_modalidade` | Não |
| `d_subelemento` | `sk_subelemento` | `chave_subelemento(ano, ..., cod_subelemento)` | `(ano_exercicio, sk_elemento, cod_subelemento)` | `d_elemento` | Não |
| `d_item_despesa` | `sk_item_despesa` | `chave_item_despesa(ano, ..., cod_item_despesa)` | `(ano_exercicio, sk_subelemento, cod_item_despesa)` | `d_subelemento` | Não |
| `d_natureza_despesa` | `sk_natureza_despesa` | `chave_natureza_despesa(ano, cod_cta_desp_sof)` | `(ano_exercicio, nk_natureza)` | Nenhum (`sk_*` nos atributos) | Não |
| `d_fonte_recurso` | `sk_fonte_recurso` | `chave_fonte_recurso(ano, cod_fonte_recurso, ...)` | `(ano_exercicio, cod_fonte_recurso, cod_exercicio_fonte, cod_referencia, cod_destinacao_recurso, cod_vinculacao_recurso, cod_vinculacao_pmsp, cod_reduzido_fonte)` | Nenhum (`NULLS NOT DISTINCT`) | Não |
| `d_tipo_credito_orcamentario` | `sk_tipo_credito_orc` | `chave_tipo_credito_orcamentario(ano, cod)` | `(ano_exercicio, cod_tipo_credito_orcamentario)` | Nenhum | Não |
| `d_emenda` | `sk_emenda` | `chave_emenda(ano, cod_emenda)` | `(ano_exercicio, cod_emenda)` | Nenhum | Não |
| `d_administracao` | `sk_administracao` | `chave_administracao(cod_administracao)` | `(cod_administracao,)` | Nenhum | Não |
| `d_conta_receita` | `sk_conta_receita` | `chave_conta_receita(ano, cod_receita)` | `(ano_exercicio, cod_receita)` | Nenhum | Não |
| `d_credor` | `sk_credor` | `chave_credor(num_cpf_cnpj)` | `(num_cpf_cnpj,)` | Nenhum | **Sim** |
| `d_coordenacao` | `sk_coordenacao` | `chave_coordenacao(cod_coordenacao)` | `(cod_coordenacao,)` | Nenhum | Não |
| `d_politica` | `sk_politica` | `chave_politica(cod_politica)` | `(cod_politica,)` | Nenhum | Não |
| `d_tipo_contrato` | `sk_tipo_contrato` | `chave_tipo_contrato(cod_tipo_contrato)` | `(cod_tipo_contrato,)` | Nenhum | Não |
| `d_categoria_contrato` | `sk_categoria_contrato` | `chave_categoria_contrato(cod_categoria_contrato)` | `(cod_categoria_contrato,)` | Nenhum | Não |
| `d_origem_contrato` | `sk_origem_contrato` | `chave_origem_contrato(cod_origem_contrato)` | `(cod_origem_contrato,)` | Nenhum | Não |
| `d_dotacao` | `sk_dotacao` | `chave_dotacao(ano, nk_dotacao)` | `(ano_exercicio, nk_dotacao)` | Nenhum (`sk_*` nos atributos) | **Sim** |
| `d_reserva` | `sk_reserva` | `chave_reserva(ano, cod_reserva_sof)` | `(ano_reserva, cod_reserva_sof)` | Nenhum (`nk_reserva` pelo repo) | Não |
| `d_empenho` | `sk_empenho` | `chave_empenho(ano, cod_empresa, cod_empenho)` | `(ano_empenho, sk_empresa, cod_empenho)` | `d_empresa` (ano do empenho) | Não |
| `d_contrato` | `sk_contrato` | `chave_contrato(ano_contrato, cod_empresa, cod_contrato)` | `(nk_contrato,)` (`"AAAA|EE|CCC"`) | Nenhum (`sk_*` nos atributos) | Não |
| `d_compromisso_pagar` | `sk_compromisso` | `chave_compromisso_pagar(ano_empenho, cod_empresa, cod_empenho, ...)` | `(nk_compromisso,)` (`"AAAA|EE|EEE|DOC|ANO_NLP|NR_NLP"`) | Nenhum (`sk_*` nos atributos) | Não |

### 3.2 Formato de `chave_comum_sof`

A coluna `chave_comum_sof` (`d_dotacao`, `f_despesa_sof_snapshot` e `f_despesa_credor_sof_snapshot`) permite reconciliar os saldos do Painel com a API-SOF na view `api_smdhc.vw_reconciliacao_painel_api_sof`. O formato canônico tem 8 segmentos separados por ponto:

```text
OO.UU.FF.SSS.PPPP.AAAA.CGMMEE.FF
```

Onde:
- `OO`: código do órgão (`2` dígitos, ex.: `"08"`, `"78"`).
- `UU`: código da unidade orçamentária (`2` dígitos, ex.: `"10"`).
- `FF`: código da função (`2` dígitos, ex.: `"08"`, `"14"`).
- `SSS`: código da subfunção (`3` dígitos, ex.: `"241"`, `"422"`).
- `PPPP`: código do programa (`4` dígitos, ex.: `"3024"`).
- `AAAA`: código do projeto/atividade (`4` dígitos, ex.: `"2100"`).
- `CGMMEE`: prefixo de 6 dígitos da natureza da despesa concatenando categoria (`1`), grupo (`1`), modalidade (`2`) e elemento (`2`) (ex.: `"339039"`).
- `FF` (final): código reduzido da fonte de recurso (`2` dígitos, ex.: `"00"`, `"08"`).

---

## 4. Regras de Normalização e Hashes (`smdhc_etl.utils`)

### 4.1 Parsers (`utils.parsers`)

| Função | Regra de Conversão | Exemplos Válidos (`entrada → saída`) | Exemplos Rejeitados (`ErroNormalizacao`) |
| --- | --- | --- | --- |
| `valor_monetario(valor)` | Aceita `str` brasileiro com vírgula (1–2 casas, sem milhar), `int` ou `Decimal` (até 2 casas). Quantiza em `Decimal("0.01")`. `""` e `None` → `None`. | `"61511,59" → Decimal("61511.59")`<br>`90000 → Decimal("90000.00")`<br>`0 → Decimal("0.00")`<br>`"" → None` | `1.5` (`float`), `"1,234"` (3 casas), `"61511.59"` (ponto), `True` |
| `codigo(valor, largura)` | Aceita `int >= 0` ou `str` só de dígitos; preenche zeros à esquerda até `largura` sem truncar códigos maiores. | `(8, 2) → "08"`<br>`(241, 3) → "241"`<br>`(4023, 4) → "4023"`<br>`("", 2) → None` | `(Decimal("8.1"), 2)`, `("A1", 2)`, `(-1, 2)` |
| `fonte_recurso(valor)` | Forma estruturada com pontos devolvida intacta; forma curta numérica preenchida com zeros à esquerda até no mínimo 2 dígitos. | `"00.1.500.9001" → "00.1.500.9001"`<br>`8 → "08"`<br>`"8" → "08"` | `Decimal("8.1")`, `"00.1.a"`, `"8."` |
| `conta_despesa(valor)` | Aceita `int` ou `str` de 6 a 8 dígitos numéricos, **sem** preenchimento de zeros. | `33903900 → "33903900"`<br>`"339039" → "339039"` | `33503` (5 dígitos), `"33.50.39"` |
| `orgao_unidade(valor)` | Separa `Decimal` ou `str` `<orgao>.<unidade>` preenchendo zero à esquerda no órgão (2 dígitos) e zero à direita na unidade (2 dígitos). | `Decimal("78.1") → ("78", "10")`<br>`Decimal("8.01") → ("08", "01")`<br>`Decimal("34.0") → ("34", "00")` | `78` (`int` sem fração), `78.1` (`float`), `"78,1"` |
| `data(valor)` | Aceita `"AAAA-MM-DD"`, `"AAAA-MM-DDTHH:MM:SS"` (descarta hora) e `"dd/mm/aaaa"`. | `"2026-11-04" → date(2026, 11, 4)`<br>`"04/11/2026" → date(2026, 11, 4)` | `"2026-02-30"`, `20261104` |
| `data_hora(valor, fuso)` | Aceita ISO 8601 com hora (1–6 casas de microssegundos); aplica `fuso` quando ingênuo ou converte para `fuso` quando tem offset. | `"2026-10-29T12:12:51.232562" → datetime(..., tzinfo=fuso)` | `"2026-10-28"` (sem hora) |
| `documento(valor)` | Remove `.`, `/` e `-` de `str`; exige exatamente 11 (CPF) ou 14 (CNPJ) dígitos. Recusa `int`. | `"50.076.064/0001-44" → "50076064000144"`<br>`"123.456.789-09" → "12345678909"` | `12345678909` (`int`), `"123.456.789"` |
| `processo_digitos(valor)` | Remove `.`, `/` e `-` e converte para `int` (`BIGINT`). Sequências só de zeros (`"0000-0.000.000-0"`, `0`) viram `None`. | `"6074.2025/0008665-5" → 6074202500086655`<br>`"0000-0.000.000-0" → None` | Mais de 18 dígitos, `"6074/ABC"` |
| `indicador(valor)` | Normaliza `"S"`/`"N"` (case-insensitive, com `strip`) ou `bool` para `"S"` ou `"N"`. | `"s" → "S"`, `True → "S"`, `"" → None` | `"SIM"`, `1`, `"X"` |

### 4.2 JSON Canônico e Hashes (`utils.hashes`)

- **`json_canonico(valor) -> bytes`:** serializa em UTF-8 com chaves ordenadas lexicograficamente em qualquer nível, separadores `","` e `":"` sem espaços, `ensure_ascii=False` e `Decimal` formatado em notação fixa (`format(d, "f")`) sem normalizar escala. Recusa `float`, `NaN` e `Infinity`.
- **`sha512_hex(dados)`:** retorna `HashSha512` (128 hex minúsculos).
- **`hash_parametros(parametros)`:** `sha512_hex(json_canonico(dict(parametros)))` — usado tanto em `etl_requisicao.hash_parametros` quanto em `hash_filtros` das tabelas de despesa.
- **`hash_payload(payload)`:** `sha512_hex(json_canonico(payload))` — gravado em `stg_raw_json.hash_payload`.
- **`hash_registro(registro)`:** `sha512_hex(json_canonico(registro))` — gravado em `hash_registro` nas tabelas fato.
- **`hash_atributos(atributos)`:** `sha512_hex(json_canonico(...))` convertendo referências `ChaveNatural` para `{"dimensao": ..., "valores": [...]}` — gravado em `hash_atributos` nas dimensões.

### 4.3 Proteção de CPF (`utils.lgpd`)

Cada função devolve uma cópia. O CPF dos testes (`529.982.247-25`) é um exemplo público, não é de pessoa real.

| Função | Regra | Exemplo |
| --- | --- | --- |
| `cpf_valido(valor)` | 11 dígitos, com ou sem `.` e `-`, com os dois dígitos verificadores corretos. Recusa sequências de um dígito só. | `"52998224725" → True`, `"52998224726" → False` |
| `mascarar_texto(texto)` | Troca por `[CPF protegido]` o CPF com pontuação (sempre) e os 11 dígitos seguidos que passam na conta do CPF. Não toca CNPJ nem números de 11 dígitos que não fecham a conta (fatura, processo). | `"CPF 529.982.247-25" → "CPF [CPF protegido]"` |
| `mascarar_nome_credor(nome)` | Tira o CPF do fim do nome de MEI, mesmo sem dígito verificador válido. Trata cada nome de uma lista separada por `;`. Se só sobra o CPF, devolve `Pessoa Fisica`. | `"JOSE DA SILVA 52998224725" → "JOSE DA SILVA"` |
| `mascarar_json(valor)` | Em objeto JSON, chave de documento (`numCpfCnpj`, `COD_CPF_CNPJ_SOF`, `cpfCnpjCredor`) com valor que não é CNPJ vira `[CPF protegido]`, e os nomes do credor no mesmo objeto (`txtRazaoSocial`, `NOM_RZAO_SOCI_SOF`, `razaoSocialCredor`, `txtNomeFantasia`) viram `Pessoa Fisica`. Os demais textos passam por `mascarar_texto`. | `{"numCpfCnpj": "52998224725", "txtRazaoSocial": "JOSE"} → {"numCpfCnpj": "[CPF protegido]", "txtRazaoSocial": "Pessoa Fisica"}` |

Onde se aplica: `ServicoLeituraPadrao` (colunas `credor_exibicao`, `credores_pessoa_juridica` e `nome_fantasia_publico` de qualquer view, em `COLUNAS_NOME_CREDOR`) e `ServicoPainelCargasPadrao` (`dados_rejeitados`, `chave_registro` e `motivo_erro` em `GET /painel/api/cargas/{id_carga}` e `GET /painel/api/exportar/erros`). Requisições e cargas não passam pela máscara por valor: 161 hashes de `etl_requisicao` têm 11 dígitos seguidos que passam na conta do CPF.

---

## 5. Mapeamento Campo a Campo dos 4 CSVs do PAINEL

### 5.1 `PAINEL_DOTACOES` (`RegistroDotacaoPainel` → `d_dotacao`, dimensões e `f_dotacao_sof_snapshot`)

| Coluna do CSV | Tipo Bruto | Destino em Dimensões (`d_*`) | Destino em `f_dotacao_sof_snapshot` | Parser / Regra |
| --- | --- | --- | --- | --- |
| `DOTACAO_FORMATADA` | `str` | `d_dotacao.nk_dotacao` e `cod_dotacao_formatado` | `sk_dotacao = chave_dotacao(ano, DOTACAO_FORMATADA)` | Texto estrito |
| `DOTACAO_FORMATADA_RESUMIDA` | `str` | `d_dotacao.dotacao_formatada_resumida` | — | Texto |
| `DOTACAO_ORIGEM` | `str` | `d_dotacao.dotacao_origem` | — | Texto |
| `DOTACAO_RESUMIDA` | `str` | `d_dotacao.dotacao_resumida` | — | Texto |
| `COD_IDT_DOTA` | `int` | `d_dotacao.cod_idt_dota_sof` | — | `int` |
| `DT_CRIA_DOTA` | `str` | `d_dotacao.dt_cria_dotacao` | — | `parsers.data` |
| `CRIADO_EM` | `str` | `d_dotacao.criado_na_origem_em` | — | `parsers.data_hora` |
| `IND_ACTC_REDC`, `IND_CNTR_COTA_PESL`, `IND_COTA_PESL`, `IND_DOTA_LQDD_PAGO`, `IND_EMND_ORCM`, `IND_DVDA_PUBC`, `IND_LANC_RCTA` | `str` | `d_dotacao.ind_*` (mesmo sufixo) | — | `parsers.indicador` |
| `COD_ORG_EMP` / `TXT_ORG_EMP` | `int` / `str` | `d_orgao` (`cod_orgao`, `desc_orgao`) e `d_dotacao.sk_orgao` | — | `codigo(v, 2)` |
| `COD_UNID_ORCM_SOF` / `TXT_UNID_ORCM` | `int` / `str` | `d_unidade` (`cod_unidade`, `desc_unidade`) e `d_dotacao.sk_unidade` | — | `codigo(v, 2)` |
| `COD_FCAO_GOVR` / `TXT_FCAO_GOVR` | `int` / `str` | `d_funcao` (`cod_funcao`, `desc_funcao`) e `d_dotacao.sk_funcao` | — | `codigo(v, 2)` |
| `COD_SUB_FCAO_GOVR` / `TXT_SUB_FCAO_GOVR` | `int` / `str` | `d_subfuncao` (`cod_subfuncao`, `desc_subfuncao`) e `d_dotacao.sk_subfuncao` | — | `codigo(v, 3)` |
| `COD_PGM_GOVR` / `TXT_PGM_GOVR` | `int` / `str` | `d_programa` (`cod_programa`, `desc_programa`) e `d_dotacao.sk_programa` | — | `codigo(v, 4)` |
| `COD_PROJ_ATVD_SOF` / `TXT_PROJ_ATVD` | `int` / `str` | `d_projeto_atividade` e `d_dotacao.sk_projeto_atividade` (`proj_ativ_descricao`) | — | `codigo(v, 4)` |
| `COD_CTA_DESP` / `TXT_CTA_DESP` | `int` / `str` | `d_natureza_despesa` (`nk_natureza`, `cod_cta_desp_sof`, `desc_natureza`), hierarquia (`d_categoria_despesa`..`d_subelemento`) e `d_dotacao.sk_natureza_despesa` | — | `parsers.conta_despesa` |
| `COD_FONT_REC`, `COD_EX_FONT_REC`, `COD_DSTN_REC`, `COD_VINC_REC_PMSP`, `TXT_FONT_REC` | `int` / `str` | `d_fonte_recurso` e `d_dotacao.sk_fonte_recurso` | — | `parsers.fonte_recurso` |
| `COD_TIP_CRED_ORCM` | `int` | `d_tipo_credito_orcamentario` e `d_dotacao.sk_tipo_credito_orc` | — | `str(v)` |
| `VAL_DOTA_AUTR` | `str \| int` | — | `vl_orcado_ano` | `parsers.valor_monetario` |
| `VAL_TOT_CRED_SPLM` | `str \| int` | — | `vl_suplementado` | `parsers.valor_monetario` |
| `VAL_TOT_CRED_ESPC` | `str \| int` | — | `vl_credito_especial` | `parsers.valor_monetario` |
| `VAL_TOT_CRED_EXT` | `str \| int` | — | `vl_credito_extraordinario` | `parsers.valor_monetario` |
| `VAL_TOT_REDC` | `str \| int` | — | `vl_reduzido` | `parsers.valor_monetario` |
| `ORCADO_ATUAL` | `str \| int` | — | `vl_orcado_atualizado` | `parsers.valor_monetario` |
| `VAL_TOT_CNGL` | `str \| int` | — | `vl_congelado` | `parsers.valor_monetario` |
| `VAL_TOT_BLOQ_DECR` | `str \| int` | — | `vl_bloqueado_decreto` | `parsers.valor_monetario` |
| `ORCADO_DISPONIVEL` | `str \| int` | — | `vl_disponivel` | `parsers.valor_monetario` |
| `VAL_SLDO_RESV_DOTA` | `str \| int` | — | `vl_saldo_reserva_dotacao` | `parsers.valor_monetario` |
| `SALDO_RESERVADO` | `str \| int` | — | `vl_saldo_reservado` | `parsers.valor_monetario` |
| `VAL_TOT_EPH` | `str \| int` | — | `vl_total_empenhado_bruto` | `parsers.valor_monetario` |
| `VAL_TOT_CANC_EPH` | `str \| int` | — | `vl_total_cancelado_empenho` | `parsers.valor_monetario` |
| `SALDO_EMPENHADO` | `str \| int` | — | `vl_saldo_empenhado` | `parsers.valor_monetario` |
| `VAL_TOT_LQDC_EPH` | `str \| int` | — | `vl_liquidado` | `parsers.valor_monetario` |
| `VAL_TOT_PGTO_DOTA` | `str \| int` | — | `vl_pago_exercicio` | `parsers.valor_monetario` |
| `SALDO_DOTACAO` | `str \| int` | — | `vl_saldo_dotacao` | `parsers.valor_monetario` |

### 5.2 `PAINEL_RESERVAS` (`RegistroReservaPainel` → `d_reserva` e `f_reserva_snapshot`)

| Coluna do CSV | Tipo Bruto | Destino em `d_reserva` / Dimensões | Destino em `f_reserva_snapshot` | Parser / Regra |
| --- | --- | --- | --- | --- |
| `ANO_RESV`, `COD_RESV_DOTA_SOF` | `int`, `int` | `d_reserva` (`ano_reserva`, `cod_reserva_sof`) | `sk_reserva = chave_reserva(ANO_RESV, COD_RESV_DOTA_SOF)` | `int > 0` |
| `DT_EFET_RESV` | `str` | `d_reserva.data_efetivacao` | — | `parsers.data` |
| `COD_NRO_PCSS_SOF` / `PROCESSO_SOF` | `str` / `str \| int` | `d_reserva.cod_processo` / `d_reserva.processo_sof` | — | Texto / `parsers.processo_digitos` |
| `HIST_RESV`, `FONTE_RELATORIO`, `EIXO_TEMATICO`, `CRIADO_EM` | `str` | `d_reserva.historico_reserva`, `fonte_relatorio`, `eixo_tematico`, `criado_na_origem_em` | — | Texto / `parsers.data_hora` |
| `DOTACAO_FORMATADA`, `DOTACAO_FORMATADA_RESUMIDA`, `DOTACAO_ORIGEM`, `DOTACAO_RESUMIDA` | `str` | `d_reserva.dotacao_*` e `d_dotacao` (inferido) | `sk_dotacao = chave_dotacao(ano_referencia, DOTACAO_FORMATADA)` | Texto |
| `COD_ORG_EMP`, `COD_UNID_ORCM_SOF`, `ORGDESC`, `TXT_UNID_ORCM` | `int` / `str` | `d_orgao`, `d_unidade` | `sk_orgao`, `sk_unidade` | `codigo(v, 2)` |
| `COD_ORG_EMP_EXEC`, `COD_UNID_ORCM_SOF_EXEC`, `TXT_ORG_EMP_EXECT`, `TXT_UNID_ORCM_EXECT` | `int` / `str` | `d_orgao`, `d_unidade` | `sk_orgao_executor`, `sk_unidade_executora` | `codigo(v, 2)` |
| `COD_FCAO_GOVR`, `COD_SUB_FCAO_GOVR`, `COD_PGM_GOVR`, `COD_PROJ_ATVD_SOF` (+ `TXT_*`) | `int` / `str` | `d_funcao`, `d_subfuncao`, `d_programa`, `d_projeto_atividade` | `sk_funcao`, `sk_subfuncao`, `sk_programa`, `sk_projeto_atividade` | `codigo` (`2, 3, 4, 4`) |
| `COD_CTA_DESP`, `COD_CATG_ECMC`, `COD_GRUP_DESP`, `COD_MODL_APLC`, `COD_ELEM_DESP`, `COD_SUB_ELEM_CONTA_DESP` | `int` | `d_natureza_despesa` e hierarquia | `sk_natureza_despesa` | `conta_despesa` e `codigo` |
| `COD_FONT_REC` | `str` | `d_fonte_recurso` | `sk_fonte_recurso` | `parsers.fonte_recurso` |
| `VL_RESV`, `VL_TRANSF_RESV`, `VL_CANC_RESV`, `VL_EPH`, `VL_SALDO_RESV` | `str \| int` | — | `vl_reservado`, `vl_transferido_reserva`, `vl_cancelado_reserva`, `vl_empenhado`, `vl_saldo_reserva` | `parsers.valor_monetario` |

### 5.3 `PAINEL_EMPENHOS` (`RegistroEmpenhoPainel` → `d_empenho` e `f_empenho_snapshot_mensal`)

| Coluna do CSV | Tipo Bruto | Destino em `d_empenho` / Dimensões | Destino em `f_empenho_snapshot_mensal` | Parser / Regra |
| --- | --- | --- | --- | --- |
| `ANO_EPH`, `COD_EPH`, `COD_EMP_PMSP`, `NOM_EMP_SOF` | `int`, `str` | `d_empenho` (`ano_empenho`, `cod_empenho`, `sk_empresa`) | `sk_empenho = chave_empenho(ANO_EPH, cod_empresa, COD_EPH)` | `codigo(v, 2)` / `int > 0` |
| `COD_IDT_EPH`, `COD_TIP_EPH_SOF`, `COD_TIP_DOC`, `COD_IDT_MODL_LICI`, `COD_MODL_LICI_SOF`, `TXT_MODL_LICI` | `int` / `str` | `d_empenho` (`cod_idt_empenho_sof`, `cod_tipo_empenho_sof`, `cod_tipo_documento`, `cod_idt_modalidade_licitacao`, `cod_modalidade_licitacao_sof`, `desc_modalidade_licitacao`) | — | Texto / `int` |
| `DT_EPH`, `CRIADO_EM`, `ATUALIZADO_EM` | `str` | `d_empenho` (`data_emissao`, `criado_na_origem_em`, `atualizado_na_origem_em`) | — | `parsers.data` / `data_hora` |
| `COD_NRO_PCSS_SOF`, `PROCESSO_SOF`, `TXT_OBS_EPH`, `COD_CAR`, `DESC_CAR`, `FONTE_RELATORIO`, `EIXO_TEMATICO` | `str \| int` | `d_empenho` (`cod_processo`, `processo_sof`, `objeto`, `cod_car`, `desc_car`, `fonte_relatorio`, `eixo_tematico`) | — | Texto / `processo_digitos` |
| `TXT_DOTACAO_FMT`, `DOTACAO_FORMATADA_RESUMIDA`, `DOTACAO_ORIGEM`, `DOTACAO_RESUMIDA`, `COD_IDT_DOTA` | `str` / `int` | `d_empenho` (`dotacao_formatada`, `dotacao_formatada_resumida`, `dotacao_origem`, `dotacao_resumida`) | `nk_dotacao_origem` (`DOTACAO_ORIGEM`) | Texto |
| `COD_CPF_CNPJ_SOF`, `NOM_RZAO_SOCI_SOF`, `COD_NAT_CRDR`, `COD_IDT_CRDR_SOF` | `str` / `int` | `d_credor` (inferido) | `sk_credor` | `parsers.documento` |
| `COD_ORG_EMP_EXECT`, `COD_UNID_ORCM_SOF_EXECT`, `TXT_ORG_EMP_EXECT`, `TXT_UNID_ORCM_EXECT` | `int` / `str` | `d_orgao`, `d_unidade` | `sk_orgao_executor`, `sk_unidade_executora` | `codigo(v, 2)` |
| `COD_FCAO_GOVR`, `COD_SUB_FCAO_GOVR`, `COD_PGM_GOVR`, `COD_PROJ_ATVD_SOF_P` (+ `COD_IDT_*` e `TXT_*`) | `int` / `str` | `d_funcao`, `d_subfuncao`, `d_programa`, `d_projeto_atividade` | `sk_funcao`, `sk_subfuncao`, `sk_programa`, `sk_projeto_atividade` | `codigo` (`2, 3, 4, 4`) |
| `COD_CTA_DESP`, `COD_CATG_ECMC`, `COD_GRUP_DESP`, `COD_MODL_APLC`, `COD_ELEM_DESP`, `COD_SUB_ELEM_DESP`, `COD_SUB_ELEM_CONTA_DESP`, `IND_CTA_SINT_ANLT`, `TXT_CTA_DESP`, `TXT_SUB_ELEM`, `COD_ITEM_DESP_SOF`, `TXT_ITEM_DESP`, `COD_IDT_CTA_DESP`, `COD_IDT_CTA_DESP1`, `COD_IDT_SUB_ELEM`, `COD_IDT_ITEM_DESP` | `int` / `str` | `d_natureza_despesa` e hierarquia | `sk_natureza_despesa` | `conta_despesa` e `codigo` |
| `COD_FONT_REC`, `TXT_FONT_REC`, `COD_IDT_FONT_REC`, `COD_FONT_REC_EXEC`, `TXT_FONT_REC_EXEC` | `str` / `int` | `d_fonte_recurso` | `sk_fonte_recurso`, `sk_fonte_recurso_exec` | `parsers.fonte_recurso` |
| `VAL_TOT_EPH`, `VAL_TOT_CANC_EPH`, `VAL_TOT_LQDC_EPH`, `VAL_TOT_PAGO_EPH`, `VAL_TOT_A_LIQ_EPH`, `VAL_TOT_A_PAG_EPH` | `str \| int` | — | `val_total_empenhado`, `val_anulado_empenho`, `val_liquidado`, `val_pago_exercicio`, `val_a_liquidar`, `val_a_pagar` | `parsers.valor_monetario` |

### 5.4 `PAINEL_LIQUIDACOES` (`RegistroLiquidacaoPainel` → `d_empenho`, `d_credor` e `f_liquidacao`)

| Coluna do CSV | Tipo Bruto | Destino em Dimensões | Destino em `f_liquidacao` | Parser / Regra |
| --- | --- | --- | --- | --- |
| `ANO_EPH`, `COD_EPH`, `COD_IDT_EMP_SOF` | `int \| str \| None`, `int` | `d_empenho` (inferido, Ajuste 2) | `sk_empenho`, `ano_empenho`, `cod_empenho_origem` | `chave_empenho` (ausente → `None` → `-1`; inválido → rejeitado) |
| `COD_CPF_CNPJ_SOF`, `NOM_RZAO_SOCI_SOF` | `str` | `d_credor` (inferido) | `sk_credor` | `parsers.documento` |
| `COD_IDT_EPH_MVTO`, `COD_NLP`, `COD_NLP_CANC` | `int` | — | `cod_idt_eph_mvto` (e `cod_liquidacao`), `cod_nlp`, `cod_nlp_canc` | `int` |
| `DT_MVTO_EPH`, `DT_INIC_RLZC_LQDC`, `DT_FIM_RLZC_LQDC`, `DT_PREV_PGTO`, `DT_PGTO` | `str` | — | `data_movimento`, `data_inicio_realizacao`, `data_fim_realizacao`, `data_previsao_pagamento`, `data_pagamento` | `parsers.data` |
| `COD_NRO_PCSS_SOF`, `PROCESSO_SOF`, `COD_NRO_PCSS_SOF_NE`, `PROCESSO_SOF_NE` | `str`, `str \| int` | — | `cod_processo_liquidacao`, `processo_sof`, `cod_processo_ne`, `processo_sof_ne` | Texto / `processo_digitos` |
| `ORGAOUNIDADE`, `ORGUNEXECUTORA` | `Decimal \| str` (`78.1`, `"08.10"`) | — | `orgao_unidade_origem`, `orgao_unidade_executora` | `parsers.orgao_unidade` (`"78.10"`) |
| `COD_REC_SOF`, `COD_CTA_DESP`, `COD_SUB_ELEM_DESP`, `TXT_DCR_DOC_LQDD`, `B2`, `B3` | `int` / `str` (`COD_SUB_ELEM_DESP`: `str \| int`, ex. `"05"`) | — | `cod_receita_sof`, `cod_conta_despesa`, `cod_subelemento_despesa`, `txt_descricao_doc_liquidado`, `ind_b2`, `ind_b3` | `conta_despesa` / `int` / texto |
| `VAL_MVTO_EPH`, `VAL_ESTN_MVTO`, `VL_INSS`, `VL_IRRF`, `VL_ISS`, `VL_OUTROS`, `VL_LIQUIDO`, `VL_LIQUIDO_CANC`, `VALOR_BRUTO_CANC` | `str \| int` | — | `val_transacao`, `val_estorno_movimento`, `vl_inss`, `vl_irrf`, `vl_iss`, `vl_outros`, `vl_liquido`, `vl_liquido_canc`, `valor_bruto_canc` | `parsers.valor_monetario` |
| `CODIGO_RETENCAO_IR`, `DESCRICAO_RETENCAO_IR`, `NUMERO_LANCAMENTO_IR`, `ANO_LANCAMENTO_IR`, `NUMERO_GUIA_IR`, `ANO_GUIA_IR`, `CODIGO_MOTIVO_ISENCAO_IR`, `TEXTO_MOTIVO_ISENCAO_IR` | `str \| int` | — | Colunas homônimas de IR em `f_liquidacao` | `int` / texto |
| `COD_IDT_OPEA`, `ATUALIZADO_POR`, `ATUALIZADO_EM` | `str` | — | `cod_idt_operador`, `atualizado_por`, `atualizado_na_origem_em` | Texto / `parsers.data_hora` |

---

## 6. Planejamento das Requisições SOF e Ordem de Execução

### 6.1 Fontes dos Parâmetros (`PlanejadorRequisicoes`)

Notação das fontes:
- **`[C]` Catálogo (`ESPECIFICACOES`):** parâmetros obrigatórios do DDL.
- **`[T]` Competência (`Competencia`):** `ano` e `mes` mapeados para `chave_ano` e `chave_mes`.
- **`[E]` Escopo (`Configuracao`):** `codEmpresa` (`escopo_empresa = "01"`) e `codOrgao` (`escopo_orgaos = ("08", "34", "78", "90")`, um pedido por órgão).
- **`[B]` Banco (dados já carregados em fase anterior):** combinações lidas do DW.

| Endpoint `SOF_API` | Parâmetros Enviados e Fonte |
| --- | --- |
| `empresas` | `[C, T] anoExercicio`; `[E] codEmpresa` |
| `orgaos` | `[C, T] anoExercicio`; `[E] codEmpresa`; `[E] codOrgao` (uma requisição por órgão) |
| `unidades` | `[C, T] anoExercicio`; `[C, E] codOrgao` (uma por órgão); `[E] codEmpresa` |
| `funcoes`, `subFuncoes`, `programas`, `projetosAtividades`, `fonteRecursos`, `contasReceita`, `categorias` | `[C, T] anoExercicio` (catálogo completo do exercício) |
| `grupos` | `[C, T] anoExercicio`; `[B] codCategoria` (uma por categoria do exercício) |
| `modalidades` | `[C, T] anoExercicio`; `[B] codCategoria, codGrupo` |
| `elementos` | `[C, T] anoExercicio`; `[B] codCategoria, codGrupo, codModalidade` |
| `subElementos` | `[C, T] anoExercicio`; `[C, B] codCategoria, codGrupo, codModalidade, codElemento` |
| `itensDespesa` | `[C, T] anoExercicio`; `[C, B] codCategoria, codGrupo, codModalidade, codElemento, codSubElemento` |
| `despesas` | `[C, T] anoDotacao, mesDotacao`; `[E] codEmpresa`; `[B]` uma requisição por combinação distinta dos 11 filtros de dotação do exercício (`PAINEL_DOTACOES` quando carregado no ano, como em 2026; empenhos `SOF_API` nos demais anos, como 2021 a 2025, com `codFonteRecurso` na forma curta de 2 dígitos). Sem dotações ou sem acesso ao banco, cai para uma requisição por órgão (`[E] codOrgao`) |
| `despesasCredor` | `[C, T] anoExercicio, mesEmpenho`; `[E] codEmpresa, codOrgao` (uma por órgão) |
| `empenhos` | `[C, T] anoEmpenho, mesEmpenho`; `[E] codEmpresa, codOrgao` (uma por órgão). Quando uma página falha de forma persistente após a repescagem (ex.: HTTP 502 determinístico), o pipeline subdivide o pedido pela hierarquia da natureza (`codCategoria` → `codGrupo` → `codModalidade` → `codElemento` → `codSubElemento` → `codItemDespesa`) até isolar só a combinação quebrada, deduplicando empenhos já gravados na carga (`uq_fem_snapshot`). `TransformadorEmpenhosSof` popula `sk_funcao` (`codFuncao`) e `sk_natureza_despesa` (`CGMMEE00` a partir de categoria a elemento), mantendo `None` (gravado `-1`) quando o dado está ausente |
| `contratos` | `[C, T] anoContrato`; `[E] codEmpresa, codOrgao` (uma por órgão) |
| `movimentosReceita` | `[C, T] anoExercicio`; `[T] mesAteMovimento`; `[E] codEmpresa` |
| `liquidacoes` | `[C, B] codEmpenho, anoEmpenho` (um pedido por empenho carregado); `[C, E] codEmpresa` |
| `compromissosPagar` | `[C, B] anoEmpenho`; `[B] numeroEmpenho` (um pedido por empenho carregado); `[E] cdEmpresa` Rota no gateway: `/CompromissosPagar`. `numeroDocumento` chega como texto livre (por exemplo `"3ª Parcela"`, `"22000052-0"` ou `"SEI nº 087773723"`) e entra na chave do compromisso como texto, sem espaços nas pontas; na chave, `\` vira `\\` e `|` vira `\|` (o atributo `numero_documento` guarda o texto original sem alteração). Para facilitar buscas e filtros sem alterar `d_compromisso_pagar` nem `nk_compromisso`, `api_smdhc.vw_compromisso_pagar_atual` expõe duas colunas derivadas ao final: `numero_sei` (somente dígitos extraídos quando `numero_documento` referencia um SEI, `NULL` caso contrário) e `numero_documento_digitos` (somente dígitos de `numero_documento`, ou `NULL` quando não há dígitos). `anoNLP`/`nrNLP` iguais a 0 contam como ausentes. `dataVencimento` anterior a `dataEmissao` (viola `chk_comp_vencimento`) não rejeita o item: o compromisso e os valores são gravados com `data_vencimento = NULL` e um aviso `AVISO_QUALIDADE` registra a data original. |
| `credoresDeContrato` | `[C, B] anoExercicio, codEmpresa, codContrato` (um pedido por contrato carregado) |
| `credores` | `[B] numCpfCnpj` (um pedido por CNPJ de 14 dígitos ainda inferido em `d_credor`; nunca consulta CPF) |

### 6.2 As 4 Ondas e 12 Fases de `ORDEM_EXECUCAO`

1. **Onda 1 — Catálogos do exercício (Fases 0 a 5):**
   - Fase 0: `empresas`, `funcoes`, `subFuncoes`, `programas`, `projetosAtividades`, `categorias`, `fonteRecursos`, `contasReceita`
   - Fase 1: `orgaos`, `grupos`
   - Fase 2: `unidades`, `modalidades`
   - Fase 3: `elementos`
   - Fase 4: `subElementos`
   - Fase 5: `itensDespesa`
2. **Onda 2 — CSVs do PAINEL (Fases 6 a 8):**
   - Fase 6: `PAINEL_DOTACOES`
   - Fase 7: `PAINEL_RESERVAS`, `PAINEL_EMPENHOS`
   - Fase 8: `PAINEL_LIQUIDACOES`
3. **Onda 3 — Fatos da API-SOF (Fases 9 e 10):**
   - Fase 9: `despesas`, `empenhos`, `contratos`, `despesasCredor`, `movimentosReceita`
   - Fase 10: `liquidacoes`, `credoresDeContrato`, `compromissosPagar`
4. **Onda 4 — Enriquecimento de Credores (Fase 11):**
   - Fase 11: `credores`

---

## 7. Contrato HTTP (`smdhc_etl.api`) e Contrato CLI (`smdhc_etl.cli`)

### 7.1 API HTTP (FastAPI)

- **Rotas de Saúde (sem autenticação):**
  - `GET /saude` → `200 OK` (`{"status": "ok", "servico": "smdhc-etl", "versao": "0.1.0"}`).
  - `GET /saude/banco` → `200 OK` (`{"status": "ok", "banco": "conectado"}`) quando `verificar_conexao()` tem sucesso e `503 Service Unavailable` (`application/problem+json`) quando falha ou quando falta `SMDHC_DB_LEITURA_SENHA`.
- **Rotas de Dados (`/v1`, protegidas por `Depends(obter_operador)`):**
  - `GET /v1/views` → catálogo `list[DescricaoView]` das 22 views de `api_smdhc`.
  - `GET /v1/{recurso}` → uma rota tipada para cada uma das 22 views (`dotacao_atual`, `execucao_orgao`, `reserva_atual`, `despesa_sof`, `despesa_credor`, `empenho_mensal`, `empenho_atual`, `contrato_atual`, `contrato_mensal`, `contrato_evento`, `contrato_indice_anual`, `compromisso_pagar_atual`, `execucao_anual`, `liquidacao`, `movimento_receita`, `catalogo_orgao_unidade`, `catalogo_programatico`, `catalogo_natureza_despesa`, `catalogo_fonte_recurso`, `catalogo_conta_receita`, `catalogo_credor`, `reconciliacao_painel_api_sof`).
  - **Parâmetros de Query:** igualdade exata em qualquer coluna de `EspecView.colunas_filtraveis` (todas as colunas não `Numeric`), `ordenar_por` (`col` ou `-col`), `limite` (`1..1000`, padrão `100`), `deslocamento` (`>= 0`, padrão `0`) e `incluir_total` (`bool`, padrão `false`). Qualquer query param fora dessa lista retorna `422 Unprocessable Content` (`application/problem+json`).
  - **Serialização de `NUMERIC`:** toda coluna `Numeric` é serializada como `str` com casas decimais fixas (`"1234.50"`) ou `null`, nunca como `float` JSON.
  - **Filtros tipados:** o valor de cada filtro é convertido para o tipo da coluna (inteiro, booleano `true`/`false`, data ou instante ISO 8601, texto); valor que não converte retorna `422`.
  - **Erros (RFC 9457):** todas as respostas de erro (`404`, `422`, `500`, `503`) usam `Content-Type: application/problem+json` com `type`, `title`, `status`, `detail` e `instance`. Sem credencial de leitura, `GET /v1/{recurso}` responde `503`.
  - **Máscara de CPF no `instance`:** o `instance` passa por `mascarar_caminho`. Uma sequência de 11 dígitos ou um CPF pontuado no caminho vira `[documento-protegido]`, sem conferir o dígito verificador. Sequências de 10, 12, 14 (CNPJ) ou 16 (processo SEI) dígitos ficam como estão. As rotas de fornecedor também não repetem o documento recebido em `detail`.
  - **CPF (LGPD):** as colunas `credor_exibicao`, `credores_pessoa_juridica` e `nome_fantasia_publico` saem sem o CPF do titular de MEI (seção 4.3). `cnpj_credor` e `cnpjs_credores` continuam públicos.
  - **Somente Leitura:** não existem rotas `POST`, `PUT`, `PATCH` ou `DELETE`.
  - **Limitação conhecida:** `GET /v1/empenho_mensal` (view `vw_empenho_mensal`) responde `500` depois de cerca de 30 s, com ou sem `incluir_total`. Na primeira medição, o log da API registrou `QueryCanceled` por `statement_timeout`, com o contexto `exibir_cnpj_publico`. Medido em 30/11/2026. O front não chama essa rota.
- **Rotas da Visão Executiva e das telas de consulta (`/v1/dashboard`, `GET`, protegidas por `Depends(obter_operador)`):** leem só `api_smdhc`, pelo pool de leitura. Dinheiro sai como `str` com 2 casas ou `null`, e percentual como `str` ou `null`, nunca como `float` JSON. Em todas as rotas, parâmetro desconhecido ou valor repetido em parâmetro de valor único retorna `422` com `erros` (`value_error.parametro_desconhecido` ou `value_error.parametro_repetido`). Sem credencial de leitura, todas respondem `503`.

  | Rota | Parâmetros | Respostas |
  | --- | --- | --- |
  | `GET /v1/dashboard/filtros` | nenhum | `200` `RespostaFiltrosDashboard` (anos, fonte de cada ano, meses ou competência, órgãos e, na fonte `dotacao`, projetos/atividades); `422`; `503` |
  | `GET /v1/dashboard/kpis` | `ano_execucao` obrigatório (`2000..2100`); `mes_referencia` (`1..12`, obrigatório na fonte `despesa_sof`, recusado na `dotacao`); `cod_orgao` e `cod_projeto_atividade` (repetíveis, até 20 caracteres alfanuméricos; PA só na `dotacao`) | `200` `RespostaKpisDashboard` (oito cartões e `por_orgao`; na `dotacao`, quebra Atividades, Folha e Emendas); `422`; `500` (linhas da API-SOF do mesmo órgão e mês que podem se sobrepor); `503` |
  | `GET /v1/dashboard/dotacoes-arvore` | os mesmos de `/kpis` | `200` `RespostaArvoreDotacoes` (PA → natureza, com orçado atualizado, empenhado, liquidado, pago, saldo e % de execução; na `despesa_sof`, `disponivel=false` com o motivo); `422`; `500`; `503` |
  | `GET /v1/dashboard/processos` | `q` (até 100 caracteres; número SEI com 3 dígitos ou mais, ou texto com 3 caracteres ou mais; vazio devolve os recentes); `limite` (`1..50`, padrão `8`) | `200` `RespostaBuscaProcessos`; `422` (`q` curto ou parâmetro inválido); `503` |
  | `GET /v1/dashboard/processos/{cod_processo}` | caminho: 16 dígitos sem pontuação; `ano_empenho` (`2000..2100`); `limite_empenhos` (`1..500`, padrão `200`); `deslocamento_empenhos` (`>= 0`, padrão `0`) | `200` `RespostaProcessoSei`; `404` (`Processo não encontrado`, quando o processo não está no catálogo); `422` (caminho fora de 16 dígitos, ou `ano_empenho` que o processo não tem, com os anos válidos no erro); `503` |
  | `GET /v1/dashboard/fornecedores` | `q` (até 100 caracteres; nome com 3 caracteres ou mais, ou CNPJ com 3 dígitos ou mais; documento de 11 dígitos ou com mais de 14 devolve lista vazia); `cod_elemento` (repetível; `-1` é sem elemento); `apenas_pagos` (booleano, padrão `false`); `ano_empenho` (`2000..2100`; sem ele, todo o catálogo); `limite` (`1..100`, padrão `20`); `deslocamento` (`>= 0`, padrão `0`) | `200` `RespostaListaFornecedores` (`total` e `totais` cobrem a lista inteira); `422`; `503` |
  | `GET /v1/dashboard/fornecedores/{cnpj}` | caminho: 14 dígitos sem pontuação; `ano_empenho`; `limite_empenhos` (`1..500`, padrão `50`); `deslocamento_empenhos` (`>= 0`, padrão `0`) | `200` `RespostaDetalheFornecedor`; `404` (CNPJ de 14 dígitos ausente dos empenhos; o CNPJ pontuado com barra também cai aqui, porque vira dois segmentos de caminho); `422` (documento fora de 14 dígitos num único segmento, inclusive CPF; o documento não é ecoado); `503` |
  | `GET /v1/dashboard/emendas/empenhos` | `ano_empenho` (`2000..2100`); `cod_projeto_atividade` (um PA, `^[0-9A-Za-z]{1,20}$`); `limite` (`1..500`, padrão `200`); `deslocamento` (`>= 0`, padrão `0`) | `200` `RespostaEmpenhosEmendas` (notas de emenda parlamentar, mais recentes primeiro, com `total` e `totais` do recorte inteiro); `422`; `503` |

  - **Catálogo em memória:** `/processos`, `/processos/{cod_processo}`, `/fornecedores`, `/fornecedores/{cnpj}` e `/emendas/empenhos` usam o mesmo snapshot de `vw_empenho_atual` (seção 6 de `docs/arquitetura.md`). Os contratos do detalhe de fornecedor vêm de `vw_contrato_atual`, fora desse snapshot.
  - **Busca (`/processos`):** `q` com só dígitos e separadores (`. - / espaço`) busca por número SEI (formatado ou não, 3 dígitos ou mais, correspondência `numero_exato` ou `numero_parcial`); qualquer outro texto busca por credor e objeto (3 caracteres ou mais, `credor` ou `objeto`). `q` vazio devolve os processos mais recentes (`recentes`) e serve para ler `catalogo.total_processos` sem criar outro endpoint. `total` conta todos os processos que casam, não só os `limite` devolvidos. A busca por objeto só alcança empenhos de 2026, porque `objeto` é nulo de 2021 a 2025 na fonte.
  - **Detalhe (`/processos/{cod_processo}`):** o caminho aceita só 16 dígitos, porque o formato `NNNN.NNNN/NNNNNNN-N` traz `/`, que o Starlette decodifica. `resumo` e `processo` cobrem o processo inteiro; `empenhos` (paginados), `liquidacoes` e `compromissos_a_pagar` são do `ano_selecionado` (sem `ano_empenho`, o maior ano do processo). `reservas`, `liquidacoes`, `compromissos_a_pagar` e `contratos` têm `disponivel`, `total` e `truncado`; se a consulta de uma seção falha, a resposta continua `200` com `disponivel=false` e um `motivo_indisponivel` fixo, sem a mensagem da exceção.
  - **Regras que afetam quem lê a resposta:**
    - `000000000000` é o valor-sentinela "sem processo" (514 empenhos de "Pessoa Fisica"): o catálogo a exclui (D1), então fica fora de `catalogo.total_processos` e aparece só em `catalogo.empenhos_sem_processo`. A busca por ela devolve 0 itens. O detalhe pela rota responde `422` por formato (12 dígitos, fora de `^[0-9]{16}$`); só uma chamada direta ao serviço chega ao `404` para a sentinela.
    - `situacao` da nota é calculada pelo serviço (`anulado`, `pago`, `pago_parcial`, `liquidado`, `empenhado`), porque a coluna `situacao` da view é sempre nula.
    - `empenhado_liquido` usa `val_empenhado_liquido` quando existe e `total − anulado` quando é nulo; `saldo_a_pagar` pode ser negativo e vem com aviso em `avisos`. `resumo.regras` traz o texto de cada fórmula.
    - A lista de liquidações não é somada e não entra no resumo: a soma de `valor_movimento` na origem SOF_API é cerca do dobro do liquidado nos empenhos.
    - `valor_contrato` soma `valor_atual` (principal + aditamentos + reajustes − anulação) dos contratos até R$ 10 bi; acima disso o contrato sai com `valor_suspeito=true` e fica fora da soma.
    - O `objeto` de contrato sai como a view o entrega; os demais textos de credor, empenho, projeto/atividade e reserva saem sem CPF (seção 4.3).

- **Rotas do painel de ETL (`/painel`, sem o prefixo `/v1`, `GET`, protegidas por `Depends(obter_operador)`):** leem `dw_smdhc` pelo pool de escrita (login de `SMDHC_DB_ESCRITA_USUARIO`, membro de `service_role`), sem passar por `api_smdhc`. Sem a credencial de escrita, respondem `503`. Erro de consulta sem tratamento próprio responde `500` (`Erro interno`, com só o nome da exceção no `detail`).

  | Rota | Parâmetros | Respostas |
  | --- | --- | --- |
  | `GET /painel` | nenhum | `200` página HTML autocontida com o painel de cargas |
  | `GET /painel/api/resumo` | `ultimas` (`1..1000`, padrão `200`) | `200` KPIs, lista de cargas, matriz dos 28 endpoints e contagens das tabelas de `dw_smdhc`; `422` |
  | `GET /painel/api/cargas/{id_carga}` | caminho: `id_carga >= 1`; `limite_itens` (`1..2000`, padrão `500`) | `200` metadados da carga, requisições e registros rejeitados; `404` (`Carga {id} não encontrada.`); `422` |
  | `GET /painel/api/exportar/{tipo}` | caminho: `tipo` em `cargas`, `requisicoes` ou `erros`; `formato` (`json` ou `csv`, padrão `json`); `id_carga` (`>= 1`, opcional); `limite` (`1..100000`) | `200` arquivo para download (`Content-Disposition: attachment`); `422`. Sem `limite`: com `id_carga`, a carga inteira; sem `id_carga`, as 1000 linhas mais recentes |

  - `GET /` responde `307` para `/painel`. Essa rota não aparece no OpenAPI.
  - Esses erros também saem como `application/problem+json`, com a máscara de `instance` descrita acima.
  - O front usa só `/api/smdhc/painel/api/*`, pelo proxy do Next (seção 1.1 de `docs/arquitetura.md`). A página `/painel` não passa pelo Next.

### 7.2 CLI (`smdhc-etl`)

| Subcomando | Argumentos | Papel |
| --- | --- | --- |
| `smdhc-etl carregar painel ARQUIVO` | `[--endpoint COD] [--data-extracao AAAA-MM-DD] [--finalidade PUBLICACAO\|DIAGNOSTICO]` | Carrega um dos 4 arquivos CSV do Painel. |
| `smdhc-etl carregar sof` | `--endpoint COD --ano AAAA [--mes 1..12] [--finalidade PUBLICACAO\|DIAGNOSTICO]` | Carrega um dos 24 endpoints da API-SOF v4. |
| `smdhc-etl carregar competencia` | `--ano AAAA --mes 1..12 [--diretorio-painel DIR] [--finalidade PUBLICACAO\|DIAGNOSTICO]` | Executa as 4 ondas (`ORDEM_EXECUCAO`) para a competência. |
| `smdhc-etl status` | `[--id-carga N] [--ultimas N]` | Consulta `dw_smdhc.vw_qualidade_carga`. |
| `smdhc-etl verificar-banco` | *(sem argumentos)* | Confere em modo somente leitura os 31 endpoints, as 22 views, os 30 membros `-1` e as permissões dos logins. |
| `smdhc-etl api servir` | `[--host HOST] [--porta PORTA]` | Sobe o servidor `uvicorn` com a factory `"smdhc_etl.api.app:create_app"`. |

**Códigos de saída da CLI:**
- `0`: `SUCESSO`
- `1`: `ERRO` (falha de configuração, banco, arquivo ou API-SOF; `verificar-banco` com alguma conferência reprovada; `status --id-carga` de carga inexistente)
- `2`: erro de sintaxe/validação de argumentos (`argparse`)
- `3`: `PARCIAL` (carga concluída com registros rejeitados ou páginas com erro)

