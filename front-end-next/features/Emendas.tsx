'use client'

import { useMemo, useState, type ReactNode } from 'react'
import { ErroApi } from '../components/ErroApi'
import { useApi } from '../hooks/useApi'
import { LIMITE_LISTA_EMENDAS, useEmpenhosEmendas, useKpisEmendas, useListaEmendas } from '../hooks/useEmendas'
import { getFiltrosDashboard } from '../lib/api'
import type {
  AnoDashboard,
  CartaoKpi,
  ItemEmpenhoEmenda,
  LinhaDotacaoAtual,
  RespostaEmpenhosEmendas,
  RespostaKpisDashboard,
} from '../lib/api'
import { filtrarPorBusca } from '../lib/buscaLocal'
import { formatBRL, formatPercent, paraNumero } from '../lib/decimal'
import { percentual, temaDaLinhaDotacao } from '../lib/mappers'
import { AlertTriangle, Calendar, Card, ProgressBar, Search, StatusPill, cn, formatDateBR } from '../lib/ui'

type View = 'consolidado' | 'detalhe' | 'recebidas'

/** Texto exibido no lugar de campo de texto nulo (valores e percentuais usam o Traço de `lib/decimal`). */
const TRACO = '—'

/** Maior `ano_execucao` com dotação detalhada (`fonte` `dotacao`); `null` quando nenhum ano tem. */
function anoDaTela(anos: readonly AnoDashboard[] | undefined): number | null {
  let maior: number | null = null
  for (const item of anos ?? []) {
    if (item.fonte === 'dotacao' && (maior === null || item.ano_execucao > maior)) maior = item.ano_execucao
  }
  return maior
}

/**
 * Rótulo fixo da competência que a tela cobre, no formato "Competência 11/2026 · extraída em 17/11/2026".
 * Sem data de extração (ou com data ilegível), o rótulo traz só o mês e o ano.
 */
function competenciaTexto(competencia: RespostaKpisDashboard['competencia']): string {
  const mesAno = `${String(competencia.mes_referencia).padStart(2, '0')}/${competencia.ano_execucao}`
  const extracao = competencia.data_extracao_fonte ? formatDateBR(competencia.data_extracao_fonte) : ''
  return extracao ? `Competência ${mesAno} · extraída em ${extracao}` : `Competência ${mesAno}`
}

/**
 * Valor do grupo Emendas (`quebra.emendas`) de um cartão da API, já somado no back-end; `null` quando o cartão
 * não existe ou não tem quebra. Só leitura: nada é somado nem subtraído aqui.
 */
function valorEmendasDoCartao(kpis: RespostaKpisDashboard, chave: CartaoKpi['chave']): string | null {
  return kpis.cartoes.find((cartao) => cartao.chave === chave)?.quebra?.emendas ?? null
}

/**
 * Texto do Aviso_Reducao do total das emendas. Em constante (e não em JSX) para as aspas de "Reduzido" ficarem
 * como no critério 11.2 sem `react/no-unescaped-entities`. Qualitativo: a diferença em reais não é exibida.
 */
const TEXTO_AVISO_REDUCAO_TOTAL =
  'O orçado atualizado das emendas é menor que o inicial. A coluna "Reduzido" da listagem mostra a redução de cada emenda.'

/** Contêiner comum dos avisos âmbar da tela; o texto vem em `children`. */
function Aviso({ children }: { children: ReactNode }) {
  return (
    <div role="status" className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  )
}

/**
 * Aviso_Reducao. Só o contêiner é fixo; o texto vem em `children`, para o Detalhe reutilizar o mesmo aviso
 * com o `vl_reduzido` da emenda aberta.
 */
function AvisoReducao({ children }: { children: ReactNode }) {
  return <Aviso>{children}</Aviso>
}

/**
 * Aviso_Regra_Pendente, componente único exibido na visão consolidada (acima da lista) e no Detalhe. Texto fixo e
 * sem valores: a regra de identificação de emendas está pendente, então parlamentar e partido não são lidos
 * dos dados nem inferidos da descrição do PA.
 */
function AvisoRegraPendente() {
  return (
    <Aviso>
      <p className="font-semibold">Regra de identificação de emendas pendente</p>
      <p className="mt-0.5">
        A regra de identificação de emendas está pendente, e por isso parlamentar e partido ainda não são identificados.
      </p>
    </Aviso>
  )
}

/**
 * Orçamento inicial e atualizado do grupo Emendas lado a lado, cada um por `formatBRL`. A comparação por
 * `paraNumero` só decide se o Aviso_Reducao aparece; nenhuma diferença é calculada nem exibida. Se um dos
 * dois valores não é numérico, o aviso é omitido.
 */
function OrcadoInicialEAtualizado({ inicial, atualizado }: { inicial: string | null; atualizado: string | null }) {
  const numeroInicial = paraNumero(inicial)
  const numeroAtualizado = paraNumero(atualizado)
  const reduzido = numeroInicial !== null && numeroAtualizado !== null && numeroAtualizado < numeroInicial
  return (
    <div className="border-t border-line pt-5">
      <div className="grid grid-cols-2 gap-6">
        <Metric label="Orçamento Inicial" top={formatBRL(inicial)} />
        <Metric label="Orçamento Atualizado" top={formatBRL(atualizado)} />
      </div>
      {reduzido && (
        <div className="mt-4">
          <AvisoReducao>{TEXTO_AVISO_REDUCAO_TOTAL}</AvisoReducao>
        </div>
      )}
    </div>
  )
}

/**
 * Percentual de execução da emenda: empenhado sobre orçado atualizado, ou `null` quando a base é
 * nula ou zero. É o único ponto que escolhe a base do percentual: a lista e o Detalhe usam esta função.
 */
function percentualDeExecucao(linha: LinhaDotacaoAtual): number | null {
  return percentual(linha.vl_empenhado_liquido, linha.vl_orcado_atualizado)
}

/**
 * Largura da barra de execução, em pontos percentuais de 0 a 100. Percentual nulo (base nula ou zero) dá 0, nunca
 * `NaN`; percentual acima de 100 ou negativo fica preso à faixa, e o texto mostra o valor real por `formatPercent`.
 */
function larguraDaBarra(pct: number | null): number {
  return pct === null ? 0 : Math.min(Math.max(pct, 0), 100)
}

/** `true` quando o valor textual é numérico e maior que zero. É só uma comparação com zero, sem somar dinheiro. */
function maiorQueZero(valor: string | null | undefined): boolean {
  return (paraNumero(valor) ?? 0) > 0
}

/** `done`: já ocorreu; `active`: em aberto; `todo`: ainda sem valor. */
type EstadoMarco = 'done' | 'active' | 'todo'

type MarcoDaExecucao = {
  titulo: string
  descricao: string
  /** Valor da dotação, como veio da API; a tela só o formata. */
  valor: string | null | undefined
  estado: EstadoMarco
}

/**
 * Marcos da Linha do Tempo da Execução, com os valores da própria dotação (orçado atualizado, empenhado, pago
 * e saldo). O estado de cada marco vem só da comparação do seu valor com zero; nada é somado nem subtraído, e não há data.
 */
function marcosDaExecucao(emenda: LinhaDotacaoAtual): MarcoDaExecucao[] {
  return [
    {
      titulo: 'Orçado atualizado',
      descricao: 'Dotação após reduções',
      valor: emenda.vl_orcado_atualizado,
      estado: maiorQueZero(emenda.vl_orcado_atualizado) ? 'done' : 'todo',
    },
    {
      titulo: 'Empenhado',
      descricao: 'Empenho líquido acumulado',
      valor: emenda.vl_empenhado_liquido,
      estado: maiorQueZero(emenda.vl_empenhado_liquido) ? 'done' : 'todo',
    },
    {
      titulo: 'Pago',
      descricao: 'Pagamento no exercício',
      valor: emenda.vl_pago_exercicio,
      estado: maiorQueZero(emenda.vl_pago_exercicio) ? 'done' : 'todo',
    },
    {
      titulo: 'Saldo da dotação',
      descricao: 'Saldo registrado na dotação',
      valor: emenda.vl_saldo_dotacao,
      estado: maiorQueZero(emenda.vl_saldo_dotacao) ? 'active' : 'todo',
    },
  ]
}

/** Parlamentar e partido do Detalhe: sempre este texto, enquanto a regra de identificação estiver pendente. */
const NAO_IDENTIFICADO = 'Não identificado'

/** Coordenação sem descrição ou com o código `-1` (sem coordenação). */
const COORDENACAO_NAO_INFORMADA = 'Não informada'

/** Campo de texto do Detalhe: nulo, ausente ou em branco vira o Traço. */
function textoOuTraco(valor: string | null | undefined): string {
  const texto = valor?.trim()
  return texto ? texto : TRACO
}

/** Coordenação da emenda: "Não informada" quando `desc_coordenacao` é nula (ou em branco) ou o código é `-1`. */
function coordenacaoDaEmenda(linha: LinhaDotacaoAtual): string {
  const descricao = linha.desc_coordenacao?.trim()
  if (!descricao || linha.cod_coordenacao?.trim() === '-1') return COORDENACAO_NAO_INFORMADA
  return descricao
}

/** Rótulo legível e tom do `StatusPill` de cada situação de nota de empenho (`situacao` da API). */
const SITUACAO_EMPENHO: Record<ItemEmpenhoEmenda['situacao'], { rotulo: string; tom: string }> = {
  anulado: { rotulo: 'Anulado', tom: 'red' },
  pago: { rotulo: 'Pago', tom: 'green' },
  pago_parcial: { rotulo: 'Pago parcial', tom: 'amber' },
  liquidado: { rotulo: 'Liquidado', tom: 'blue' },
  empenhado: { rotulo: 'Empenhado', tom: 'slate' },
}

/** Situação que a tela não conhece (a API ganhou um valor novo): o Traço, e nunca `undefined` na célula. */
const SITUACAO_DESCONHECIDA = { rotulo: TRACO, tom: 'slate' }

/** Data de emissão por `formatDateBR`; data nula ou ilegível vira o Traço. */
function dataOuTraco(iso: string | null | undefined): string {
  return (iso ? formatDateBR(iso) : '') || TRACO
}

/** Inteiro em pt-BR para os contadores de notas. */
function formatarInteiro(valor: number): string {
  return valor.toLocaleString('pt-BR')
}

/**
 * Resposta das notas de empenho só quando ela pertence à emenda aberta. `useApi` mantém a resposta anterior
 * até a nova chegar, e a rota ecoa `cod_projeto_atividade` e `ano_empenho`: uma resposta de outro PA ou de
 * outro ano nunca é exibida como se fosse desta emenda.
 */
function notasDaEmenda(
  resposta: RespostaEmpenhosEmendas | null,
  ano: number,
  codProjetoAtividade: string | null,
): RespostaEmpenhosEmendas | null {
  if (resposta === null || codProjetoAtividade === null) return null
  return resposta.cod_projeto_atividade === codProjetoAtividade && resposta.ano_empenho === ano ? resposta : null
}

/**
 * Texto em que a busca procura: só o código PA e a descrição. O separador é uma quebra de linha, que
 * não se digita na caixa, para o termo nunca casar atravessando os dois campos.
 */
function textoBuscavelEmenda(linha: LinhaDotacaoAtual): string {
  return [linha.cod_projeto_atividade, linha.desc_projeto_atividade]
    .filter((v): v is string => typeof v === 'string' && v.length > 0)
    .join('\n')
}

function SubNav({ view, onView }: { view: View; onView: (v: View) => void }) {
  const items: { key: View; label: string }[] = [
    { key: 'consolidado', label: 'Ao Orçamento' },
    { key: 'recebidas', label: 'Emendas Recebidas' },
  ]
  return (
    <div className="flex gap-1 rounded-lg border border-line bg-white p-1">
      {items.map((it) => (
        <button
          key={it.key}
          onClick={() => onView(it.key)}
          className={cn(
            'rounded-md px-3 py-1.5 text-sm font-semibold transition-colors',
            (view === it.key || (view === 'detalhe' && it.key === 'consolidado'))
              ? 'bg-brand text-white'
              : 'text-ink-soft hover:bg-slate-50',
          )}
        >
          {it.label}
        </button>
      ))}
    </div>
  )
}

/** Caixa controlada: o estado do termo fica em `Emendas()`; quem filtra a lista é o `Consolidado`. */
function SearchBox({ valor, onChange }: { valor: string; onChange: (termo: string) => void }) {
  return (
    <Card className="p-5">
      <h2 className="font-archivo text-lg font-bold text-ink">Consultar Emenda por Código PA ou Descrição</h2>
      <p className="mt-1 text-sm text-ink-soft">
        Filtre as emendas parlamentares da listagem pelo código PA ou pela descrição do projeto/atividade.
      </p>
      <div className="mt-4">
        <label className="relative block">
          <span className="sr-only">Buscar por código PA ou descrição</span>
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={valor}
            onChange={(e) => onChange(e.target.value)}
            autoComplete="off"
            aria-describedby="emendas-busca-aviso"
            placeholder="Ex: 9234 ou parte da descrição..."
            className="w-full rounded-md border border-line bg-slate-50 py-3 pl-10 pr-3 text-base text-ink outline-none placeholder:text-slate-500 focus:border-brand focus:bg-white sm:text-sm"
          />
        </label>
        <p id="emendas-busca-aviso" className="mt-1.5 text-[11px] text-slate-500">
          A busca filtra somente as emendas já carregadas.
        </p>
      </div>
    </Card>
  )
}

/* ---- Consolidated list -------------------------------------------------- */
function Consolidado({
  ano,
  kpis,
  carregandoKpis,
  erroKpis,
  rotuloCompetencia,
  linhas,
  carregando,
  erro,
  busca,
  onBusca,
  onOpen,
}: {
  ano: number
  kpis: RespostaKpisDashboard | null
  carregandoKpis: boolean
  erroKpis: Error | null
  rotuloCompetencia: string | null
  linhas: LinhaDotacaoAtual[]
  carregando: boolean
  erro: Error | null
  busca: string
  onBusca: (termo: string) => void
  onOpen: (nkDotacao: string) => void
}) {
  const kpisDisponiveis = !carregandoKpis && !erroKpis && kpis !== null
  const listaDisponivel = !carregando && !erro
  const limiteAtingido = listaDisponivel && linhas.length === LIMITE_LISTA_EMENDAS
  // Busca local sobre a lista já carregada: nenhuma requisição, e `linhas` (a lista inteira) não muda.
  const visiveis = useMemo(() => filtrarPorBusca(linhas, busca, textoBuscavelEmenda), [linhas, busca])
  return (
    <>
      <SearchBox valor={busca} onChange={onBusca} />
      <Card className="p-5">
        <h3 className="font-archivo text-base font-bold text-ink">Consolidado de Emendas ao Orçamento</h3>
        <p className="text-sm text-ink-soft">Visão consolidada de todas as emendas parlamentares vinculadas a projetos e atividades orçamentárias</p>
        <div className="mt-4 flex flex-wrap items-center gap-2 rounded-[10px] bg-canvas p-4 text-[13px] text-ink-soft">
          <Calendar className="size-5 text-slate-500" />
          {rotuloCompetencia && <span className="font-bold">{rotuloCompetencia}</span>}
          <span>
            Esta tela cobre somente o ano carregado ({ano}): os anos anteriores não têm dotação detalhada no banco.
          </span>
        </div>
        <div className="mt-5 grid grid-cols-1 gap-x-6 gap-y-5 pb-5 sm:grid-cols-2 lg:grid-cols-4 min-[2080px]:grid-cols-8">
          {carregandoKpis && (
            <p role="status" className="col-span-full text-sm text-ink-soft">
              Carregando indicadores…
            </p>
          )}
          {!carregandoKpis && erroKpis && (
            <div className="col-span-full">
              <ErroApi erro={erroKpis} />
            </div>
          )}
          {/* Um cartão por elemento de `cartoes`, na ordem da API (o de saldo é o de chave `saldo`); o valor é o
              `quebra.emendas` que o back-end já calculou, só formatado aqui. */}
          {kpisDisponiveis &&
            kpis.cartoes.map((cartao) => (
              <Metric
                key={cartao.chave}
                label={cartao.titulo}
                top={cartao.quebra ? formatBRL(cartao.quebra.emendas) : TRACO}
                title={cartao.quebra ? undefined : (cartao.motivo_indisponivel ?? undefined)}
              />
            ))}
          <Metric top={listaDisponivel ? String(linhas.length) : TRACO} main="emendas vinculadas" label="Total de Emendas" accent />
        </div>
        {kpisDisponiveis && (
          <OrcadoInicialEAtualizado
            inicial={valorEmendasDoCartao(kpis, 'orcamento_inicial')}
            atualizado={valorEmendasDoCartao(kpis, 'atualizado')}
          />
        )}
      </Card>

      <AvisoRegraPendente />

      <Card className="overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4">
          <h3 className="font-archivo text-base font-bold text-ink">Listagem de Emendas</h3>
          {listaDisponivel && (
            <span className="rounded-full bg-brand px-3 py-1 text-xs font-semibold text-white">{visiveis.length} registros</span>
          )}
        </div>
        {limiteAtingido && (
          <p role="status" className="border-t border-amber-200 bg-amber-50/60 px-5 py-3 text-sm text-amber-800">
            A lista está limitada a {LIMITE_LISTA_EMENDAS} emendas, o máximo da rota, e pode haver mais emendas do que as exibidas.
          </p>
        )}
        {carregando && (
          <p role="status" className="border-t border-line px-5 py-8 text-center text-sm text-ink-soft">
            Carregando emendas…
          </p>
        )}
        {!carregando && erro && (
          <div className="border-t border-line p-5">
            <ErroApi erro={erro} />
          </div>
        )}
        {listaDisponivel && linhas.length === 0 && (
          <p role="status" className="border-t border-line px-5 py-8 text-center text-sm text-ink-soft">
            Nenhuma emenda carregada
          </p>
        )}
        {listaDisponivel && linhas.length > 0 && visiveis.length === 0 && (
          <p role="status" className="border-t border-line px-5 py-8 text-center text-sm text-ink-soft">
            Nenhuma emenda encontrada para a busca
          </p>
        )}
        {listaDisponivel && visiveis.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1140px] border-t border-line">
              <thead>
                <tr className="text-left text-[11px] font-semibold uppercase text-ink-soft">
                  <th className="py-2.5 pl-5 pr-3">Código PA</th>
                  <th className="px-3 py-2.5">
                    Temática
                    {/* Rótulo da heurística provisória, visível e sem caixa alta (o `th` está em `uppercase`). */}
                    <span className="block text-[11px] font-normal normal-case">classificação provisória</span>
                  </th>
                  <th className="px-3 py-2.5 text-right">Orçado Inicial</th>
                  <th className="px-3 py-2.5 text-right">Reduzido</th>
                  <th className="px-3 py-2.5 text-right">Orçado Atualizado</th>
                  <th className="px-3 py-2.5 text-right">Empenhado</th>
                  <th className="px-3 py-2.5 text-right">Pago</th>
                  <th className="px-3 py-2.5 text-right">% Execução</th>
                </tr>
              </thead>
              <tbody>
                {visiveis.map((linha, indice) => {
                  const nk = linha.nk_dotacao
                  const codigoPa = linha.cod_projeto_atividade ?? TRACO
                  const pct = percentualDeExecucao(linha)
                  const reduzida = (paraNumero(linha.vl_reduzido) ?? 0) > 0
                  return (
                    <tr
                      key={nk ?? `sem-nk-${indice}`}
                      data-reduzida={reduzida || undefined}
                      className={cn('border-t border-line text-sm hover:bg-slate-50', reduzida && 'bg-amber-50/30')}
                    >
                      <td className="py-3.5 pl-5 pr-3">
                        {nk != null ? (
                          <button type="button" onClick={() => onOpen(nk)} className="font-semibold text-brand hover:underline tabular-nums">
                            {codigoPa}
                          </button>
                        ) : (
                          <span className="font-semibold text-ink tabular-nums">{codigoPa}</span>
                        )}
                        <p className="mt-1 max-w-80 text-xs leading-snug text-ink-soft">{linha.desc_projeto_atividade ?? TRACO}</p>
                        {reduzida && (
                          <span className="mt-1.5 inline-flex">
                            <StatusPill tone="amber">Reduzida</StatusPill>
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-3.5">
                        {/* Pílula cinza da tela anterior. A temática vem só de `temaDaLinhaDotacao` (heurística
                            provisória de `lib/mappers.ts`); nenhum campo de partido entra aqui. */}
                        <StatusPill tone="slate">{temaDaLinhaDotacao(linha)}</StatusPill>
                      </td>
                      <td className="px-3 py-3.5 text-right text-ink tabular-nums">{formatBRL(linha.vl_orcado_ano)}</td>
                      <td className={cn('px-3 py-3.5 text-right tabular-nums', reduzida ? 'font-semibold text-amber-700' : 'text-ink-soft')}>
                        {formatBRL(linha.vl_reduzido)}
                      </td>
                      <td className="px-3 py-3.5 text-right text-ink tabular-nums">{formatBRL(linha.vl_orcado_atualizado)}</td>
                      <td className="px-3 py-3.5 text-right text-ink-soft tabular-nums">{formatBRL(linha.vl_empenhado_liquido)}</td>
                      <td className="px-3 py-3.5 text-right text-ink-soft tabular-nums">{formatBRL(linha.vl_pago_exercicio)}</td>
                      <td
                        className={cn(
                          'px-3 py-3.5 text-right font-semibold tabular-nums',
                          pct === null
                            ? 'text-ink-soft'
                            : pct >= 80
                              ? 'text-emerald-600'
                              : pct >= 60
                                ? 'text-amber-600'
                                : 'text-red-500',
                        )}
                      >
                        {formatPercent(pct)}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  )
}

function Metric({ top, main, label, accent, title }: { top: string; main?: string; label: string; accent?: boolean; title?: string }) {
  return (
    <div title={title}>
      <p className="text-[11px] font-semibold uppercase text-ink-soft">{label}</p>
      <p className={cn('mt-1 font-bold tabular-nums', accent ? 'text-2xl text-brand' : 'text-lg text-ink')}>{top}</p>
      {main && <p className="text-xs text-slate-500">{main}</p>}
    </div>
  )
}

/* ---- Notas de empenho vinculadas ---------------------------------------- */
/**
 * Seção "Notas de Empenho Vinculadas" do Detalhe, com uma linha por nota (Item_Empenho_Emenda) e os valores como
 * vieram da API, só formatados. Carregamento e erro ficam só nesta seção: o resto do Detalhe não depende deles.
 * `resposta` já é a da emenda aberta (ver `notasDaEmenda`); `null` sem carregando nem erro é o estado vazio.
 */
function NotasDeEmpenho({
  ano,
  carregando,
  erro,
  resposta,
}: {
  ano: number
  carregando: boolean
  erro: Error | null
  resposta: RespostaEmpenhosEmendas | null
}) {
  const itens = resposta?.itens ?? []
  const disponivel = !carregando && !erro
  // Lista limitada pela página da rota: `total` cobre o recorte inteiro, e `itens` só a página recebida.
  const limitada = disponivel && resposta !== null && resposta.total > itens.length
  return (
    <Card className="overflow-hidden">
      <div className="px-5 pb-4 pt-5">
        <h3 className="font-archivo text-base font-bold text-ink">Notas de Empenho Vinculadas</h3>
        <p className="text-sm text-ink-soft">Notas de empenho de emenda parlamentar deste PA em {ano}</p>
      </div>
      {carregando && (
        <p role="status" className="border-t border-line px-5 py-8 text-center text-sm text-ink-soft">
          Carregando notas de empenho…
        </p>
      )}
      {!carregando && erro && (
        <div className="border-t border-line p-5">
          <ErroApi erro={erro} />
        </div>
      )}
      {disponivel && itens.length === 0 && (
        <p role="status" className="border-t border-line px-5 py-8 text-center text-sm text-ink-soft">
          Nenhum empenho de emenda carregado
        </p>
      )}
      {limitada && resposta && (
        <p role="status" className="border-t border-amber-200 bg-amber-50/60 px-5 py-3 text-sm text-amber-800">
          Mostrando {formatarInteiro(itens.length)} de {formatarInteiro(resposta.total)} notas de empenho. A lista foi limitada.
        </p>
      )}
      {disponivel && itens.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] border-t border-line">
            <thead>
              <tr className="text-left text-[11px] font-semibold uppercase text-ink-soft">
                <th className="py-2.5 pl-5 pr-3">Empenho</th>
                <th className="px-3 py-2.5">Emissão</th>
                <th className="px-3 py-2.5">Credor</th>
                <th className="px-3 py-2.5 text-right">Empenhado</th>
                <th className="px-3 py-2.5 text-right">Liquidado</th>
                <th className="px-3 py-2.5 text-right">Pago</th>
                <th className="py-2.5 pl-3 pr-5">Situação</th>
              </tr>
            </thead>
            <tbody>
              {itens.map((item) => {
                const situacao = SITUACAO_EMPENHO[item.situacao] ?? SITUACAO_DESCONHECIDA
                return (
                  <tr key={`${item.ano_empenho}-${item.cod_empenho}`} className="border-t border-line text-sm hover:bg-slate-50">
                    <td className="py-3.5 pl-5 pr-3">
                      <span className="font-semibold text-ink tabular-nums">{item.cod_empenho}</span>
                      <p className="text-xs text-ink-soft tabular-nums">Ano {item.ano_empenho}</p>
                    </td>
                    <td className="px-3 py-3.5 text-ink-soft tabular-nums">{dataOuTraco(item.data_emissao)}</td>
                    <td className="max-w-64 px-3 py-3.5 text-ink">{textoOuTraco(item.credor_exibicao)}</td>
                    <td className="px-3 py-3.5 text-right text-ink tabular-nums">{formatBRL(item.empenhado)}</td>
                    <td className="px-3 py-3.5 text-right text-ink-soft tabular-nums">{formatBRL(item.liquidado)}</td>
                    <td className="px-3 py-3.5 text-right text-ink-soft tabular-nums">{formatBRL(item.pago)}</td>
                    <td className="py-3.5 pl-3 pr-5">
                      <StatusPill tone={situacao.tom}>{situacao.rotulo}</StatusPill>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

/* ---- PA detail ---------------------------------------------------------- */
/* Cabeçalho, resumo financeiro, barra de execução, avisos, notas de empenho e Linha do Tempo. */
function Detalhe({
  emenda,
  ano,
  rotuloCompetencia,
  onBack,
}: {
  emenda: LinhaDotacaoAtual
  /** Ano da tela: o mesmo `ano_execucao` da dotação, usado como `ano_empenho` das notas. */
  ano: number
  rotuloCompetencia: string | null
  onBack: () => void
}) {
  const reduzida = (paraNumero(emenda.vl_reduzido) ?? 0) > 0
  // Mesmo percentual e mesma base da coluna "% Execução" da lista: só `percentualDeExecucao` escolhe o denominador.
  const pct = percentualDeExecucao(emenda)
  const marcos = marcosDaExecucao(emenda)
  // Notas de empenho do PA aberto. Sem PA a rota não é chamada e a seção mostra o estado vazio; com PA, a seção
  // espera até chegar a resposta desta emenda (a anterior, que `useApi` mantém, não vale).
  const codigoPa = emenda.cod_projeto_atividade ?? null
  const notasReq = useEmpenhosEmendas(ano, codigoPa)
  const erroNotas = notasReq.error
  const notas = erroNotas ? null : notasDaEmenda(notasReq.data, ano, codigoPa)
  const carregandoNotas = codigoPa !== null && !erroNotas && notas === null
  return (
    <>
      <button type="button" onClick={onBack} className="self-start text-sm font-semibold text-brand hover:underline">
        ‹ Voltar à listagem
      </button>
      <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
        <div className="flex min-w-0 flex-col gap-4">
          <Card className="p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
              <span className="font-archivo text-lg font-bold text-brand">PA: {textoOuTraco(emenda.cod_projeto_atividade)}</span>
              {rotuloCompetencia && <span className="text-xs text-slate-500">{rotuloCompetencia}</span>}
            </div>
            <div className="grid gap-6 pt-4 sm:grid-cols-2">
              <div className="space-y-1.5 text-sm">
                <p className="mb-1 text-[11px] font-semibold uppercase text-ink-soft">Dados da Emenda</p>
                <Field k="Projeto/Atividade:" v={textoOuTraco(emenda.desc_projeto_atividade)} />
                <Field k="Dotação:" v={textoOuTraco(emenda.cod_dotacao_formatado)} />
                <Field k="Órgão:" v={textoOuTraco(emenda.desc_orgao)} />
                <Field k="Coordenação:" v={coordenacaoDaEmenda(emenda)} />
                <Field k="Parlamentar:" v={NAO_IDENTIFICADO} />
                <Field k="Partido:" v={NAO_IDENTIFICADO} />
              </div>
              {/* Valores da dotação como vieram da API, só formatados: o saldo é o `vl_saldo_dotacao`, sem conta aqui. */}
              <div className="space-y-1.5 text-sm">
                <p className="mb-1 text-[11px] font-semibold uppercase text-ink-soft">Resumo Financeiro</p>
                <Field k="Orçado Inicial:" v={formatBRL(emenda.vl_orcado_ano)} />
                <Field k="Reduzido:" v={formatBRL(emenda.vl_reduzido)} />
                <Field k="Orçado Atualizado:" v={formatBRL(emenda.vl_orcado_atualizado)} />
                <Field k="Congelado:" v={formatBRL(emenda.vl_congelado_liquido)} />
                <Field k="Empenhado:" v={formatBRL(emenda.vl_empenhado_liquido)} />
                <Field k="Liquidado:" v={formatBRL(emenda.vl_liquidado)} />
                <Field k="Pago:" v={formatBRL(emenda.vl_pago_exercicio)} />
                <Field k="Saldo da Dotação:" v={formatBRL(emenda.vl_saldo_dotacao)} strong />
              </div>
            </div>
            <div className="mt-4" title={pct === null ? 'Percentual indisponível: orçado atualizado nulo ou igual a zero' : undefined}>
              <p className="mb-1.5 text-[11px] font-semibold uppercase text-ink-soft">Execução (empenhado sobre orçado atualizado)</p>
              <ProgressBar pct={larguraDaBarra(pct)} rotulo={formatPercent(pct)} />
            </div>
          </Card>
          <AvisoRegraPendente />
          {reduzida && (
            <AvisoReducao>
              Orçado reduzido desta emenda: {formatBRL(emenda.vl_reduzido)}. É o mesmo valor da coluna Reduzido da listagem.
            </AvisoReducao>
          )}
          <NotasDeEmpenho ano={ano} carregando={carregandoNotas} erro={erroNotas} resposta={notas} />
        </div>
        <div className="flex flex-col gap-4">
          <Card className="p-5">
            <h3 className="font-archivo text-base font-bold text-ink">Linha do Tempo da Execução</h3>
            <p className="text-sm text-ink-soft">Orçado, empenho, pagamento e saldo da dotação deste PA</p>
            <ol className="mt-4 space-y-4">
              {marcos.map((marco, indice) => {
                const ultimo = indice === marcos.length - 1
                return (
                  <li key={marco.titulo} className="relative flex gap-3" data-estado={marco.estado}>
                    {!ultimo && (
                      <span
                        className={cn('absolute left-[7px] top-4 h-full w-0.5', marco.estado === 'todo' ? 'bg-slate-200' : 'bg-emerald-400')}
                        aria-hidden="true"
                      />
                    )}
                    <span
                      className={cn(
                        'relative z-10 mt-0.5 size-4 shrink-0 rounded-full border-2',
                        marco.estado === 'done' && 'border-emerald-500 bg-emerald-500',
                        marco.estado === 'active' && 'border-amber-500 bg-white',
                        marco.estado === 'todo' && 'border-slate-300 bg-white',
                      )}
                    />
                    <div className={cn(marco.estado === 'todo' && 'opacity-60')}>
                      <p className="text-sm font-semibold text-ink">{marco.titulo}</p>
                      <p className="text-xs text-slate-500">{marco.descricao}</p>
                      <p className="text-sm font-semibold text-brand tabular-nums">{formatBRL(marco.valor)}</p>
                    </div>
                  </li>
                )
              })}
            </ol>
          </Card>
        </div>
      </div>
    </>
  )
}

function Field({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return (
    <p className="text-sm">
      <span className="text-ink-soft">{k} </span>
      <span className={cn('font-semibold', strong ? 'text-orange-500' : 'text-ink')}>{v}</span>
    </p>
  )
}

/* ---- Emendas recebidas -------------------------------------------------- */
function Recebidas() {
  return (
    <Card className="border-l-4 border-l-amber-400 p-5">
      <h2 className="font-archivo text-lg font-bold text-ink">Emendas Recebidas</h2>
      <p className="mt-1 text-sm text-ink-soft">
        Não há fonte no banco para as emendas recebidas. Por isso esta aba não exibe valores.
      </p>
    </Card>
  )
}

export function Emendas() {
  const [view, setView] = useState<View>('consolidado')
  const [nkAberta, setNkAberta] = useState<string | null>(null)
  // Fica aqui, e não no `Consolidado`, para o termo sobreviver à ida ao Detalhe e à volta.
  const [busca, setBusca] = useState('')
  const filtrosReq = useApi(getFiltrosDashboard, [])
  const ano = anoDaTela(filtrosReq.data?.anos)
  const listaReq = useListaEmendas(ano)
  const kpisReq = useKpisEmendas(ano)
  // `useApi` mantém o `data` anterior enquanto a próxima resposta carrega, e com erro a lista antiga não é exibida.
  // Com o ano já conhecido e sem resposta nem erro, a requisição da lista ainda não saiu: a tela espera.
  const erroLista = listaReq.error
  const linhas = erroLista ? [] : (listaReq.data?.itens ?? [])
  const carregandoLista = listaReq.loading || (!erroLista && listaReq.data === null)
  // Os KPIs seguem a mesma regra e são independentes da lista: a falha de um não esconde o outro.
  const erroKpis = kpisReq.error
  const kpis = erroKpis ? null : kpisReq.data
  const carregandoKpis = kpisReq.loading || (!erroKpis && kpisReq.data === null)
  const rotuloCompetencia = kpis ? competenciaTexto(kpis.competencia) : null
  const emendaAberta = nkAberta === null ? null : (linhas.find((linha) => linha.nk_dotacao === nkAberta) ?? null)

  let conteudo: ReactNode = null
  if (view !== 'recebidas') {
    if (filtrosReq.error) {
      conteudo = <ErroApi erro={filtrosReq.error} />
    } else if (filtrosReq.loading) {
      conteudo = (
        <Card className="p-8 text-center text-sm text-ink-soft">
          <p role="status">Carregando emendas…</p>
        </Card>
      )
    } else if (ano === null) {
      conteudo = (
        <Card className="p-8 text-center text-sm text-ink-soft">
          <p role="status">Nenhuma dotação detalhada carregada</p>
        </Card>
      )
    } else if (view === 'detalhe' && emendaAberta) {
      conteudo = (
        <Detalhe emenda={emendaAberta} ano={ano} rotuloCompetencia={rotuloCompetencia} onBack={() => setView('consolidado')} />
      )
    } else {
      conteudo = (
        <Consolidado
          ano={ano}
          kpis={kpis}
          carregandoKpis={carregandoKpis}
          erroKpis={erroKpis}
          rotuloCompetencia={rotuloCompetencia}
          linhas={linhas}
          carregando={carregandoLista}
          erro={erroLista}
          busca={busca}
          onBusca={setBusca}
          onOpen={(nk) => {
            setNkAberta(nk)
            setView('detalhe')
          }}
        />
      )
    }
  }

  return (
    <div className="flex w-full flex-col gap-4 px-4 py-6 sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
          Programas <span className="text-slate-300">›</span>{' '}
          <span className="text-brand">{view === 'recebidas' ? 'Emendas Recebidas' : 'Consolidado de Emendas'}</span>
        </p>
        <SubNav view={view} onView={setView} />
      </div>
      {view === 'recebidas' && <Recebidas />}
      {conteudo}
    </div>
  )
}
