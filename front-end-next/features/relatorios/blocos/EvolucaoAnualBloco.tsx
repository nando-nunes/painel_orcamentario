'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { EChart, type EChartHandle } from '@/components/EChart'
import type { Bloco, RecorteGlobal } from '@/lib/relatorios'
import { useDadosEvolucaoAnual } from '../dados/useDadosRelatorio'
import { montarOpcaoEvolucaoAnual } from '../opcoes/evolucaoAnual'
import { CartaoBloco } from './CartaoBloco'

const TITULO = 'Evolução Anual 2021–2026'
const NOME_ARQUIVO_PNG = 'evolucao-anual'
const AVISO_GRAFICO = 'Não foi possível carregar o gráfico. Os valores continuam disponíveis em "Ver dados em tabela".'

/**
 * Props no padrão dos blocos do design: recorte global, o bloco da especificação e o registro do
 * "Baixar PNG". `registrarPng` é passado só no modo de leitura: o bloco o chama com a função que
 * baixa o PNG quando o gráfico está pronto e com `null` quando deixa de haver gráfico. Sem
 * `registrarPng` (modo de edição), o cartão não mostra "Baixar PNG".
 */
export type EvolucaoAnualBlocoProps = {
  recorte: RecorteGlobal
  bloco: Extract<Bloco, { tipo: 'evolucao_anual' }>
  registrarPng?: (baixar: (() => void) | null) => void
}

/**
 * Evolução Anual: um `getKpisDashboard` por ano de /v1/dashboard/filtros. Só `orgaos` do recorte
 * entra na consulta; `ano` e `mes` são ignorados (Requisito 5.13). Se qualquer ano falha, a chamada
 * composta rejeita e o bloco mostra só `ErroApi`, sem pontos parciais (Requisito 7.2).
 * Nenhum valor monetário é somado ou subtraído aqui.
 */
export function EvolucaoAnualBloco({ recorte, registrarPng }: EvolucaoAnualBlocoProps) {
  const { data, loading, error } = useDadosEvolucaoAnual(recorte.orgaos)
  const [handle, setHandle] = useState<EChartHandle | null>(null)
  const [graficoFalhou, setGraficoFalhou] = useState(false)

  const resultado = useMemo(() => (data ? montarOpcaoEvolucaoAnual(data) : null), [data])

  const emErro = error !== null
  const carregando = !emErro && (loading || resultado === null)
  const semDados = resultado !== null && resultado.semDados
  const comGrafico = !emErro && !carregando && resultado !== null && !semDados

  // Quando o gráfico deixa de ser exibido, a instância do ECharts é descartada: o handle antigo deixa de servir.
  if (!comGrafico && handle !== null) setHandle(null)

  // `registrarPng` pode mudar de identidade a cada render do pai; a ref evita recadastrar em laço.
  const registrarRef = useRef(registrarPng)
  useEffect(() => {
    registrarRef.current = registrarPng
  }, [registrarPng])

  useEffect(() => {
    registrarRef.current?.(handle ? () => handle.baixarPng(NOME_ARQUIVO_PNG) : null)
  }, [handle])

  useEffect(() => {
    return () => registrarRef.current?.(null)
  }, [])

  const aoFicarPronto = useCallback((novo: EChartHandle) => setHandle(novo), [])
  const aoFalhar = useCallback(() => setGraficoFalhou(true), [])

  const baixarPng = comGrafico && registrarPng !== undefined && handle !== null ? () => handle.baixarPng(NOME_ARQUIVO_PNG) : undefined

  const avisos: string[] = []
  if (resultado?.aviso) avisos.push(resultado.aviso)
  if (graficoFalhou) avisos.push(AVISO_GRAFICO)

  return (
    <CartaoBloco
      titulo={TITULO}
      carregando={carregando}
      erro={error}
      semDados={semDados}
      tabela={resultado?.tabela}
      onBaixarPng={baixarPng}
      avisos={avisos}
    >
      {resultado && (
        <EChart
          option={resultado.option}
          ariaLabel={resultado.ariaLabel}
          className="h-96 w-full"
          onReady={aoFicarPronto}
          onErro={aoFalhar}
        />
      )}
    </CartaoBloco>
  )
}
