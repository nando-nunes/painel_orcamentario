'use client'

import { useState } from 'react'
import { Card, ChevronDown, Search, StatusPill, cn, formatDateBR } from '../lib/ui'
import { Donut, HBarChart } from '../components/charts'
import { ErroApi } from '../components/ErroApi'
import { ApiError } from '../lib/api'
import type { ItemFornecedor, RespostaDetalheFornecedor } from '../lib/api'
import { ATRASO_BUSCA_FORNECEDORES_MS, useCredor, useCredores } from '../hooks/useCredores'
import { useDebounce } from '../hooks/useDebounce'
import { termoBuscaValido } from '../hooks/useEmpenhos'
import { formatBRL, formatPercent, paraNumero } from '../lib/decimal'
import {
  descreverRecorte,
  formatarCnpj,
  ordenarContratos,
  percentual,
  proporcaoBarra,
  rotuloSituacaoVigencia,
  urgenciaContrato,
} from '../lib/mappers'
import type { ChaveOrdemContrato, DirecaoOrdem, FaixaUrgencia, SituacaoVigencia } from '../lib/mappers'
import {
  deslocamentoDaPagina,
  formatarIntervalo,
  paginaDoDeslocamento,
  podeAvancarPagina,
  podeVoltarPagina,
} from '../lib/paginacao'

/** Itens por página da lista de fornecedores (Requisito 15.1). */
const LIMITE_FORNECEDORES = 20

/** Itens por página da tabela de empenhos do detalhe (Requisito 18.17). A API aceita de 1 a 500. */
const LIMITE_EMPENHOS = 50

/** Valor do seletor de ano que consulta a API sem `ano_empenho`. */
const TODOS_OS_ANOS = 'todos'

/**
 * Título do cartão do grupo de pessoa física (Requisito 17.6). Substitui o `nome` que a API manda
 * para esse grupo; a tela nunca monta nem mostra documento de pessoa física.
 */
const TITULO_PESSOA_FISICA = 'CPF protegido (LGPD)'

/** Fornecedor selecionável: tem CNPJ de 14 dígitos (o grupo de pessoa física não tem). */
type FornecedorComCnpj = ItemFornecedor & { cnpj: string }

const temCnpj = (item: ItemFornecedor): item is FornecedorComCnpj => item.cnpj !== null

/** Selo exibido quando a API marca `folha_pagamento` (Requisito 17.5). Não altera valores nem ordem. */
function SeloFolhaPagamento() {
  return (
    <span className="shrink-0 rounded-full border border-amber-300 bg-amber-100 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-amber-900">
      Folha de pagamento
    </span>
  )
}

/* Micro-visualização inline: proporção Empenhado vs Liquidado vs Pago ----- */
function ProportionBar({ empenhado, liquidado, pago }: { empenhado: string; liquidado: string; pago: string }) {
  // `null` quando o empenhado é zero ou algum valor não é numérico: barra vazia e "—", nunca NaN.
  const barra = proporcaoBarra(empenhado, liquidado, pago)
  return (
    <div className="mt-3">
      <div
        className="flex h-1.5 w-full overflow-hidden rounded-full bg-slate-100"
        title={
          barra
            ? `Pago ${formatPercent(barra.pago, 0)} · Liquidado ${formatPercent(barra.liquidado, 0)} do empenhado`
            : 'Sem empenhado para calcular a proporção'
        }
      >
        {barra && (
          <>
            <span className="h-full bg-emerald-500" style={{ width: `${barra.pago}%` }} />
            <span className="h-full bg-blue-400" style={{ width: `${barra.liquidadoAPagar}%` }} />
            <span className="h-full bg-slate-300" style={{ width: `${barra.aLiquidar}%` }} />
          </>
        )}
      </div>
      <div className="mt-1.5 flex items-center gap-3 text-[9px] font-semibold uppercase tracking-wide text-slate-500">
        <span className="flex items-center gap-1"><span className="size-2 rounded-full bg-emerald-500" />Pago {formatPercent(barra?.pago, 0)}</span>
        <span className="flex items-center gap-1"><span className="size-2 rounded-full bg-blue-400" />Liq {formatPercent(barra?.liquidado, 0)}</span>
      </div>
    </div>
  )
}

/** `cod_elemento` que a API usa quando a fonte não informa o elemento de despesa. */
const COD_ELEMENTO_NAO_INFORMADO = '-1'

/** Inteiro em pt-BR; `null` e `undefined` viram "—". */
function formatarInteiro(valor: number | null | undefined): string {
  return valor == null ? '—' : valor.toLocaleString('pt-BR')
}

/** "25/11/2026 14:30" no fuso de São Paulo; ausente ou inválido vira "—". */
function formatarMomento(iso: string | null | undefined): string {
  if (!iso) return '—'
  const data = new Date(iso)
  if (Number.isNaN(data.getTime())) return '—'
  return data.toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Sao_Paulo' })
}

/* Detalhe do fornecedor: cabeçalho, distribuição por órgão e empenhos ------- */
/* Tudo vem de `GET /v1/dashboard/fornecedores/{cnpj}`. O navegador não soma nem agrupa valores:
   `por_orgao` e `resumo` chegam prontos, e `paraNumero` serve só ao desenho dos gráficos. */

type OrgaoFornecedor = RespostaDetalheFornecedor['por_orgao'][number]
type EmpenhoFornecedor = RespostaDetalheFornecedor['empenhos']['itens'][number]

/** Cores da rosca, na ordem de `por_orgao`. Repetem quando há mais órgãos que cores. */
const CORES_ORGAOS = ['#1e3a8a', '#3b82f6', '#059669', '#f59e0b', '#8b5cf6', '#e11d48', '#0891b2', '#64748b']

const somenteDigitos = (valor: string) => valor.replace(/\D/g, '')

/** Período dos selos do detalhe: o ano da lista ou "Todos os anos" (Requisito 18.4). */
const rotuloPeriodo = (ano: number | null) => (ano === null ? 'Todos os anos' : String(ano))

/**
 * `useApi` mantém o `data` anterior enquanto a próxima resposta carrega. Só vale a resposta do CNPJ
 * e do ano pedidos agora; a de outro fornecedor ou ano vira `null`, para o detalhe não exibir dados
 * do fornecedor anterior como se fossem do novo.
 */
function detalheDoFornecedor(
  resposta: RespostaDetalheFornecedor | null,
  cnpj: string | null,
  ano: number | null,
): RespostaDetalheFornecedor | null {
  if (resposta === null || cnpj === null) return null
  const { cabecalho } = resposta
  return somenteDigitos(cabecalho.cnpj) === somenteDigitos(cnpj) && cabecalho.ano_empenho === ano ? resposta : null
}

/**
 * Rótulo de cada órgão nos gráficos, na ordem recebida. Dois órgãos com a mesma descrição ganham o
 * código para se distinguirem; nenhum é juntado a outro.
 */
function rotulosDosOrgaos(porOrgao: readonly OrgaoFornecedor[]): string[] {
  const repeticoes = new Map<string, number>()
  for (const orgao of porOrgao) repeticoes.set(orgao.desc_orgao, (repeticoes.get(orgao.desc_orgao) ?? 0) + 1)
  return porOrgao.map((orgao) =>
    (repeticoes.get(orgao.desc_orgao) ?? 0) > 1 && orgao.cod_orgao ? `${orgao.desc_orgao} (${orgao.cod_orgao})` : orgao.desc_orgao,
  )
}

/** `000000000000` é o `cod_processo` que a API usa para empenho sem processo SEI. */
const SEM_PROCESSO = /^0+$/

function CabecalhoDetalhe({
  cnpj,
  nome,
  folhaPagamento,
  periodo,
  totalSelecionados,
  carregando,
  erro,
  onRepetir,
}: {
  cnpj: string
  nome: string
  folhaPagamento: boolean
  periodo: string
  totalSelecionados: number
  carregando: boolean
  erro: Error | null
  onRepetir: () => void
}) {
  // Com mais de um fornecedor selecionado o detalhe é o do primeiro; o nome diz qual (Requisito 18.2).
  const variosSelecionados = totalSelecionados > 1
  return (
    <Card className="border-l-4 border-l-blue-600 p-5 shadow-xs">
      <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-blue-700">Fornecedor em detalhe</p>
      <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1.5">
        <h2 className="font-archivo text-lg font-bold leading-snug text-slate-900">
          {variosSelecionados ? nome : 'Detalhe do fornecedor'}
        </h2>
        {folhaPagamento && <SeloFolhaPagamento />}
      </div>
      <p className="mt-1 font-mono text-[11px] text-slate-500">
        {formatarCnpj(cnpj)} · {periodo}
        {variosSelecionados && ` · primeiro de ${totalSelecionados} selecionados`}
      </p>

      {erro && (
        <div className="mt-4 flex flex-col gap-2">
          <ErroApi erro={erro} />
          {!(erro instanceof ApiError && erro.status === 404) && (
            <button
              type="button"
              onClick={onRepetir}
              className="self-start rounded-md border border-slate-200 px-3 py-2 text-xs font-bold text-slate-600 transition-colors hover:border-slate-400 hover:bg-slate-50"
            >
              Tentar novamente
            </button>
          )}
        </div>
      )}
      {carregando && <p role="status" className="mt-4 text-sm text-slate-500">Carregando detalhe do fornecedor…</p>}
    </Card>
  )
}

/** Rosca e barras de "Distribuição por Órgão Executante" a partir de `por_orgao` (Requisitos 18.3 e 18.4). */
function DistribuicaoPorOrgao({ detalhe, periodo }: { detalhe: RespostaDetalheFornecedor; periodo: string }) {
  const { por_orgao: porOrgao, resumo } = detalhe
  const rotulos = rotulosDosOrgaos(porOrgao)
  // Só para o desenho: valor negativo ou não numérico não ocupa fatia, e sem nenhum valor positivo
  // os gráficos ficam de fora (rosca e barras dividiriam por zero).
  const valores = porOrgao.map((orgao) => Math.max(0, paraNumero(orgao.empenhado) ?? 0))
  const temValor = valores.some((valor) => valor > 0)
  const lider = porOrgao[0]
  const semEmpenhos = <p className="mt-4 text-sm text-slate-500">Este fornecedor não tem empenhos neste período.</p>

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Card className="p-5 shadow-2xs border border-slate-200/80">
        <div className="flex items-center justify-between mb-2">
          <div>
            <h3 className="font-archivo text-base font-bold text-slate-900">
              Distribuição por Órgão Executante
            </h3>
            <p className="text-xs text-slate-500">
              Divisão proporcional dos recursos repassados por secretaria / fundo
            </p>
          </div>
          <span className="text-[11px] font-semibold bg-slate-100 text-slate-600 px-2.5 py-1 rounded-md">
            {periodo}
          </span>
        </div>

        {porOrgao.length === 0 ? (
          semEmpenhos
        ) : (
          <div className="mt-4 flex flex-col sm:flex-row items-center gap-6">
            {temValor && (
              <Donut
                data={porOrgao.map((orgao, i) => ({
                  label: rotulos[i],
                  value: valores[i],
                  color: CORES_ORGAOS[i % CORES_ORGAOS.length],
                }))}
                centerTop={formatBRL(resumo.empenhado)}
                centerBottom="Total empenhado"
                centerTopClassName="px-6 text-center text-xs leading-tight"
              />
            )}
            <ul className="flex-1 space-y-2.5 w-full">
              {porOrgao.map((orgao, i) => (
                <li key={orgao.cod_orgao ?? 'sem-orgao'} className="flex items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="size-3 rounded-xs shrink-0" style={{ background: CORES_ORGAOS[i % CORES_ORGAOS.length] }} />
                    <span className="text-slate-800 font-medium truncate" title={rotulos[i]}>{rotulos[i]}</span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-slate-500 font-mono">{formatBRL(orgao.empenhado)}</span>
                    <span className="min-w-12 text-right font-bold text-slate-900 font-mono bg-slate-100 px-1.5 py-0.5 rounded text-[11px]">
                      {formatPercent(percentual(orgao.empenhado, resumo.empenhado))}
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}
      </Card>

      <Card className="p-5 shadow-2xs border border-slate-200/80">
        <div className="flex items-center justify-between gap-3 mb-4">
          <div>
            <h3 className="font-archivo text-base font-bold text-slate-900">
              Empenhos por Órgão Executante (Valores R$)
            </h3>
            <p className="text-xs text-slate-500">
              Valores absolutos empenhados por unidade orçamentária
            </p>
          </div>
          {lider && (
            <span
              title={lider.desc_orgao}
              className="max-w-64 truncate text-[11px] font-semibold bg-blue-50 text-blue-700 px-2.5 py-1 rounded-md border border-blue-200"
            >
              Líder: {lider.desc_orgao}
            </span>
          )}
        </div>
        {porOrgao.length === 0 ? (
          semEmpenhos
        ) : temValor ? (
          <HBarChart
            data={porOrgao.map((orgao, i) => ({
              label: rotulos[i],
              value: valores[i],
              display: formatBRL(orgao.empenhado),
            }))}
          />
        ) : (
          <p className="text-sm text-slate-500">Sem valor empenhado neste período para comparar os órgãos.</p>
        )}
      </Card>
    </div>
  )
}

/** Tabela de empenhos do fornecedor, com paginação própria e o total `empenhos.total` (Requisito 18.17). */
function EmpenhosDoFornecedor({
  empenhos,
  periodo,
  atualizando,
  onAnterior,
  onProxima,
}: {
  empenhos: RespostaDetalheFornecedor['empenhos']
  periodo: string
  atualizando: boolean
  onAnterior: () => void
  onProxima: () => void
}) {
  const estado = { deslocamento: empenhos.deslocamento, limite: empenhos.limite, total: empenhos.total }
  const linhaDoEmpenho = (nota: EmpenhoFornecedor, indice: number) => {
    const processo = SEM_PROCESSO.test(nota.cod_processo) ? null : nota.cod_processo
    const projeto = [nota.cod_projeto_atividade, nota.desc_projeto_atividade].filter(Boolean).join(' · ')
    const elemento = [nota.cod_elemento, nota.desc_elemento].filter(Boolean).join(' · ')
    return (
      <tr key={`${nota.ano_empenho}-${nota.cod_empenho}-${indice}`} className="hover:bg-slate-50/80 transition-colors text-xs">
        <td className="py-3.5 pl-5 pr-3">
          <p className="font-bold text-slate-900 font-mono">{nota.cod_empenho}</p>
          <p className="text-[10px] text-slate-500 font-mono">Ano {nota.ano_empenho}</p>
        </td>
        <td className="px-3 py-3.5 text-slate-600 tabular-nums whitespace-nowrap">{(nota.data_emissao && formatDateBR(nota.data_emissao)) || '—'}</td>
        <td className="px-3 py-3.5 text-slate-700">{nota.desc_orgao ?? '—'}</td>
        <td className="px-3 py-3.5 font-mono text-[11px] text-slate-600">
          {processo ?? <span className="font-sans italic text-slate-500">Sem processo</span>}
        </td>
        <td className="px-3 py-3.5 text-slate-700">{projeto || '—'}</td>
        <td className="px-3 py-3.5 text-slate-600">{elemento || '—'}</td>
        <td className="px-3 py-3.5 text-slate-600 max-w-xs">
          <span className="line-clamp-2" title={nota.objeto ?? undefined}>{nota.objeto ?? '—'}</span>
        </td>
        <td className="px-3 py-3.5 text-right font-mono font-bold text-slate-900 tabular-nums">{formatBRL(nota.empenhado)}</td>
        <td className="px-3 py-3.5 text-right font-mono text-slate-600 tabular-nums">{formatBRL(nota.liquidado)}</td>
        <td className="px-3 py-3.5 text-right font-mono font-bold text-emerald-700 tabular-nums">{formatBRL(nota.pago)}</td>
      </tr>
    )
  }

  return (
    <Card className="overflow-hidden border border-slate-200/90 shadow-2xs">
      <div className="bg-slate-900 text-white px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h3 className="font-archivo text-base font-bold text-white">Empenhos do Fornecedor</h3>
          <p className="text-xs text-slate-300">Notas de empenho emitidas para este CNPJ · {periodo}</p>
        </div>
        <span className="text-xs font-medium bg-slate-800 text-slate-300 px-3 py-1 rounded-lg border border-slate-700">
          Total: {formatarInteiro(empenhos.total)} {empenhos.total === 1 ? 'empenho' : 'empenhos'}
        </span>
      </div>

      {atualizando && <p role="status" className="border-b border-slate-200 px-5 py-2 text-xs text-slate-500">Carregando empenhos…</p>}
      <div aria-busy={atualizando} className={cn('overflow-x-auto transition-opacity', atualizando && 'opacity-50')}>
        <table className="w-full min-w-[1180px] text-left border-collapse">
          <thead>
            <tr className="bg-slate-100/80 text-[11px] font-bold uppercase tracking-wider text-slate-600 border-b border-slate-200">
              <th className="py-3 pl-5 pr-3">Empenho</th>
              <th className="px-3 py-3">Emissão</th>
              <th className="px-3 py-3">Órgão</th>
              <th className="px-3 py-3">Processo</th>
              <th className="px-3 py-3">Projeto/Atividade</th>
              <th className="px-3 py-3">Elemento</th>
              <th className="px-3 py-3">Objeto</th>
              <th className="px-3 py-3 text-right">Empenhado</th>
              <th className="px-3 py-3 text-right">Liquidado</th>
              <th className="px-3 py-3 text-right">Pago</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200/80">
            {empenhos.itens.map(linhaDoEmpenho)}
            {empenhos.itens.length === 0 && (
              <tr>
                <td colSpan={10} className="py-8 text-center text-sm text-slate-500">
                  Nenhum empenho deste fornecedor neste período.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {empenhos.total > 0 && (
        <nav aria-label="Paginação de empenhos do fornecedor" className="flex items-center justify-between gap-3 border-t border-slate-200 px-5 py-3 text-xs text-slate-600">
          <button
            type="button"
            onClick={onAnterior}
            disabled={!podeVoltarPagina(estado) || atualizando}
            className="rounded-md border border-slate-200 px-3 py-2 font-bold transition-colors hover:border-slate-400 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            ← Anterior
          </button>
          <span className="text-center tabular-nums">
            {formatarIntervalo(estado, empenhos.itens.length)} empenhos
            {' · '}Página {paginaDoDeslocamento(empenhos.deslocamento, empenhos.limite)} de {Math.max(1, Math.ceil(empenhos.total / empenhos.limite))}
          </span>
          <button
            type="button"
            onClick={onProxima}
            disabled={!podeAvancarPagina(estado) || atualizando}
            className="rounded-md border border-slate-200 px-3 py-2 font-bold transition-colors hover:border-slate-400 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Próxima →
          </button>
        </nav>
      )}
    </Card>
  )
}

/* Detalhe do fornecedor: contratos com vigência e urgência ------------------- */
/* `dias_restantes`, `situacao_vigencia` e `valor_atual` chegam calculados da API. O navegador só
   formata (urgenciaContrato, rotuloSituacaoVigencia, formatBRL) e reordena a lista recebida. */

type SecaoContratos = RespostaDetalheFornecedor['contratos']
type ContratoFornecedor = SecaoContratos['itens'][number]
type OrdemContratos = { chave: ChaveOrdemContrato; direcao: DirecaoOrdem }

/** Texto de `motivo_indisponivel` quando a API não manda nenhum (a seção continua sem contratos). */
const MOTIVO_CONTRATOS_INDISPONIVEIS = 'Não foi possível ler os contratos deste fornecedor agora.'

/** Classes do selo de urgência por faixa de cor de `urgenciaContrato`. */
const CLASSES_URGENCIA: Record<FaixaUrgencia, string> = {
  vermelho: 'bg-red-100 text-red-800 border border-red-300 font-bold',
  ambar: 'bg-amber-100 text-amber-900 border border-amber-300 font-bold',
  verde: 'bg-emerald-100 text-emerald-800 border border-emerald-300 font-bold',
  neutro: 'bg-slate-100 text-slate-600 border border-slate-300 font-bold',
}

const TOM_SITUACAO_VIGENCIA: Record<SituacaoVigencia, 'green' | 'slate' | 'amber'> = {
  vigente: 'green',
  encerrado: 'slate',
  sem_data: 'amber',
}

/** Vigência (`data_fim_vigencia` em dd/mm/aaaa) e selo de urgência de um contrato (Requisitos 18.7 a 18.11). */
function VigenciaDoContrato({ contrato }: { contrato: ContratoFornecedor }) {
  const urgencia = urgenciaContrato(contrato.dias_restantes, contrato.situacao_vigencia)
  const fim = (contrato.data_fim_vigencia && formatDateBR(contrato.data_fim_vigencia)) || '—'
  return (
    <>
      <p className="font-bold text-slate-900">{fim}</p>
      {contrato.situacao_vigencia === 'sem_data' ? (
        <p className="mt-1 text-[10px] italic text-slate-500">{urgencia.texto}</p>
      ) : (
        <span className={cn('inline-block mt-1 px-2 py-0.5 rounded text-[10px] whitespace-nowrap', CLASSES_URGENCIA[urgencia.faixa])}>
          {urgencia.texto}
        </span>
      )}
    </>
  )
}

/**
 * Tabela de contratos em que o CNPJ aparece, com o total `contratos.total`. A seção independe do
 * ano da lista. Se a API a marca como indisponível, só ela mostra o motivo; as demais seções do
 * detalhe seguem visíveis (Requisitos 18.5 a 18.16).
 */
function ContratosDoFornecedor({ contratos }: { contratos: SecaoContratos }) {
  const [ordem, setOrdem] = useState<OrdemContratos | null>(null)
  const itens = ordem ? ordenarContratos(contratos.itens, ordem.chave, ordem.direcao) : contratos.itens

  const alternarOrdem = (chave: ChaveOrdemContrato) =>
    setOrdem((anterior) =>
      anterior?.chave === chave ? { chave, direcao: anterior.direcao === 'asc' ? 'desc' : 'asc' } : { chave, direcao: 'desc' },
    )
  const setaDaOrdem = (chave: ChaveOrdemContrato) => (ordem?.chave === chave ? (ordem.direcao === 'asc' ? ' ↑' : ' ↓') : ' ↕')
  const ariaSort = (chave: ChaveOrdemContrato) =>
    ordem?.chave === chave ? (ordem.direcao === 'asc' ? 'ascending' : 'descending') : undefined

  return (
    <Card className="overflow-hidden border border-slate-200/90 shadow-2xs">
      <div className="bg-slate-900 text-white px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h3 className="font-archivo text-base font-bold text-white">Contratos Ativos e Históricos</h3>
          <p className="text-xs text-slate-300">
            Instrumentos vigentes e encerrados em que o CNPJ aparece, de todos os anos
          </p>
        </div>
        <span className="text-xs font-medium bg-slate-800 text-slate-300 px-3 py-1 rounded-lg border border-slate-700">
          {contratos.disponivel
            ? `Total: ${formatarInteiro(contratos.total)} ${contratos.total === 1 ? 'registro' : 'registros'}`
            : 'Indisponível'}
        </span>
      </div>

      {!contratos.disponivel ? (
        <p role="status" className="px-5 py-6 text-sm text-amber-700">
          {contratos.motivo_indisponivel ?? MOTIVO_CONTRATOS_INDISPONIVEIS}
        </p>
      ) : contratos.itens.length === 0 ? (
        <p role="status" className="px-5 py-8 text-center text-sm text-slate-500">
          Nenhum contrato encontrado para este CNPJ
        </p>
      ) : (
        <>
          {contratos.truncado && (
            <p role="status" className="border-b border-slate-200 bg-amber-50 px-5 py-2 text-xs font-medium text-amber-800">
              Mostrando {formatarInteiro(contratos.itens.length)} de {formatarInteiro(contratos.total)} contratos. A lista foi limitada.
            </p>
          )}
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-left border-collapse">
              <thead>
                <tr className="bg-slate-100/80 text-[11px] font-bold uppercase tracking-wider text-slate-600 border-b border-slate-200">
                  <th className="py-3 pl-5 pr-3">Nº Contrato / SEI</th>
                  <th className="px-3 py-3">Órgão</th>
                  <th className="px-3 py-3">Objeto do Contrato</th>
                  <th className="px-3 py-3 text-right" aria-sort={ariaSort('valor')}>
                    <button type="button" onClick={() => alternarOrdem('valor')} className="font-bold uppercase tracking-wider hover:text-blue-700 cursor-pointer">
                      Valor Global<span className="text-slate-500">{setaDaOrdem('valor')}</span>
                    </button>
                  </th>
                  <th className="px-3 py-3" aria-sort={ariaSort('dias')}>
                    <button type="button" onClick={() => alternarOrdem('dias')} className="font-bold uppercase tracking-wider hover:text-blue-700 cursor-pointer">
                      Vigência &amp; Urgência<span className="text-slate-500">{setaDaOrdem('dias')}</span>
                    </button>
                  </th>
                  <th className="px-3 py-3 text-center">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200/80">
                {itens.map((contrato) => (
                  <tr key={contrato.nk_contrato} className="hover:bg-slate-50/80 transition-colors text-xs">
                    <td className="py-3.5 pl-5 pr-3">
                      <p className="font-bold text-slate-900 font-mono">{contrato.numero_original_contrato ?? contrato.nk_contrato}</p>
                      {contrato.cod_processo && <p className="text-[10px] text-slate-500 font-mono">SEI: {contrato.cod_processo}</p>}
                    </td>
                    <td className="px-3 py-3.5 font-semibold text-slate-700">
                      {contrato.desc_orgao ? (
                        <span className="bg-slate-100 text-slate-800 px-2 py-0.5 rounded text-[11px]">{contrato.desc_orgao}</span>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="px-3 py-3.5 text-slate-600 max-w-xs font-medium">
                      <span className="line-clamp-3" title={contrato.objeto ?? undefined}>{contrato.objeto ?? '—'}</span>
                    </td>
                    <td className="px-3 py-3.5 text-right font-bold text-slate-900 font-mono text-sm tabular-nums">
                      {contrato.valor_suspeito ? (
                        <span className="rounded-full bg-amber-50 px-2.5 py-0.5 font-sans text-[11px] font-semibold text-amber-700">
                          Valor inconsistente na fonte
                        </span>
                      ) : (
                        formatBRL(contrato.valor_atual)
                      )}
                    </td>
                    <td className="px-3 py-3.5 text-slate-600 font-mono text-[11px]">
                      <VigenciaDoContrato contrato={contrato} />
                    </td>
                    <td className="px-3 py-3.5 text-center">
                      <StatusPill tone={TOM_SITUACAO_VIGENCIA[contrato.situacao_vigencia] ?? 'slate'}>
                        {rotuloSituacaoVigencia(contrato.situacao_vigencia)}
                      </StatusPill>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Card>
  )
}

/**
 * Cartão compacto exibido com Fornecedor_Ativo (Requisito 19). O banco guarda só a versão ativa de
 * cada credor, então não há linha do tempo nem comparação entre versões. Não recebe props nem usa
 * hook de dados: não consulta a API e não mostra nenhuma versão.
 */
function HistoricoVersoesIndisponivel() {
  return (
    <Card className="border border-slate-200/90 px-5 py-4 shadow-2xs">
      <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-blue-700">Cadastro do credor</p>
      <h3 className="mt-1 font-archivo text-base font-bold text-slate-900">Histórico de versões indisponível</h3>
      <p className="mt-1 text-xs text-slate-500">
        O banco guarda apenas a versão ativa de cada credor, por isso não há versões anteriores nem comparação de atributos para exibir.
      </p>
    </Card>
  )
}

/**
 * Entrada da tela. Uma chamada leve (`limite=1`, sem `ano_empenho`) lê só `anos_disponiveis`, que
 * não depende de filtro. O conteúdo só é montado depois dela, para que a lista já nasça com o ano
 * inicial e nunca consulte "Todos os anos" por engano.
 */
export function Fornecedores() {
  const anosReq = useCredores({ limite: 1 })

  if (anosReq.error) {
    return (
      <div className="flex w-full flex-col gap-3 px-[clamp(1rem,3vw,4rem)] pt-2.5 pb-10">
        <ErroApi erro={anosReq.error} />
        <button
          type="button"
          onClick={() => void anosReq.refetch()}
          className="self-start rounded-md border border-slate-200 px-3 py-2 text-xs font-bold text-slate-600 transition-colors hover:border-slate-400 hover:bg-slate-50"
        >
          Tentar novamente
        </button>
      </div>
    )
  }

  if (!anosReq.data) {
    return (
      <div className="flex w-full flex-col gap-3 px-[clamp(1rem,3vw,4rem)] pt-2.5 pb-10">
        <p role="status" className="text-sm text-slate-500">Carregando fornecedores…</p>
      </div>
    )
  }

  const anos = [...anosReq.data.anos_disponiveis].sort((a, b) => b - a)
  return <FornecedoresConteudo anosDisponiveis={anos} />
}

function FornecedoresConteudo({ anosDisponiveis }: { anosDisponiveis: readonly number[] }) {
  // Ano inicial: o maior de `anos_disponiveis`. Sem nenhum ano, consulta todos os anos.
  const [ano, setAno] = useState<number | null>(anosDisponiveis[0] ?? null)
  const [pagina, setPagina] = useState(1)
  // Seleção por CNPJ. Guarda o item inteiro para sobreviver à troca de página (Requisito 17.11).
  const [selecionados, setSelecionados] = useState<FornecedorComCnpj[]>([])
  const [activeTags, setActiveTags] = useState<string[]>([])
  const [onlyPaid, setOnlyPaid] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [showSupplierDropdown, setShowSupplierDropdown] = useState(false)

  const deslocamento = deslocamentoDaPagina(pagina, LIMITE_FORNECEDORES)
  const listaReq = useCredores({
    ano_empenho: ano,
    cod_elemento: activeTags,
    apenas_pagos: onlyPaid,
    q: searchQuery,
    limite: LIMITE_FORNECEDORES,
    deslocamento,
  })
  // `useApi` mantém o `data` anterior enquanto a próxima resposta carrega: só `loading` muda.
  // Com erro, a lista antiga não é exibida.
  const resposta = listaReq.error ? null : listaReq.data
  const itens = resposta?.itens ?? []
  const carregandoLista = listaReq.loading
  const estadoPagina = { deslocamento, limite: LIMITE_FORNECEDORES, total: resposta?.total ?? null }

  // As tags da API dependem só do ano. `listaReq.data` guarda a última resposta mesmo durante o
  // carregamento ou após um erro, então a lista de tags não pisca nem some ao filtrar por busca,
  // tags ou pagamento.
  const tags = listaReq.data?.tags ?? []
  const tagsCarregadas = listaReq.data !== null
  const totalEmpenhosDasTags = tags.reduce((soma, tag) => soma + tag.quantidade_empenhos, 0)
  const todasSemElemento = tags.length > 0 && tags.every((tag) => tag.cod_elemento === COD_ELEMENTO_NAO_INFORMADO)

  // Busca que de fato foi enviada à API: a mesma regra de `useCredores` (300 ms de pausa e mínimo
  // de 3 caracteres, ou 3 dígitos). Descreve o recorte sem anunciar um filtro que a API não recebeu.
  const buscaAtrasada = useDebounce(searchQuery, ATRASO_BUSCA_FORNECEDORES_MS).trim()
  const buscaAplicada = termoBuscaValido(buscaAtrasada) ? buscaAtrasada : ''
  const tagsDoRecorte = activeTags.map(
    (codigo) => tags.find((tag) => tag.cod_elemento === codigo) ?? { cod_elemento: codigo, desc_elemento: '' },
  )
  const descricaoRecorte =
    descreverRecorte({ ano, tags: tagsDoRecorte, busca: buscaAplicada }) +
    (onlyPaid ? ' · apenas empresas pagas (pago > 0)' : '')

  // Panorama: valores e contagens vêm prontos da API; aqui só se calcula a razão de exibição.
  const totais = resposta?.totais ?? null
  const percentualLiquidado = percentual(totais?.liquidado, totais?.empenhado)
  const percentualPago = percentual(totais?.pago, totais?.liquidado)

  const activeSupplier: FornecedorComCnpj | undefined = selecionados[0]

  // Detalhe do Fornecedor_Ativo (o primeiro CNPJ da seleção), no mesmo ano da lista (Requisito 18.1).
  const cnpjAtivo = activeSupplier?.cnpj ?? null
  // A página de empenhos pertence ao fornecedor e ao ano em que foi aberta: trocar de um ou de outro
  // volta à página 1, qualquer que seja o caminho que mudou o Fornecedor_Ativo.
  const chaveDetalhe = cnpjAtivo === null ? null : `${cnpjAtivo}:${ano ?? TODOS_OS_ANOS}`
  const [estadoEmpenhos, setEstadoEmpenhos] = useState<{ chave: string | null; pagina: number }>({ chave: chaveDetalhe, pagina: 1 })
  if (estadoEmpenhos.chave !== chaveDetalhe) setEstadoEmpenhos({ chave: chaveDetalhe, pagina: 1 })
  const paginaEmpenhos = estadoEmpenhos.chave === chaveDetalhe ? estadoEmpenhos.pagina : 1
  const irParaPaginaEmpenhos = (pagina: number) => setEstadoEmpenhos({ chave: chaveDetalhe, pagina: Math.max(1, pagina) })

  const detalheReq = useCredor(cnpjAtivo, ano, {
    limiteEmpenhos: LIMITE_EMPENHOS,
    deslocamentoEmpenhos: deslocamentoDaPagina(paginaEmpenhos, LIMITE_EMPENHOS),
  })
  // Erro (inclusive 404) e carregamento ficam na área do detalhe; a lista segue visível (18.18 e 18.19).
  // Com erro, o `data` antigo não é exibido, e uma resposta de outro fornecedor ou ano não vale.
  const erroDetalhe = cnpjAtivo !== null ? detalheReq.error : null
  const detalhe = erroDetalhe === null ? detalheDoFornecedor(detalheReq.data, cnpjAtivo, ano) : null
  // Sem resposta válida e sem erro, a tela espera; só a troca de página de empenhos mantém o detalhe e escurece a tabela.
  const carregandoDetalhe = cnpjAtivo !== null && erroDetalhe === null && detalhe === null
  const atualizandoDetalhe = detalhe !== null && detalheReq.loading

  const fornecedoresDaPagina = itens.filter((item): item is FornecedorComCnpj => !item.pessoa_fisica && temCnpj(item))

  const alterarAno = (valor: string) => {
    setAno(valor === TODOS_OS_ANOS ? null : Number(valor))
    // As tags dependem do ano: um `cod_elemento` que não existe no novo ano deixaria a lista vazia,
    // presa a um filtro que nenhuma tag do novo ano mostra como selecionado. As tags do novo ano só
    // chegam com a resposta, então a seleção volta a "Todos os tipos" já nesta mudança, e a consulta
    // sai uma única vez, com o ano novo.
    setActiveTags((atuais) => (atuais.length === 0 ? atuais : []))
    setSelecionados([])
    setPagina(1)
  }

  const alterarApenasPagos = (valor: boolean) => {
    setOnlyPaid(valor)
    setPagina(1)
  }

  const alterarBusca = (valor: string) => {
    setSearchQuery(valor)
    setPagina(1)
  }

  const toggleTag = (codigo: string) => {
    setSelecionados([])
    setPagina(1)
    if (activeTags.includes(codigo)) {
      setActiveTags(activeTags.filter((c) => c !== codigo))
    } else {
      const proximas = [...activeTags, codigo]
      // Todas as tags disponíveis selecionadas equivalem a "Todos os tipos": consulta sem `cod_elemento`.
      const todasSelecionadas = tags.length > 0 && tags.every((tag) => proximas.includes(tag.cod_elemento))
      setActiveTags(todasSelecionadas ? [] : proximas)
    }
  }

  const clearAllTags = () => {
    setActiveTags([])
    setSelecionados([])
    setPagina(1)
  }

  const chooseSupplier = (item: FornecedorComCnpj, mode: 'select' | 'isolate') => {
    setSelecionados((current) => {
      if (mode === 'isolate') return [item]
      return current.some((s) => s.cnpj === item.cnpj) ? current.filter((s) => s.cnpj !== item.cnpj) : [...current, item]
    })
  }

  return (
    <div className="flex w-full flex-col gap-5 pb-10">
      {/* Main Container */}
      <div className="flex w-full max-w-none flex-col gap-5 px-[clamp(1rem,3vw,4rem)]">
        {/* Breadcrumb */}
        <p className="pt-2.5 pr-0 pb-0 pl-0 text-[11px] font-bold uppercase tracking-wider text-slate-500">
          Auditoria <span className="text-slate-300">›</span>{' '}
          <span className="text-blue-600 font-extrabold">Fornecedores &amp; Credores da União</span>
        </p>

        {/* 2. CONSOLIDADO */}
        {selecionados.length === 0 && <Card className="p-6 border-l-4 border-l-blue-600 shadow-xs">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
              <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-blue-700">Panorama consolidado</p>
              <h1 className="mt-1 font-archivo text-xl sm:text-2xl font-black text-slate-900 leading-snug">
                Execução dos fornecedores
              </h1>
              <p className="mt-1 text-xs sm:text-sm font-medium text-slate-500">
                Recorte: {descricaoRecorte}
              </p>
            </div>
            <p className="text-[11px] font-medium text-slate-500 md:text-right">
              Dados atualizados em{' '}
              <time dateTime={resposta?.catalogo.carregado_em} className="font-semibold text-slate-700 tabular-nums">
                {formatarMomento(resposta?.catalogo.carregado_em)}
              </time>
            </p>
          </div>

          <div aria-busy={carregandoLista} className={cn('mt-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 transition-opacity', carregandoLista && 'opacity-50')}>
            <div className="rounded-xl border border-slate-200/80 bg-white p-4 shadow-2xs hover:border-blue-300 transition-colors">
              <div className="flex items-center justify-between text-slate-500 mb-1">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Empenhado</span>
              </div>
              <p className="text-lg sm:text-xl font-black text-slate-900 tabular-nums">
                {formatBRL(totais?.empenhado)}
              </p>
              <p className="text-[11px] font-medium text-slate-500 mt-1">Total alocado em empenhos</p>
            </div>

            <div className="rounded-xl border border-slate-200/80 bg-white p-4 shadow-2xs hover:border-blue-300 transition-colors">
              <div className="flex items-center justify-between text-slate-500 mb-1">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Liquidado</span>
              </div>
              <p className="text-lg sm:text-xl font-black text-slate-900 tabular-nums">
                {formatBRL(totais?.liquidado)}
              </p>
              <p className="text-[11px] font-medium text-emerald-600 mt-1 font-semibold">
                {percentualLiquidado === null ? '—' : `${formatPercent(percentualLiquidado)} do total empenhado`}
              </p>
            </div>

            <div className="rounded-xl border border-slate-200/80 bg-white p-4 shadow-2xs hover:border-blue-300 transition-colors">
              <div className="flex items-center justify-between text-slate-500 mb-1">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Pago</span>
              </div>
              <p className="text-lg sm:text-xl font-black text-green-700 tabular-nums">
                {formatBRL(totais?.pago)}
              </p>
              <p className="text-[11px] font-medium text-slate-500 mt-1">
                {percentualPago === null ? '—' : `${formatPercent(percentualPago)} da liquidação efetuada`}
              </p>
            </div>

            <div className="rounded-xl border border-slate-200/80 bg-white p-4 shadow-2xs hover:border-blue-300 transition-colors">
              <div className="flex items-center justify-between text-slate-500 mb-1">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Empenhos / Fornecedores</span>
              </div>
              <p className="text-lg sm:text-xl font-black text-slate-900 tabular-nums">
                {totais ? `${formatarInteiro(totais.quantidade_empenhos)} ${totais.quantidade_empenhos === 1 ? 'empenho' : 'empenhos'}` : '—'}
              </p>
              <p className="text-[11px] font-medium text-slate-500 mt-1">
                {totais ? `${formatarInteiro(totais.quantidade_credores)} ${totais.quantidade_credores === 1 ? 'fornecedor' : 'fornecedores'}` : '—'}
              </p>
            </div>
          </div>
        </Card>}

        {/* 4. SEÇÃO DE FILTROS AVANÇADOS (Estilo Imagem 2) */}
        <Card className="p-5 shadow-2xs border border-slate-200/90">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 pb-3 border-b border-slate-200/80">
            <div>
              <h3 className="text-xs sm:text-sm font-extrabold uppercase tracking-wide text-slate-800">
                FILTROS AVANÇADOS: TIPO DE DESPESA (ELEMENTO)
              </h3>
              <div className="flex items-center gap-1.5 flex-wrap mt-1">
                <span className="text-[11px] font-semibold text-slate-500">Status:</span>
                {activeTags.length === 0 ? (
                  <span className="font-mono text-xs font-bold text-blue-700 bg-blue-50 px-2 py-0.5 rounded border border-blue-200">
                    Todos os tipos{tagsCarregadas && ` (${formatarInteiro(totalEmpenhosDasTags)})`}
                  </span>
                ) : (
                  <div className="flex items-center gap-1 flex-wrap">
                    <span className="text-[11px] font-bold text-blue-600 bg-blue-50 px-1.5 py-0.5 rounded border border-blue-200">
                      {activeTags.length} selecionado{activeTags.length > 1 ? 's' : ''}
                    </span>
                    {activeTags.map((code) => (
                      <span
                        key={code}
                        className="font-mono text-[10px] font-bold text-blue-900 bg-blue-100 px-1.5 py-0.5 rounded flex items-center gap-1"
                      >
                        {code}
                        <button
                          onClick={() => toggleTag(code)}
                          className="hover:text-red-600 text-[10px] font-bold"
                          title="Remover"
                        >
                          ×
                        </button>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-4 text-xs">
              <label className="flex items-center gap-2 text-slate-700 font-medium">
                <span>Ano do empenho</span>
                <select
                  value={ano === null ? TODOS_OS_ANOS : String(ano)}
                  onChange={(e) => alterarAno(e.target.value)}
                  className="rounded-md border border-slate-200 bg-white px-2 py-1.5 text-xs font-semibold text-slate-800 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100"
                >
                  {anosDisponiveis.map((valor) => (
                    <option key={valor} value={String(valor)}>{valor}</option>
                  ))}
                  <option value={TODOS_OS_ANOS}>Todos os anos</option>
                </select>
              </label>

              <label className="flex items-center gap-2 text-slate-700 font-medium cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={onlyPaid}
                  onChange={(e) => alterarApenasPagos(e.target.checked)}
                  className="rounded text-blue-600 focus:ring-blue-500 size-4 border-slate-300"
                />
                <span>Apenas empresas pagas nesta classificação (pago &gt; 0)</span>
              </label>

              {activeTags.length > 0 && (
                <button
                  onClick={clearAllTags}
                  className="text-slate-500 hover:text-red-600 font-semibold flex items-center gap-1 transition-colors"
                >
                  ✕ Limpar filtro de despesa
                </button>
              )}
            </div>
          </div>

          <div className="relative mt-4 max-w-3xl">
            <label htmlFor="supplier-search" className="mb-1.5 block text-[10px] font-bold uppercase tracking-[0.14em] text-slate-500">Pesquisa de fornecedor</label>
            <div className="relative flex items-center">
              <Search className="pointer-events-none absolute left-3.5 size-4 text-slate-500" />
              <input
                id="supplier-search"
                type="text"
                value={searchQuery}
                onChange={(e) => alterarBusca(e.target.value)}
                placeholder="Buscar por nome ou CNPJ do fornecedor..."
                className="w-full rounded-lg border border-slate-200 bg-slate-50 py-2.5 pl-10 pr-10 text-sm text-slate-800 placeholder:text-slate-500 transition-colors hover:border-blue-200 focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
              />
              <button onClick={() => setShowSupplierDropdown((prev) => !prev)} className="absolute right-2 rounded p-1 text-slate-500 transition-colors hover:bg-blue-50 hover:text-blue-700" title="Selecionar fornecedor">
                <ChevronDown className={cn('size-4 transition-transform', showSupplierDropdown && 'rotate-180')} />
              </button>
            </div>
            {showSupplierDropdown && (
              <div className="absolute left-0 right-0 top-full z-50 mt-1.5 overflow-hidden rounded-lg border border-slate-200 bg-white shadow-xl">
                <div className="border-b border-slate-100 bg-slate-50 p-2 text-[11px] font-semibold uppercase text-slate-500">Selecionar fornecedor da lista</div>
                <ul>
                  {fornecedoresDaPagina.map((supplier) => (
                    <li key={supplier.cnpj}>
                      <button onClick={() => { setSelecionados([supplier]); setShowSupplierDropdown(false) }} className="flex w-full items-center justify-between gap-3 px-3 py-2.5 text-left text-xs transition-colors hover:bg-blue-50">
                        <span className="font-medium text-slate-700">{supplier.nome}</span><span className="shrink-0 font-mono text-slate-500">{formatarCnpj(supplier.cnpj)}</span>
                      </button>
                    </li>
                  ))}
                  {fornecedoresDaPagina.length === 0 && <li className="px-3 py-2.5 text-xs text-slate-500">Nenhum fornecedor nesta página.</li>}
                </ul>
              </div>
            )}
          </div>

          {/* Tags Grid */}
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              aria-pressed={activeTags.length === 0}
              onClick={clearAllTags}
              className={cn(
                'px-3 py-1.5 rounded-full text-xs font-semibold transition-all select-none',
                activeTags.length === 0
                  ? 'bg-blue-600 text-white shadow-xs'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200',
              )}
            >
              Todos os tipos{tagsCarregadas && <span className="ml-1 opacity-70">({formatarInteiro(totalEmpenhosDasTags)})</span>}
            </button>

            {tags.map((tag) => {
              const isSelected = activeTags.includes(tag.cod_elemento)
              return (
                <button
                  key={tag.cod_elemento}
                  type="button"
                  aria-pressed={isSelected}
                  title={`${tag.cod_elemento} · ${tag.desc_elemento}`}
                  onClick={() => toggleTag(tag.cod_elemento)}
                  className={cn(
                    'px-3 py-1.5 rounded-full text-xs font-medium transition-all select-none border flex items-center gap-1.5 cursor-pointer',
                    isSelected
                      ? 'bg-blue-600 text-white border-blue-600 font-bold shadow-xs'
                      : 'bg-slate-50/90 text-slate-700 border-slate-200/80 hover:bg-blue-50 hover:border-blue-300 hover:text-blue-900',
                  )}
                >
                  <span className="font-mono font-bold text-[11px]">{tag.cod_elemento}</span>
                  <span>•</span>
                  <span className="max-w-64 truncate">{tag.desc_elemento}</span>
                  <span
                    className={cn(
                      'ml-0.5 px-1.5 py-0.2 rounded-full text-[10px] font-mono font-bold',
                      isSelected ? 'bg-blue-800 text-white' : 'bg-slate-200/80 text-slate-600',
                    )}
                  >
                    {formatarInteiro(tag.quantidade_empenhos)}
                  </span>
                </button>
              )
            })}
            {!tagsCarregadas && !listaReq.error && (
              <span role="status" className="px-1 py-1.5 text-xs text-slate-500">Carregando elementos de despesa…</span>
            )}
          </div>

          {todasSemElemento && (
            <p role="note" className="mt-3 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-900">
              Elemento de despesa não informado pela fonte neste período
            </p>
          )}
        </Card>

        <section aria-label="Fornecedores encontrados" aria-busy={carregandoLista} className="space-y-3">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-blue-700">Resultado do recorte</p>
              <h2 className="font-archivo text-lg font-bold text-slate-900">Fornecedores encontrados <span className="font-mono text-sm text-slate-500">{resposta ? resposta.total : '—'}</span></h2>
            </div>
            <p className="max-w-xs text-right text-xs text-slate-500">Use as ações em cada card para acumular fornecedores ou analisar apenas um.</p>
          </div>

          {listaReq.error && <ErroApi erro={listaReq.error} />}

          {carregandoLista && <p role="status" className="text-sm text-slate-500">Carregando fornecedores…</p>}

          <div className={cn('grid gap-3 transition-opacity md:grid-cols-2', carregandoLista && 'opacity-50')}>
            {itens.map((item) => {
              const selecionavel = !item.pessoa_fisica && temCnpj(item) ? item : null
              const selected = selecionavel !== null && selecionados.some((s) => s.cnpj === selecionavel.cnpj)
              // Órgãos além do `orgao_principal` (Requisito 17.3).
              const orgaosAdicionais = item.quantidade_orgaos > 1 ? item.quantidade_orgaos - 1 : 0
              return (
                <article key={item.cnpj ?? 'pessoa-fisica'} className={cn('group min-h-52 rounded-xl bg-white p-5 transition-all hover:-translate-y-0.5 hover:shadow-md', selected ? 'ring-2 ring-blue-600 shadow-sm' : 'shadow-[0_1px_2px_rgba(15,23,42,0.06)]')}>
                  <div className="flex items-start justify-between gap-4">
                    <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                      <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-slate-600">{item.orgao_principal ?? 'Órgão não informado'}</span>
                      {orgaosAdicionais > 0 && (
                        <span className="text-[10px] font-semibold text-slate-500">
                          +{orgaosAdicionais} {orgaosAdicionais === 1 ? 'órgão adicional' : 'órgãos adicionais'}
                        </span>
                      )}
                    </div>
                    {selecionavel && <span className={cn('size-5 shrink-0 rounded-full border-2 grid place-items-center text-[10px]', selected ? 'border-blue-600 bg-blue-600 text-white' : 'border-slate-300 text-transparent')}>{selected ? '✓' : '•'}</span>}
                  </div>
                  <div className="mt-4 flex flex-wrap items-start gap-x-2 gap-y-1.5">
                    {/* Pessoa física: título fixo no lugar do `nome` da API. Os demais mostram o `nome` como veio. */}
                    <h3 className="font-archivo text-base font-bold leading-snug text-slate-900">{item.pessoa_fisica ? TITULO_PESSOA_FISICA : item.nome}</h3>
                    {item.folha_pagamento && <SeloFolhaPagamento />}
                  </div>
                  <p className="mt-1 font-mono text-[11px] text-slate-500">{!item.pessoa_fisica && item.cnpj !== null && `${formatarCnpj(item.cnpj)} · `}{formatarInteiro(item.quantidade_empenhos)} {item.quantidade_empenhos === 1 ? 'empenho' : 'empenhos'}</p>
                  {item.objeto_principal && <p className="mt-3 line-clamp-2 text-xs leading-relaxed text-slate-600">{item.objeto_principal}</p>}
                  <div className="mt-4 grid grid-cols-3 gap-2 border-t border-slate-100 pt-3 font-mono text-[11px] tabular-nums">
                    <span><b className="block text-slate-500">EMP.</b><strong className="text-slate-800">{formatBRL(item.empenhado)}</strong></span>
                    <span><b className="block text-slate-500">LIQ.</b><strong className="text-slate-800">{formatBRL(item.liquidado)}</strong></span>
                    <span><b className="block text-slate-500">PAGO</b><strong className="text-emerald-700">{formatBRL(item.pago)}</strong></span>
                  </div>
                  <ProportionBar empenhado={item.empenhado} liquidado={item.liquidado} pago={item.pago} />
                  <p className="mt-3 text-[10px] font-bold uppercase tracking-wide text-blue-700">{item.politica_principal ?? '—'} · PA {item.projeto_atividade_principal ?? '—'}</p>
                  {selecionavel && (
                    <div className="mt-4 grid grid-cols-2 gap-2">
                      <button type="button" aria-pressed={selected} onClick={() => chooseSupplier(selecionavel, 'select')} className={cn('rounded-md px-3 py-2 text-xs font-bold transition-colors', selected ? 'bg-blue-700 text-white hover:bg-blue-800' : 'bg-blue-50 text-blue-700 hover:bg-blue-100')}>Selecionar</button>
                      <button type="button" onClick={() => chooseSupplier(selecionavel, 'isolate')} className="rounded-md border border-slate-200 px-3 py-2 text-xs font-bold text-slate-600 transition-colors hover:border-slate-400 hover:bg-slate-50">Isolar</button>
                    </div>
                  )}
                </article>
              )
            })}
          </div>
          {resposta && !carregandoLista && itens.length === 0 && <div role="status" className="py-10 text-center text-sm text-slate-500">Nenhum fornecedor encontrado</div>}

          {resposta && (
            <nav aria-label="Paginação de fornecedores" className="flex items-center justify-between gap-3 border-t border-slate-200 pt-3 text-xs text-slate-600">
              <button
                type="button"
                onClick={() => setPagina((atual) => Math.max(1, atual - 1))}
                disabled={!podeVoltarPagina(estadoPagina) || carregandoLista}
                className="rounded-md border border-slate-200 px-3 py-2 font-bold transition-colors hover:border-slate-400 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                ← Anterior
              </button>
              <span className="text-center tabular-nums">
                {formatarIntervalo({ deslocamento: resposta.deslocamento, limite: resposta.limite, total: resposta.total }, itens.length)} fornecedores
                {' · '}Página {paginaDoDeslocamento(resposta.deslocamento, resposta.limite)} de {Math.max(1, Math.ceil(resposta.total / resposta.limite))}
              </span>
              <button
                type="button"
                onClick={() => setPagina((atual) => atual + 1)}
                disabled={!podeAvancarPagina(estadoPagina) || carregandoLista}
                className="rounded-md border border-slate-200 px-3 py-2 font-bold transition-colors hover:border-slate-400 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Próxima →
              </button>
            </nav>
          )}

          {selecionados.length > 0 && (
            <div className="mt-6 space-y-3 border-t border-slate-200 pt-6">
              <div className="flex items-center justify-between">
                <div><p className="text-[10px] font-bold uppercase tracking-[0.16em] text-blue-700">Fornecedores em análise</p><h2 className="font-archivo text-lg font-bold text-slate-900">Detalhes selecionados</h2></div>
                <span className="font-mono text-xs font-bold text-slate-500">{selecionados.length} registro{selecionados.length > 1 ? 's' : ''}</span>
              </div>
              <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {selecionados.map((supplier) => (
                  <Card key={supplier.cnpj} className="p-4 border-l-4 border-l-blue-600 shadow-xs">
                    <div>
                      <h3 className="font-archivo text-sm font-black leading-snug text-slate-900">{supplier.nome}</h3>
                      <p className="mt-2 text-xs font-semibold text-slate-600">{supplier.orgao_principal ?? '—'}</p>
                    </div>
                    <p className="mt-3 border-t border-slate-100 pt-3 text-[10px] font-bold uppercase tracking-wide text-blue-700">Temática · {supplier.politica_principal ?? '—'}</p>
                  </Card>
                ))}
              </div>
            </div>
          )}
        </section>

        {activeSupplier && (
          <CabecalhoDetalhe
            cnpj={activeSupplier.cnpj}
            nome={detalhe?.cabecalho.nome ?? activeSupplier.nome}
            folhaPagamento={detalhe?.cabecalho.folha_pagamento ?? activeSupplier.folha_pagamento}
            periodo={rotuloPeriodo(ano)}
            totalSelecionados={selecionados.length}
            carregando={carregandoDetalhe}
            erro={erroDetalhe}
            onRepetir={() => void detalheReq.refetch()}
          />
        )}

        {/* HISTÓRICO DE VERSÕES: o banco guarda só a versão ativa; cartão estático, sem chamada à API */}
        {activeSupplier && <HistoricoVersoesIndisponivel />}

        {/* 5. GRÁFICOS: distribuição por órgão a partir de `por_orgao` */}
        {detalhe && <DistribuicaoPorOrgao detalhe={detalhe} periodo={rotuloPeriodo(ano)} />}

        {/* 7. CONTRATOS DO FORNECEDOR: independem do ano; seção indisponível não derruba as demais */}
        {detalhe && <ContratosDoFornecedor contratos={detalhe.contratos} />}

        {/* 8. EMPENHOS DO FORNECEDOR: paginação própria (`limite_empenhos`/`deslocamento_empenhos`) */}
        {detalhe && (
          <EmpenhosDoFornecedor
            empenhos={detalhe.empenhos}
            periodo={rotuloPeriodo(ano)}
            atualizando={atualizandoDetalhe}
            onAnterior={() => irParaPaginaEmpenhos(paginaEmpenhos - 1)}
            onProxima={() => irParaPaginaEmpenhos(paginaEmpenhos + 1)}
          />
        )}
      </div>
    </div>
  )
}
