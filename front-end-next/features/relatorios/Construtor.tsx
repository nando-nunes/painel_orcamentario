'use client'

import { useSearchParams } from 'next/navigation'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { ErroApi } from '@/components/ErroApi'
import type { AnoDashboard, RespostaFiltrosDashboard } from '@/lib/api'
import { camposComCpf, relatorioInicial, validarLimites, validarRelatorioSpec } from '@/lib/relatorios'
import type { RelatorioSpec } from '@/lib/relatorios'
import { decodificarRelatorio } from '@/lib/relatoriosCodec'
import { lerRascunho, salvarRascunho } from '@/lib/relatoriosRascunho'
import { useDadosRelatorio } from './dados/useDadosRelatorio'
import { blocosTemCampoInvalido, EditorBlocos } from './EditorBlocos'
import { ajustarRecorteAoAno, EditorRecorte, erroCamposRecorte } from './EditorRecorte'
import { PainelLink } from './PainelLink'
import { RelatorioView } from './RelatorioView'

// Construtor de relatórios (Requirements 2, 4, 9.12, 10.14, 10.15, 12).
//
// Estado inicial, em ordem de prioridade:
//   1. `r` válido na URL (mesmo que exista Rascunho);
//   2. `r` inválido: aviso "Link inválido" e relatório inicial, sem restaurar o Rascunho (10.15);
//   3. sem `r`: Rascunho válido de `localStorage`;
//   4. sem nenhum: `relatorioInicial` com o ano mais recente de /v1/dashboard/filtros.
// `localStorage` e a decodificação de `r` só rodam em efeito, depois da montagem, para o HTML do
// servidor e a primeira renderização do cliente serem iguais (Requirement 12.8).
// A página deve envolver este componente em <Suspense>, por causa de `useSearchParams`.

/** Espera após a última edição antes de gravar o Rascunho. */
const ATRASO_RASCUNHO_MS = 400

const MSG_RASCUNHO = 'Não foi possível salvar o rascunho neste navegador'
const MSG_CAMPO_BLOCO = 'Há um campo inválido em um bloco de texto. Corrija o campo antes de gerar o link.'
const MSG_CPF = 'O texto parece conter um CPF. Remova antes de compartilhar.'
const MSG_NOVO_RELATORIO = 'Substituir o relatório atual por um relatório novo? O rascunho salvo também será substituído.'

const estiloBotao =
  'inline-flex items-center rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-bold text-ink-soft transition-colors hover:border-brand hover:text-brand disabled:cursor-not-allowed disabled:opacity-50'

/** Como o estado inicial foi decidido para um valor específico de `r` (`null` = parâmetro ausente). */
type Inicio = {
  r: string | null
  /** `null` quando ainda falta o ano de /filtros para montar o relatório inicial. */
  spec: RelatorioSpec | null
  linkInvalido: boolean
}

/** Decodifica, valida e aplica os limites de `r`; `null` para qualquer falha (Requirements 10.7 a 10.9). */
async function lerLink(r: string): Promise<RelatorioSpec | null> {
  let bruto: unknown
  try {
    bruto = await decodificarRelatorio(r)
  } catch {
    return null
  }
  const spec = validarRelatorioSpec(bruto)
  if (spec === null) return null
  return validarLimites(spec, window.location.href).ok ? spec : null
}

async function decidirInicio(r: string | null): Promise<Inicio> {
  if (r !== null) {
    const spec = await lerLink(r)
    return spec !== null ? { r, spec, linkInvalido: false } : { r, spec: null, linkInvalido: true }
  }
  return { r, spec: lerRascunho(), linkInvalido: false }
}

/** Relatório inicial no ano mais recente, com um mês válido quando a fonte do ano é `despesa_sof`. */
function inicialDosAnos(anos: readonly AnoDashboard[]): RelatorioSpec | null {
  if (anos.length === 0) return null
  const maisRecente = Math.max(...anos.map((a) => a.ano_execucao))
  const base = relatorioInicial(maisRecente)
  return { ...base, recorte: ajustarRecorteAoAno(base.recorte, maisRecente, anos) }
}

/** O Rascunho só guarda spec que a leitura aceitaria; senão a próxima abertura o descartaria. */
function gravarRascunho(spec: RelatorioSpec): boolean {
  if (validarRelatorioSpec(spec) === null || !validarLimites(spec).ok) return true
  return salvarRascunho(spec)
}

/**
 * Motivo para bloquear "Gerar link compartilhável" além dos limites que o `PainelLink` já confere.
 * Inclui o CPF em textos livres (Requirement 16), com os campos afetados.
 */
function motivoBloqueioLink(spec: RelatorioSpec): string | null {
  const campoRecorte = erroCamposRecorte(spec)
  if (campoRecorte !== null) return campoRecorte
  if (blocosTemCampoInvalido(spec.blocos)) return MSG_CAMPO_BLOCO
  const comCpf = camposComCpf(spec)
  if (comCpf.length > 0) return `${MSG_CPF} Campos: ${comCpf.join('; ')}.`
  return null
}

/** Fallback do `<Suspense>` da página `/relatorios`. */
export function ConstrutorCarregando() {
  return (
    <p role="status" className="rounded-lg border border-line bg-white p-4 text-sm text-ink-soft">
      Carregando o construtor…
    </p>
  )
}

export function Construtor() {
  const searchParams = useSearchParams()
  const r = searchParams.get('r')

  const [inicio, setInicio] = useState<Inicio | null>(null)
  // Só passa a existir depois de uma edição do usuário (ou "Novo relatório"); até lá vale `inicio`.
  const [edicao, setEdicao] = useState<RelatorioSpec | null>(null)
  const [falhaRascunho, setFalhaRascunho] = useState(false)
  const pendente = useRef<RelatorioSpec | null>(null)

  const filtros = useDadosRelatorio<RespostaFiltrosDashboard>({ endpoint: 'filtros' })
  const anos = filtros.data?.anos ?? null

  useEffect(() => {
    let cancelado = false
    void decidirInicio(r).then((decidido) => {
      if (cancelado) return
      setEdicao(null)
      setInicio(decidido)
    })
    return () => {
      cancelado = true
    }
  }, [r])

  // Relatório inicial: só é montado quando não veio de link nem de Rascunho e /filtros respondeu.
  const inicialDeFiltros = useMemo(() => (anos !== null ? inicialDosAnos(anos) : null), [anos])
  const spec: RelatorioSpec | null = edicao ?? inicio?.spec ?? (inicio !== null ? inicialDeFiltros : null)

  // Grava o Rascunho depois de uma pausa na edição, nunca durante a renderização (Requirement 12.1).
  useEffect(() => {
    if (edicao === null) return
    pendente.current = edicao
    const temporizador = setTimeout(() => {
      pendente.current = null
      setFalhaRascunho(!gravarRascunho(edicao))
    }, ATRASO_RASCUNHO_MS)
    return () => clearTimeout(temporizador)
  }, [edicao])

  // Ao sair da página com uma gravação ainda na espera, grava na hora.
  useEffect(() => {
    const gravarPendente = () => {
      const ultimo = pendente.current
      if (ultimo === null) return
      pendente.current = null
      gravarRascunho(ultimo)
    }
    window.addEventListener('pagehide', gravarPendente)
    return () => {
      window.removeEventListener('pagehide', gravarPendente)
      gravarPendente()
    }
  }, [])

  const novoRelatorio = () => {
    if (inicialDeFiltros === null) return
    if (!window.confirm(MSG_NOVO_RELATORIO)) return
    setEdicao(inicialDeFiltros)
  }

  if (inicio === null) return <ConstrutorCarregando />

  let corpo: ReactNode
  if (spec === null) {
    if (filtros.error) {
      corpo = (
        <div className="space-y-3">
          <ErroApi erro={filtros.error} />
          <button type="button" onClick={() => void filtros.refetch()} className={estiloBotao}>
            Tentar novamente
          </button>
        </div>
      )
    } else if (anos !== null) {
      corpo = (
        <p role="alert" className="rounded-lg border border-line bg-white p-4 text-sm text-ink-soft">
          Nenhum ano está disponível para montar um relatório.
        </p>
      )
    } else {
      corpo = <ConstrutorCarregando />
    }
  } else {
    const bloqueioExtra = motivoBloqueioLink(spec)
    corpo = (
      <div className="grid gap-6 lg:grid-cols-[24rem_minmax(0,1fr)] lg:items-start">
        <div className="min-w-0 space-y-5">
          <EditorRecorte spec={spec} onChange={setEdicao} />
          <EditorBlocos blocos={spec.blocos} onChange={(blocos) => setEdicao({ ...spec, blocos })} />
          <PainelLink spec={spec} bloqueioExtra={bloqueioExtra} />
        </div>
        <section aria-label="Pré-visualização do relatório" className="min-w-0">
          <RelatorioView spec={spec} modo="edicao" />
        </section>
      </div>
    )
  }

  return (
    <div className="min-w-0 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="font-archivo text-xl font-bold text-ink">Construtor de relatórios</h1>
        <button type="button" onClick={novoRelatorio} disabled={inicialDeFiltros === null} className={estiloBotao}>
          Novo relatório
        </button>
      </div>
      {inicio.linkInvalido && (
        <p role="alert" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          Link inválido. O relatório do link não pôde ser aberto; o construtor abriu com um relatório novo.
        </p>
      )}
      {falhaRascunho && (
        <p role="alert" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          {MSG_RASCUNHO}
        </p>
      )}
      {corpo}
    </div>
  )
}
