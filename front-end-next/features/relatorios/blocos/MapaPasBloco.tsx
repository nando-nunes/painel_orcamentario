'use client'
import { useMemo } from 'react'
import { EChart } from '@/components/EChart'
import type { RespostaArvoreDotacoes, RespostaFiltrosDashboard } from '@/lib/api'
import type { Bloco, RecorteGlobal } from '@/lib/relatorios'
import { filtrosDoRecorte } from '../dados/filtrosDoRecorte'
import { useDadosRelatorio, type ChamadaDados } from '../dados/useDadosRelatorio'
import { construirMapaPas, type ItemLegendaTema } from '../opcoes/mapaPas'
import { CartaoBloco } from './CartaoBloco'
import {
  AVISO_ANO_INDISPONIVEL,
  AVISO_MES_INDISPONIVEL,
  usePngDoGrafico,
  type RegistrarPng,
} from './graficoKpisBloco'

const TITULO = 'Mapa de PAs 2026'

/**
 * Props no padrão dos blocos do design: recorte global, o bloco da especificação e o registro do
 * "Baixar PNG". `registrarPng` só é passado no modo de leitura; sem ele o cartão não mostra o botão.
 */
export type MapaPasBlocoProps = {
  recorte: RecorteGlobal
  bloco: Extract<Bloco, { tipo: 'mapa_pas' }>
  registrarPng?: RegistrarPng
}

/** `/v1/dashboard/filtros` + `/v1/dashboard/dotacoes-arvore` do recorte, ambos pelo cache de `useDadosRelatorio`. */
function useArvoreDoRecorte(recorte: RecorteGlobal) {
  const filtrosApi = useDadosRelatorio<RespostaFiltrosDashboard>({ endpoint: 'filtros' })
  const filtros = filtrosApi.data ? filtrosDoRecorte(recorte, filtrosApi.data.anos) : null
  const indisponivel = filtros !== null && 'indisponivel' in filtros ? filtros.indisponivel : null
  const chamada: ChamadaDados | null =
    filtros !== null && !('indisponivel' in filtros) ? { endpoint: 'arvore', filtros } : null
  const arvoreApi = useDadosRelatorio<RespostaArvoreDotacoes>(chamada)
  const erro = filtrosApi.error ?? arvoreApi.error
  const carregando =
    !erro && (filtrosApi.loading || (chamada !== null && (arvoreApi.loading || arvoreApi.data === null)))
  return { resposta: arvoreApi.data, indisponivel, carregando, erro }
}

/** Dica de uso do zoom, mostrada abaixo da legenda (não vai para a impressão). */
const DICA_ZOOM =
  "Use o scroll ou clique para aproximar os PAs menores, ou abra 'Ver dados em tabela' para consultar todos os valores."

/**
 * Legenda de temáticas desenhada em React (o treemap não tem legenda própria). Cada item é texto;
 * o quadrado de cor é decorativo (`aria-hidden`) e o rótulo avisa que a classificação é provisória.
 */
function LegendaTematicas({ itens, rotulo }: { itens: readonly ItemLegendaTema[]; rotulo: string }) {
  return (
    <div className="mb-3">
      <p className="text-xs font-semibold text-ink-soft">Temáticas ({rotulo})</p>
      <ul className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1">
        {itens.map((item) => (
          <li key={item.tema} className="flex items-center gap-1.5 text-xs text-ink">
            <span
              aria-hidden="true"
              className="inline-block size-3 shrink-0 rounded-sm"
              style={{ backgroundColor: item.cor }}
            />
            {item.tema}
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-muted print:hidden">{DICA_ZOOM}</p>
    </div>
  )
}

/**
 * Treemap dos projetos/atividades de /v1/dashboard/dotacoes-arvore (Requisitos 5.4, 6.12 a 6.16).
 * A área é o `orcado_atualizado`; nenhum valor monetário é somado ou subtraído no navegador.
 */
export function MapaPasBloco({ recorte, registrarPng }: MapaPasBlocoProps) {
  const { resposta, indisponivel, carregando, erro } = useArvoreDoRecorte(recorte)

  const mapa = useMemo(
    () => (resposta ? construirMapaPas(resposta, recorte.orgaos) : null),
    [resposta, recorte.orgaos],
  )

  const graficoVisivel = !erro && !carregando && indisponivel === null && mapa?.estado === 'ok'
  const png = usePngDoGrafico(registrarPng, `mapa-de-pas-${recorte.ano}`, graficoVisivel)

  if (indisponivel !== null && !erro) {
    return (
      <CartaoBloco titulo={TITULO} carregando={false}>
        <p className="py-4 text-sm text-ink-soft">
          {indisponivel === 'ano' ? AVISO_ANO_INDISPONIVEL : AVISO_MES_INDISPONIVEL}
        </p>
      </CartaoBloco>
    )
  }

  // `disponivel` falso: aviso e `motivo` da API no lugar do treemap (Requisito 6.16).
  if (!erro && !carregando && mapa?.estado === 'indisponivel') {
    return (
      <CartaoBloco titulo={TITULO} carregando={false}>
        <div className="py-4 text-sm text-ink-soft">
          <p className="font-semibold text-ink">{mapa.aviso}</p>
          {mapa.motivo && <p className="mt-1">{mapa.motivo}</p>}
        </div>
      </CartaoBloco>
    )
  }

  return (
    <CartaoBloco
      titulo={TITULO}
      carregando={carregando}
      erro={erro ?? png.erroGrafico ?? undefined}
      semDados={mapa === null || mapa.estado === 'sem_dados'}
      tabela={mapa?.estado === 'ok' ? mapa.tabela : undefined}
      onBaixarPng={png.onBaixarPng}
    >
      {mapa?.estado === 'ok' && (
        <>
          <LegendaTematicas itens={mapa.legenda} rotulo={mapa.rotuloLegenda} />
          <EChart
            option={mapa.option}
            ariaLabel={mapa.ariaLabel}
            className="h-[28rem] w-full"
            onReady={png.onReady}
            onErro={png.onErro}
          />
        </>
      )}
    </CartaoBloco>
  )
}
