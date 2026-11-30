'use client'

import { useMemo } from 'react'
import { EChart } from '@/components/EChart'
import type { ItemFornecedor } from '@/lib/api'
import { paraNumero } from '@/lib/decimal'
import { contemCpf } from '@/lib/relatorios'
import type { Bloco, RecorteGlobal } from '@/lib/relatorios'
import { alturaBarrasHorizontais } from '../opcoes/eixos'
import { GRUPO_CPF_PROTEGIDO, montarOpcaoRankingFornecedores } from '../opcoes/rankingFornecedores'
import { CartaoBloco } from './CartaoBloco'
import {
  LIMITE_LISTA_COMPLETA,
  useFornecedoresDoRecorte,
  usePngDoGrafico,
  type RegistrarPng,
} from './fornecedoresBloco'

const MENSAGEM_SEM_FORNECEDORES = 'Sem fornecedores no recorte'

const AVISO_RANKING_POR_EMPENHADO = 'Ranking entre os 100 maiores fornecedores por empenhado'

/**
 * Props no padrão dos blocos do design: recorte global, o bloco da especificação e o registro do
 * "Baixar PNG". `registrarPng` é passado só no modo de leitura: o bloco o chama com a função que
 * baixa o PNG quando o gráfico está pronto e com `null` quando deixa de haver gráfico. Sem
 * `registrarPng` (modo de edição), o cartão não mostra "Baixar PNG".
 */
export type RankingFornecedoresBlocoProps = {
  recorte: RecorteGlobal
  bloco: Extract<Bloco, { tipo: 'ranking_fornecedores' }>
  registrarPng?: RegistrarPng
}

/**
 * LGPD (Requisito 13.6): o CPF nunca é exibido. Para `pessoa_fisica`, o `nome` da API já identifica o
 * grupo único "CPF protegido (LGPD)"; se, por defeito do dado, ele parecer um CPF, é trocado pelo nome
 * do grupo. O CNPJ é omitido nesse caso (e o builder de opções nem lê o campo `cnpj`).
 */
function protegerPessoaFisica(item: ItemFornecedor): ItemFornecedor {
  if (!item.pessoa_fisica) return item
  const nome = contemCpf(item.nome ?? '') ? GRUPO_CPF_PROTEGIDO : item.nome
  return { ...item, nome, cnpj: null }
}

/**
 * Top Fornecedores (Requisitos 5.5, 5.6, 5.15 a 5.18 e 6.17 a 6.19): `getFornecedores` só com
 * `ano_empenho` e `limite` (100 para `liquidado` e `pago`, o `limite` do bloco para `empenhado`).
 * Para `liquidado` e `pago`, o builder reordena e corta; o aviso lembra que o ranking é entre os 100
 * maiores por empenhado. Nenhum valor monetário é somado ou subtraído aqui.
 */
export function RankingFornecedoresBloco({ recorte, bloco, registrarPng }: RankingFornecedoresBlocoProps) {
  const { metrica, limite } = bloco
  const limiteApi = metrica === 'empenhado' ? limite : LIMITE_LISTA_COMPLETA
  const { resposta, carregando, erro, avisosEscopo } = useFornecedoresDoRecorte(recorte, limiteApi)

  const resultado = useMemo(
    () => (resposta ? montarOpcaoRankingFornecedores(resposta.itens.map(protegerPessoaFisica), metrica, limite) : null),
    [resposta, metrica, limite],
  )

  const listaVazia = resultado !== null && resultado.linhas.length === 0
  const semValores = resultado !== null && !listaVazia && resultado.linhas.every((linha) => paraNumero(linha.valor) === null)
  const emErro = erro !== null
  const comGrafico = !emErro && !carregando && resultado !== null && !listaVazia && !semValores

  const nomeArquivo = `ranking-fornecedores-${recorte.ano}-${metrica}`
  const png = usePngDoGrafico(registrarPng, nomeArquivo, comGrafico)

  const titulo = `Top ${limite} Fornecedores por ${metrica}`
  const ariaLabel = `Gráfico de barras horizontais: ${resultado?.linhas.length ?? 0} maiores fornecedores por valor ${metrica} nos empenhos de ${recorte.ano}`

  const avisos: string[] = [...avisosEscopo]
  if (metrica !== 'empenhado') avisos.push(AVISO_RANKING_POR_EMPENHADO)
  if (png.graficoFalhou) avisos.push(`${png.mensagemFalhaGrafico} Os valores continuam disponíveis em "Ver dados em tabela".`)

  return (
    <CartaoBloco
      titulo={titulo}
      carregando={carregando}
      erro={erro}
      semDados={semValores}
      tabela={comGrafico ? resultado.tabela : undefined}
      onBaixarPng={png.onBaixarPng}
      avisos={avisos}
    >
      {listaVazia && <p className="py-8 text-center text-sm text-ink-soft">{MENSAGEM_SEM_FORNECEDORES}</p>}
      {comGrafico && (
        <EChart
          option={resultado.option}
          ariaLabel={ariaLabel}
          className={alturaBarrasHorizontais(resultado.linhas.length)}
          onReady={png.onReady}
          onErro={png.onErro}
        />
      )}
    </CartaoBloco>
  )
}
