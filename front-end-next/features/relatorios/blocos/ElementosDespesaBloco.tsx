'use client'

import { useMemo } from 'react'
import { EChart } from '@/components/EChart'
import type { Bloco, RecorteGlobal } from '@/lib/relatorios'
import { alturaBarrasHorizontais } from '../opcoes/eixos'
import { LIMITE_ELEMENTOS, montarOpcaoElementosDespesa } from '../opcoes/elementosDespesa'
import { CartaoBloco } from './CartaoBloco'
import {
  LIMITE_LISTA_COMPLETA,
  useFornecedoresDoRecorte,
  usePngDoGrafico,
  type RegistrarPng,
} from './fornecedoresBloco'

const TITULO = 'Elementos de Despesa'

/**
 * Props no padrão dos blocos do design: recorte global, o bloco da especificação e o registro do
 * "Baixar PNG". `registrarPng` é passado só no modo de leitura: o bloco o chama com a função que
 * baixa o PNG quando o gráfico está pronto e com `null` quando deixa de haver gráfico. Sem
 * `registrarPng` (modo de edição), o cartão não mostra "Baixar PNG". Este bloco não tem campos
 * próprios, então `bloco` não é lido.
 */
export type ElementosDespesaBlocoProps = {
  recorte: RecorteGlobal
  bloco: Extract<Bloco, { tipo: 'elementos_despesa' }>
  registrarPng?: RegistrarPng
}

/**
 * Elementos de Despesa (Requisitos 5.7, 5.16, 5.17 e 6.20 a 6.21): `getFornecedores` só com `ano_empenho`
 * e `limite`, usando o campo `tags` da resposta. O `limite` é o mesmo do ranking por liquidado ou pago,
 * para os dois blocos compartilharem a mesma entrada do cache; `tags` não depende dele.
 * Os valores são contagens de empenhos, na ordem da API.
 */
export function ElementosDespesaBloco({ recorte, registrarPng }: ElementosDespesaBlocoProps) {
  const { resposta, carregando, erro, avisosEscopo } = useFornecedoresDoRecorte(recorte, LIMITE_LISTA_COMPLETA)

  const resultado = useMemo(() => (resposta ? montarOpcaoElementosDespesa(resposta.tags) : null), [resposta])

  const emErro = erro !== null
  const semDados = !emErro && !carregando && resultado !== null && resultado.semDados
  const comGrafico = !emErro && !carregando && resultado !== null && !semDados

  const png = usePngDoGrafico(registrarPng, `elementos-despesa-${recorte.ano}`, comGrafico)

  const ariaLabel = `Gráfico de barras horizontais: quantidade de empenhos dos ${LIMITE_ELEMENTOS} primeiros elementos de despesa em ${recorte.ano}`

  const avisos: string[] = [...avisosEscopo]
  if (resultado?.aviso) avisos.push(resultado.aviso)
  if (png.graficoFalhou) avisos.push(`${png.mensagemFalhaGrafico} Os valores continuam disponíveis em "Ver dados em tabela".`)

  return (
    <CartaoBloco
      titulo={TITULO}
      carregando={carregando}
      erro={erro}
      semDados={semDados}
      tabela={comGrafico ? resultado.tabela : undefined}
      onBaixarPng={png.onBaixarPng}
      avisos={avisos}
    >
      {comGrafico && (
        <EChart
          option={resultado.option}
          ariaLabel={ariaLabel}
          className={alturaBarrasHorizontais(resultado.tabela.linhas.length)}
          onReady={png.onReady}
          onErro={png.onErro}
        />
      )}
    </CartaoBloco>
  )
}
