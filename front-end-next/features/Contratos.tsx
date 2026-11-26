'use client'

import { useMemo, useState } from 'react'
import { Card, Search, cn } from '../lib/ui'
import { formatBRL } from '../lib/decimal'
import type { LinhaView } from '../lib/api'
import { ErroApi } from '../components/ErroApi'
import { useContratos, LIMITE_CONTRATOS } from '../hooks/useContratos'
import { useContratoEventos } from '../hooks/useContratoEventos'
import { useOrgaosContrato } from '../hooks/useOrgaosContrato'
import { useAnoExercicioDisponivel } from '../hooks/useAnoExercicioDisponivel'
import { filtrarPorBusca, textoBuscavel } from '../lib/buscaLocal'
import { combinarFiltros, filtroDeSelecao, type SelecaoFiltro } from '../lib/filtrosView'
import {
  formatarIntervalo,
  podeAvancarPagina,
  podeVoltarPagina,
  deslocamentoDaPagina,
} from '../lib/paginacao'

type Contrato = LinhaView<'contrato_atual'>
type Evento = LinhaView<'contrato_evento'>

const AVISO_SOMENTE_LEITURA = 'Cadastro manual indisponível no protótipo (API somente leitura)'

const CAMPOS_VALOR: [keyof Contrato, string][] = [
  ['valor_assinado', 'Valor assinado'],
  ['valor_principal', 'Valor principal'],
  ['valor_total', 'Valor total'],
  ['valor_anual_assinado', 'Valor anual assinado'],
  ['valor_anual_corrigido', 'Valor anual corrigido'],
  ['valor_aditamentos', 'Aditamentos'],
  ['valor_reajustes', 'Reajustes'],
  ['valor_anulacao', 'Anulação'],
  ['valor_caf', 'CAF'],
  ['valor_total_empenhado', 'Total empenhado'],
  ['valor_anulado_empenho', 'Anulado de empenho'],
  ['valor_empenhado_liquido', 'Empenhado líquido'],
  ['valor_liquidado', 'Liquidado'],
  ['valor_pago', 'Pago'],
]

function Campo({ rotulo, children, largo }: { rotulo: string; children: React.ReactNode; largo?: boolean }) {
  return (
    <div className={cn('flex flex-col gap-0.5', largo && 'sm:col-span-2 lg:col-span-3')}>
      <dt className="text-[11px] font-bold uppercase tracking-wider text-slate-500">{rotulo}</dt>
      <dd className="break-words text-sm text-slate-800">{children}</dd>
    </div>
  )
}

function SeloOrigem({ origem }: { origem: string | null | undefined }) {
  return (
    <span className="inline-flex items-center rounded bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-600">
      {texto(origem)}
    </span>
  )
}

function EventosContrato({ nkContrato }: { nkContrato: string }) {
  const eventos = useContratoEventos(nkContrato)
  const itens: Evento[] = eventos.data?.itens ?? []
  return (
    <section className="mt-5 border-t border-line pt-4">
      <h3 className="mb-2 font-archivo text-sm font-bold text-ink">Eventos</h3>
      {eventos.loading && <p className="text-sm text-slate-500">Carregando eventos…</p>}
      {!eventos.loading && eventos.error && <ErroApi erro={eventos.error} />}
      {!eventos.loading && !eventos.error && itens.length === 0 && (
        <p className="text-sm text-slate-500">Nenhum evento carregado</p>
      )}
      {!eventos.loading && !eventos.error && itens.length > 0 && (
        <ul className="divide-y divide-slate-100 text-xs">
          {itens.map((e, i) => (
            <li key={e.nk_evento ?? `evento-${i}`} className="grid gap-x-4 gap-y-1 py-2 sm:grid-cols-4">
              <span className="font-semibold text-slate-800">{texto(e.tipo_evento)}</span>
              <span className="tabular-nums text-slate-500">{texto(e.data_evento)}</span>
              <span className="text-slate-700">{texto(e.tipo_aditamento)}</span>
              <span className="text-right font-bold tabular-nums text-ink">{formatBRL(e.valor)}</span>
              <span className="text-slate-600 sm:col-span-4">{texto(e.descricao)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

const TODOS = 'Todos'
const TRACO = '—'

const texto = (v: string | number | null | undefined) => (v === null || v === undefined || v === '' ? TRACO : String(v))

const selectClass =
  'rounded-lg border border-line bg-white px-3 py-2 text-sm text-slate-800 focus:border-brand focus:outline-none focus:ring-2 focus:ring-blue-100'

export function Contratos() {
  const [ano, setAno] = useState<SelecaoFiltro>(TODOS)
  const [orgao, setOrgao] = useState<SelecaoFiltro>(TODOS)
  const [pagina, setPagina] = useState(1)
  const [busca, setBusca] = useState('')
  const [contratoAbertoNk, setContratoAbertoNk] = useState<string | null>(null)

  const { anos } = useAnoExercicioDisponivel('contrato_atual', 'ano_contrato')
  const { orgaos } = useOrgaosContrato()

  const filtros = combinarFiltros(
    filtroDeSelecao('ano_contrato', ano),
    filtroDeSelecao('cod_orgao', orgao),
  ) as { ano_contrato?: number; cod_orgao?: string }

  const resultado = useContratos(filtros, pagina)
  const itens = useMemo<Contrato[]>(() => resultado.data?.itens ?? [], [resultado.data])
  const total = resultado.data?.total ?? null

  const contratoAberto = useMemo(
    () => (contratoAbertoNk ? (itens.find((c) => c.nk_contrato === contratoAbertoNk) ?? null) : null),
    [itens, contratoAbertoNk],
  )

  const filtrados = useMemo(() => filtrarPorBusca(itens, busca, textoBuscavel), [itens, busca])

  const estado = {
    deslocamento: deslocamentoDaPagina(pagina, LIMITE_CONTRATOS),
    limite: LIMITE_CONTRATOS,
    total,
  }

  const trocarAno = (valor: string) => {
    setAno(valor === TODOS ? TODOS : Number(valor))
    setPagina(1)
  }
  const trocarOrgao = (valor: string) => {
    setOrgao(valor === TODOS ? TODOS : valor)
    setPagina(1)
  }

  return (
    <div className="flex w-full flex-col gap-5 px-[clamp(1rem,3vw,4rem)] pb-12 pt-4">
      {/* Busca local (somente na página carregada) */}
      <div>
        <div className="relative flex items-center">
          <Search className="pointer-events-none absolute left-4 size-4 text-slate-500" />
          <input
            value={busca}
            onChange={(e) => setBusca(e.target.value)}
            placeholder="Buscar por empresa, nº do processo, parte do objeto ou CNPJ..."
            className="w-full rounded-xl border border-line bg-white py-3.5 pl-11 pr-4 text-sm text-slate-800 placeholder:text-slate-500 shadow-xs transition-colors focus:border-brand focus:outline-none focus:ring-2 focus:ring-blue-100"
          />
        </div>
        <p className="mt-1.5 text-[11px] text-slate-500">
          A busca vale somente para a página atual.
          {busca.trim() !== '' && (
            <span className="ml-1 font-semibold text-brand tabular-nums">
              {filtrados.length} correspondência(s) nesta página.
            </span>
          )}
        </p>
      </div>

      {/* Filtros */}
      <div className="flex flex-wrap items-end gap-4">
        <label className="flex flex-col gap-1.5">
          <span className="text-[11px] font-bold uppercase tracking-wider text-ink-soft">Ano</span>
          <select value={String(ano)} onChange={(e) => trocarAno(e.target.value)} className={selectClass}>
            <option value={TODOS}>{TODOS}</option>
            {anos.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1.5">
          <span className="text-[11px] font-bold uppercase tracking-wider text-ink-soft">Órgão</span>
          <select value={String(orgao)} onChange={(e) => trocarOrgao(e.target.value)} className={cn(selectClass, 'max-w-sm')}>
            <option value={TODOS}>{TODOS}</option>
            {orgaos.map((o) => (
              <option key={o.cod_orgao} value={o.cod_orgao}>
                {o.desc_orgao}
              </option>
            ))}
          </select>
        </label>
      </div>

      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3.5">
          <h2 className="font-archivo text-base font-bold text-ink">Contratos</h2>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              disabled
              title={AVISO_SOMENTE_LEITURA}
              className="rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-bold text-ink-soft disabled:cursor-not-allowed disabled:opacity-50"
            >
              Novo contrato
            </button>
            <span className="text-[11px] text-slate-500">{AVISO_SOMENTE_LEITURA}</span>
            <span className="tabular-nums text-[11px] font-semibold text-brand">
              {resultado.loading
                ? 'Carregando…'
                : `${formatarIntervalo(estado, itens.length)}${total === null ? '' : ' contratos'}`}
            </span>
            <button
              onClick={() => setPagina((p) => Math.max(1, p - 1))}
              disabled={!podeVoltarPagina(estado) || resultado.loading}
              className="rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-bold text-ink-soft transition-colors hover:border-brand hover:text-brand disabled:cursor-not-allowed disabled:opacity-50"
            >
              ← Anterior
            </button>
            <span className="tabular-nums text-xs font-semibold text-slate-600">Página {pagina}</span>
            <button
              onClick={() => setPagina((p) => p + 1)}
              disabled={!podeAvancarPagina(estado) || resultado.loading}
              className="rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-bold text-ink-soft transition-colors hover:border-brand hover:text-brand disabled:cursor-not-allowed disabled:opacity-50"
            >
              Próxima →
            </button>
          </div>
        </div>

        {resultado.error && (
          <div className="p-5">
            <ErroApi erro={resultado.error} />
          </div>
        )}

        {!resultado.error && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1040px] border-collapse text-left">
              <thead>
                <tr className="border-b border-line bg-slate-50/80 text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  <th className="py-2.5 pl-5 pr-3">Contrato</th>
                  <th className="px-3 py-2.5">Ano</th>
                  <th className="px-3 py-2.5">Órgão</th>
                  <th className="px-3 py-2.5">Processo</th>
                  <th className="px-3 py-2.5">Objeto</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">Origem</th>
                  <th className="px-3 py-2.5">Fim da vigência</th>
                  <th className="px-3 py-2.5 text-right">Valor assinado</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!resultado.loading &&
                  filtrados.map((c, i) => (
                    <tr
                      key={c.nk_contrato ?? `linha-${i}`}
                      onClick={() => setContratoAbertoNk(c.nk_contrato ?? null)}
                      className={cn(
                        'cursor-pointer text-xs transition-colors hover:bg-slate-50',
                        c.nk_contrato && c.nk_contrato === contratoAbertoNk && 'bg-blue-50/50',
                      )}
                    >
                      <td className="py-3 pl-5 pr-3 font-semibold text-brand tabular-nums">
                        {texto(c.numero_original_contrato ?? c.nk_contrato)}
                      </td>
                      <td className="px-3 py-3 tabular-nums text-slate-500">{texto(c.ano_contrato)}</td>
                      <td className="px-3 py-3 text-slate-700">{texto(c.desc_orgao)}</td>
                      <td className="px-3 py-3 tabular-nums text-slate-500">{texto(c.cod_processo)}</td>
                      <td className="max-w-[320px] truncate px-3 py-3 text-slate-700" title={c.objeto ?? undefined}>
                        {texto(c.objeto)}
                      </td>
                      <td className="px-3 py-3 text-slate-700">{texto(c.status)}</td>
                      <td className="px-3 py-3">
                        <SeloOrigem origem={c.cod_origem_dado} />
                      </td>
                      <td className="px-3 py-3 tabular-nums text-slate-500">{texto(c.data_fim_vigencia)}</td>
                      <td className="px-3 py-3 text-right tabular-nums font-bold text-ink">
                        {formatBRL(c.valor_assinado)}
                      </td>
                    </tr>
                  ))}
                {resultado.loading && (
                  <tr>
                    <td colSpan={9} className="py-12 text-center text-sm text-slate-500">
                      Carregando contratos…
                    </td>
                  </tr>
                )}
                {!resultado.loading && filtrados.length === 0 && (
                  <tr>
                    <td colSpan={9} className="py-12 text-center text-sm text-slate-500">
                      Nenhum contrato encontrado
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {contratoAberto && (
        <Card className="p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-archivo text-base font-bold text-ink">
              Contrato {texto(contratoAberto.numero_original_contrato ?? contratoAberto.nk_contrato)}
            </h2>
            <div className="flex flex-wrap items-center gap-3">
              <SeloOrigem origem={contratoAberto.cod_origem_dado} />
              <span className="text-[11px] text-slate-500">{AVISO_SOMENTE_LEITURA}</span>
              <button
                type="button"
                disabled
                title={AVISO_SOMENTE_LEITURA}
                className="rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-bold text-ink-soft disabled:cursor-not-allowed disabled:opacity-50"
              >
                Salvar
              </button>
              <button
                type="button"
                onClick={() => setContratoAbertoNk(null)}
                className="rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-bold text-ink-soft transition-colors hover:border-brand hover:text-brand"
              >
                Fechar
              </button>
            </div>
          </div>
          <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2 lg:grid-cols-3">
            <Campo rotulo="Chave (nk_contrato)">{texto(contratoAberto.nk_contrato)}</Campo>
            <Campo rotulo="Ano">{texto(contratoAberto.ano_contrato)}</Campo>
            <Campo rotulo="Órgão">{texto(contratoAberto.desc_orgao)}</Campo>
            <Campo rotulo="Nº original">{texto(contratoAberto.numero_original_contrato)}</Campo>
            <Campo rotulo="Processo">{texto(contratoAberto.cod_processo)}</Campo>
            <Campo rotulo="Status">{texto(contratoAberto.status)}</Campo>
            <Campo rotulo="Assinatura">{texto(contratoAberto.data_assinatura)}</Campo>
            <Campo rotulo="Início da vigência">{texto(contratoAberto.data_inicio_vigencia)}</Campo>
            <Campo rotulo="Fim da vigência">{texto(contratoAberto.data_fim_vigencia)}</Campo>
            <Campo rotulo="Objeto" largo>
              {texto(contratoAberto.objeto)}
            </Campo>
            <Campo rotulo="Produto" largo>
              {texto(contratoAberto.produto)}
            </Campo>
            <Campo rotulo="CNPJs dos credores" largo>
              {texto(contratoAberto.cnpjs_credores)}
            </Campo>
            <Campo rotulo="Credores pessoa jurídica" largo>
              {texto(contratoAberto.credores_pessoa_juridica)}
            </Campo>
            {CAMPOS_VALOR.map(([chave, rotulo]) => (
              <Campo key={chave} rotulo={rotulo}>
                <span className="tabular-nums">{formatBRL(contratoAberto[chave] as string | null | undefined)}</span>
              </Campo>
            ))}
          </dl>
          {contratoAberto.nk_contrato && <EventosContrato nkContrato={contratoAberto.nk_contrato} />}
        </Card>
      )}
    </div>
  )
}
