'use client'

// Apoio local aos blocos alimentados por /v1/dashboard/fornecedores (`RankingFornecedoresBloco` e
// `ElementosDespesaBloco`). Não é um contrato compartilhado do módulo: cada bloco continua exportando
// as suas props no padrão `recorte + bloco + registrarPng`.

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { EChartHandle } from '@/components/EChart'
import type { RespostaFiltrosDashboard, RespostaListaFornecedores } from '@/lib/api'
import type { RecorteGlobal } from '@/lib/relatorios'
import { useDadosRelatorio } from '../dados/useDadosRelatorio'

export const AVISO_ORGAO_NAO_SE_APLICA = 'O filtro de órgão não se aplica a este bloco'
export const AVISO_MES_NAO_SE_APLICA = 'O mês não se aplica a este bloco'

/** Quantidade de itens pedida à API quando o bloco precisa reordenar (liquidado e pago) ou ler `tags`. */
export const LIMITE_LISTA_COMPLETA = 100

/** Mensagem fixa: o texto técnico da falha de carregamento do ECharts não é exibido ao usuário. */
const MENSAGEM_FALHA_GRAFICO = 'Não foi possível carregar o gráfico.'

/**
 * Registro do "Baixar PNG": o bloco entrega a função de download quando o gráfico está pronto e
 * `null` quando ele sai de cena (carregando, erro, sem dados, desmontagem).
 */
export type RegistrarPng = (baixar: (() => void) | null) => void

export type FornecedoresDoRecorte = {
  resposta: RespostaListaFornecedores | null
  carregando: boolean
  erro: Error | null
  /** Avisos de escopo (Requisitos 5.16 e 5.17): órgão e mês não se aplicam a `/fornecedores`. */
  avisosEscopo: readonly string[]
}

/**
 * `/v1/dashboard/fornecedores` com só `ano_empenho` e `limite` (Requisitos 5.5 a 5.7), pelo cache de
 * `useDadosRelatorio`. `orgaos` e `mes` do recorte nunca são enviados.
 * `/v1/dashboard/filtros` só informa a Fonte_Dados do ano para o aviso do mês; se falhar, o bloco segue
 * sem esse aviso, porque a lista de fornecedores não depende dela.
 */
export function useFornecedoresDoRecorte(recorte: RecorteGlobal, limite: number): FornecedoresDoRecorte {
  const api = useDadosRelatorio<RespostaListaFornecedores>({
    endpoint: 'fornecedores',
    filtros: { ano_empenho: recorte.ano, limite },
  })
  const filtrosApi = useDadosRelatorio<RespostaFiltrosDashboard>({ endpoint: 'filtros' })

  const fonte = filtrosApi.data?.anos.find((ano) => ano.ano_execucao === recorte.ano)?.fonte
  const avisosEscopo: string[] = []
  if (recorte.orgaos.length > 0) avisosEscopo.push(AVISO_ORGAO_NAO_SE_APLICA)
  if (recorte.mes !== null && fonte === 'despesa_sof') avisosEscopo.push(AVISO_MES_NAO_SE_APLICA)

  return {
    resposta: api.data,
    carregando: api.error === null && (api.loading || api.data === null),
    erro: api.error,
    avisosEscopo,
  }
}

export type PngDoGrafico = {
  onReady: (handle: EChartHandle) => void
  /** Repassar ao `EChart`; o bloco inclui o aviso de `graficoFalhou` nos avisos do `CartaoBloco`. */
  onErro: (erro: Error) => void
  graficoFalhou: boolean
  mensagemFalhaGrafico: string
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
  const [graficoFalhou, setGraficoFalhou] = useState(false)
  const registrarRef = useRef(registrarPng)

  useEffect(() => {
    registrarRef.current = registrarPng
  }, [registrarPng])

  // O `EChart` desmontado descarta a instância: o handle antigo não pode mais ser usado.
  if (!graficoVisivel && handle !== null) setHandle(null)

  const onReady = useCallback((novo: EChartHandle) => setHandle(novo), [])
  const onErro = useCallback(() => setGraficoFalhou(true), [])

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
    graficoFalhou,
    mensagemFalhaGrafico: MENSAGEM_FALHA_GRAFICO,
    onBaixarPng: registrarPng !== undefined && baixar !== null ? baixar : undefined,
  }
}
