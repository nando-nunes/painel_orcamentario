'use client'

// Apoio local aos blocos de gráfico alimentados por /v1/dashboard/kpis do recorte
// (`ExecucaoOrcamentariaBloco` e `ComposicaoGrupoBloco`). Não é um contrato compartilhado do módulo:
// cada bloco continua exportando as suas props no padrão `recorte + bloco + registrarPng`.

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { EChartHandle } from '@/components/EChart'
import type { RespostaFiltrosDashboard, RespostaKpisDashboard } from '@/lib/api'
import type { RecorteGlobal } from '@/lib/relatorios'
import { filtrosDoRecorte } from '../dados/filtrosDoRecorte'
import { useDadosRelatorio, type ChamadaDados } from '../dados/useDadosRelatorio'

export const AVISO_ANO_INDISPONIVEL = 'O ano do relatório não está disponível'
export const AVISO_MES_INDISPONIVEL = 'O mês do relatório não está disponível'

/** Mensagem fixa: o texto técnico da falha de carregamento do ECharts não é exibido ao usuário. */
const MENSAGEM_FALHA_GRAFICO = 'Não foi possível carregar o gráfico.'

/**
 * Registro do "Baixar PNG": o bloco entrega a função de download quando o gráfico está pronto e
 * `null` quando ele sai de cena (carregando, erro, sem dados, desmontagem).
 */
export type RegistrarPng = (baixar: (() => void) | null) => void

export type KpisDoRecorte = {
  resposta: RespostaKpisDashboard | null
  /** Motivo de o recorte não poder ser consultado (Requisitos 2.15 e 2.16); sem chamada a /kpis. */
  indisponivel: 'ano' | 'mes' | null
  carregando: boolean
  erro: Error | null
}

/** `/v1/dashboard/filtros` + `/v1/dashboard/kpis` do recorte, ambos pelo cache de `useDadosRelatorio`. */
export function useKpisDoRecorte(recorte: RecorteGlobal): KpisDoRecorte {
  const filtrosApi = useDadosRelatorio<RespostaFiltrosDashboard>({ endpoint: 'filtros' })

  const filtros = filtrosApi.data ? filtrosDoRecorte(recorte, filtrosApi.data.anos) : null
  const indisponivel = filtros !== null && 'indisponivel' in filtros ? filtros.indisponivel : null
  const chamada: ChamadaDados | null =
    filtros !== null && !('indisponivel' in filtros) ? { endpoint: 'kpis', filtros } : null

  const kpisApi = useDadosRelatorio<RespostaKpisDashboard>(chamada)

  const erro = filtrosApi.error ?? kpisApi.error
  const carregando =
    !erro && (filtrosApi.loading || (chamada !== null && (kpisApi.loading || kpisApi.data === null)))

  return { resposta: kpisApi.data, indisponivel, carregando, erro }
}

export type PngDoGrafico = {
  onReady: (handle: EChartHandle) => void
  /** Repassar ao `EChart`; o bloco inclui `erroGrafico` no `erro` do `CartaoBloco`. */
  onErro: (erro: Error) => void
  erroGrafico: Error | null
  /** Presente só quando o bloco recebeu `registrarPng` (modo de leitura) e o gráfico está pronto. */
  onBaixarPng: (() => void) | undefined
}

/**
 * Liga o `onReady` do `EChart` ao `CartaoBloco` (botão "Baixar PNG") e ao `registrarPng` do bloco.
 * `graficoVisivel` é verdadeiro só quando o `EChart` está montado (sem carregamento, erro ou "Sem dados").
 */
export function usePngDoGrafico(
  registrarPng: RegistrarPng | undefined,
  nomeArquivo: string,
  graficoVisivel: boolean,
): PngDoGrafico {
  const [handle, setHandle] = useState<EChartHandle | null>(null)
  const [erroGrafico, setErroGrafico] = useState<Error | null>(null)
  const registrarRef = useRef(registrarPng)

  useEffect(() => {
    registrarRef.current = registrarPng
  }, [registrarPng])

  // O `EChart` desmontado (carregando, erro ou sem dados) descarta a instância: o handle antigo não pode mais ser usado.
  if (!graficoVisivel && handle !== null) setHandle(null)

  const onReady = useCallback((novo: EChartHandle) => setHandle(novo), [])
  const onErro = useCallback(() => setErroGrafico(new Error(MENSAGEM_FALHA_GRAFICO)), [])

  const baixar = useMemo<(() => void) | null>(
    () => (handle !== null && graficoVisivel ? () => handle.baixarPng(nomeArquivo) : null),
    [handle, graficoVisivel, nomeArquivo],
  )

  useEffect(() => {
    registrarRef.current?.(baixar)
    return () => registrarRef.current?.(null)
  }, [baixar])

  return {
    onReady,
    onErro,
    erroGrafico,
    onBaixarPng: registrarPng !== undefined && baixar !== null ? baixar : undefined,
  }
}
