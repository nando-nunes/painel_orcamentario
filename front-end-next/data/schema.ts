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

export interface ControleCarga {
  /** Coluna Postgres: `id`. */ id: string
  /** Coluna Postgres: `origem`. */ origem: string
  /** Coluna Postgres: `data_inicio`. */ data_inicio: Date
  /** Coluna Postgres: `data_fim`. */ data_fim: Date | null
  /** Coluna Postgres: `qtd_linhas_lidas`. */ qtd_linhas_lidas: number
  /** Coluna Postgres: `qtd_linhas_inseridas`. */ qtd_linhas_inseridas: number
  /** Coluna Postgres: `qtd_linhas_atualizadas`. */ qtd_linhas_atualizadas: number
  /** Coluna Postgres: `qtd_linhas_rejeitadas`. */ qtd_linhas_rejeitadas: number
  /** Coluna Postgres: `status`. */ status: 'EM ANDAMENTO' | 'SUCESSO' | 'ERRO'
  /** Coluna Postgres: `msg_erro`. */ msg_erro: string | null
}

export interface ErroRegistroCarga {
  /** Coluna Postgres: `id_erro`. */ id_erro: string
  /** Coluna Postgres: `id_carga`. */ id_carga: string
  /** Coluna Postgres: `tabela_destino`. */ tabela_destino: string
  /** Coluna Postgres: `data_erro`. */ data_erro: Date
  /** Coluna Postgres: `motivo_erro`. */ motivo_erro: string
  /** Coluna Postgres: `dados_rejeitados`. */ dados_rejeitados: unknown
  /** Coluna Postgres: `status_correcao`. */ status_correcao: 'PENDENTE' | 'IGNORADO' | 'CORRIGIDO'
}

export interface StgRawJson {
  /** Coluna Postgres: `sk_staging`. */ sk_staging: number
  /** Coluna Postgres: `id_carga`. */ id_carga: string
  /** Coluna Postgres: `endpoint_origem`. */ endpoint_origem: string
  /** Coluna Postgres: `data_ingestao`. */ data_ingestao: Date
  /** Coluna Postgres: `payload`. */ payload: unknown
}

/** Contrato da view Postgres: `vw_stg_json_fazenda`. */
export interface VwStgJsonFazenda {
  /** Coluna Postgres: `cd_dotacao_id`. */ cd_dotacao_id: string
  /** Coluna Postgres: `cd_orgao`. */ cd_orgao: string
  /** Coluna Postgres: `vl_orcado_ano`. */ vl_orcado_ano: number
  /** Coluna Postgres: `vl_empenhado_liquido`. */ vl_empenhado_liquido: number
  /** Coluna Postgres: `vl_liquidado`. */ vl_liquidado: number
  /** Coluna Postgres: `vl_pago`. */ vl_pago: number
  /** Coluna Postgres: `data_extracao`. */ data_extracao: Date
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
