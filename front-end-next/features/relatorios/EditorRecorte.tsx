'use client'

import { useId } from 'react'
import { ErroApi } from '@/components/ErroApi'
import type { AnoDashboard, RespostaFiltrosDashboard } from '@/lib/api'
import { LIMITES } from '@/lib/relatorios'
import type { RecorteGlobal, RelatorioSpec } from '@/lib/relatorios'
import { cn } from '@/lib/ui'
import { useDadosRelatorio } from './dados/useDadosRelatorio'

// Título, subtítulo, ano, mês e órgãos do relatório (Requirements 2.3, 2.4, 2.7 a 2.12, 4.6 a 4.8).
// Os anos, as fontes, os meses e os órgãos vêm de /v1/dashboard/filtros, pelo mesmo cache de
// promessas dos blocos. Todo texto é renderizado como texto React.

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

const MIN_TITULO = 1

const campoClass =
  'w-full rounded-lg border border-line bg-white px-3 py-2 text-sm text-slate-800 focus:border-brand focus:outline-none focus:ring-2 focus:ring-blue-100'
const campoInvalidoClass = 'border-red-400 focus:border-red-500 focus:ring-red-100'
const rotuloClass = 'text-[11px] font-bold uppercase tracking-wider text-ink-soft'

/** Último mês de `meses_disponiveis` (o maior valor), ou `null` se a lista é vazia ou ausente. */
function ultimoMes(meses: readonly number[] | null | undefined): number | null {
  if (!meses || meses.length === 0) return null
  return Math.max(...meses)
}

/**
 * Recorte depois da troca de ano (Requirements 2.9, 2.10 e 2.12):
 * - `mes` vira `null` quando a fonte do novo ano é `dotacao`;
 * - na fonte `despesa_sof`, mantém o mês atual se ele existe no novo ano e, se não, usa o último mês disponível;
 * - `orgaos` perde os códigos que não existem no novo ano.
 * Se o novo ano não consta em `anos`, só troca o ano.
 */
export function ajustarRecorteAoAno(
  recorte: RecorteGlobal,
  novoAno: number,
  anos: readonly AnoDashboard[],
): RecorteGlobal {
  const ano = anos.find((a) => a.ano_execucao === novoAno)
  if (!ano) return { ...recorte, ano: novoAno }

  let mes: number | null = null
  if (ano.fonte === 'despesa_sof') {
    const meses = ano.meses_disponiveis ?? []
    mes = recorte.mes !== null && meses.includes(recorte.mes) ? recorte.mes : ultimoMes(meses)
  }
  const codigos = new Set(ano.orgaos.map((o) => o.cod_orgao))
  return { ano: novoAno, mes, orgaos: recorte.orgaos.filter((cod) => codigos.has(cod)) }
}

/** Mensagem de erro de `titulo` (1 a 120 caracteres), ou `null` se o campo é válido. */
export function erroTitulo(titulo: string): string | null {
  if (titulo.length < MIN_TITULO) return 'Informe um título de 1 a 120 caracteres.'
  if (titulo.length > LIMITES.MAX_TITULO) return `O título pode ter no máximo ${LIMITES.MAX_TITULO} caracteres.`
  return null
}

/** Mensagem de erro de `subtitulo` (0 a 200 caracteres), ou `null` se o campo é válido. */
export function erroSubtitulo(subtitulo: string): string | null {
  if (subtitulo.length > LIMITES.MAX_SUBTITULO) {
    return `O subtítulo pode ter no máximo ${LIMITES.MAX_SUBTITULO} caracteres.`
  }
  return null
}

/**
 * Primeira mensagem de campo inválido entre título e subtítulo, ou `null`. O Construtor usa para
 * bloquear "Gerar link compartilhável" (Requirement 4.9), já que `validarLimites` só confere o máximo.
 */
export function erroCamposRecorte(spec: RelatorioSpec): string | null {
  return erroTitulo(spec.titulo) ?? erroSubtitulo(spec.subtitulo)
}

function rotuloMes(mes: number): string {
  const nome = mes >= 1 && mes <= 12 ? NOMES_MES[mes - 1] : null
  return nome ? `${String(mes).padStart(2, '0')} – ${nome}` : String(mes)
}

type CampoTextoProps = {
  rotulo: string
  valor: string
  maximo: number
  erro: string | null
  onChange: (valor: string) => void
}

/** Campo de texto com contador "usados/máximo" e mensagem quando inválido (Requirements 4.7 e 4.8). */
function CampoTexto({ rotulo, valor, maximo, erro, onChange }: CampoTextoProps) {
  const id = useId()
  const idErro = `${id}-erro`
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className={rotuloClass}>
        {rotulo}
      </label>
      <input
        id={id}
        type="text"
        value={valor}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={erro !== null}
        aria-describedby={erro !== null ? idErro : undefined}
        className={cn(campoClass, erro !== null && campoInvalidoClass)}
      />
      <div className="flex items-start justify-between gap-3 text-xs">
        <span id={idErro} role={erro !== null ? 'alert' : undefined} className="text-red-700">
          {erro}
        </span>
        <span
          className={cn('ml-auto shrink-0 tabular-nums', valor.length > maximo ? 'font-semibold text-red-700' : 'text-muted')}
        >
          {valor.length}/{maximo}
        </span>
      </div>
    </div>
  )
}

export type EditorRecorteProps = {
  spec: RelatorioSpec
  onChange: (spec: RelatorioSpec) => void
}

export function EditorRecorte({ spec, onChange }: EditorRecorteProps) {
  const idAno = useId()
  const idMes = useId()
  const filtros = useDadosRelatorio<RespostaFiltrosDashboard>({ endpoint: 'filtros' })

  const { recorte } = spec
  const anos = filtros.data?.anos ?? null
  const anoAtual = anos?.find((a) => a.ano_execucao === recorte.ano) ?? null

  const alterarRecorte = (proximo: RecorteGlobal) => onChange({ ...spec, recorte: proximo })

  const trocarAno = (valor: string) => {
    const novoAno = Number(valor)
    if (!Number.isInteger(novoAno) || anos === null) return
    alterarRecorte(ajustarRecorteAoAno(recorte, novoAno, anos))
  }

  const trocarMes = (valor: string) => {
    alterarRecorte({ ...recorte, mes: valor === '' ? null : Number(valor) })
  }

  const alternarOrgao = (cod: string, marcado: boolean) => {
    if (marcado) {
      if (recorte.orgaos.includes(cod) || recorte.orgaos.length >= LIMITES.MAX_ORGAOS) return
      alterarRecorte({ ...recorte, orgaos: [...recorte.orgaos, cod] })
    } else {
      alterarRecorte({ ...recorte, orgaos: recorte.orgaos.filter((c) => c !== cod) })
    }
  }

  const mesesDisponiveis = anoAtual?.fonte === 'despesa_sof' ? [...(anoAtual.meses_disponiveis ?? [])].sort((a, b) => a - b) : []
  const mesAusente = anoAtual?.fonte === 'despesa_sof' && (recorte.mes === null || !mesesDisponiveis.includes(recorte.mes))

  const orgaosDoAno = anoAtual?.orgaos ?? []
  const codigosDoAno = new Set(orgaosDoAno.map((o) => o.cod_orgao))
  // Códigos já escolhidos que o ano carregado não tem (por exemplo, vindos de um link): ficam visíveis para o usuário poder removê-los.
  const orgaosForaDoAno = anoAtual ? recorte.orgaos.filter((cod) => !codigosDoAno.has(cod)) : []
  const limiteDeOrgaosAtingido = recorte.orgaos.length >= LIMITES.MAX_ORGAOS

  return (
    <section aria-label="Recorte do relatório" className="space-y-4">
      <CampoTexto
        rotulo="Título"
        valor={spec.titulo}
        maximo={LIMITES.MAX_TITULO}
        erro={erroTitulo(spec.titulo)}
        onChange={(titulo) => onChange({ ...spec, titulo })}
      />
      <CampoTexto
        rotulo="Subtítulo ou responsável"
        valor={spec.subtitulo}
        maximo={LIMITES.MAX_SUBTITULO}
        erro={erroSubtitulo(spec.subtitulo)}
        onChange={(subtitulo) => onChange({ ...spec, subtitulo })}
      />

      {filtros.error ? <ErroApi erro={filtros.error} /> : null}

      <div className="flex flex-wrap items-start gap-4">
        <div className="flex flex-col gap-1.5">
          <label htmlFor={idAno} className={rotuloClass}>
            Ano
          </label>
          <select
            id={idAno}
            value={String(recorte.ano)}
            onChange={(e) => trocarAno(e.target.value)}
            disabled={anos === null}
            className={cn(campoClass, 'w-auto min-w-28')}
          >
            {/* Ano do relatório que não consta em /filtros continua visível, para não parecer outro ano. */}
            {anos !== null && anoAtual === null && <option value={String(recorte.ano)}>{recorte.ano} (indisponível)</option>}
            {anos === null && <option value={String(recorte.ano)}>{recorte.ano}</option>}
            {anos?.map((a) => (
              <option key={a.ano_execucao} value={String(a.ano_execucao)}>
                {a.ano_execucao}
              </option>
            ))}
          </select>
          {filtros.loading && anos === null && <span className="text-xs text-muted">Carregando anos…</span>}
        </div>

        {anoAtual?.fonte === 'despesa_sof' && (
          <div className="flex flex-col gap-1.5">
            <label htmlFor={idMes} className={rotuloClass}>
              Mês
            </label>
            <select
              id={idMes}
              value={recorte.mes === null ? '' : String(recorte.mes)}
              onChange={(e) => trocarMes(e.target.value)}
              required
              aria-invalid={mesAusente}
              className={cn(campoClass, 'w-auto min-w-40', mesAusente && campoInvalidoClass)}
            >
              {mesAusente && <option value="">Selecione o mês</option>}
              {recorte.mes !== null && !mesesDisponiveis.includes(recorte.mes) && (
                <option value={String(recorte.mes)}>{rotuloMes(recorte.mes)} (indisponível)</option>
              )}
              {mesesDisponiveis.map((m) => (
                <option key={m} value={String(m)}>
                  {rotuloMes(m)}
                </option>
              ))}
            </select>
            {mesAusente && (
              <span role="alert" className="text-xs text-red-700">
                Escolha um mês disponível para este ano.
              </span>
            )}
          </div>
        )}
      </div>

      <fieldset className="space-y-2" disabled={anoAtual === null}>
        <legend className={rotuloClass}>Órgãos (opcional)</legend>
        <p className="text-xs text-muted">
          Sem seleção, o relatório usa todos os órgãos. Selecionados: <span className="tabular-nums">{recorte.orgaos.length}</span>
          {' de '}
          <span className="tabular-nums">{LIMITES.MAX_ORGAOS}</span>.
        </p>
        {limiteDeOrgaosAtingido && (
          <p role="status" className="text-xs text-ink-soft">
            Limite de {LIMITES.MAX_ORGAOS} órgãos atingido.
          </p>
        )}
        {anoAtual === null ? (
          <p className="text-xs text-muted">
            {anos === null ? 'Os órgãos aparecem quando os anos são carregados.' : 'O ano do relatório não está disponível.'}
          </p>
        ) : (
          <ul className="max-h-56 space-y-1 overflow-y-auto rounded-lg border border-line bg-white p-2">
            {orgaosForaDoAno.map((cod) => (
              <li key={`fora-${cod}`}>
                <label className="flex items-start gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked
                    onChange={() => alternarOrgao(cod, false)}
                    className="mt-0.5 size-4 shrink-0"
                  />
                  <span className="break-words">
                    {cod} <span className="text-xs text-muted">(não existe neste ano)</span>
                  </span>
                </label>
              </li>
            ))}
            {orgaosDoAno.map((o) => {
              const marcado = recorte.orgaos.includes(o.cod_orgao)
              return (
                <li key={o.cod_orgao}>
                  <label className="flex items-start gap-2 text-sm text-slate-700">
                    <input
                      type="checkbox"
                      checked={marcado}
                      disabled={!marcado && limiteDeOrgaosAtingido}
                      onChange={(e) => alternarOrgao(o.cod_orgao, e.target.checked)}
                      className="mt-0.5 size-4 shrink-0"
                    />
                    <span className="break-words">
                      {o.cod_orgao}
                      {o.desc_orgao ? ` – ${o.desc_orgao}` : ''}
                    </span>
                  </label>
                </li>
              )
            })}
            {orgaosDoAno.length === 0 && orgaosForaDoAno.length === 0 && (
              <li className="text-xs text-muted">Nenhum órgão disponível neste ano.</li>
            )}
          </ul>
        )}
      </fieldset>
    </section>
  )
}
