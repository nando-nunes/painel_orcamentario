'use client'

import { Fragment, useState, type FormEvent } from 'react'
import { ErroApi } from '@/components/ErroApi'
import { JsonViewer } from '@/components/JsonViewer'
import type { ControleCarga, ErroRegistroCarga, RequisicaoCarga, ResumoPainel, StatusCarga, StatusCorrecao } from '@/data/schema'
import { useApi } from '@/hooks/useApi'
import { useCargas } from '@/hooks/useCargas'
import { useReconciliacao } from '@/hooks/useReconciliacao'
import { getDetalheCarga, urlExportacaoPainel, type LinhaView, type TipoExportacaoPainel } from '@/lib/api'
import { BaseCard as Card, Btn, ProcessSlideOver } from '@/lib/atoms'
import { formatBRL } from '@/lib/decimal'
import { formatarIntervalo, paginaDoDeslocamento, podeAvancarPagina, podeVoltarPagina } from '@/lib/paginacao'
import { StatusPill, cn } from '@/lib/ui'

type AbaEtl = 'cargas' | 'erros' | 'reconciliacao'
type TomPill = 'blue' | 'green' | 'amber' | 'red' | 'slate'
type ChaveMedida = 'orcado_atualizado' | 'empenhado_liquido' | 'liquidado' | 'pago_exercicio'
type LinhaReconciliacao = LinhaView<'reconciliacao_painel_api_sof'>

/** Cargas do resumo (`?ultimas=N`). */
const ULTIMAS_CARGAS = 50
/** Requisições e rejeições carregadas por carga. Acima disso, a tela avisa e aponta a exportação. */
const LIMITE_DETALHE = 500
const LIMITE_RECONCILIACAO = 50

const STATUS_CARGA: StatusCarga[] = ['EM_ANDAMENTO', 'SUCESSO', 'PARCIAL', 'ERRO', 'CANCELADO']

const TOM_CARGA: Record<StatusCarga, TomPill> = {
  EM_ANDAMENTO: 'blue',
  SUCESSO: 'green',
  PARCIAL: 'amber',
  ERRO: 'red',
  CANCELADO: 'slate',
}

const TOM_CORRECAO: Record<StatusCorrecao, TomPill> = {
  PENDENTE: 'amber',
  IGNORADO: 'slate',
  CORRIGIDO: 'green',
  REPROCESSADO: 'blue',
}

const MEDIDAS: { chave: ChaveMedida; rotulo: string }[] = [
  { chave: 'orcado_atualizado', rotulo: 'Orçado atualizado' },
  { chave: 'empenhado_liquido', rotulo: 'Empenhado líquido' },
  { chave: 'liquidado', rotulo: 'Liquidado' },
  { chave: 'pago_exercicio', rotulo: 'Pago no exercício' },
]

const estiloBotao =
  'inline-flex items-center rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-semibold text-ink-soft transition-colors hover:bg-slate-50'

function inteiro(valor: number | null | undefined): string {
  return valor === null || valor === undefined ? '—' : valor.toLocaleString('pt-BR')
}

function texto(valor: string | null | undefined): string {
  return valor ? valor : '—'
}

function dataHora(valor: string | null): string {
  if (!valor) return '—'
  const data = new Date(valor)
  return Number.isNaN(data.getTime()) ? '—' : data.toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'medium' })
}

/** Data sem horário (`AAAA-MM-DD`), montada sem passar pelo fuso horário. */
function dataSimples(valor: string | null): string {
  if (!valor) return '—'
  const [ano, mes, dia] = valor.split('-')
  return ano && mes && dia ? `${dia}/${mes}/${ano}` : valor
}

/** Competência `MM/AAAA` a partir de `ano_referencia` e `mes_referencia`. */
function competencia(linha: { ano_referencia?: number | null; mes_referencia?: number | null }): string {
  if (!linha.ano_referencia || !linha.mes_referencia) return '—'
  return `${String(linha.mes_referencia).padStart(2, '0')}/${linha.ano_referencia}`
}

function valorDaMedida(linha: LinhaReconciliacao, prefixo: 'painel' | 'sof' | 'dif', medida: ChaveMedida): string | null {
  const chave = `${prefixo}_${medida}` as const
  return linha[chave] ?? null
}

function Exportar({ tipo, rotulo, idCarga }: { tipo: TipoExportacaoPainel; rotulo: string; idCarga?: number }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-xs font-semibold text-muted">{rotulo}</span>
      <a href={urlExportacaoPainel(tipo, 'csv', idCarga)} download className={estiloBotao}>
        CSV
      </a>
      <a href={urlExportacaoPainel(tipo, 'json', idCarga)} download className={estiloBotao}>
        JSON
      </a>
    </div>
  )
}

function Indicador({ rotulo, valor }: { rotulo: string; valor: string }) {
  return (
    <Card className="p-4">
      <p className="text-[10px] font-bold uppercase tracking-wider text-muted">{rotulo}</p>
      <p className="mt-2 font-archivo text-xl font-black tabular-nums text-ink">{valor}</p>
    </Card>
  )
}

function SubNav({ aba, onAba }: { aba: AbaEtl; onAba: (aba: AbaEtl) => void }) {
  const itens: { chave: AbaEtl; rotulo: string }[] = [
    { chave: 'cargas', rotulo: 'Cargas' },
    { chave: 'erros', rotulo: 'Erros' },
    { chave: 'reconciliacao', rotulo: 'Reconciliação' },
  ]
  return (
    <div className="flex flex-wrap gap-1 rounded-lg border border-line bg-white p-1">
      {itens.map((item) => (
        <button
          key={item.chave}
          type="button"
          aria-pressed={aba === item.chave}
          onClick={() => onAba(item.chave)}
          className={cn(
            'rounded-md px-3 py-1.5 text-sm font-semibold transition-colors',
            aba === item.chave ? 'bg-brand text-white' : 'text-ink-soft hover:bg-slate-50',
          )}
        >
          {item.rotulo}
        </button>
      ))}
    </div>
  )
}

function MedidaCarga({ rotulo, valor }: { rotulo: string; valor: number }) {
  return (
    <div>
      <dt className="text-muted">{rotulo}</dt>
      <dd className="mt-0.5 font-bold tabular-nums text-ink">{inteiro(valor)}</dd>
    </div>
  )
}

function CartaoCarga({ carga, onAbrir }: { carga: ControleCarga; onAbrir: () => void }) {
  return (
    <Card className="cursor-pointer p-4 transition-all hover:-translate-y-0.5 hover:border-slate-300" onClick={onAbrir}>
      <div className="flex items-start justify-between gap-3">
        <p className="min-w-0 truncate font-semibold text-ink" title={carga.codigo_execucao}>
          {carga.endpoint ?? carga.codigo_execucao}
        </p>
        <StatusPill tone={TOM_CARGA[carga.status]}>{carga.status}</StatusPill>
      </div>
      <p className="mt-2 text-xs tabular-nums text-muted">
        Carga {carga.id_carga} · competência {texto(carga.competencia)}
      </p>
      <p className="mt-1 text-xs tabular-nums text-muted">Início: {dataHora(carga.iniciado_em)}</p>
      <dl className="mt-4 grid grid-cols-3 gap-x-3 gap-y-2 border-t border-line pt-3 text-xs">
        <MedidaCarga rotulo="Inseridas" valor={carga.qtd_linhas_inseridas} />
        <MedidaCarga rotulo="Atualizadas" valor={carga.qtd_linhas_atualizadas} />
        <MedidaCarga rotulo="Rejeitadas" valor={carga.qtd_linhas_rejeitadas} />
      </dl>
      {carga.status === 'EM_ANDAMENTO' && (
        <p className="mt-3 animate-pulse text-[11px] font-semibold text-brand">Processamento em andamento</p>
      )}
    </Card>
  )
}

function CargaDetalhes({ carga }: { carga: ControleCarga }) {
  const campos: [string, string][] = [
    ['Código de execução', carga.codigo_execucao],
    ['Origem', carga.cod_origem_dado],
    ['Endpoint', texto(carga.endpoint)],
    ['Competência', texto(carga.competencia)],
    ['Tipo', carga.tipo_carga],
    ['Janela', carga.janela_inicial || carga.janela_final ? `${dataSimples(carga.janela_inicial)} a ${dataSimples(carga.janela_final)}` : '—'],
    ['Início', dataHora(carga.iniciado_em)],
    ['Término', dataHora(carga.finalizado_em)],
    ['Duração', carga.duracao_segundos === null ? '—' : `${carga.duracao_segundos.toLocaleString('pt-BR', { maximumFractionDigits: 2 })} s`],
    ['Requisições registradas', inteiro(carga.qtd_requisicoes_registrada)],
    ['Requisições com erro', inteiro(carga.qtd_requisicoes_erro)],
    ['Linhas lidas', inteiro(carga.qtd_linhas_lidas)],
    ['Linhas inseridas', inteiro(carga.qtd_linhas_inseridas)],
    ['Linhas atualizadas', inteiro(carga.qtd_linhas_atualizadas)],
    ['Linhas rejeitadas', inteiro(carga.qtd_linhas_rejeitadas)],
    ['Erros pendentes', inteiro(carga.erros_pendentes)],
  ]
  return (
    <div className="space-y-5">
      <dl className="divide-y divide-line rounded-lg border border-line">
        {campos.map(([rotulo, valor]) => (
          <div key={rotulo} className="flex items-start justify-between gap-4 px-3.5 py-2.5 text-sm">
            <dt className="text-muted">{rotulo}</dt>
            <dd className="max-w-[60%] break-words text-right font-semibold tabular-nums text-ink">{valor}</dd>
          </div>
        ))}
      </dl>
      {carga.mensagem_erro && (
        <div>
          <p className="mb-2 text-[10px] font-black uppercase tracking-[0.16em] text-danger">Mensagem de erro</p>
          <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-lg border border-red-200 bg-red-50 p-3 text-xs leading-5 text-red-950">
            {carga.mensagem_erro}
          </pre>
        </div>
      )}
    </div>
  )
}

function RequisicoesDaCarga({
  idCarga,
  carga,
  requisicoes,
}: {
  idCarga: number
  carga: ControleCarga | null
  requisicoes: RequisicaoCarga[]
}) {
  const cheia = requisicoes.length >= LIMITE_DETALHE
  return (
    <div className="space-y-4 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-ink-soft">
          {carga
            ? `${inteiro(requisicoes.length)} de ${inteiro(carga.qtd_requisicoes_registrada)} requisições carregadas.`
            : 'Carregando requisições…'}
        </p>
        <Exportar tipo="requisicoes" rotulo="Exportar requisições" idCarga={idCarga} />
      </div>
      {cheia && (
        <p className="text-xs text-amber-700">Mostrando as primeiras {LIMITE_DETALHE} requisições. A exportação traz todas.</p>
      )}
      <div className="max-h-[60vh] overflow-auto rounded-lg border border-line">
        <table className="w-full min-w-[620px] text-left text-xs">
          <thead className="sticky top-0 bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-muted">
            <tr>
              <th className="px-3 py-2.5">ID</th>
              <th className="px-3 py-2.5">Endpoint</th>
              <th className="px-3 py-2.5">Página</th>
              <th className="px-3 py-2.5">Competência</th>
              <th className="px-3 py-2.5">HTTP</th>
              <th className="px-3 py-2.5">Situação SOF</th>
              <th className="px-3 py-2.5">Registros</th>
              <th className="px-3 py-2.5">Finalizada em</th>
            </tr>
          </thead>
          <tbody>
            {requisicoes.map((requisicao) => (
              <tr key={requisicao.id_requisicao} className="border-t border-line text-ink-soft">
                <td className="px-3 py-2 font-mono text-ink">{requisicao.id_requisicao}</td>
                <td className="px-3 py-2">{requisicao.cod_endpoint}</td>
                <td className="px-3 py-2 tabular-nums">{requisicao.num_pagina}</td>
                <td className="px-3 py-2 tabular-nums">{competencia(requisicao)}</td>
                <td className="px-3 py-2 tabular-nums">{requisicao.http_status ?? '—'}</td>
                <td className="px-3 py-2">{requisicao.status_sof}</td>
                <td className="px-3 py-2 tabular-nums">{inteiro(requisicao.qtd_registros)}</td>
                <td className="px-3 py-2 tabular-nums">{dataHora(requisicao.finalizado_em)}</td>
              </tr>
            ))}
            {carga !== null && requisicoes.length === 0 && (
              <tr>
                <td colSpan={8} className="p-6 text-center text-muted">
                  Nenhuma requisição registrada.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function GavetaCarga({ idCarga, onFechar }: { idCarga: number; onFechar: () => void }) {
  const detalhe = useApi(() => getDetalheCarga(idCarga, LIMITE_DETALHE), [idCarga])
  const carga = detalhe.data?.carga ?? null
  return (
    <ProcessSlideOver
      open
      onClose={onFechar}
      eyebrow="Carga do ETL"
      processNumber={`Carga ${idCarga}`}
      details={
        detalhe.error ? (
          <ErroApi erro={detalhe.error} />
        ) : carga ? (
          <CargaDetalhes carga={carga} />
        ) : (
          <p className="text-sm text-muted">Carregando…</p>
        )
      }
      history={
        detalhe.error ? (
          <ErroApi erro={detalhe.error} />
        ) : (
          <RequisicoesDaCarga idCarga={idCarga} carga={carga} requisicoes={detalhe.data?.requisicoes ?? []} />
        )
      }
    />
  )
}

function CargasView({
  resumo,
  carregando,
  erro,
}: {
  resumo: ResumoPainel | null
  carregando: boolean
  erro: Error | null
}) {
  const [abertaId, setAbertaId] = useState<number | null>(null)
  const cargas = resumo?.cargas ?? []
  const kpis = resumo?.kpis
  return (
    <div className="space-y-6">
      {erro && <ErroApi erro={erro} />}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-6">
        <Indicador rotulo={`Cargas (últimas ${ULTIMAS_CARGAS})`} valor={inteiro(kpis?.total_cargas)} />
        <Indicador rotulo="Requisições" valor={inteiro(kpis?.total_requisicoes)} />
        <Indicador rotulo="Linhas inseridas" valor={inteiro(kpis?.total_linhas_inseridas)} />
        <Indicador rotulo="Linhas atualizadas" valor={inteiro(kpis?.total_linhas_atualizadas)} />
        <Indicador rotulo="Linhas rejeitadas" valor={inteiro(kpis?.total_linhas_rejeitadas)} />
        <Indicador
          rotulo="Endpoints executados"
          valor={kpis ? `${inteiro(kpis.endpoints_executados)} de ${inteiro(kpis.endpoints_em_escopo)}` : '—'}
        />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-ink-soft">
          Somente leitura. A lista se atualiza a cada 5 segundos enquanto houver carga em andamento.
        </p>
        <Exportar tipo="cargas" rotulo="Histórico de cargas (até 1000 mais recentes)" />
      </div>
      {carregando && resumo === null && <p className="text-sm text-muted">Carregando cargas…</p>}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
        {STATUS_CARGA.map((status) => {
          const itens = cargas.filter((carga) => carga.status === status)
          return (
            <section key={status} className="rounded-xl border border-line bg-slate-50/70 p-3">
              <div className="mb-3 flex items-center justify-between border-b border-line px-1 pb-3">
                <StatusPill tone={TOM_CARGA[status]}>{status}</StatusPill>
                <span className="rounded-full bg-white px-2 py-0.5 text-xs font-bold tabular-nums text-muted">
                  {itens.length}
                </span>
              </div>
              <div className="space-y-3">
                {itens.map((carga) => (
                  <CartaoCarga key={carga.id_carga} carga={carga} onAbrir={() => setAbertaId(carga.id_carga)} />
                ))}
                {resumo !== null && itens.length === 0 && (
                  <p className="p-4 text-center text-xs text-muted">Nenhuma carga neste estado.</p>
                )}
              </div>
            </section>
          )
        })}
      </div>
      {abertaId !== null && <GavetaCarga key={abertaId} idCarga={abertaId} onFechar={() => setAbertaId(null)} />}
    </div>
  )
}

function RejeicoesDaCarga({ idCarga }: { idCarga: number }) {
  const detalhe = useApi(() => getDetalheCarga(idCarga, LIMITE_DETALHE), [idCarga])
  const [registroAberto, setRegistroAberto] = useState<ErroRegistroCarga | null>(null)
  const rejeitados = detalhe.data?.rejeitados ?? []
  const cheia = rejeitados.length >= LIMITE_DETALHE

  return (
    <>
      <Card className="overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-line px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="font-archivo font-black text-ink">Registros rejeitados da carga {idCarga}</h2>
            <p className="mt-1 text-sm text-ink-soft">
              {detalhe.data ? `${inteiro(rejeitados.length)} registros rejeitados carregados.` : 'Carregando…'} Somente
              leitura: o status de correção não muda aqui.
            </p>
          </div>
          <Exportar tipo="erros" rotulo="Exportar erros" idCarga={idCarga} />
        </div>
        {detalhe.error && (
          <div className="p-5">
            <ErroApi erro={detalhe.error} />
          </div>
        )}
        {cheia && (
          <p className="px-5 pt-4 text-xs text-amber-700">
            Mostrando os primeiros {LIMITE_DETALHE} registros. A exportação traz todos.
          </p>
        )}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[1040px] text-left">
            <thead className="bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-muted">
              <tr>
                <th className="px-5 py-3">ID erro</th>
                <th className="px-3 py-3">Tabela destino</th>
                <th className="px-3 py-3">Chave do registro</th>
                <th className="px-3 py-3">Motivo</th>
                <th className="px-3 py-3">Categoria</th>
                <th className="px-3 py-3">Criado em</th>
                <th className="px-3 py-3">Status de correção</th>
                <th className="px-5 py-3 text-right">Dados</th>
              </tr>
            </thead>
            <tbody>
              {rejeitados.map((erro) => (
                <tr key={erro.id_erro} className="border-t border-line text-sm text-ink-soft transition-colors hover:bg-slate-50">
                  <td className="px-5 py-3 font-mono text-xs text-ink">{erro.id_erro}</td>
                  <td className="px-3 py-3 font-mono text-xs">{erro.tabela_destino}</td>
                  <td className="max-w-56 px-3 py-3">
                    <span className="block truncate font-mono text-xs" title={texto(erro.chave_registro)}>
                      {texto(erro.chave_registro)}
                    </span>
                  </td>
                  <td className="max-w-72 px-3 py-3">
                    <span className="block truncate text-xs" title={erro.motivo_erro}>
                      {erro.motivo_erro}
                    </span>
                  </td>
                  <td className="px-3 py-3 text-xs">{texto(erro.categoria_erro)}</td>
                  <td className="px-3 py-3 text-xs tabular-nums">{dataHora(erro.criado_em)}</td>
                  <td className="px-3 py-3">
                    <StatusPill tone={TOM_CORRECAO[erro.status_correcao]}>{erro.status_correcao}</StatusPill>
                  </td>
                  <td className="px-5 py-3 text-right">
                    <Btn size="sm" variant="ghost" onClick={() => setRegistroAberto(erro)}>
                      Ver dados
                    </Btn>
                  </td>
                </tr>
              ))}
              {detalhe.loading && detalhe.data === null && (
                <tr>
                  <td colSpan={8} className="p-10 text-center text-sm text-muted">
                    Carregando registros…
                  </td>
                </tr>
              )}
              {detalhe.data !== null && rejeitados.length === 0 && (
                <tr>
                  <td colSpan={8} className="p-10 text-center text-sm text-muted">
                    Esta carga não tem registros rejeitados.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>
      {registroAberto !== null && (
        <ProcessSlideOver
          open
          onClose={() => setRegistroAberto(null)}
          eyebrow="Registro rejeitado"
          processNumber={`Erro ${registroAberto.id_erro}`}
          details={
            <div className="space-y-5">
              <dl className="divide-y divide-line rounded-lg border border-line text-sm">
                <div className="flex justify-between gap-4 px-3 py-2.5">
                  <dt className="text-muted">Tabela destino</dt>
                  <dd className="font-mono text-ink">{registroAberto.tabela_destino}</dd>
                </div>
                <div className="flex justify-between gap-4 px-3 py-2.5">
                  <dt className="text-muted">Chave do registro</dt>
                  <dd className="break-all font-mono text-ink">{texto(registroAberto.chave_registro)}</dd>
                </div>
                <div className="flex justify-between gap-4 px-3 py-2.5">
                  <dt className="text-muted">Motivo</dt>
                  <dd className="max-w-[65%] text-right text-ink">{registroAberto.motivo_erro}</dd>
                </div>
              </dl>
              <JsonViewer data={registroAberto.dados_rejeitados} />
            </div>
          }
          history={<p className="text-sm text-ink-soft">Registrado em {dataHora(registroAberto.criado_em)}.</p>}
        />
      )}
    </>
  )
}

function ErrosView({ resumo, erro }: { resumo: ResumoPainel | null; erro: Error | null }) {
  const [digitado, setDigitado] = useState('')
  const [escolhida, setEscolhida] = useState<number | null>(null)
  const cargas = resumo?.cargas ?? []
  const comRejeicao = cargas.filter((carga) => carga.qtd_linhas_rejeitadas > 0)
  const idAtivo = escolhida ?? comRejeicao[0]?.id_carga ?? cargas[0]?.id_carga ?? null

  const abrirCarga = (evento: FormEvent<HTMLFormElement>) => {
    evento.preventDefault()
    const numero = Number(digitado)
    if (Number.isInteger(numero) && numero >= 1) setEscolhida(numero)
  }

  return (
    <div className="space-y-5">
      {erro && <ErroApi erro={erro} />}
      <Card className="p-5">
        <form onSubmit={abrirCarga} className="flex flex-wrap items-end gap-3">
          <label className="text-xs font-semibold text-ink-soft">
            ID da carga
            <input
              type="number"
              min={1}
              inputMode="numeric"
              value={digitado}
              onChange={(evento) => setDigitado(evento.target.value)}
              placeholder="ex.: 405"
              className="mt-1 block w-40 rounded-md border border-line bg-white px-3 py-2 text-sm text-ink outline-none focus:border-brand focus:ring-2 focus:ring-brand/10"
            />
          </label>
          <Btn type="submit" size="sm">
            Abrir carga
          </Btn>
        </form>
        {comRejeicao.length > 0 && (
          <div className="mt-4">
            <p className="mb-2 text-[10px] font-bold uppercase tracking-wider text-muted">Cargas recentes com rejeições</p>
            <div className="flex flex-wrap gap-2">
              {comRejeicao.map((carga) => (
                <button
                  key={carga.id_carga}
                  type="button"
                  aria-pressed={carga.id_carga === idAtivo}
                  onClick={() => setEscolhida(carga.id_carga)}
                  className={cn(
                    'rounded-full border px-3 py-1.5 text-xs font-semibold tabular-nums transition-colors',
                    carga.id_carga === idAtivo ? 'border-brand bg-brand text-white' : 'border-line bg-white text-ink-soft hover:bg-slate-50',
                  )}
                >
                  {carga.id_carga}
                </button>
              ))}
            </div>
          </div>
        )}
        <p className="mt-4 text-xs text-muted">
          A lista traz só as últimas {ULTIMAS_CARGAS} cargas. Para outra carga, digite o ID.
        </p>
      </Card>
      {idAtivo !== null && <RejeicoesDaCarga key={idAtivo} idCarga={idAtivo} />}
      {idAtivo === null && !erro && <p className="text-sm text-muted">Carregando cargas…</p>}
    </div>
  )
}

function ReconciliacaoView() {
  const [pagina, setPagina] = useState(1)
  const { data, loading, error } = useReconciliacao(pagina, LIMITE_RECONCILIACAO)
  const itens = data?.itens ?? []
  const estado = {
    deslocamento: data?.deslocamento ?? (pagina - 1) * LIMITE_RECONCILIACAO,
    limite: LIMITE_RECONCILIACAO,
    total: data?.total ?? null,
  }
  const colunas = 3 + MEDIDAS.length * 3

  return (
    <Card className="overflow-hidden">
      <div className="border-b border-line px-5 py-4">
        <h2 className="font-archivo font-black text-ink">Reconciliação Painel × API-SOF</h2>
        <p className="mt-1 text-sm text-ink-soft">
          Compara, dotação a dotação, o valor do painel com o da API-SOF. As diferenças vêm prontas da view. Somente leitura.
        </p>
      </div>
      {error ? (
        <div className="p-5">
          <ErroApi erro={error} />
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[1320px] text-left text-sm">
            <thead className="bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-muted">
              <tr>
                <th rowSpan={2} className="px-5 py-3">Competência</th>
                <th rowSpan={2} className="px-3 py-3">Chave comum SOF</th>
                <th rowSpan={2} className="px-3 py-3">Status</th>
                {MEDIDAS.map((medida) => (
                  <th key={medida.chave} colSpan={3} className="border-l border-line px-3 py-2 text-center">
                    {medida.rotulo}
                  </th>
                ))}
              </tr>
              <tr>
                {MEDIDAS.map((medida) => (
                  <Fragment key={medida.chave}>
                    <th className="border-l border-line px-3 py-2 text-right">Painel</th>
                    <th className="px-3 py-2 text-right">SOF</th>
                    <th className="px-3 py-2 text-right">Diferença</th>
                  </Fragment>
                ))}
              </tr>
            </thead>
            <tbody>
              {itens.map((linha) => (
                <tr
                  key={`${linha.ano_referencia}-${linha.mes_referencia}-${linha.chave_comum_sof}`}
                  className="border-t border-line text-ink-soft transition-colors hover:bg-slate-50"
                >
                  <td className="px-5 py-3 tabular-nums">{competencia(linha)}</td>
                  <td className="px-3 py-3 font-mono text-xs text-ink">{texto(linha.chave_comum_sof)}</td>
                  <td className="px-3 py-3">
                    <StatusPill tone={linha.status_reconciliacao === 'SEM_CORRESPONDENCIA' ? 'amber' : 'slate'}>
                      {texto(linha.status_reconciliacao)}
                    </StatusPill>
                  </td>
                  {MEDIDAS.map((medida) => (
                    <Fragment key={medida.chave}>
                      <td className="border-l border-line px-3 py-3 text-right tabular-nums">
                        {formatBRL(valorDaMedida(linha, 'painel', medida.chave))}
                      </td>
                      <td className="px-3 py-3 text-right tabular-nums">{formatBRL(valorDaMedida(linha, 'sof', medida.chave))}</td>
                      <td className="px-3 py-3 text-right tabular-nums">{formatBRL(valorDaMedida(linha, 'dif', medida.chave))}</td>
                    </Fragment>
                  ))}
                </tr>
              ))}
              {loading && data === null && (
                <tr>
                  <td colSpan={colunas} className="p-10 text-center text-sm text-muted">
                    Carregando…
                  </td>
                </tr>
              )}
              {data !== null && itens.length === 0 && (
                <tr>
                  <td colSpan={colunas} className="p-10 text-center text-sm text-muted">
                    Nenhuma linha nesta página.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      <div className="flex items-center justify-between gap-3 border-t border-line px-5 py-3 text-sm text-ink-soft">
        <span>{data && !loading ? formatarIntervalo(estado, itens.length) : ''}</span>
        <div className="flex items-center gap-2">
          <Btn variant="ghost" disabled={loading || !podeVoltarPagina(estado)} onClick={() => setPagina((atual) => Math.max(1, atual - 1))}>
            Anterior
          </Btn>
          <span className="text-xs">Página {paginaDoDeslocamento(estado.deslocamento, LIMITE_RECONCILIACAO)}</span>
          <Btn
            variant="ghost"
            disabled={loading || !podeAvancarPagina(estado) || itens.length === 0}
            onClick={() => setPagina((atual) => atual + 1)}
          >
            Próxima
          </Btn>
        </div>
      </div>
    </Card>
  )
}

export function Etl() {
  const [aba, setAba] = useState<AbaEtl>('cargas')
  const resumo = useCargas(ULTIMAS_CARGAS)
  return (
    <div className="mx-auto w-full max-w-[1440px] px-4 pb-10 pt-6 sm:px-6 lg:px-8">
      <div className="flex flex-col justify-between gap-4 border-l-2 border-brand pl-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-brand">Operação de dados</p>
          <h1 className="mt-1 font-archivo text-2xl font-black tracking-tight text-ink">Monitoramento ETL</h1>
          <p className="mt-1 text-sm text-ink-soft">Acompanhe a ingestão, a qualidade e a reconciliação dos dados orçamentários.</p>
        </div>
        <SubNav aba={aba} onAba={setAba} />
      </div>
      <div className="mt-6">
        {aba === 'cargas' && <CargasView resumo={resumo.data} carregando={resumo.loading} erro={resumo.error} />}
        {aba === 'erros' && <ErrosView resumo={resumo.data} erro={resumo.error} />}
        {aba === 'reconciliacao' && <ReconciliacaoView />}
      </div>
    </div>
  )
}
