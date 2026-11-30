'use client'
import { useMemo } from 'react'
import { EChart } from '@/components/EChart'
import type { Bloco, RecorteGlobal } from '@/lib/relatorios'
import { montarOpcaoExecucaoOrgao } from '../opcoes/execucaoOrgao'
import { CartaoBloco } from './CartaoBloco'
import {
  AVISO_ANO_INDISPONIVEL,
  AVISO_MES_INDISPONIVEL,
  useKpisDoRecorte,
  usePngDoGrafico,
  type RegistrarPng,
} from './graficoKpisBloco'

const TITULO = 'Execução por Órgão'

/**
 * Props no padrão dos blocos do design: recorte global, o bloco da especificação e o registro do
 * "Baixar PNG". `registrarPng` só é passado no modo de leitura; sem ele o cartão não mostra o botão.
 */
export type ExecucaoOrgaoBlocoProps = {
  recorte: RecorteGlobal
  bloco: Extract<Bloco, { tipo: 'execucao_orgao' }>
  registrarPng?: RegistrarPng
}

/**
 * Barras agrupadas de Atualizado, Empenhado e Pago por órgão, a partir de `por_orgao` de
 * /v1/dashboard/kpis (Requisitos 5.3, 6.11). Os valores chegam somados pela API; nada é somado aqui.
 */
export function ExecucaoOrgaoBloco({ recorte, registrarPng }: ExecucaoOrgaoBlocoProps) {
  const { resposta, indisponivel, carregando, erro } = useKpisDoRecorte(recorte)

  const montagem = useMemo(
    () => (resposta ? montarOpcaoExecucaoOrgao(resposta.por_orgao ?? []) : null),
    [resposta],
  )

  const graficoVisivel = !erro && !carregando && indisponivel === null && montagem !== null && !montagem.semDados
  const png = usePngDoGrafico(registrarPng, `execucao-por-orgao-${recorte.ano}`, graficoVisivel)

  if (indisponivel !== null && !erro) {
    return (
      <CartaoBloco titulo={TITULO} carregando={false}>
        <p className="py-4 text-sm text-ink-soft">
          {indisponivel === 'ano' ? AVISO_ANO_INDISPONIVEL : AVISO_MES_INDISPONIVEL}
        </p>
      </CartaoBloco>
    )
  }

  const ariaLabel = 'Gráfico de barras agrupadas com Atualizado, Empenhado e Pago por órgão'

  return (
    <CartaoBloco
      titulo={TITULO}
      carregando={carregando}
      erro={erro ?? png.erroGrafico ?? undefined}
      semDados={montagem === null || montagem.semDados}
      tabela={montagem?.tabela}
      onBaixarPng={png.onBaixarPng}
    >
      {montagem && (
        <EChart
          option={montagem.option}
          ariaLabel={ariaLabel}
          className="h-96 w-full"
          onReady={png.onReady}
          onErro={png.onErro}
        />
      )}
    </CartaoBloco>
  )
}
