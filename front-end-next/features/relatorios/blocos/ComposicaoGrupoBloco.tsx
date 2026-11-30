'use client'

import { useMemo } from 'react'
import { EChart } from '@/components/EChart'
import type { Bloco, RecorteGlobal } from '@/lib/relatorios'
import { construirComposicaoGrupo } from '../opcoes/composicaoGrupo'
import { CartaoBloco } from './CartaoBloco'
import {
  AVISO_ANO_INDISPONIVEL,
  AVISO_MES_INDISPONIVEL,
  useKpisDoRecorte,
  usePngDoGrafico,
  type RegistrarPng,
} from './graficoKpisBloco'

const TITULO = 'Composição por Grupo'

/**
 * Props no padrão dos blocos do design: recorte global, o bloco da especificação e o registro do
 * "Baixar PNG". `registrarPng` só é passado no modo de leitura; sem ele o cartão não mostra o botão.
 */
export type ComposicaoGrupoBlocoProps = {
  recorte: RecorteGlobal
  bloco: Extract<Bloco, { tipo: 'composicao_grupo' }>
  registrarPng?: RegistrarPng
}

/** Rosca Atividades, Folha e Emendas da métrica do bloco. Na fonte `despesa_sof` mostra o motivo sem quebra. */
export function ComposicaoGrupoBloco({ recorte, bloco, registrarPng }: ComposicaoGrupoBlocoProps) {
  const { resposta, indisponivel, carregando, erro } = useKpisDoRecorte(recorte)

  const resultado = useMemo(
    () => (resposta ? construirComposicaoGrupo(resposta, bloco.metrica) : null),
    [resposta, bloco.metrica],
  )

  const graficoVisivel = !erro && !carregando && indisponivel === null && resultado?.estado === 'ok'
  const png = usePngDoGrafico(registrarPng, `composicao-grupo-${bloco.metrica}-${recorte.ano}`, graficoVisivel)

  if (indisponivel !== null && !erro) {
    return (
      <CartaoBloco titulo={TITULO} carregando={false}>
        <p className="py-4 text-sm text-ink-soft">
          {indisponivel === 'ano' ? AVISO_ANO_INDISPONIVEL : AVISO_MES_INDISPONIVEL}
        </p>
      </CartaoBloco>
    )
  }

  const erroCartao = erro ?? png.erroGrafico ?? undefined

  // Fonte `despesa_sof`: sem gráfico, o motivo da API ocupa o lugar dele (Requisito 6.10).
  if (resultado?.estado === 'sem_quebra') {
    return (
      <CartaoBloco titulo={TITULO} carregando={carregando} erro={erroCartao}>
        <p className="py-4 text-sm text-ink-soft">{resultado.motivo}</p>
      </CartaoBloco>
    )
  }

  const ok = resultado?.estado === 'ok' ? resultado : null

  return (
    <CartaoBloco
      titulo={TITULO}
      carregando={carregando}
      erro={erroCartao}
      semDados={ok === null}
      tabela={ok?.tabela}
      onBaixarPng={png.onBaixarPng}
    >
      {ok && <EChart option={ok.option} ariaLabel={ok.ariaLabel} onReady={png.onReady} onErro={png.onErro} />}
    </CartaoBloco>
  )
}
