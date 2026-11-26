/**
 * Contratos espelhados das tabelas Postgres do painel.
 * Valores monetários são expostos pela camada de dados como `number`.
 */

export interface DCredor {
  /** Coluna Postgres: `sk_credor`. */ sk_credor: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_credor`. */ cod_credor: string
  /** Coluna Postgres: `nom_credor`. */ nom_credor: string
}

export interface DDotacao {
  /** Coluna Postgres: `sk_dotacao`. */ sk_dotacao: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_dotacao`. */ cod_dotacao: string
  /** Coluna Postgres: `desc_dotacao`. */ desc_dotacao: string
}

export interface DOrgao {
  /** Coluna Postgres: `sk_orgao`. */ sk_orgao: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_orgao`. */ cod_orgao: string
  /** Coluna Postgres: `sigla_orgao`. */ sigla_orgao: string
  /** Coluna Postgres: `nom_orgao`. */ nom_orgao: string
}

export interface DUnidade {
  /** Coluna Postgres: `sk_unidade`. */ sk_unidade: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_unidade`. */ cod_unidade: string
  /** Coluna Postgres: `sigla_unidade`. */ sigla_unidade: string
  /** Coluna Postgres: `nom_unidade`. */ nom_unidade: string
}

export interface DFuncao {
  /** Coluna Postgres: `sk_funcao`. */ sk_funcao: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_funcao`. */ cod_funcao: string
  /** Coluna Postgres: `desc_funcao`. */ desc_funcao: string
}

export interface DSubfuncao {
  /** Coluna Postgres: `sk_subfuncao`. */ sk_subfuncao: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_subfuncao`. */ cod_subfuncao: string
  /** Coluna Postgres: `desc_subfuncao`. */ desc_subfuncao: string
}

export interface DPrograma {
  /** Coluna Postgres: `sk_programa`. */ sk_programa: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_programa`. */ cod_programa: string
  /** Coluna Postgres: `desc_programa`. */ desc_programa: string
}

export interface DProjetoAtividade {
  /** Coluna Postgres: `sk_projeto_atividade`. */ sk_projeto_atividade: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_projeto_atividade`. */ cod_projeto_atividade: string
  /** Coluna Postgres: `desc_projeto_atividade`. */ desc_projeto_atividade: string
}

export interface DDespesa {
  /** Coluna Postgres: `sk_despesa`. */ sk_despesa: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_despesa`. */ cod_despesa: string
  /** Coluna Postgres: `desc_despesa`. */ desc_despesa: string
}

export interface DCategoriaDespesa {
  /** Coluna Postgres: `sk_categoria_despesa`. */ sk_categoria_despesa: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_categoria_despesa`. */ cod_categoria_despesa: string
  /** Coluna Postgres: `desc_categoria_despesa`. */ desc_categoria_despesa: string
}

export interface DGrupoDespesa {
  /** Coluna Postgres: `sk_grupo_despesa`. */ sk_grupo_despesa: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_grupo_despesa`. */ cod_grupo_despesa: string
  /** Coluna Postgres: `desc_grupo_despesa`. */ desc_grupo_despesa: string
}

export interface DModalidade {
  /** Coluna Postgres: `sk_modalidade`. */ sk_modalidade: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_modalidade`. */ cod_modalidade: string
  /** Coluna Postgres: `desc_modalidade`. */ desc_modalidade: string
}

export interface DElemento {
  /** Coluna Postgres: `sk_elemento`. */ sk_elemento: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_elemento`. */ cod_elemento: string
  /** Coluna Postgres: `desc_elemento`. */ desc_elemento: string
}

export interface DSubelemento {
  /** Coluna Postgres: `sk_subelemento`. */ sk_subelemento: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_subelemento`. */ cod_subelemento: string
  /** Coluna Postgres: `desc_subelemento`. */ desc_subelemento: string
}

export interface DItemDespesa {
  /** Coluna Postgres: `sk_item_despesa`. */ sk_item_despesa: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_item_despesa`. */ cod_item_despesa: string
  /** Coluna Postgres: `desc_item_despesa`. */ desc_item_despesa: string
}

export interface DFonte {
  /** Coluna Postgres: `sk_fonte`. */ sk_fonte: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_fonte`. */ cod_fonte: string
  /** Coluna Postgres: `desc_fonte`. */ desc_fonte: string
}

export interface DEmpresa {
  /** Coluna Postgres: `sk_empresa`. */ sk_empresa: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_empresa`. */ cod_empresa: string
  /** Coluna Postgres: `nom_empresa`. */ nom_empresa: string
}

export interface DTipoCredorOrcamentario {
  /** Coluna Postgres: `sk_tipo_credor_orcamentario`. */ sk_tipo_credor_orcamentario: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_tipo_credor_orcamentario`. */ cod_tipo_credor_orcamentario: string
  /** Coluna Postgres: `desc_tipo_credor_orcamentario`. */ desc_tipo_credor_orcamentario: string
}

export interface DTempo {
  /** Coluna Postgres: `sk_tempo`. */ sk_tempo: number
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `cod_tempo`. */ cod_tempo: string
  /** Coluna Postgres: `desc_tempo`. */ desc_tempo: string
}

/** Dimensão Postgres: `d_partido`. */
export interface DPartido {
  /** Coluna Postgres: `sk_partido`. */ sk_partido: number
  /** Coluna Postgres: `cod_partido`. */ cod_partido: string
  /** Coluna Postgres: `sigla_partido`. */ sigla_partido: string
  /** Coluna Postgres: `nom_partido`. */ nom_partido: string
}

/** Dimensão Postgres: `d_parlamentar`. */
export interface DParlamentar {
  /** Coluna Postgres: `sk_parlamentar`. */ sk_parlamentar: number
  /** Coluna Postgres: `cod_parlamentar`. */ cod_parlamentar: string
  /** Coluna Postgres: `nom_parlamentar`. */ nom_parlamentar: string
  /** Coluna Postgres: `sk_partido`. */ sk_partido: number | null
}

/** Fato Postgres: `fato_emenda`. */
export interface FatoEmenda {
  /** Coluna Postgres: `sk_emenda`. */ sk_emenda: number
  /** Coluna Postgres: `sk_parlamentar`. */ sk_parlamentar: number
  /** Coluna Postgres: `cod_emenda`. */ cod_emenda: string
  /** Coluna Postgres: `vl_autorizado`. */ vl_autorizado: number
  /** Coluna Postgres: `vl_empenhado`. */ vl_empenhado: number
  /** Coluna Postgres: `vl_pago`. */ vl_pago: number
  /** Coluna Postgres: `sk_dotacao`. */ sk_dotacao: number
}

/** Contrato da API `/emendas`, com dimensões necessárias à interface. */
export interface EmendaComDimensoes extends FatoEmenda {
  /** Coluna Postgres: `nom_parlamentar` (join de `d_parlamentar`). */ nom_parlamentar: string
  /** Coluna Postgres: `sigla_partido` (join de `d_partido`). */ sigla_partido: string | null
  /** Coluna Postgres: `nom_partido` (join de `d_partido`). */ nom_partido: string | null
  /** Coluna Postgres: `cod_dotacao` (join de `d_dotacao`). */ cod_dotacao: string
  /** Coluna Postgres: `desc_dotacao` (join de `d_dotacao`). */ desc_dotacao: string
  /** Coluna Postgres: `sigla_orgao` (join opcional de `d_orgao`). */ sigla_orgao?: string | null
  /** Coluna Postgres: `coordenacao`. */ coordenacao?: string | null
}

export interface FatoDotacaoSnapshot {
  /** Coluna Postgres: `data_extracao`. */ data_extracao: Date
  /** Coluna Postgres: `val_dotacao_inicial`. */ val_dotacao_inicial: number
  /** Coluna Postgres: `val_dotacao_atualizada`. */ val_dotacao_atualizada: number
  /** Coluna Postgres: `val_suplementacao`. */ val_suplementacao: number
  /** Coluna Postgres: `val_reducao`. */ val_reducao: number
  /** Coluna Postgres: `val_congelado`. */ val_congelado: number
  /** Coluna Postgres: `val_descongelado`. */ val_descongelado: number
  /** Coluna Postgres: `val_reserva`. */ val_reserva: number
  /** Coluna Postgres: `val_total_empenhado`. */ val_total_empenhado: number
  /** Coluna Postgres: `val_anulado_empenho`. */ val_anulado_empenho: number
  /** Coluna Postgres: `val_liquidado`. */ val_liquidado: number
  /** Coluna Postgres: `val_anulado_liquidacao`. */ val_anulado_liquidacao: number
  /** Coluna Postgres: `val_pago`. */ val_pago: number
  /** Coluna Postgres: `val_anulado_pagamento`. */ val_anulado_pagamento: number
  /** Coluna Postgres: `val_total_empenhado_restos`. */ val_total_empenhado_restos: number
  /** Coluna Postgres: `val_anulado_empenho_restos`. */ val_anulado_empenho_restos: number
  /** Coluna Postgres: `val_liquidado_restos`. */ val_liquidado_restos: number
  /** Coluna Postgres: `val_anulado_liquidado_restos`. */ val_anulado_liquidado_restos: number
  /** Coluna Postgres: `val_pago_restos`. */ val_pago_restos: number
  /** Coluna Postgres: `val_anulado_pagamento_restos`. */ val_anulado_pagamento_restos: number
}

export interface FatoEmpenho {
  /** Coluna Postgres: `val_total_empenhado`. */ val_total_empenhado: number
  /** Coluna Postgres: `val_anulado_empenho`. */ val_anulado_empenho: number
  /** Coluna Postgres: `val_liquidado_restos`. */ val_liquidado_restos: number
  /** Coluna Postgres: `val_pago_restos`. */ val_pago_restos: number
  /** Coluna Postgres: `num_reserva`. */ num_reserva: string
}

/** Contrato da view Postgres: `vw_execucao_orgao`. */
export interface VwExecucaoOrgao {
  /** Coluna Postgres: `ano_exercicio`. */ ano_exercicio: number
  /** Coluna Postgres: `sigla_orgao`. */ sigla_orgao: string
  /** Coluna Postgres: `desc_orgao`. */ desc_orgao: string
  /** Coluna Postgres: `vl_orcado_atualizado`. */ vl_orcado_atualizado: number
  /** Coluna Postgres: `vl_empenhado`. */ vl_empenhado: number
  /** Coluna Postgres: `vl_liquidado`. */ vl_liquidado: number
  /** Coluna Postgres: `vl_pago`. */ vl_pago: number
}

/** Situação de uma carga (`controle_carga.status`, constraint `chk_carga_status`). */
export type StatusCarga = 'EM_ANDAMENTO' | 'SUCESSO' | 'PARCIAL' | 'ERRO' | 'CANCELADO'

/** Situação da correção de um registro rejeitado (`erro_registro_carga.status_correcao`). */
export type StatusCorrecao = 'PENDENTE' | 'IGNORADO' | 'CORRIGIDO' | 'REPROCESSADO'

/**
 * Carga do ETL, como `/painel/api/resumo` e `/painel/api/cargas/{id}` a devolvem.
 * Essas rotas devolvem `dict` sem modelo no OpenAPI, então o tipo é escrito à mão.
 */
export interface ControleCarga {
  id_carga: number
  codigo_execucao: string
  cod_origem_dado: string
  iniciado_em: string
  finalizado_em: string | null
  status: StatusCarga
  tipo_carga: 'SNAPSHOT' | 'INCREMENTAL'
  janela_inicial: string | null
  janela_final: string | null
  parametros: Record<string, unknown> | null
  qtd_requisicoes: number
  qtd_linhas_lidas: number
  qtd_linhas_inseridas: number
  qtd_linhas_atualizadas: number
  qtd_linhas_rejeitadas: number
  mensagem_erro: string | null
  qtd_requisicoes_registrada: number
  qtd_requisicoes_ok: number
  qtd_requisicoes_erro: number
  erros_pendentes: number
  /** Código do endpoint, extraído de `codigo_execucao`. */
  endpoint: string | null
  /** Competência `AAAA-MM`, extraída de `codigo_execucao`. */
  competencia: string | null
  duracao_segundos: number | null
}

/** Requisição HTTP do ETL (`etl_requisicao`). */
export interface RequisicaoCarga {
  id_requisicao: number
  id_carga: number
  cod_endpoint: string
  metodo: string
  finalidade: string
  url_sem_credencial: string | null
  parametros: Record<string, unknown> | null
  num_pagina: number
  ano_referencia: number | null
  mes_referencia: number | null
  qtd_paginas: number | null
  http_status: number | null
  status_sof: 'PENDENTE' | 'OK' | 'SEM_REGISTROS' | 'ERRO_HTTP' | 'ERRO_SOF'
  mensagem_sof: string | null
  qtd_registros: number | null
  iniciado_em: string
  finalizado_em: string | null
}

/** Registro rejeitado de uma carga (`erro_registro_carga`). CPF e nome de pessoa física já vêm mascarados. */
export interface ErroRegistroCarga {
  id_erro: number
  id_carga: number
  id_requisicao: number | null
  tabela_destino: string
  chave_registro: string | null
  dados_rejeitados: unknown
  motivo_erro: string
  categoria_erro: string | null
  criado_em: string
  status_correcao: StatusCorrecao
}

/** Resposta de `GET /painel/api/cargas/{id_carga}`. */
export interface DetalheCarga {
  carga: ControleCarga
  requisicoes: RequisicaoCarga[]
  rejeitados: ErroRegistroCarga[]
}

/** Parte da resposta de `GET /painel/api/resumo` que a tela usa. */
export interface ResumoPainel {
  kpis: {
    total_cargas: number
    por_status: Record<string, number>
    total_requisicoes: number
    total_linhas_lidas: number
    total_linhas_inseridas: number
    total_linhas_atualizadas: number
    total_linhas_rejeitadas: number
    endpoints_em_escopo: number
    endpoints_executados: number
  }
  cargas: ControleCarga[]
}

export interface NeonUser {
  /** Coluna Postgres: `id`. */ id: string
  /** Coluna Postgres: `name`. */ name: string
  /** Coluna Postgres: `email`. */ email: string
  /** Coluna Postgres: `email_verified`. */ emailVerified: boolean
  /** Coluna Postgres: `image`. */ image: string | null
  /** Coluna Postgres: `role`. */ role: string
  /** Coluna Postgres: `created_at`. */ createdAt: Date
  /** Coluna Postgres: `updated_at`. */ updatedAt: Date
}

export interface NeonSession {
  /** Coluna Postgres: `id`. */ id: string
  /** Coluna Postgres: `token`. */ token: string
  /** Coluna Postgres: `user_id`. */ userId: string
  /** Coluna Postgres: `active_organization_id`. */ activeOrganizationId: string | null
  /** Coluna Postgres: `ip_address`. */ ipAddress: string | null
  /** Coluna Postgres: `user_agent`. */ userAgent: string | null
  /** Coluna Postgres: `expires_at`. */ expiresAt: Date
  /** Coluna Postgres: `created_at`. */ createdAt: Date
  /** Coluna Postgres: `updated_at`. */ updatedAt: Date
}

export interface NeonOrganization {
  /** Coluna Postgres: `id`. */ id: string
  /** Coluna Postgres: `name`. */ name: string
  /** Coluna Postgres: `slug`. */ slug: string
  /** Coluna Postgres: `logo`. */ logo: string | null
  /** Coluna Postgres: `metadata`. */ metadata: unknown
  /** Coluna Postgres: `created_at`. */ createdAt: Date
}

export interface NeonMember {
  /** Coluna Postgres: `id`. */ id: string
  /** Coluna Postgres: `organization_id`. */ organizationId: string
  /** Coluna Postgres: `user_id`. */ userId: string
  /** Coluna Postgres: `role`. */ role: string
  /** Coluna Postgres: `created_at`. */ createdAt: Date
}

export interface NeonInvitation {
  /** Coluna Postgres: `id`. */ id: string
  /** Coluna Postgres: `organization_id`. */ organizationId: string
  /** Coluna Postgres: `email`. */ email: string
  /** Coluna Postgres: `role`. */ role: string
  /** Coluna Postgres: `status`. */ status: string
  /** Coluna Postgres: `expires_at`. */ expiresAt: Date
  /** Coluna Postgres: `inviter_id`. */ inviterId: string
  /** Coluna Postgres: `created_at`. */ createdAt: Date
}
