'use client'

import type { ReactNode } from 'react'
import { ErroApi } from '@/components/ErroApi'
import type { AnoDashboard, RespostaFiltrosDashboard } from '@/lib/api'
import type { Bloco, RelatorioSpec } from '@/lib/relatorios'
import { cn, formatDateBR } from '@/lib/ui'
import type { RegistrarPng } from './blocos/graficoKpisBloco'
import { ComposicaoGrupoBloco } from './blocos/ComposicaoGrupoBloco'
import { BlocoBoundary } from './blocos/BlocoBoundary'
import { ElementosDespesaBloco } from './blocos/ElementosDespesaBloco'
import { EvolucaoAnualBloco } from './blocos/EvolucaoAnualBloco'
import { ExecucaoOrcamentariaBloco } from './blocos/ExecucaoOrcamentariaBloco'
import { ExecucaoOrgaoBloco } from './blocos/ExecucaoOrgaoBloco'
import { MapaPasBloco } from './blocos/MapaPasBloco'
import { RankingFornecedoresBloco } from './blocos/RankingFornecedoresBloco'
import { ResumoExecutivoBloco } from './blocos/ResumoExecutivoBloco'
import { TextoAnaliseBloco } from './blocos/TextoAnaliseBloco'
import { filtrosDoRecorte } from './dados/filtrosDoRecorte'
import { useDadosRelatorio } from './dados/useDadosRelatorio'

/**
 * `edicao`: pré-visualização do Construtor (sem "Baixar PNG").
 * `leitura`: Visualizador (cada gráfico com dados mostra "Baixar PNG").
 */
export type ModoRelatorio = 'edicao' | 'leitura'

export type RelatorioViewProps = {
  spec: RelatorioSpec
  modo: ModoRelatorio
  className?: string
}

const AVISO_ANO = 'O ano do relatório não está disponível'
const AVISO_MES = 'O mês do relatório não está disponível'

const NOMES_MES = [
  'janeiro',
  'fevereiro',
  'março',
  'abril',
  'maio',
  'junho',
  'julho',
  'agosto',
  'setembro',
  'outubro',
  'novembro',
  'dezembro',
] as const

const ROTULO_FONTE = {
  dotacao: 'Dotação (PAINEL)',
  despesa_sof: 'Despesa SOF',
} as const

/**
 * O "Baixar PNG" de cada bloco é desenhado pelo `CartaoBloco`, que só o mostra quando o bloco recebe
 * `registrarPng`. O cartão guarda o handle do gráfico por conta própria, então aqui basta uma função
 * estável que aceita o registro. Em modo `edicao` ela não é passada.
 */
const REGISTRAR_PNG_LEITURA: RegistrarPng = () => {}

/** Título do cartão de fallback do `BlocoBoundary`, igual ao título que o bloco mostra. */
function tituloDoBloco(bloco: Bloco): string {
  switch (bloco.tipo) {
    case 'resumo_executivo':
      return 'Resumo Executivo (KPIs)'
    case 'texto_analise':
      return bloco.titulo
    case 'execucao_orcamentaria':
      return 'Execução Orçamentária'
    case 'composicao_grupo':
      return 'Composição por Grupo'
    case 'execucao_orgao':
      return 'Execução por Órgão'
    case 'mapa_pas':
      return 'Mapa de PAs 2026'
    case 'ranking_fornecedores':
      return 'Ranking de Fornecedores'
    case 'elementos_despesa':
      return 'Elementos de Despesa'
    case 'evolucao_anual':
      return 'Evolução Anual 2021–2026'
    default:
      return assertNever(bloco)
  }
}

function assertNever(valor: never): never {
  throw new Error(`Tipo de bloco desconhecido: ${JSON.stringify(valor)}`)
}

/** Blocos largos ocupam as duas colunas da grade; os demais dividem a linha. */
function larguraTotal(bloco: Bloco): boolean {
  switch (bloco.tipo) {
    case 'resumo_executivo':
    case 'texto_analise':
    case 'mapa_pas':
    case 'evolucao_anual':
      return true
    case 'execucao_orcamentaria':
    case 'composicao_grupo':
    case 'execucao_orgao':
    case 'ranking_fornecedores':
    case 'elementos_despesa':
      return false
    default:
      return assertNever(bloco)
  }
}

function eBlocoDeTexto(bloco: Bloco): boolean {
  return bloco.tipo === 'texto_analise'
}

/** Renderiza o componente do tipo do bloco. `switch` exaustivo: um tipo novo no catálogo quebra a compilação. */
function renderizarBloco(
  bloco: Bloco,
  recorte: RelatorioSpec['recorte'],
  registrarPng: RegistrarPng | undefined,
): ReactNode {
  switch (bloco.tipo) {
    case 'resumo_executivo':
      return <ResumoExecutivoBloco recorte={recorte} bloco={bloco} />
    case 'texto_analise':
      return <TextoAnaliseBloco recorte={recorte} bloco={bloco} />
    case 'execucao_orcamentaria':
      return <ExecucaoOrcamentariaBloco recorte={recorte} bloco={bloco} registrarPng={registrarPng} />
    case 'composicao_grupo':
      return <ComposicaoGrupoBloco recorte={recorte} bloco={bloco} registrarPng={registrarPng} />
    case 'execucao_orgao':
      return <ExecucaoOrgaoBloco recorte={recorte} bloco={bloco} registrarPng={registrarPng} />
    case 'mapa_pas':
      return <MapaPasBloco recorte={recorte} bloco={bloco} registrarPng={registrarPng} />
    case 'ranking_fornecedores':
      return <RankingFornecedoresBloco recorte={recorte} bloco={bloco} registrarPng={registrarPng} />
    case 'elementos_despesa':
      return <ElementosDespesaBloco recorte={recorte} bloco={bloco} registrarPng={registrarPng} />
    case 'evolucao_anual':
      return <EvolucaoAnualBloco recorte={recorte} bloco={bloco} registrarPng={registrarPng} />
    default:
      return assertNever(bloco)
  }
}

function textoCompetencia(ano: AnoDashboard, mesDoRecorte: number | null, anoDoRecorte: number): string {
  // Fonte `dotacao`: a competência vem do PAINEL. Fonte `despesa_sof`: é o mês do recorte.
  const mes = ano.fonte === 'dotacao' ? (ano.competencia?.mes_referencia ?? null) : mesDoRecorte
  const anoCompetencia = ano.fonte === 'dotacao' ? (ano.competencia?.ano_execucao ?? anoDoRecorte) : anoDoRecorte
  const nomeMes = mes !== null && mes >= 1 && mes <= 12 ? NOMES_MES[mes - 1] : null
  return nomeMes ? `${nomeMes} de ${anoCompetencia}` : String(anoCompetencia)
}

/** Selo_Competencia: competência (mês e ano), Fonte_Dados e, na fonte `dotacao`, a extração da fonte. */
function SeloCompetencia({ ano, spec }: { ano: AnoDashboard; spec: RelatorioSpec }) {
  const extracao =
    ano.fonte === 'dotacao' && ano.competencia?.data_extracao_fonte
      ? formatDateBR(ano.competencia.data_extracao_fonte)
      : ''
  return (
    <p className="inline-flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-line bg-white px-3 py-1.5 text-xs text-ink-soft">
      <span>
        Competência: <strong className="text-ink">{textoCompetencia(ano, spec.recorte.mes, spec.recorte.ano)}</strong>
      </span>
      <span>
        Fonte: <strong className="text-ink">{ROTULO_FONTE[ano.fonte]}</strong>
      </span>
      {extracao !== '' && (
        <span>
          Extração da fonte: <strong className="text-ink">{extracao}</strong>
        </span>
      )}
    </p>
  )
}

/** Recorte_Global em texto: ano, mês (quando existir) e órgãos selecionados. */
function textoRecorte(spec: RelatorioSpec, ano: AnoDashboard | null): string {
  const partes = [`Ano ${spec.recorte.ano}`]
  if (spec.recorte.mes !== null) {
    const nomeMes = spec.recorte.mes >= 1 && spec.recorte.mes <= 12 ? NOMES_MES[spec.recorte.mes - 1] : null
    partes.push(nomeMes ?? `mês ${spec.recorte.mes}`)
  }
  const orgaos = spec.recorte.orgaos
  if (orgaos.length === 0) {
    partes.push('Todos os órgãos')
  } else {
    const nomes = orgaos.map((cod) => {
      const desc = ano?.orgaos.find((o) => o.cod_orgao === cod)?.desc_orgao
      return desc ? `${cod} – ${desc}` : cod
    })
    partes.push(`Órgãos: ${nomes.join('; ')}`)
  }
  return partes.join(' · ')
}

/**
 * Grade de blocos compartilhada entre a pré-visualização do Construtor (`edicao`) e o Visualizador (`leitura`).
 * Título e subtítulo entram como texto React. Cada bloco fica no seu próprio `BlocoBoundary`.
 */
export function RelatorioView({ spec, modo, className }: RelatorioViewProps) {
  const filtrosApi = useDadosRelatorio<RespostaFiltrosDashboard>({ endpoint: 'filtros' })
  const anos = filtrosApi.data?.anos ?? null
  const anoDoRecorte = anos?.find((a) => a.ano_execucao === spec.recorte.ano) ?? null

  const erroFiltros = filtrosApi.error
  const mapeado = anos !== null ? filtrosDoRecorte(spec.recorte, anos) : null
  const indisponivel = mapeado !== null && 'indisponivel' in mapeado ? mapeado.indisponivel : null

  // Sem consulta possível (erro em /filtros ou recorte indisponível), só os blocos de texto continuam visíveis.
  const aviso = erroFiltros ? null : indisponivel === 'ano' ? AVISO_ANO : indisponivel === 'mes' ? AVISO_MES : null
  const somenteTexto = Boolean(erroFiltros) || indisponivel !== null
  const registrarPng = modo === 'leitura' ? REGISTRAR_PNG_LEITURA : undefined

  const blocosVisiveis = spec.blocos
    .map((bloco, indice) => ({ bloco, indice }))
    .filter(({ bloco }) => !somenteTexto || eBlocoDeTexto(bloco))

  return (
    <article className={cn('relatorio-view space-y-5', className)} data-modo={modo}>
      <header className="relatorio-cabecalho space-y-2 break-inside-avoid">
        <h1 className="font-archivo text-2xl font-bold leading-tight text-ink break-words">{spec.titulo}</h1>
        {spec.subtitulo !== '' && <p className="text-base text-ink-soft break-words">{spec.subtitulo}</p>}
        {anoDoRecorte !== null && <SeloCompetencia ano={anoDoRecorte} spec={spec} />}
        <p className="text-xs text-muted">{textoRecorte(spec, anoDoRecorte)}</p>
      </header>

      {erroFiltros ? <ErroApi erro={erroFiltros} /> : null}
      {aviso !== null && (
        <p role="status" className="rounded-lg border border-line bg-white p-4 text-sm text-ink-soft">
          {aviso}
        </p>
      )}

      <div className="relatorio-grade grid grid-cols-1 gap-5 lg:grid-cols-2">
        {blocosVisiveis.map(({ bloco, indice }) => (
          <div
            key={`${indice}-${bloco.tipo}`}
            className={cn('relatorio-bloco min-w-0', larguraTotal(bloco) && 'lg:col-span-2')}
          >
            <BlocoBoundary titulo={tituloDoBloco(bloco)} resetKey={JSON.stringify(bloco)}>
              {renderizarBloco(bloco, spec.recorte, registrarPng)}
            </BlocoBoundary>
          </div>
        ))}
      </div>
    </article>
  )
}
