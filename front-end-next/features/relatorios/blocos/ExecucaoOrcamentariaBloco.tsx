'use client'

import { useMemo } from 'react'
import { EChart } from '@/components/EChart'
import type { Bloco, RecorteGlobal } from '@/lib/relatorios'
import { montarOpcaoExecucaoOrcamentaria } from '../opcoes/execucaoOrcamentaria'
import { CartaoBloco } from './CartaoBloco'
import {
  AVISO_ANO_INDISPONIVEL,
  AVISO_MES_INDISPONIVEL,
  useKpisDoRecorte,
  usePngDoGrafico,
  type RegistrarPng,
} from './graficoKpisBloco'

const TITULO = 'Execução Orçamentária'

/**
 * Props no padrão dos blocos do design: recorte global, o bloco da especificação e o registro do
 * "Baixar PNG". `registrarPng` só é passado no modo de leitura; sem ele o cartão não mostra o botão.
 */
export type ExecucaoOrcamentariaBlocoProps = {
  recorte: RecorteGlobal
  bloco: Extract<Bloco, { tipo: 'execucao_orcamentaria' }>
  registrarPng?: RegistrarPng
}

/** Etapas da execução orçamentária em barras ou funil, a partir dos cartões de /v1/dashboard/kpis. */
export function ExecucaoOrcamentariaBloco({ recorte, bloco, registrarPng }: ExecucaoOrcamentariaBlocoProps) {
  const { resposta, indisponivel, carregando, erro } = useKpisDoRecorte(recorte)

  // A opção só muda com a resposta ou o visual: o `EChart` reaplica `setOption` a cada nova identidade.
  const montagem = useMemo(
    () => (resposta ? montarOpcaoExecucaoOrcamentaria(resposta.cartoes, resposta.fonte, bloco.visual) : null),
    [resposta, bloco.visual],
  )

  const graficoVisivel = !erro && !carregando && indisponivel === null && montagem !== null && !montagem.semDados
  const png = usePngDoGrafico(registrarPng, `execucao-orcamentaria-${recorte.ano}`, graficoVisivel)

  if (indisponivel !== null && !erro) {
    return (
      <CartaoBloco titulo={TITULO} carregando={false}>
        <p className="py-4 text-sm text-ink-soft">
          {indisponivel === 'ano' ? AVISO_ANO_INDISPONIVEL : AVISO_MES_INDISPONIVEL}
        </p>
      </CartaoBloco>
    )
  }

  const notas = (montagem?.notas ?? []).map(
    (nota) => `${nota.titulo}: ${nota.motivo ?? 'indisponível para este recorte.'}`,
  )
  const tipoGrafico = bloco.visual === 'funil' ? 'funil de barras horizontais' : 'barras'
  const resumoValores = (montagem?.tabela.linhas ?? []).map((linha) => `${linha[0]} ${linha[1]}`).join('; ')
  const ariaLabel = `Gráfico de ${tipoGrafico} da execução orçamentária por etapa: ${resumoValores}`

  return (
    <CartaoBloco
      titulo={TITULO}
      carregando={carregando}
      erro={erro ?? png.erroGrafico ?? undefined}
      semDados={montagem === null || montagem.semDados}
      tabela={montagem?.tabela}
      onBaixarPng={png.onBaixarPng}
      avisos={notas}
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
