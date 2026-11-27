'use client'

import { useEffect, useId, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Card, Search, cn, formatDateBR } from '@/lib/ui'
import { ApiError } from '@/lib/api'
import type { ItemBuscaProcesso, RespostaProcessoSei } from '@/lib/api'
import { formatBRL, formatPercent, paraNumero } from '@/lib/decimal'
import { useDebounce } from '@/hooks/useDebounce'
import { termoBuscaValido, useBuscaProcessos, useDetalheProcesso } from '@/hooks/useEmpenhos'
import { ErroApi } from '@/components/ErroApi'

/* Máscara do padrão SEI: NNNN.NNNN/NNNNNNN-N ------------------------------ */
function formatSei(raw: string) {
  const d = raw.replace(/\D/g, '').slice(0, 16)
  let out = d.slice(0, 4)
  if (d.length > 4) out += '.' + d.slice(4, 8)
  if (d.length > 8) out += '/' + d.slice(8, 15)
  if (d.length > 15) out += '-' + d.slice(15, 16)
  return out
}

const onlyDigits = (s: string) => s.replace(/\D/g, '')

/** Só dígitos e separadores de número SEI: aplica a máscara. Qualquer outra coisa é busca por texto. */
const SOMENTE_NUMERO_SEI = /^[\d.\-/\s]*$/

const ATRASO_BUSCA_MS = 300
const TAMANHO_PAGINA_EMPENHOS = 50
const MAX_CREDORES_VISIVEIS = 5

const ROTULO_SITUACAO: Record<RespostaProcessoSei['empenhos']['itens'][number]['situacao'], { texto: string; classe: string }> = {
  anulado: { texto: 'Anulado', classe: 'bg-amber-50 text-amber-700' },
  pago: { texto: 'Pago', classe: 'bg-emerald-50 text-emerald-700' },
  pago_parcial: { texto: 'Pago parcial', classe: 'bg-sky-50 text-sky-700' },
  liquidado: { texto: 'Liquidado', classe: 'bg-violet-50 text-violet-700' },
  empenhado: { texto: 'Empenhado', classe: 'bg-slate-100 text-slate-600' },
}

/** CNPJ de 14 dígitos com pontuação; qualquer outro formato volta como veio. */
function formatCnpj(valor: string) {
  const d = onlyDigits(valor)
  if (d.length !== 14) return valor
  return `${d.slice(0, 2)}.${d.slice(2, 5)}.${d.slice(5, 8)}/${d.slice(8, 12)}-${d.slice(12)}`
}

/** Documento do credor: CNPJ quando existe; sem CNPJ o credor é pessoa física e o CPF não é exibido. */
function documentoCredor(cnpj: string | null) {
  return cnpj ? formatCnpj(cnpj) : 'CPF protegido (LGPD)'
}

/* Icons for process view */
function FileTextIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="16" y1="13" x2="8" y2="13" />
      <line x1="16" y1="17" x2="8" y2="17" />
      <line x1="10" y1="9" x2="8" y2="9" />
    </svg>
  )
}

function CopyIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect width="14" height="14" x="8" y="8" rx="2" ry="2" />
      <path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" />
    </svg>
  )
}

function ChevronUpIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="m18 15-6-6-6 6" />
    </svg>
  )
}

function ChevronDownIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="m6 9 6 6 6-6" />
    </svg>
  )
}

function XIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M18 6 6 18" />
      <path d="m6 6 12 12" />
    </svg>
  )
}

/* Cartão de indicador (um dos 7 do resumo financeiro) ---------------------- */
type TileProps = {
  titulo: string
  valor: string | null
  legenda: string
  tom?: 'neutro' | 'alerta' | 'pago'
  className?: string
}

function Tile({ titulo, valor, legenda, tom = 'neutro', className }: TileProps) {
  const borda = tom === 'alerta' ? 'border-amber-300 bg-amber-50/20' : 'border-slate-200/80 bg-white'
  const corTitulo = tom === 'alerta' ? 'font-semibold text-amber-600' : tom === 'pago' ? 'font-medium text-rose-600' : 'font-medium text-slate-500'
  const corValor = tom === 'alerta' ? 'text-amber-600' : tom === 'pago' ? 'text-rose-600' : 'text-slate-900'
  return (
    <div className={cn('rounded-xl border p-2.5 sm:p-3 shadow-2xs', borda, className)}>
      <p className={cn('text-[11px] sm:text-xs truncate', corTitulo)}>{titulo}</p>
      <p className={cn('mt-1 font-mono text-sm sm:text-base font-bold truncate tabular-nums', corValor)}>{formatBRL(valor)}</p>
      <p className="mt-1 text-[10px] sm:text-[11px] text-slate-500 truncate">{legenda}</p>
    </div>
  )
}

/** "12,3% do contrato"; sem percentual (denominador zero ou ausente) mostra só o texto de apoio. */
function legendaPercentual(percentual: string | null, sufixo: string, vazio: string) {
  const numero = paraNumero(percentual)
  return numero == null ? vazio : `${formatPercent(numero)} ${sufixo}`
}

type PropsDetalhe = {
  dados: RespostaProcessoSei
  atualizando: boolean
  deslocamento: number
  onAno: (ano: number) => void
  onDeslocamento: (valor: number) => void
}

/* Detalhe do processo selecionado ------------------------------------------- */
function DetalheProcesso({ dados, atualizando, deslocamento, onAno, onDeslocamento }: PropsDetalhe) {
  const [copied, setCopied] = useState(false)
  const [listOpen, setListOpen] = useState(true)

  const { processo, resumo, empenhos, contratos, avisos } = dados
  const percentualPago = paraNumero(resumo.percentual_pago)
  const larguraBarra = percentualPago == null ? 0 : Math.min(100, Math.max(0, percentualPago))
  const saldoNegativo = resumo.saldo_a_pagar.trim().startsWith('-') && paraNumero(resumo.saldo_a_pagar) !== 0
  const credoresVisiveis = processo.credores.slice(0, MAX_CREDORES_VISIVEIS)
  const credoresOcultos = processo.total_credores - credoresVisiveis.length
  const orgaoPrincipal = processo.orgaos[0]?.desc_orgao ?? 'Órgão não informado'
  const primeiroContrato = contratos.itens[0]
  const inicioPagina = empenhos.total === 0 ? 0 : empenhos.deslocamento + 1
  const fimPagina = empenhos.deslocamento + empenhos.itens.length

  const handleCopy = () => {
    void navigator.clipboard.writeText(processo.numero_sei)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <Card className={cn('p-5 sm:p-7 flex flex-col gap-6 transition-opacity', atualizando && 'opacity-60')} >
      {/* Header Process Info */}
      <div className="flex flex-col gap-3 pb-2 border-b border-slate-100">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2 sm:gap-3">
            <span className="text-xs font-bold uppercase tracking-wider text-indigo-900">PROCESSO SEI</span>
            <span className="font-mono text-lg sm:text-xl font-bold text-slate-900">{processo.numero_sei}</span>
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-white px-2.5 py-0.5 text-xs font-medium text-slate-600 hover:bg-slate-50 hover:text-slate-900 transition cursor-pointer"
            >
              <CopyIcon className="size-3.5 text-slate-500" />
              {copied ? 'Copiado!' : 'Copiar'}
            </button>
            {atualizando && <span className="text-xs font-medium text-slate-500">Atualizando…</span>}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-purple-100/80 text-purple-700 text-xs font-semibold px-3 py-1">
              {empenhos.total} nota(s) de empenho em {dados.ano_selecionado}
            </span>
            <span className="rounded-full bg-slate-100 text-slate-600 text-xs font-medium px-3 py-1">
              {!contratos.disponivel
                ? 'Contratos indisponíveis'
                : contratos.total === 0
                  ? 'Sem contrato vinculado'
                  : `${contratos.total} contrato(s) vinculado(s)`}
            </span>
          </div>
        </div>

        <p className="text-xs text-slate-500 font-medium">
          <span className="font-bold text-slate-800">{orgaoPrincipal}</span>
          {processo.total_orgaos > 1 && <span className="ml-1">(+{processo.total_orgaos - 1} órgão(s))</span>}
          {processo.unidades.length > 0 && (
            <>
              <span className="mx-2 text-slate-300">•</span>
              Unidade / Coordenadoria: <span className="font-bold text-slate-800">{processo.unidades.join('; ')}</span>
            </>
          )}
        </p>
      </div>

      {avisos.length > 0 && (
        <ul role="status" className="flex flex-col gap-1 rounded-xl border border-amber-200 bg-amber-50/60 p-3 text-xs text-amber-800">
          {avisos.map((aviso) => (
            <li key={aviso}>{aviso}</li>
          ))}
        </ul>
      )}

      {/* Cards Grid: Fornecedor, Vigência, Objeto */}
      <div className="grid gap-4 md:grid-cols-2">
        {/* Card 1: Fornecedor / Credor */}
        <div className="rounded-xl border border-slate-200/80 bg-slate-50/40 p-4">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-indigo-900/80">
            <span>FORNECEDOR / CREDOR</span>
          </div>
          {credoresVisiveis.length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">Credor não informado pela fonte.</p>
          ) : (
            <ul className="mt-2 flex flex-col gap-2">
              {credoresVisiveis.map((credor) => (
                <li key={`${credor.cnpj_credor ?? 'sem-cnpj'}-${credor.credor_exibicao ?? ''}`}>
                  <p className="text-sm sm:text-base font-bold text-slate-900">{credor.credor_exibicao ?? 'Credor não informado'}</p>
                  <p className="font-mono text-xs text-slate-500">{documentoCredor(credor.cnpj_credor)}</p>
                </li>
              ))}
            </ul>
          )}
          {credoresOcultos > 0 && <p className="mt-2 text-xs text-slate-500">e mais {credoresOcultos} credor(es) neste processo.</p>}
        </div>

        {/* Card 2: Vigência & Gestão do Contrato */}
        <div className="rounded-xl border border-slate-200/80 bg-slate-50/40 p-4">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-indigo-900/80">
            <span>VIGÊNCIA & GESTÃO DO CONTRATO</span>
          </div>
          {!contratos.disponivel ? (
            <p className="mt-2 text-xs sm:text-sm text-slate-600 leading-relaxed">
              Não foi possível ler os contratos deste processo agora. Tente abrir o processo novamente.
            </p>
          ) : primeiroContrato ? (
            <div className="mt-2 text-xs sm:text-sm text-slate-600 leading-relaxed">
              <p>
                Contrato <span className="font-mono font-bold text-slate-800">{primeiroContrato.numero_original_contrato ?? primeiroContrato.nk_contrato}</span>
                {primeiroContrato.desc_orgao && <> · {primeiroContrato.desc_orgao}</>}
              </p>
              <p>
                Vigência:{' '}
                <span className="font-semibold text-slate-800">
                  {primeiroContrato.data_inicio_vigencia ? formatDateBR(primeiroContrato.data_inicio_vigencia) : '—'} a{' '}
                  {primeiroContrato.data_fim_vigencia ? formatDateBR(primeiroContrato.data_fim_vigencia) : '—'}
                </span>
              </p>
              {contratos.total > 1 && <p>e mais {contratos.total - 1} contrato(s) neste processo.</p>}
            </div>
          ) : (
            <p className="mt-2 text-xs sm:text-sm text-slate-600 leading-relaxed">
              Sem contrato vinculado. A despesa foi executada por nota de empenho.
            </p>
          )}
        </div>

        {/* Card 3: Objeto do Processo */}
        <div className="md:col-span-2 rounded-xl border border-amber-200/80 bg-amber-50/10 p-4">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-indigo-900/80">
            <span>OBJETO DO PROCESSO</span>
          </div>
          {processo.objetos.length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">Objeto não informado pela fonte.</p>
          ) : (
            <ul className="mt-2 flex flex-col gap-1">
              {processo.objetos.map((objeto) => (
                <li key={objeto} className="text-sm sm:text-base font-bold text-slate-900">
                  {objeto}
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* Tags / Metadata Row */}
      <div className="flex flex-wrap items-start gap-x-6 gap-y-2 text-xs text-slate-600">
        <TagGrupo titulo="Projetos / Atividades">
          {processo.projetos_atividades.map((p) => (
            <TagItem key={`${p.codigo}-${p.descricao}`} codigo={p.codigo} descricao={p.descricao} />
          ))}
        </TagGrupo>
        <TagGrupo titulo="Elementos de Despesa">
          {processo.elementos.map((e) => (
            <TagItem key={`${e.codigo}-${e.descricao}`} codigo={e.codigo} descricao={e.descricao} />
          ))}
        </TagGrupo>
        <TagGrupo titulo="Políticas Públicas">
          {processo.politicas.map((politica) => (
            <TagItem key={politica} codigo={null} descricao={politica} />
          ))}
        </TagGrupo>
      </div>

      {/* Execução Financeira Consolidada do Processo (todos os anos) */}
      <div className="rounded-xl border border-slate-200/80 bg-slate-50/30 p-5">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700">
            EXECUÇÃO FINANCEIRA CONSOLIDADA DO PROCESSO
          </h3>
          <span className="text-xs sm:text-sm font-bold text-slate-900">{formatPercent(percentualPago)} pago</span>
        </div>

        {/* 7 KPI Tiles: valores e percentuais calculados pela API */}
        <div className="mt-4">
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 sm:gap-3">
            <Tile
              titulo="Valor do Contrato"
              valor={resumo.valor_contrato}
              legenda={resumo.valor_contrato == null ? 'Sem contrato vinculado' : 'Valor global'}
              tom="neutro"
            />
            <Tile
              titulo="Total Empenhado"
              valor={resumo.total_empenhado}
              legenda={legendaPercentual(resumo.percentual_empenhado_contrato, 'do contrato', 'Valor bruto')}
            />
            <Tile
              titulo="Total Liquidado"
              valor={resumo.liquidado}
              legenda={legendaPercentual(resumo.percentual_liquidado_empenhado, 'empenhado', 'Sem empenhado líquido')}
            />
            <Tile
              titulo="Parcial. Anulado"
              valor={resumo.anulado}
              legenda={legendaPercentual(resumo.percentual_anulado, 'anulado', 'Sem empenhos')}
              tom="alerta"
            />
            <Tile
              titulo="Total Pago"
              valor={resumo.pago}
              legenda={legendaPercentual(resumo.percentual_pago, 'empenhado', 'Sem empenhado líquido')}
              tom="pago"
            />
            <Tile titulo="Pressão" valor={resumo.pressao} legenda="Contrato - Emp. líquido" />
            <Tile
              titulo="Saldo a Pagar"
              valor={resumo.saldo_a_pagar}
              legenda={saldoNegativo ? 'Pago acima do empenhado' : 'Restante a pagar'}
              tom={saldoNegativo ? 'alerta' : 'neutro'}
              className="col-span-2 sm:col-span-1"
            />
          </div>
        </div>

        {/* Progress Bar */}
        <div
          className="mt-4 h-2.5 w-full overflow-hidden rounded-full bg-slate-200/80"
          role="progressbar"
          aria-label="Percentual pago do empenhado líquido"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(larguraBarra)}
        >
          <div className="h-full bg-emerald-500 rounded-full transition-all duration-500" style={{ width: `${larguraBarra}%` }} />
        </div>
      </div>

      {/* Notas de Empenho Vinculadas a este Processo */}
      <div className="pt-2">
        <div className="flex flex-col gap-3 border-b border-slate-100 pb-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2 text-sm font-bold text-slate-800">
            <span>Notas de Empenho Vinculadas a este Processo ({empenhos.total})</span>
            <span className="rounded-full border border-purple-200 bg-purple-50 px-2.5 py-1 font-mono text-[10px] font-bold text-purple-700">
              Ano {dados.ano_selecionado}
            </span>
          </div>
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-2 text-xs font-semibold text-slate-600">
              Ano do empenho
              <select
                value={dados.ano_selecionado}
                onChange={(event) => onAno(Number(event.target.value))}
                className="rounded-md border border-slate-200 bg-white px-2 py-1.5 font-mono text-xs text-slate-800 outline-none focus:border-purple-500 focus:ring-2 focus:ring-purple-100"
              >
                {processo.anos_empenho.map((a) => (
                  <option key={a.ano_empenho} value={a.ano_empenho}>
                    {a.ano_empenho}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              onClick={() => setListOpen(!listOpen)}
              className="flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-800 cursor-pointer transition"
            >
              {listOpen ? 'Recolher lista' : 'Expandir lista'}
              {listOpen ? <ChevronUpIcon className="size-3.5" /> : <ChevronDownIcon className="size-3.5" />}
            </button>
          </div>
        </div>

        {listOpen && (
          <>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[1480px] text-left text-xs sm:text-sm">
                <thead>
                  <tr className="border-b border-slate-100 text-slate-500 font-medium">
                    <th className="py-2.5 px-3">Empenho</th>
                    <th className="py-2.5 px-3">Data</th>
                    <th className="py-2.5 px-3">Projeto/Atividade</th>
                    <th className="py-2.5 px-3">Elemento</th>
                    <th className="py-2.5 px-3">Nº reserva</th>
                    <th className="py-2.5 px-3 text-right">Total empenhado</th>
                    <th className="py-2.5 px-3 text-right">Anulado empenho</th>
                    <th className="py-2.5 px-3 text-right">Liquidado</th>
                    <th className="py-2.5 px-3 text-right">Pago</th>
                    <th className="py-2.5 px-3 text-right">Liquidado restos</th>
                    <th className="py-2.5 px-3 text-right">Pago restos</th>
                    <th className="py-2.5 px-3 text-center">Situação</th>
                  </tr>
                </thead>
                <tbody>
                  {empenhos.itens.map((nota) => {
                    const situacao = ROTULO_SITUACAO[nota.situacao]
                    return (
                      <tr key={`${nota.ano_empenho}-${nota.cod_empenho}`} className="border-b border-slate-100/70 hover:bg-slate-50/50">
                        <td className="py-3 px-3 font-bold text-slate-900 font-mono">{nota.cod_empenho}</td>
                        <td className="py-3 px-3 text-slate-600 tabular-nums">{nota.data_emissao ? formatDateBR(nota.data_emissao) : '—'}</td>
                        <td className="py-3 px-3 text-slate-700">{[nota.cod_projeto_atividade, nota.desc_projeto_atividade].filter(Boolean).join(' · ') || '—'}</td>
                        <td className="py-3 px-3 font-mono text-slate-600">{[nota.cod_elemento, nota.desc_elemento].filter(Boolean).join(' · ') || '—'}</td>
                        <td className="py-3 px-3 font-mono text-[11px] text-slate-600">{nota.num_reserva ?? '—'}</td>
                        <td className="py-3 px-3 text-right font-mono font-bold text-slate-900 tabular-nums">{formatBRL(nota.total_empenhado)}</td>
                        <td className="py-3 px-3 text-right font-mono text-amber-700 tabular-nums">{formatBRL(nota.anulado)}</td>
                        <td className="py-3 px-3 text-right font-mono text-slate-600 tabular-nums">{formatBRL(nota.liquidado)}</td>
                        <td className="py-3 px-3 text-right font-mono font-bold text-emerald-600 tabular-nums">{formatBRL(nota.pago)}</td>
                        <td className="py-3 px-3 text-right font-mono text-slate-600 tabular-nums">{formatBRL(nota.liquidado_restos)}</td>
                        <td className="py-3 px-3 text-right font-mono text-slate-600 tabular-nums">{formatBRL(nota.pago_restos)}</td>
                        <td className="py-3 px-3 text-center">
                          <span className={cn('rounded-full px-2.5 py-0.5 text-[11px] font-semibold', situacao.classe)}>{situacao.texto}</span>
                        </td>
                      </tr>
                    )
                  })}
                  {empenhos.itens.length === 0 && (
                    <tr>
                      <td colSpan={12} className="py-8 text-center text-sm text-slate-500">
                        Não há empenhos deste processo em {dados.ano_selecionado}.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            {empenhos.total > 0 && (
              <div className="mt-3 flex items-center justify-between gap-3 text-xs text-slate-600">
                <span>
                  Mostrando {inicioPagina} a {fimPagina} de {empenhos.total}
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={empenhos.deslocamento === 0 || atualizando}
                    onClick={() => onDeslocamento(Math.max(0, empenhos.deslocamento - empenhos.limite))}
                    className="rounded-full border border-slate-200 px-3 py-1 font-semibold transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
                  >
                    Anterior
                  </button>
                  <button
                    type="button"
                    disabled={deslocamento + empenhos.itens.length >= empenhos.total || atualizando}
                    onClick={() => onDeslocamento(empenhos.deslocamento + empenhos.limite)}
                    className="rounded-full border border-slate-200 px-3 py-1 font-semibold transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
                  >
                    Próxima
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>

      <SecoesComplementares dados={dados} />
    </Card>
  )
}

/* Seções recolhidas: Reservas, Liquidações, Compromissos a pagar e Contratos ------ */
type SecaoBasica = { disponivel: boolean; motivo_indisponivel: string | null; total: number; truncado: boolean }

type PropsSecao = {
  titulo: string
  secao: SecaoBasica
  quantidadeItens: number
  vazio: string
  nota?: string
  children: ReactNode
}

function SecaoColapsavel({ titulo, secao, quantidadeItens, vazio, nota, children }: PropsSecao) {
  return (
    <details className="group rounded-xl border border-slate-200/80 bg-white">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 text-sm font-bold text-slate-800 [&::-webkit-details-marker]:hidden">
        <span className="flex items-center gap-2">
          {titulo}
          {secao.disponivel ? (
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-mono text-[11px] font-bold text-slate-600">{secao.total}</span>
          ) : (
            <span className="rounded-full bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold text-amber-700">Indisponível</span>
          )}
        </span>
        <ChevronDownIcon className="size-4 text-slate-500 transition-transform group-open:rotate-180" />
      </summary>
      <div className="border-t border-slate-100 px-4 py-3">
        {!secao.disponivel ? (
          <p role="status" className="text-sm text-amber-700">
            Seção indisponível. Tente novamente.
            {secao.motivo_indisponivel && <span className="ml-1 text-xs text-slate-500">({secao.motivo_indisponivel})</span>}
          </p>
        ) : quantidadeItens === 0 ? (
          <p className="text-sm text-slate-500">{vazio}</p>
        ) : (
          <>
            {secao.truncado && (
              <p role="status" className="mb-2 text-xs text-amber-700">
                Mostrando {quantidadeItens} de {secao.total}. A lista foi limitada.
              </p>
            )}
            {nota && <p className="mb-2 text-xs text-slate-500">{nota}</p>}
            <div className="overflow-x-auto">{children}</div>
          </>
        )}
      </div>
    </details>
  )
}

const TH = 'py-2 px-3 font-medium'
const TD = 'py-2.5 px-3'
const THEAD = 'border-b border-slate-100 text-slate-500'
const TR = 'border-b border-slate-100/70 hover:bg-slate-50/50'
const TABELA = 'w-full text-left text-xs sm:text-sm'

const dataOuTraco = (iso: string | null) => (iso ? formatDateBR(iso) || '—' : '—')

function CredorCelula({ nome, cnpj }: { nome: string | null; cnpj: string | null }) {
  if (nome == null && cnpj == null) return <span className="text-slate-400">—</span>
  return (
    <>
      <p className="font-semibold text-slate-800">{nome ?? 'Credor não informado'}</p>
      <p className="font-mono text-[11px] text-slate-500">{documentoCredor(cnpj)}</p>
    </>
  )
}

function SecoesComplementares({ dados }: { dados: RespostaProcessoSei }) {
  const { reservas, liquidacoes, compromissos_a_pagar: compromissos, contratos } = dados
  return (
    <div className="flex flex-col gap-3 border-t border-slate-100 pt-4">
      <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700">Informações complementares do processo</h3>

      <SecaoColapsavel titulo="Reservas" secao={reservas} quantidadeItens={reservas.itens.length} vazio="Sem reservas vinculadas a este processo.">
        <table className={cn(TABELA, 'min-w-[900px]')}>
          <thead>
            <tr className={THEAD}>
              <th className={TH}>Reserva</th>
              <th className={TH}>Ano</th>
              <th className={TH}>Efetivação</th>
              <th className={TH}>Projeto/Atividade</th>
              <th className={cn(TH, 'text-right')}>Reservado</th>
              <th className={cn(TH, 'text-right')}>Cancelado</th>
              <th className={cn(TH, 'text-right')}>Empenhado</th>
              <th className={cn(TH, 'text-right')}>Saldo</th>
            </tr>
          </thead>
          <tbody>
            {reservas.itens.map((r, i) => (
              <tr key={`${r.ano_reserva}-${r.cod_reserva_sof}-${i}`} className={TR}>
                <td className={cn(TD, 'font-mono font-bold text-slate-900')}>{r.cod_reserva_sof ?? '—'}</td>
                <td className={cn(TD, 'tabular-nums text-slate-600')}>{r.ano_reserva ?? '—'}</td>
                <td className={cn(TD, 'tabular-nums text-slate-600')}>{dataOuTraco(r.data_efetivacao)}</td>
                <td className={cn(TD, 'text-slate-700')}>{r.desc_projeto_atividade ?? '—'}</td>
                <td className={cn(TD, 'text-right font-mono tabular-nums')}>{formatBRL(r.vl_reservado)}</td>
                <td className={cn(TD, 'text-right font-mono tabular-nums text-amber-700')}>{formatBRL(r.vl_cancelado_reserva)}</td>
                <td className={cn(TD, 'text-right font-mono tabular-nums')}>{formatBRL(r.vl_empenhado)}</td>
                <td className={cn(TD, 'text-right font-mono font-bold tabular-nums text-slate-900')}>{formatBRL(r.vl_saldo_reserva)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </SecaoColapsavel>

      <SecaoColapsavel
        titulo={`Liquidações de ${dados.ano_selecionado}`}
        secao={liquidacoes}
        quantidadeItens={liquidacoes.itens.length}
        vazio={`Sem liquidações deste processo em ${dados.ano_selecionado}.`}
        nota="Os valores são os movimentos de cada liquidação, sem soma. O total liquidado do processo está no resumo financeiro."
      >
        <table className={cn(TABELA, 'min-w-[1100px]')}>
          <thead>
            <tr className={THEAD}>
              <th className={TH}>Empenho</th>
              <th className={TH}>Liquidação</th>
              <th className={TH}>Movimento</th>
              <th className={TH}>Pagamento</th>
              <th className={TH}>Credor</th>
              <th className={cn(TH, 'text-right')}>Valor do movimento</th>
              <th className={cn(TH, 'text-right')}>Estorno</th>
              <th className={cn(TH, 'text-right')}>Líquido</th>
              <th className={TH}>Origem</th>
            </tr>
          </thead>
          <tbody>
            {liquidacoes.itens.map((l, i) => (
              <tr key={`${l.cod_empenho}-${l.cod_liquidacao}-${i}`} className={TR}>
                <td className={cn(TD, 'font-mono font-bold text-slate-900')}>{l.cod_empenho ?? '—'}</td>
                <td className={cn(TD, 'font-mono text-slate-600')}>{l.cod_liquidacao ?? '—'}</td>
                <td className={cn(TD, 'tabular-nums text-slate-600')}>{dataOuTraco(l.data_movimento)}</td>
                <td className={cn(TD, 'tabular-nums text-slate-600')}>{dataOuTraco(l.data_pagamento)}</td>
                <td className={TD}>
                  <CredorCelula nome={l.credor_exibicao} cnpj={l.cnpj_credor} />
                </td>
                <td className={cn(TD, 'text-right font-mono tabular-nums')}>{formatBRL(l.valor_movimento)}</td>
                <td className={cn(TD, 'text-right font-mono tabular-nums text-amber-700')}>{formatBRL(l.val_estorno_movimento)}</td>
                <td className={cn(TD, 'text-right font-mono tabular-nums')}>{formatBRL(l.vl_liquido)}</td>
                <td className={cn(TD, 'text-slate-600')}>{l.origem ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </SecaoColapsavel>

      <SecaoColapsavel
        titulo={`Compromissos a pagar de ${dados.ano_selecionado}`}
        secao={compromissos}
        quantidadeItens={compromissos.itens.length}
        vazio={`Sem compromissos a pagar deste processo em ${dados.ano_selecionado}.`}
        nota={
          compromissos.soma_val_em_aberto != null
            ? `Em aberto no total dos ${compromissos.total} compromisso(s): ${formatBRL(compromissos.soma_val_em_aberto)}.`
            : undefined
        }
      >
        <table className={cn(TABELA, 'min-w-[1200px]')}>
          <thead>
            <tr className={THEAD}>
              <th className={TH}>Nº SEI do documento</th>
              <th className={TH}>Documento</th>
              <th className={TH}>Empenho</th>
              <th className={TH}>Emissão</th>
              <th className={TH}>Vencimento</th>
              <th className={TH}>Credor</th>
              <th className={cn(TH, 'text-right')}>Documento</th>
              <th className={cn(TH, 'text-right')}>Cancelado</th>
              <th className={cn(TH, 'text-right')}>Pago</th>
              <th className={cn(TH, 'text-right')}>Em aberto</th>
            </tr>
          </thead>
          <tbody>
            {compromissos.itens.map((c, i) => (
              <tr key={`${c.cod_empenho}-${c.numero_documento}-${c.numero_sei}-${i}`} className={TR}>
                <td className={cn(TD, 'font-mono font-bold text-slate-900')}>{c.numero_sei ?? '—'}</td>
                <td className={cn(TD, 'text-slate-600')}>{[c.tipo_documento, c.numero_documento].filter(Boolean).join(' ') || '—'}</td>
                <td className={cn(TD, 'font-mono text-slate-600')}>{c.cod_empenho ?? '—'}</td>
                <td className={cn(TD, 'tabular-nums text-slate-600')}>{dataOuTraco(c.data_emissao)}</td>
                <td className={cn(TD, 'tabular-nums text-slate-600')}>{dataOuTraco(c.data_vencimento)}</td>
                <td className={TD}>
                  <CredorCelula nome={c.credor_exibicao} cnpj={c.cnpj_credor} />
                </td>
                <td className={cn(TD, 'text-right font-mono tabular-nums')}>{formatBRL(c.val_documento)}</td>
                <td className={cn(TD, 'text-right font-mono tabular-nums text-amber-700')}>{formatBRL(c.val_cancelado)}</td>
                <td className={cn(TD, 'text-right font-mono tabular-nums text-emerald-600')}>{formatBRL(c.val_pago)}</td>
                <td className={cn(TD, 'text-right font-mono font-bold tabular-nums text-slate-900')}>{formatBRL(c.val_em_aberto)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </SecaoColapsavel>

      <SecaoColapsavel
        titulo="Contratos"
        secao={contratos}
        quantidadeItens={contratos.itens.length}
        vazio="Sem contrato vinculado."
        nota={
          contratos.quantidade_suspeitos > 0
            ? `${contratos.quantidade_suspeitos} contrato(s) com valor inconsistente na fonte. Esses valores não entram no valor do contrato.`
            : undefined
        }
      >
        <table className={cn(TABELA, 'min-w-[1000px]')}>
          <thead>
            <tr className={THEAD}>
              <th className={TH}>Contrato</th>
              <th className={TH}>Ano</th>
              <th className={TH}>Órgão</th>
              <th className={TH}>Objeto</th>
              <th className={TH}>Vigência</th>
              <th className={cn(TH, 'text-right')}>Valor atual</th>
            </tr>
          </thead>
          <tbody>
            {contratos.itens.map((c) => (
              <tr key={c.nk_contrato} className={TR}>
                <td className={cn(TD, 'font-mono font-bold text-slate-900')}>{c.numero_original_contrato ?? c.nk_contrato}</td>
                <td className={cn(TD, 'tabular-nums text-slate-600')}>{c.ano_contrato ?? '—'}</td>
                <td className={cn(TD, 'text-slate-700')}>{c.desc_orgao ?? '—'}</td>
                <td className={cn(TD, 'max-w-[320px] text-slate-700')}>
                  <span className="line-clamp-2" title={c.objeto ?? undefined}>
                    {c.objeto ?? '—'}
                  </span>
                </td>
                <td className={cn(TD, 'tabular-nums text-slate-600')}>
                  {dataOuTraco(c.data_inicio_vigencia)} a {dataOuTraco(c.data_fim_vigencia)}
                </td>
                <td className={cn(TD, 'text-right font-mono tabular-nums')}>
                  {c.valor_suspeito ? (
                    <span className="rounded-full bg-amber-50 px-2.5 py-0.5 font-sans text-[11px] font-semibold text-amber-700">
                      Valor suspeito, não considerado
                    </span>
                  ) : (
                    <span className="font-bold text-slate-900">{formatBRL(c.valor_atual)}</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </SecaoColapsavel>
    </div>
  )
}

function TagGrupo({ titulo, children }: { titulo: string; children: ReactNode }) {
  const vazio = Array.isArray(children) && children.length === 0
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="font-semibold text-slate-500">{titulo}:</span>
      {vazio ? <span className="text-slate-400">—</span> : children}
    </div>
  )
}

function TagItem({ codigo, descricao }: { codigo: string | null; descricao: string | null }) {
  return (
    <span className="rounded-full bg-slate-100 border border-slate-200/80 px-2.5 py-0.5 font-semibold text-slate-700">
      {codigo && <span className="font-mono font-bold">{codigo}</span>}
      {codigo && descricao && ' '}
      {descricao}
    </span>
  )
}

/* Tela ------------------------------------------------------------------------ */
export function ProcessoSei() {
  const listaId = useId()
  const boxRef = useRef<HTMLDivElement>(null)

  const [query, setQuery] = useState('')
  const [showSuggestions, setShowSuggestions] = useState(false)
  const [searched, setSearched] = useState(false)
  const [cod, setCod] = useState<string | null>(null)
  const [ano, setAno] = useState<number | null>(null)
  const [deslocamento, setDeslocamento] = useState(0)

  // Chamada inicial: total do catálogo e aquecimento do cache do servidor.
  const catalogoReq = useBuscaProcessos('', { limite: 1, permitirVazio: true })
  const totalProcessos = catalogoReq.data?.catalogo.total_processos ?? null

  // Busca preditiva: uma requisição por pausa de 300 ms na digitação.
  const debounced = useDebounce(query, ATRASO_BUSCA_MS)
  const busca = useBuscaProcessos(debounced, { ativo: showSuggestions })
  const termoValido = termoBuscaValido(query)
  const aguardandoPausa = query.trim() !== debounced.trim()
  const buscando = termoValido && (aguardandoPausa || busca.loading)
  const sugestoes = !aguardandoPausa && termoValido ? (busca.data?.itens ?? []) : []

  const detalhe = useDetalheProcesso(cod, ano, {
    limiteEmpenhos: TAMANHO_PAGINA_EMPENHOS,
    deslocamentoEmpenhos: deslocamento,
  })
  // Enquanto o processo novo carrega, `detalhe.data` ainda guarda o anterior.
  const dados = detalhe.data && detalhe.data.processo.cod_processo === cod ? detalhe.data : null
  const naoEncontrado = detalhe.error instanceof ApiError && detalhe.error.status === 404

  // Fecha o dropdown ao clicar fora
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setShowSuggestions(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  const abrirProcesso = (codProcesso: string, numeroSei: string) => {
    setCod(codProcesso)
    setAno(null)
    setDeslocamento(0)
    setQuery(numeroSei)
    setSearched(true)
    setShowSuggestions(false)
  }

  const pickSuggestion = (item: ItemBuscaProcesso) => abrirProcesso(item.cod_processo, item.numero_sei)

  const runSearch = () => {
    const digits = onlyDigits(query)
    if (SOMENTE_NUMERO_SEI.test(query) && digits.length === 16) {
      abrirProcesso(digits, formatSei(digits))
      return
    }
    setSearched(true)
    if (!termoValido) {
      setShowSuggestions(false)
      return
    }
    setCod(null)
    if (sugestoes.length > 0) {
      pickSuggestion(sugestoes[0])
    } else {
      setShowSuggestions(true)
    }
  }

  const handleClear = () => {
    setQuery('')
    setCod(null)
    setAno(null)
    setDeslocamento(0)
    setSearched(false)
    setShowSuggestions(false)
  }

  const mostrarLista = showSuggestions && termoValido

  return (
    <div className="flex w-full flex-col gap-5 px-4 py-6 sm:px-6 lg:px-8">
      {/* Search Bar / Header Card */}
      <Card className="p-4 sm:p-5">
        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="font-bold text-slate-800 text-sm sm:text-base tracking-wide uppercase whitespace-nowrap">
              CONSULTA DE PROCESSOS SEI
            </h2>
            {totalProcessos != null ? (
              <span className="rounded-full bg-purple-100 text-purple-700 text-xs px-3 py-1 font-medium whitespace-nowrap">
                {totalProcessos.toLocaleString('pt-BR')} processos catalogados
              </span>
            ) : catalogoReq.loading ? (
              <span className="rounded-full bg-slate-100 text-slate-500 text-xs px-3 py-1 font-medium whitespace-nowrap">
                Carregando catálogo…
              </span>
            ) : null}
          </div>

          <form
            className="flex items-center w-full md:w-auto"
            onSubmit={(e) => {
              e.preventDefault()
              if (query.trim()) runSearch()
            }}
          >
            <div ref={boxRef} className="relative w-full md:w-[380px]">
              <div className="relative flex items-center w-full rounded-full border border-slate-200 bg-slate-50/80 p-1 pl-3.5 focus-within:border-purple-500 focus-within:bg-white focus-within:ring-2 focus-within:ring-purple-100 transition shadow-2xs">
                <Search className="pointer-events-none size-4 text-slate-500 shrink-0 mr-2" />
                <input
                  value={query}
                  onChange={(e) => {
                    const valor = e.target.value
                    setQuery(SOMENTE_NUMERO_SEI.test(valor) ? formatSei(valor) : valor.slice(0, 100))
                    setShowSuggestions(true)
                    setSearched(false)
                  }}
                  onFocus={() => setShowSuggestions(true)}
                  role="combobox"
                  aria-label="Número do processo SEI, credor ou objeto"
                  aria-autocomplete="list"
                  aria-expanded={mostrarLista}
                  aria-controls={listaId}
                  placeholder="Ex: 6074.2026/0004731-7 ou nome do credor"
                  className="w-full bg-transparent text-sm text-slate-800 outline-none placeholder:text-slate-500"
                />
                {query && (
                  <button
                    type="button"
                    onClick={handleClear}
                    className="flex items-center text-xs text-slate-500 hover:text-slate-700 p-1 mr-1 cursor-pointer transition shrink-0"
                    title="Limpar"
                  >
                    <XIcon className="size-3.5" />
                  </button>
                )}
                <button
                  type="submit"
                  className="rounded-full bg-purple-600 hover:bg-purple-700 text-white text-xs font-semibold px-4 py-1.5 transition cursor-pointer shrink-0"
                >
                  Buscar
                </button>
              </div>

              {mostrarLista && (
                <ul
                  id={listaId}
                  role="listbox"
                  className="absolute left-0 right-0 top-full z-50 mt-2 max-h-80 overflow-auto rounded-2xl border border-slate-200 bg-white p-1.5 shadow-xl"
                >
                  {buscando && <li className="px-3 py-2 text-xs text-slate-500">Buscando…</li>}
                  {!buscando && busca.error && (
                    <li className="p-1">
                      <ErroApi erro={busca.error} />
                    </li>
                  )}
                  {!buscando && !busca.error && sugestoes.length === 0 && (
                    <li className="px-3 py-2 text-xs text-slate-500">Nenhum processo encontrado.</li>
                  )}
                  {!buscando && !busca.error && sugestoes.length > 0 && (
                    <>
                      <li className="px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                        Correspondências ({busca.data?.total ?? sugestoes.length})
                      </li>
                      {sugestoes.map((p) => (
                        <li key={p.cod_processo} role="option" aria-selected={cod === p.cod_processo}>
                          <button
                            type="button"
                            onClick={() => pickSuggestion(p)}
                            className="flex w-full flex-col gap-0.5 rounded-xl px-3 py-2 text-left transition hover:bg-purple-50"
                          >
                            <span className="flex items-center justify-between gap-2">
                              <span className="font-mono text-sm font-bold text-slate-900">{p.numero_sei}</span>
                              <span className="shrink-0 max-w-[55%] truncate rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-600">
                                {p.desc_orgao ?? 'Órgão não informado'}
                              </span>
                            </span>
                            <span className="truncate text-xs text-slate-500">
                              {p.credor_exibicao ?? 'Credor não informado'}
                              {p.cnpj_credor ? ` · ${formatCnpj(p.cnpj_credor)}` : ' · CPF protegido (LGPD)'}
                            </span>
                            {p.objeto && <span className="truncate text-xs text-slate-500">{p.objeto}</span>}
                          </button>
                        </li>
                      ))}
                    </>
                  )}
                </ul>
              )}
            </div>
          </form>
        </div>

        {catalogoReq.loading && (
          <p className="mt-3 text-xs text-slate-500">
            Carregando o catálogo de processos. Na primeira abertura isso pode levar alguns segundos (cerca de 8 s).
          </p>
        )}
        {catalogoReq.error && <ErroApi erro={catalogoReq.error} className="mt-3 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800" />}
      </Card>

      {!cod && !searched && (
        <Card className="p-10 text-center flex flex-col items-center justify-center gap-3 text-slate-500">
          <div className="flex size-14 items-center justify-center rounded-2xl bg-purple-50 text-purple-500">
            <Search className="size-6" />
          </div>
          <p className="text-sm font-semibold text-slate-700">Nenhum processo selecionado.</p>
          <p className="max-w-md text-xs text-slate-500">
            Digite o número do processo SEI no campo acima, ou parte do nome do credor ou do objeto (mínimo de 3 caracteres).
            Sugestões aparecem enquanto você digita. O objeto só está preenchido nos empenhos de 2026 em diante.
          </p>
        </Card>
      )}

      {!cod && searched && (
        <Card className="p-10 text-center flex flex-col items-center justify-center gap-3 text-slate-500">
          <div className="flex size-14 items-center justify-center rounded-2xl bg-amber-50 text-amber-500">
            <FileTextIcon className="size-6" />
          </div>
          {termoValido ? (
            <>
              <p className="text-sm font-semibold text-slate-700">
                {buscando ? 'Buscando processos…' : <>Nenhum processo encontrado para <span className="font-mono text-slate-900">{query}</span>.</>}
              </p>
              <p className="max-w-md text-xs text-slate-500">
                Verifique o número digitado ou tente outro termo. Você pode buscar por número, credor ou objeto (objeto só em 2026).
              </p>
            </>
          ) : (
            <p className="text-sm font-semibold text-slate-700">Digite ao menos 3 dígitos ou 3 caracteres para buscar.</p>
          )}
          <button
            type="button"
            onClick={handleClear}
            className="mt-1 rounded-full border border-slate-200 px-4 py-1.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-50"
          >
            Limpar busca
          </button>
        </Card>
      )}

      {cod && detalhe.error && naoEncontrado && (
        <Card className="p-10 text-center flex flex-col items-center justify-center gap-3 text-slate-500">
          <div className="flex size-14 items-center justify-center rounded-2xl bg-amber-50 text-amber-500">
            <FileTextIcon className="size-6" />
          </div>
          <p className="text-sm font-semibold text-slate-700">Nenhum processo encontrado para o número informado.</p>
          <button
            type="button"
            onClick={handleClear}
            className="mt-1 rounded-full border border-slate-200 px-4 py-1.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-50"
          >
            Limpar busca
          </button>
        </Card>
      )}

      {cod && detalhe.error && !naoEncontrado && (
        <Card className="p-5">
          <ErroApi erro={detalhe.error} />
          <button
            type="button"
            onClick={() => void detalhe.refetch()}
            className="mt-3 rounded-full border border-slate-200 px-4 py-1.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-50 cursor-pointer"
          >
            Tentar novamente
          </button>
        </Card>
      )}

      {cod && !dados && !detalhe.error && (
        <Card className="p-10 text-center flex flex-col items-center justify-center gap-2 text-slate-500" >
          <p role="status" className="text-sm font-semibold text-slate-700">Carregando processo…</p>
          <p className="max-w-md text-xs text-slate-500">
            Na primeira abertura, o catálogo e as liquidações podem levar alguns segundos (até cerca de 8 s com o cache frio).
          </p>
        </Card>
      )}

      {cod && dados && !naoEncontrado && (
        <DetalheProcesso
          dados={dados}
          atualizando={detalhe.loading}
          deslocamento={deslocamento}
          onAno={(novoAno) => {
            setAno(novoAno)
            setDeslocamento(0)
          }}
          onDeslocamento={setDeslocamento}
        />
      )}
    </div>
  )
}
