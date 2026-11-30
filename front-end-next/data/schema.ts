/**
 * Contratos espelhados das tabelas Postgres do painel.
 * Valores monetários são expostos pela camada de dados como `number`.
 */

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
