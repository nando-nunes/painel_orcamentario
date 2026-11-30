'use client'

import type { RespostaFiltrosDashboard, RespostaKpisDashboard } from '@/lib/api'
import { formatBRL } from '@/lib/decimal'
import type { Bloco, RecorteGlobal } from '@/lib/relatorios'
import { cn } from '@/lib/ui'
import { filtrosDoRecorte } from '../dados/filtrosDoRecorte'
import { useDadosRelatorio, type ChamadaDados } from '../dados/useDadosRelatorio'
import { CartaoBloco } from './CartaoBloco'

const TITULO = 'Resumo Executivo (KPIs)'
const AVISO_ANO = 'O ano do relatório não está disponível'
const AVISO_MES = 'O mês do relatório não está disponível'

/**
 * Props no padrão dos blocos do design: recorte global, o bloco da especificação e o registro do
 * "Baixar PNG". Este bloco não tem gráfico, então `registrarPng` existe só para manter o mesmo
 * formato dos demais blocos e nunca é chamado (o cartão não mostra "Baixar PNG").
 */
export type ResumoExecutivoBlocoProps = {
  recorte: RecorteGlobal
  bloco: Extract<Bloco, { tipo: 'resumo_executivo' }>
  registrarPng?: (baixar: (() => void) | null) => void
}

/** Cartões oficiais de /v1/dashboard/kpis, na ordem da API (Requisitos 6.1 e 6.2). */
export function ResumoExecutivoBloco({ recorte }: ResumoExecutivoBlocoProps) {
  const filtrosApi = useDadosRelatorio<RespostaFiltrosDashboard>({ endpoint: 'filtros' })

  // Recorte indisponível (ano ou mês): nenhuma chamada a /kpis (Requisitos 2.15 e 2.16).
  const filtros = filtrosApi.data ? filtrosDoRecorte(recorte, filtrosApi.data.anos) : null
  const indisponivel = filtros !== null && 'indisponivel' in filtros ? filtros.indisponivel : null
  const chamada: ChamadaDados | null =
    filtros !== null && !('indisponivel' in filtros) ? { endpoint: 'kpis', filtros } : null

  const kpisApi = useDadosRelatorio<RespostaKpisDashboard>(chamada)

  const erro = filtrosApi.error ?? kpisApi.error
  const carregando =
    !erro && (filtrosApi.loading || (chamada !== null && (kpisApi.loading || kpisApi.data === null)))

  if (indisponivel !== null && !erro) {
    return (
      <CartaoBloco titulo={TITULO} carregando={false}>
        <p className="py-4 text-sm text-ink-soft">{indisponivel === 'ano' ? AVISO_ANO : AVISO_MES}</p>
      </CartaoBloco>
    )
  }

  const cartoes = kpisApi.data?.cartoes ?? []

  return (
    <CartaoBloco titulo={TITULO} carregando={carregando} erro={erro} semDados={cartoes.length === 0}>
      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {cartoes.map((cartao, indice) => {
          const indisponivelCartao = cartao.total === null
          return (
            <li
              key={`${cartao.chave}-${indice}`}
              className="flex min-w-0 flex-col rounded-xl border border-line bg-white p-3.5"
            >
              <p className="text-sm font-bold text-ink-soft">{cartao.titulo}</p>
              <p
                className={cn(
                  'mt-1 font-archivo font-bold tabular-nums',
                  indisponivelCartao ? 'text-sm text-muted' : 'text-base text-ink sm:text-lg',
                )}
              >
                {formatBRL(cartao.total)}
              </p>
              {indisponivelCartao && cartao.motivo_indisponivel && (
                <p className="mt-1 text-xs text-ink-soft">{cartao.motivo_indisponivel}</p>
              )}
            </li>
          )
        })}
      </ul>
    </CartaoBloco>
  )
}
