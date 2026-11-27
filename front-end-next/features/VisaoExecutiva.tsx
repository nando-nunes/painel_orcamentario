'use client'

import { useState, type ReactNode } from 'react'
import { ErroApi } from '@/components/ErroApi'
import { SkeletonKpiCard } from '@/components/SkeletonScreen'
import { useApi } from '@/hooks/useApi'
import { useDotacoes } from '@/hooks/useDotacoes'
import {
  consultaDashboard,
  getFiltrosDashboard,
  getKpisDashboard,
  type AnoDashboard,
  type FiltrosDashboard,
  type FonteDashboard,
  type MetricasOrgao,
  type RespostaArvoreDotacoes,
  type RespostaKpisDashboard,
} from '@/lib/api'
import { formatBRL } from '@/lib/decimal'
import {
  mapearArvore,
  mapearCartoes,
  temasDoProjeto,
  type CartaoVisual,
  type LinhaDotacao,
  type StatusExecucao,
} from '@/lib/mappers'
import { AlertTriangle, Button, Calendar, Card, CheckCircle, ChevronDown, ChevronRight, ProgressBar, Tag, cn, formatDateBR } from '@/lib/ui'

const MESES = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'] as const
const nomeMes = (mes: number) => MESES[mes - 1] ?? String(mes)
const ROTULO_FONTE_SOF = 'Fonte: API-SOF, totais por órgão'
const ROTULO_PROVISORIA = 'classificação provisória'

function competenciaTexto(ano: AnoDashboard): string {
  const competencia = ano.competencia
  if (!competencia) return ''
  const mesAno = `${String(competencia.mes_referencia).padStart(2, '0')}/${competencia.ano_execucao}`
  const extracao = competencia.data_extracao_fonte ? ` · extraída em ${formatDateBR(competencia.data_extracao_fonte)}` : ''
  return `Competência ${mesAno}${extracao}`
}

/* ---- Seleção por pílulas ------------------------------------------------- */
type Opcao<V extends string | number> = { valor: V; rotulo: string; titulo?: string }

function Pilula({ ativa, onClick, titulo, children }: { ativa: boolean; onClick: () => void; titulo?: string; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={(evento) => {
        evento.stopPropagation()
        onClick()
      }}
      aria-pressed={ativa}
      title={titulo}
      className={cn(
        'rounded-full border px-4 py-2 text-[13px] font-medium transition-colors',
        ativa ? 'border-[#002d62] bg-[#002d62] text-white' : 'border-line bg-white text-ink-soft hover:bg-slate-50',
      )}
    >
      {children}
    </button>
  )
}

/** Uma opção por vez (ano, mês). */
function PilulasUnicas<V extends string | number>({ opcoes, valor, onChange }: { opcoes: Opcao<V>[]; valor: V | null; onChange: (valor: V) => void }) {
  return (
    <div className="flex flex-wrap gap-3">
      {opcoes.map((opcao) => (
        <Pilula key={String(opcao.valor)} ativa={opcao.valor === valor} titulo={opcao.titulo} onClick={() => onChange(opcao.valor)}>
          {opcao.rotulo}
        </Pilula>
      ))}
    </div>
  )
}

/** Várias opções; lista vazia é "Todos". Marcar todas ou desmarcar a última volta para "Todos". */
function PilulasMultiplas({ opcoes, selecionadas, onChange, rotuloTodos }: { opcoes: Opcao<string>[]; selecionadas: string[]; onChange: (valores: string[]) => void; rotuloTodos: string }) {
  const alternar = (valor: string) => {
    const proximas = selecionadas.includes(valor) ? selecionadas.filter((item) => item !== valor) : [...selecionadas, valor]
    onChange(proximas.length === opcoes.length ? [] : proximas)
  }
  return (
    <div className="flex flex-wrap gap-3">
      <Pilula ativa={selecionadas.length === 0} onClick={() => onChange([])}>
        {rotuloTodos}
      </Pilula>
      {opcoes.map((opcao) => (
        <Pilula key={opcao.valor} ativa={selecionadas.includes(opcao.valor)} titulo={opcao.titulo} onClick={() => alternar(opcao.valor)}>
          {opcao.rotulo}
        </Pilula>
      ))}
    </div>
  )
}

/* ---- Painel de filtros --------------------------------------------------- */
function FilterPanel({
  anos,
  anoAtual,
  onAno,
  mes,
  onMes,
  orgaos,
  onOrgaos,
  carregando,
  erro,
  onTentarNovamente,
}: {
  anos: AnoDashboard[]
  anoAtual: AnoDashboard | null
  onAno: (ano: number) => void
  mes: number | null
  onMes: (mes: number) => void
  orgaos: string[]
  onOrgaos: (orgaos: string[]) => void
  carregando: boolean
  erro: Error | null
  onTentarNovamente: () => void
}) {
  const [aberto, setAberto] = useState(false)
  const opcoesOrgao: Opcao<string>[] = (anoAtual?.orgaos ?? []).map((orgao) => ({
    valor: orgao.cod_orgao,
    rotulo: orgao.desc_orgao ?? `Órgão ${orgao.cod_orgao}`,
    titulo: `cod_orgao ${orgao.cod_orgao}`,
  }))
  const nomesOrgaos = orgaos.length
    ? opcoesOrgao.filter((opcao) => orgaos.includes(opcao.valor)).map((opcao) => opcao.rotulo).join(', ')
    : 'Todos'
  const periodo = anoAtual
    ? anoAtual.fonte === 'dotacao'
      ? competenciaTexto(anoAtual)
      : `Mês: ${mes !== null ? nomeMes(mes) : '—'} · ${ROTULO_FONTE_SOF}`
    : ''

  if (erro) {
    return (
      <Card className="p-4">
        <ErroApi erro={erro} />
        <Button variant="ghost" className="mt-3" onClick={onTentarNovamente}>Tentar novamente</Button>
      </Card>
    )
  }

  if (!aberto) {
    return (
      <Card className="cursor-pointer p-4 transition-all hover:bg-slate-50" onClick={() => setAberto(true)}>
        <div className="flex items-center justify-between gap-3" aria-busy={carregando}>
          <div className="flex items-center gap-3">
            <div className="flex size-8 items-center justify-center rounded-lg bg-brand/10 text-brand">
              <ChevronDown className="size-5 -rotate-90" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-ink">Filtros de Pesquisa</h3>
              {carregando ? (
                <span className="skeleton mt-1 block h-3 w-72" />
              ) : (
                <p className="text-xs text-ink-soft">
                  Órgão: <span className="font-semibold text-ink">{nomesOrgaos}</span> · Exercício:{' '}
                  <span className="font-semibold text-ink">{anoAtual?.ano_execucao ?? '—'}</span>
                  {periodo && <> · <span className="font-semibold text-ink">{periodo}</span></>}
                </p>
              )}
            </div>
          </div>
          <span className="text-xs font-semibold text-brand hover:underline">Clique para expandir</span>
        </div>
      </Card>
    )
  }

  return (
    <Card className="p-5">
      <div className="mb-4 flex items-center justify-between border-b border-line pb-3">
        <h3 className="text-sm font-bold text-ink">Filtros de Pesquisa</h3>
        <button
          type="button"
          onClick={(evento) => {
            evento.stopPropagation()
            setAberto(false)
          }}
          className="flex items-center gap-1.5 text-xs font-semibold text-ink-soft hover:text-ink"
        >
          <span>Recolher filtros</span>
          <ChevronDown className="size-4 rotate-180" />
        </button>
      </div>

      {carregando ? (
        <div className="flex flex-col gap-3" aria-busy="true">
          <span className="skeleton block h-8 w-2/3" />
          <span className="skeleton block h-8 w-1/2" />
        </div>
      ) : (
        <>
          <div className="flex flex-col gap-6 lg:flex-row">
            <div className="flex-1">
              <p className="mb-3 text-xs font-bold uppercase text-ink-soft">Órgãos (combine livremente)</p>
              <PilulasMultiplas opcoes={opcoesOrgao} selecionadas={orgaos} onChange={onOrgaos} rotuloTodos="Todos" />
            </div>
            <div className="lg:w-[38%]">
              <p className="mb-3 text-xs font-bold uppercase text-ink-soft">Ano de execução</p>
              <PilulasUnicas
                opcoes={anos.map((ano) => ({
                  valor: ano.ano_execucao,
                  rotulo: String(ano.ano_execucao),
                  titulo: ano.fonte === 'dotacao' ? 'Dotação do PAINEL' : 'API-SOF, totais por órgão',
                }))}
                valor={anoAtual?.ano_execucao ?? null}
                onChange={onAno}
              />
            </div>
          </div>

          {anoAtual?.fonte === 'despesa_sof' ? (
            <div className="mt-4 rounded-[10px] bg-canvas p-4">
              <div className="mb-3 flex flex-wrap items-center gap-2">
                <Calendar className="size-5 text-slate-500" />
                <p className="text-[13px] font-bold text-ink-soft">Mês da execução (obrigatório)</p>
                <Tag>{ROTULO_FONTE_SOF}</Tag>
              </div>
              <PilulasUnicas
                opcoes={(anoAtual.meses_disponiveis ?? []).map((item) => ({ valor: item, rotulo: nomeMes(item) }))}
                valor={mes}
                onChange={onMes}
              />
            </div>
          ) : anoAtual ? (
            <div className="mt-4 flex flex-wrap items-center gap-2 rounded-[10px] bg-canvas p-4 text-[13px] text-ink-soft">
              <Calendar className="size-5 text-slate-500" />
              <span className="font-bold">{competenciaTexto(anoAtual)}</span>
              <span>A dotação tem uma competência por ano; não há filtro de mês.</span>
            </div>
          ) : null}
        </>
      )}
    </Card>
  )
}

/* ---- Cartões ------------------------------------------------------------- */
function KpiCard({ cartao }: { cartao: CartaoVisual }) {
  return (
    <div
      className={cn(
        'flex min-w-[220px] flex-col rounded-2xl border border-[#e0e5ed] bg-white p-3.5 shadow-[0px_2px_6px_0px_rgba(0,0,0,0.04)]',
        cartao.destaque && 'bg-blue-50/20',
      )}
      title={cartao.motivo ?? undefined}
    >
      <p className="flex min-h-[36px] items-center text-sm font-bold text-ink-soft">{cartao.titulo}</p>
      <p
        className={cn(
          'mt-1 font-archivo font-bold tabular-nums',
          cartao.disponivel ? 'text-base text-[#111b2d] sm:text-lg' : 'text-sm text-muted',
        )}
        style={{ fontVariationSettings: '"wdth" 100' }}
      >
        {cartao.total}
      </p>
      <div className="my-2 h-px bg-[#e0e3e8]" />
      <div className="flex flex-col gap-1.5 text-xs">
        {cartao.quebra && (
          <>
            <div className="flex items-center justify-between">
              <span className="text-amber-700">Atividades</span>
              <span className="font-inter font-semibold text-amber-700 tabular-nums">{cartao.quebra.atividades}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-blue-700">Folha</span>
              <span className="font-inter font-semibold text-[#1e3a8a] tabular-nums">{cartao.quebra.folha}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-emerald-700">Emendas</span>
              <span className="font-inter font-semibold text-[#065f46] tabular-nums">{cartao.quebra.emendas}</span>
            </div>
            <div className="my-1 h-px w-full bg-[#e0e3e8]" />
          </>
        )}
        {cartao.extras.map((extra) => (
          <div key={extra.rotulo} className="flex items-center justify-between gap-2 pt-0.5">
            <span className="font-inter font-medium text-[#667085]">{extra.rotulo}</span>
            <span className="font-inter font-semibold text-[#2159ed] tabular-nums">{extra.valor}</span>
          </div>
        ))}
        {!cartao.disponivel && cartao.motivo && <p className="text-[11px] leading-snug text-muted">{cartao.motivo}</p>}
      </div>
    </div>
  )
}

function EstadoVazio({ texto, onLimpar }: { texto: string; onLimpar: () => void }) {
  return (
    <div className="flex flex-col items-center gap-3 p-8 text-center text-sm text-muted">
      <p>{texto}</p>
      <Button variant="ghost" onClick={onLimpar}>Limpar filtros</Button>
    </div>
  )
}

function ErroComRepeticao({ erro, onTentarNovamente }: { erro: Error; onTentarNovamente: () => void }) {
  return (
    <div className="flex flex-col gap-3">
      <ErroApi erro={erro} />
      <div>
        <Button variant="ghost" onClick={onTentarNovamente}>Tentar novamente</Button>
      </div>
    </div>
  )
}

function TabelaOrgaos({ linhas, fonte }: { linhas: MetricasOrgao[]; fonte: FonteDashboard }) {
  const colunas: { chave: keyof MetricasOrgao; rotulo: string }[] = [
    { chave: 'orcamento_inicial', rotulo: 'Orçamento inicial' },
    ...(fonte === 'dotacao' ? [{ chave: 'congelado' as const, rotulo: 'Congelado' }] : []),
    { chave: 'disponivel', rotulo: 'Disponível' },
    { chave: 'atualizado', rotulo: 'Atualizado' },
    { chave: 'empenhado', rotulo: 'Empenhado' },
    { chave: 'liquidado', rotulo: 'Liquidado' },
    { chave: 'pago', rotulo: 'Pago' },
    ...(fonte === 'dotacao' ? [{ chave: 'saldo' as const, rotulo: 'Saldo de dotação' }] : []),
  ]
  return (
    <div className="mt-5 overflow-x-auto rounded-lg border border-line">
      <table className="w-full min-w-[1040px] text-left">
        <thead className="bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-muted">
          <tr>
            <th className="px-4 py-3">Código</th>
            <th className="px-3 py-3">Órgão</th>
            {colunas.map((coluna) => <th key={coluna.chave} className="px-3 py-3 text-right">{coluna.rotulo}</th>)}
          </tr>
        </thead>
        <tbody>
          {linhas.map((linha) => (
            <tr key={linha.cod_orgao ?? 'sem-orgao'} className="border-t border-line text-sm hover:bg-slate-50">
              <td className="px-4 py-3 font-mono font-bold text-brand">{linha.cod_orgao ?? '—'}</td>
              <td className="px-3 py-3 text-ink">{linha.desc_orgao ?? 'Órgão não informado'}</td>
              {colunas.map((coluna) => (
                <td key={coluna.chave} className="px-3 py-3 text-right tabular-nums text-ink-soft">
                  {formatBRL(linha[coluna.chave] as string | null)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {fonte === 'despesa_sof' && <p className="border-t border-line px-4 py-2 text-xs text-muted">{ROTULO_FONTE_SOF}. Congelado e saldo não são publicados pela API-SOF.</p>}
    </div>
  )
}

function KpiPanel({
  resposta,
  carregando,
  erro,
  semResultado,
  onTentarNovamente,
  onLimpar,
}: {
  resposta: RespostaKpisDashboard | null
  carregando: boolean
  erro: Error | null
  semResultado: boolean
  onTentarNovamente: () => void
  onLimpar: () => void
}) {
  const [porOrgao, setPorOrgao] = useState(false)
  const cartoes = resposta ? mapearCartoes(resposta) : []
  const vazio = semResultado || (resposta !== null && resposta.quantidade_registros === 0)
  const podeVerPorOrgao = !carregando && !erro && !vazio && resposta !== null

  return (
    <Card className="p-5">
      <section aria-busy={carregando} aria-label="Valores gerais de execução orçamentária">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-bold text-ink">Valores Gerais de Execução Orçamentária</h3>
            {resposta?.fonte === 'despesa_sof' && <Tag>{ROTULO_FONTE_SOF}</Tag>}
          </div>
          <Button variant="ghost" disabled={!podeVerPorOrgao} onClick={() => setPorOrgao((atual) => !atual)}>
            {porOrgao ? 'Ocultar por órgão' : 'Ver por órgão'}
          </Button>
        </div>
        {carregando ? (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 min-[2160px]:grid-cols-8">
            {Array.from({ length: 8 }, (_, indice) => <SkeletonKpiCard key={indice} delay={indice * 55} />)}
          </div>
        ) : erro ? (
          <ErroComRepeticao erro={erro} onTentarNovamente={onTentarNovamente} />
        ) : vazio ? (
          <EstadoVazio texto="Nenhum valor de execução para os filtros selecionados" onLimpar={onLimpar} />
        ) : resposta ? (
          <>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 min-[2160px]:grid-cols-8">
              {cartoes.map((cartao) => <KpiCard key={cartao.chave} cartao={cartao} />)}
            </div>
            <p className="mt-3 text-xs text-muted">{resposta.regra_classificacao ?? resposta.motivo_sem_quebra}</p>
            {porOrgao && <TabelaOrgaos linhas={resposta.por_orgao} fonte={resposta.fonte} />}
          </>
        ) : (
          <p className="p-8 text-center text-sm text-muted">Os indicadores aparecem quando os filtros carregarem.</p>
        )}
      </section>
    </Card>
  )
}

/* ---- Temáticas e PAs (só fonte dotacao) --------------------------------- */
function ThematicFilterPanel({
  temas,
  temasSelecionados,
  onTemas,
  projetos,
  projetosSelecionados,
  onProjetos,
}: {
  temas: string[]
  temasSelecionados: string[]
  onTemas: (temas: string[]) => void
  projetos: Opcao<string>[]
  projetosSelecionados: string[]
  onProjetos: (projetos: string[]) => void
}) {
  const [aberto, setAberto] = useState(true)
  const [segmento, setSegmento] = useState<'tematicas' | 'projetos'>('tematicas')
  const resumoTemas = temasSelecionados.length ? temasSelecionados.join(', ') : 'Todas as temáticas'
  const resumoProjetos = projetosSelecionados.length ? `${projetosSelecionados.length} selecionado(s)` : 'Todos'

  if (!aberto) {
    return (
      <Card className="cursor-pointer p-4 transition-all hover:bg-slate-50" onClick={() => setAberto(true)}>
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex size-8 items-center justify-center rounded-lg bg-brand/10 text-brand">
              <ChevronDown className="size-5 -rotate-90" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-ink">Temáticas e Projetos / Atividades</h3>
              <p className="text-xs text-ink-soft">
                Temática: <span className="font-semibold text-ink">{resumoTemas}</span> · PAs:{' '}
                <span className="font-semibold text-ink">{resumoProjetos}</span>
              </p>
            </div>
          </div>
          <span className="text-xs font-semibold text-brand hover:underline">Clique para expandir</span>
        </div>
      </Card>
    )
  }

  return (
    <Card className="p-5">
      <div className="mb-4 flex items-center justify-between border-b border-line pb-3">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-bold text-ink">Temáticas e Projetos / Atividades</h3>
          <Tag>{ROTULO_PROVISORIA}</Tag>
        </div>
        <button type="button" onClick={() => setAberto(false)} className="flex items-center gap-1.5 text-xs font-semibold text-ink-soft hover:text-ink">
          <span>Recolher</span>
          <ChevronDown className="size-4 rotate-180" />
        </button>
      </div>

      <div className="flex flex-col gap-4 md:flex-row md:items-center">
        <div className="inline-flex shrink-0 gap-1 rounded-[10px] border border-[#e8ecf1] bg-white p-1">
          {(['tematicas', 'projetos'] as const).map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => setSegmento(item)}
              className={cn('rounded-lg px-3 py-2 text-sm font-medium transition-colors', segmento === item ? 'bg-[#142b4a] text-white' : 'text-ink-soft hover:bg-slate-50')}
            >
              {item === 'tematicas' ? 'Temáticas' : 'Projetos / Atividades'}
            </button>
          ))}
        </div>
        <p className="min-w-0 flex-1 text-[12px] leading-snug text-[#667085]">
          {segmento === 'tematicas'
            ? 'Classificação provisória: a temática é deduzida do nome de cada PA (e do fundo, nos PAs 1220, 2803 e 3002). Não há temática no banco.'
            : 'Clique para isolar um ou mais projetos/atividades. A seleção vale para os cartões e para a tabela de dotações.'}
        </p>
      </div>

      <div className="mt-4">
        {segmento === 'tematicas' ? (
          <PilulasMultiplas opcoes={temas.map((tema) => ({ valor: tema, rotulo: tema }))} selecionadas={temasSelecionados} onChange={onTemas} rotuloTodos="Todas as temáticas" />
        ) : (
          <PilulasMultiplas opcoes={projetos} selecionadas={projetosSelecionados} onChange={onProjetos} rotuloTodos="Todos os PAs" />
        )}
      </div>
    </Card>
  )
}

/* ---- Tabela de dotações -------------------------------------------------- */
function StatusIcon({ status }: { status: StatusExecucao }) {
  if (status === 'danger') return <AlertTriangle className="size-4 text-red-500" />
  if (status === 'warn') return <span className="inline-block size-2 rounded-full bg-amber-500" />
  if (status === 'neutro') return <span className="inline-block size-2 rounded-full bg-slate-300" title="Sem orçado atualizado" />
  return <CheckCircle className="size-4 text-emerald-500" />
}

function Execucao({ pct }: { pct: number | null }) {
  if (pct === null) return <span className="text-xs text-muted" title="Orçado atualizado igual a zero">—</span>
  return <ProgressBar pct={Math.round(pct)} className="w-40" />
}

function Row({ linha }: { linha: LinhaDotacao }) {
  const [aberto, setAberto] = useState(linha.status === 'danger')
  const temFilhos = linha.filhos.length > 0
  const critico = linha.status === 'danger'
  return (
    <>
      <tr
        onClick={() => temFilhos && setAberto((atual) => !atual)}
        className={cn(
          'border-b border-line align-top',
          temFilhos && 'cursor-pointer',
          critico ? 'bg-red-50/40 hover:bg-red-100/50' : linha.status === 'warn' ? 'bg-amber-50/30 hover:bg-amber-100/40' : 'hover:bg-slate-50',
        )}
      >
        <td className="py-4 pl-4 pr-3">
          <div className="flex items-start gap-2">
            <button
              type="button"
              onClick={(evento) => {
                evento.stopPropagation()
                if (temFilhos) setAberto((atual) => !atual)
              }}
              aria-label={aberto ? 'Recolher' : 'Expandir'}
              aria-expanded={temFilhos ? aberto : undefined}
              className={cn('mt-0.5 text-slate-500', !temFilhos && 'invisible')}
            >
              {aberto ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
            </button>
            <div className="flex flex-col gap-1">
              <span className={cn('text-sm font-semibold', critico ? 'text-red-700' : 'text-ink')}>{linha.descricao}</span>
              {linha.temas.length > 0 && (
                <span className="flex flex-wrap gap-1" title={ROTULO_PROVISORIA}>
                  {linha.temas.map((tema) => <Tag key={tema}>{tema}</Tag>)}
                </span>
              )}
            </div>
          </div>
        </td>
        <td className="px-3 py-4 text-sm text-ink-soft tabular-nums">{linha.codigo}</td>
        <td className="px-3 py-4 text-right text-sm font-semibold text-ink tabular-nums">{linha.orcado}</td>
        <td className="px-3 py-4 text-right text-sm text-ink-soft tabular-nums">{linha.empenhado}</td>
        <td className="px-3 py-4 text-right text-sm text-ink-soft tabular-nums">{linha.liquidado}</td>
        <td className="px-3 py-4 text-right text-sm text-ink-soft tabular-nums">{linha.pago}</td>
        <td className="px-3 py-4"><Execucao pct={linha.pct} /></td>
        <td className="px-3 py-4 text-right text-sm font-semibold text-ink tabular-nums">{linha.saldo}</td>
        <td className="px-3 py-4 text-center"><div className="flex justify-center"><StatusIcon status={linha.status} /></div></td>
      </tr>
      {aberto &&
        linha.filhos.map((filho) => (
          <tr key={filho.chave} className="border-b border-line bg-slate-50/40 text-sm">
            <td className="py-3 pl-12 pr-3 text-ink-soft">
              <span className="flex items-center gap-2"><span className="size-1.5 rounded-full bg-slate-400" />{filho.descricao}</span>
            </td>
            <td className="px-3 py-3 text-slate-500 tabular-nums">{filho.codigo}</td>
            <td className="px-3 py-3 text-right text-ink tabular-nums">{filho.orcado}</td>
            <td className="px-3 py-3 text-right text-ink-soft tabular-nums">{filho.empenhado}</td>
            <td className="px-3 py-3 text-right text-ink-soft tabular-nums">{filho.liquidado}</td>
            <td className="px-3 py-3 text-right text-ink-soft tabular-nums">{filho.pago}</td>
            <td className="px-3 py-3"><Execucao pct={filho.pct} /></td>
            <td className="px-3 py-3 text-right text-ink tabular-nums">{filho.saldo}</td>
            <td className="px-3 py-3 text-center"><div className="flex justify-center"><StatusIcon status={filho.status} /></div></td>
          </tr>
        ))}
    </>
  )
}

const COLUNAS_DOTACOES = 9

function DotacoesCard({
  fonte,
  resposta,
  carregando,
  erro,
  semResultado,
  temasPorPa,
  onTentarNovamente,
  onLimpar,
}: {
  fonte: FonteDashboard | null
  resposta: RespostaArvoreDotacoes | null
  carregando: boolean
  erro: Error | null
  semResultado: boolean
  temasPorPa: ReadonlyMap<string, string[]>
  onTentarNovamente: () => void
  onLimpar: () => void
}) {
  const linhas = resposta?.disponivel ? mapearArvore(resposta.projetos_atividades, temasPorPa) : []
  // A fonte do ano decide na hora; a resposta anterior (de outro ano) não conta enquanto carrega.
  const indisponivel = fonte === 'despesa_sof' || (!carregando && resposta !== null && !resposta.disponivel)
  const vazio = semResultado || (resposta !== null && resposta.disponivel && linhas.length === 0)

  return (
    <Card className="overflow-hidden">
      <section aria-busy={carregando} aria-label="Dotações orçamentárias">
        <div className="flex flex-wrap items-center justify-between gap-3 p-5">
          <div>
            <h2 className="font-archivo text-lg font-bold text-brand">Dotações Orçamentárias</h2>
            <p className="text-sm text-ink-soft">Projetos/atividades e, abaixo de cada um, as naturezas de despesa</p>
          </div>
          <Button variant="ghost" disabled title="Exportação CSV ainda não disponível">Exportar Dados</Button>
        </div>
        {erro ? (
          <div className="border-t border-line p-5"><ErroComRepeticao erro={erro} onTentarNovamente={onTentarNovamente} /></div>
        ) : indisponivel ? (
          <div className="border-t border-line p-5">
            <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
              <AlertTriangle className="mt-0.5 size-4 shrink-0" />
              <div className="min-w-0 flex-1">
                <p className="font-semibold">Árvore de dotações indisponível para este ano</p>
                {carregando || resposta === null || resposta.disponivel ? (
                  <span className="skeleton mt-2 block h-3 w-2/3" />
                ) : (
                  <p className="mt-1">{resposta.motivo}</p>
                )}
              </div>
            </div>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1180px] border-t border-line">
              <thead>
                <tr className="bg-slate-50 text-left text-[11px] font-semibold uppercase text-ink-soft">
                  <th className="py-2.5 pl-4 pr-3">Descrição</th>
                  <th className="px-3 py-2.5">Código</th>
                  <th className="px-3 py-2.5 text-right">Orçado Atualizado</th>
                  <th className="px-3 py-2.5 text-right">Empenhado</th>
                  <th className="px-3 py-2.5 text-right">Liquidado</th>
                  <th className="px-3 py-2.5 text-right">Pago</th>
                  <th className="px-3 py-2.5">% Execução</th>
                  <th className="px-3 py-2.5 text-right">Saldo Restante</th>
                  <th className="px-3 py-2.5 text-center">Status</th>
                </tr>
              </thead>
              <tbody>
                {carregando
                  ? Array.from({ length: 5 }, (_, indice) => (
                      <tr key={indice} className="border-b border-line">
                        {Array.from({ length: COLUNAS_DOTACOES }, (_, coluna) => (
                          <td key={coluna} className="px-3 py-4"><span className="skeleton block h-3 w-full" /></td>
                        ))}
                      </tr>
                    ))
                  : vazio
                    ? (
                      <tr>
                        <td colSpan={COLUNAS_DOTACOES}>
                          <EstadoVazio texto="Nenhuma dotação encontrada para os filtros selecionados" onLimpar={onLimpar} />
                        </td>
                      </tr>
                    )
                    : linhas.map((linha) => <Row key={linha.chave} linha={linha} />)}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </Card>
  )
}

/* ---- Tela ---------------------------------------------------------------- */
export function VisaoExecutiva() {
  const filtrosReq = useApi(getFiltrosDashboard, [])
  const anos = filtrosReq.data?.anos ?? []

  const [anoEscolhido, setAnoEscolhido] = useState<number | null>(null)
  const [mesEscolhido, setMesEscolhido] = useState<number | null>(null)
  const [orgaos, setOrgaos] = useState<string[]>([])
  const [temas, setTemas] = useState<string[]>([])
  const [projetos, setProjetos] = useState<string[]>([])

  // Seleções que deixaram de existir nas opções (outro ano, outro órgão) valem como "Todos".
  const anoAtual = anos.find((ano) => ano.ano_execucao === anoEscolhido) ?? anos[0] ?? null
  const fonte = anoAtual?.fonte ?? null
  const meses = anoAtual?.meses_disponiveis ?? []
  const mes = fonte === 'despesa_sof' ? (mesEscolhido !== null && meses.includes(mesEscolhido) ? mesEscolhido : meses.at(-1) ?? null) : null
  const orgaosDoAno = new Set(anoAtual?.orgaos.map((orgao) => orgao.cod_orgao) ?? [])
  const orgaosEfetivos = orgaos.filter((orgao) => orgaosDoAno.has(orgao))

  const projetosDoAno = fonte === 'dotacao' ? anoAtual?.projetos_atividades ?? [] : []
  const temasPorPa = new Map(projetosDoAno.map((pa) => [pa.cod_projeto_atividade, temasDoProjeto(pa, orgaosEfetivos)]))
  const projetosOpcoes = projetosDoAno.filter((pa) => (temasPorPa.get(pa.cod_projeto_atividade) ?? []).length > 0)
  const temasOpcoes = Array.from(new Set(projetosOpcoes.flatMap((pa) => temasPorPa.get(pa.cod_projeto_atividade) ?? []))).sort((a, b) => a.localeCompare(b, 'pt-BR'))
  const temasEfetivos = temas.filter((tema) => temasOpcoes.includes(tema))
  const projetosEfetivos = projetos.filter((codigo) => projetosOpcoes.some((pa) => pa.cod_projeto_atividade === codigo))
  const filtrandoPa = temasEfetivos.length > 0 || projetosEfetivos.length > 0
  const pasDoFiltro = filtrandoPa
    ? projetosOpcoes
        .filter((pa) => temasEfetivos.length === 0 || (temasPorPa.get(pa.cod_projeto_atividade) ?? []).some((tema) => temasEfetivos.includes(tema)))
        .filter((pa) => projetosEfetivos.length === 0 || projetosEfetivos.includes(pa.cod_projeto_atividade))
        .map((pa) => pa.cod_projeto_atividade)
    : []
  const semPaNoFiltro = filtrandoPa && pasDoFiltro.length === 0

  const consulta: FiltrosDashboard | null =
    anoAtual === null || semPaNoFiltro || (fonte === 'despesa_sof' && mes === null)
      ? null
      : { ano_execucao: anoAtual.ano_execucao, mes_referencia: mes, cod_orgao: orgaosEfetivos, cod_projeto_atividade: pasDoFiltro }
  const chave = consulta ? consultaDashboard(consulta) : null
  const kpisReq = useApi(async () => (consulta ? getKpisDashboard(consulta) : null), [chave])
  // Também na fonte despesa_sof: a resposta traz disponivel=false e o motivo exibido no aviso.
  const arvoreReq = useDotacoes(consulta)

  const aguardandoFiltros = filtrosReq.loading && filtrosReq.data === null
  const limparFiltros = () => {
    setAnoEscolhido(null)
    setMesEscolhido(null)
    setOrgaos([])
    setTemas([])
    setProjetos([])
  }
  const escolherAno = (ano: number) => {
    setAnoEscolhido(ano)
    setMesEscolhido(null)
    setTemas([])
    setProjetos([])
  }

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:px-8" aria-busy={aguardandoFiltros || kpisReq.loading}>
      <div className="flex flex-wrap items-center gap-3 border-l-2 border-brand pl-4">
        <h1 className="font-archivo text-2xl font-black tracking-tight text-ink">Visão Executiva</h1>
        {anoAtual && (
          <span className="text-sm text-ink-soft">
            {anoAtual.fonte === 'dotacao' ? competenciaTexto(anoAtual) : `${mes !== null ? `${nomeMes(mes)}/${anoAtual.ano_execucao}` : anoAtual.ano_execucao} · ${ROTULO_FONTE_SOF}`}
          </span>
        )}
      </div>

      <FilterPanel
        anos={anos}
        anoAtual={anoAtual}
        onAno={escolherAno}
        mes={mes}
        onMes={setMesEscolhido}
        orgaos={orgaosEfetivos}
        onOrgaos={setOrgaos}
        carregando={aguardandoFiltros}
        erro={filtrosReq.error}
        onTentarNovamente={() => void filtrosReq.refetch()}
      />

      {!aguardandoFiltros && !filtrosReq.error && anos.length === 0 ? (
        <Card className="p-8 text-center text-sm text-muted">Nenhum ano com dados em vw_dotacao_atual ou vw_despesa_sof.</Card>
      ) : (
        <>
          <KpiPanel
            resposta={kpisReq.data}
            carregando={aguardandoFiltros || (consulta !== null && kpisReq.loading)}
            erro={kpisReq.error}
            semResultado={semPaNoFiltro}
            onTentarNovamente={() => void kpisReq.refetch()}
            onLimpar={limparFiltros}
          />

          {fonte === 'dotacao' && (
            <ThematicFilterPanel
              temas={temasOpcoes}
              temasSelecionados={temasEfetivos}
              onTemas={setTemas}
              projetos={projetosOpcoes.map((pa) => ({
                valor: pa.cod_projeto_atividade,
                rotulo: `${pa.cod_projeto_atividade} · ${pa.desc_projeto_atividade ?? 'sem descrição'}`,
              }))}
              projetosSelecionados={projetosEfetivos}
              onProjetos={setProjetos}
            />
          )}

          <DotacoesCard
            fonte={fonte}
            resposta={arvoreReq.data}
            carregando={aguardandoFiltros || (consulta !== null && arvoreReq.loading)}
            erro={arvoreReq.error}
            semResultado={semPaNoFiltro}
            temasPorPa={temasPorPa}
            onTentarNovamente={() => void arvoreReq.refetch()}
            onLimpar={limparFiltros}
          />
        </>
      )}
    </div>
  )
}
