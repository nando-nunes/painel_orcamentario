'use client'

import { useRef, useState } from 'react'
import { LIMITES, validarLimites } from '@/lib/relatorios'
import type { RelatorioSpec } from '@/lib/relatorios'
import { codificarRelatorio } from '@/lib/relatoriosCodec'
import { cn } from '@/lib/ui'

export type PainelLinkProps = {
  spec: RelatorioSpec
  /**
   * Motivo de bloqueio vindo de fora (por exemplo, CPF detectado em texto, Requirement 16).
   * Texto não vazio bloqueia "Gerar link compartilhável" e é exibido como aviso.
   */
  bloqueioExtra?: string | null
  className?: string
}

/** Caminho da rota do Visualizador. */
const CAMINHO_VISUALIZADOR = '/relatorios/ver'
/** A partir daqui o uso de blocos e de caracteres é exibido (Requirement 9.12). */
const BLOCOS_AVISO = 10
const CARACTERES_AVISO = 3600

const MSG_COPIADO = 'Link copiado.'
const MSG_FALHA_COPIA = 'Não foi possível copiar. Selecione o link e copie manualmente'
const MSG_FALHA_GERAR = 'Não foi possível gerar o link neste navegador.'

type Gerado = {
  /** Spec que originou o link; se o spec mudar, o link deixa de ser exibido. */
  spec: RelatorioSpec
  /** Link montado; `null` quando o limite de caracteres da URL foi excedido. */
  url: string | null
  tamanho: number
  erro: string | null
}

const formatoInteiro = (n: number): string => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.')

export function PainelLink({ spec, bloqueioExtra, className }: PainelLinkProps) {
  const [gerado, setGerado] = useState<Gerado | null>(null)
  const [gerando, setGerando] = useState(false)
  const [copia, setCopia] = useState<{ url: string; ok: boolean } | null>(null)
  const campoRef = useRef<HTMLInputElement>(null)
  // Descarta o resultado de uma geração antiga quando outra foi iniciada.
  const sequencia = useRef(0)

  const limites = validarLimites(spec)
  const motivoBloqueio: string | null = !limites.ok
    ? limites.motivo
    : bloqueioExtra
      ? bloqueioExtra
      : null

  // O link só vale para o spec que o gerou.
  const atual = gerado !== null && gerado.spec === spec ? gerado : null
  const url = atual?.url ?? null
  const mensagemCopia = copia !== null && copia.url === url ? copia : null

  const blocos = spec.blocos.length
  const caracteres = atual?.tamanho ?? null
  const mostrarUso = blocos >= BLOCOS_AVISO || (caracteres !== null && caracteres >= CARACTERES_AVISO)

  async function gerar() {
    if (motivoBloqueio !== null || gerando) return
    const minha = ++sequencia.current
    setGerando(true)
    setCopia(null)
    let resultado: Gerado
    try {
      const r = await codificarRelatorio(spec)
      const completa = `${window.location.origin}${CAMINHO_VISUALIZADOR}?r=${encodeURIComponent(r)}`
      const conferido = validarLimites(spec, completa)
      resultado = conferido.ok
        ? { spec, url: completa, tamanho: completa.length, erro: null }
        : { spec, url: null, tamanho: completa.length, erro: conferido.motivo }
    } catch {
      resultado = { spec, url: null, tamanho: 0, erro: MSG_FALHA_GERAR }
    }
    if (minha !== sequencia.current) return
    setGerado(resultado)
    setGerando(false)
  }

  async function copiar() {
    if (url === null) return
    let ok = false
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(url)
        ok = true
      }
    } catch {
      ok = false
    }
    if (!ok) {
      // Fallback: seleciona o texto do campo e tenta o comando de cópia do navegador.
      const campo = campoRef.current
      if (campo) {
        campo.focus()
        campo.select()
        try {
          ok = document.execCommand('copy')
        } catch {
          ok = false
        }
      }
    }
    setCopia({ url, ok })
  }

  return (
    <section
      aria-label="Link compartilhável"
      className={cn('rounded-lg border border-gray-200 bg-white p-4 text-sm', className)}
    >
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={gerar}
          disabled={motivoBloqueio !== null || gerando}
          className="rounded-md bg-blue-700 px-3 py-2 font-semibold text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {gerando ? 'Gerando…' : 'Gerar link compartilhável'}
        </button>
        {mostrarUso && (
          <p className="text-gray-600">
            Blocos: {blocos} de {LIMITES.MAX_BLOCOS}
            {caracteres !== null && (
              <>
                {' · '}
                Caracteres do link: {formatoInteiro(caracteres)} de {formatoInteiro(LIMITES.MAX_URL)}
              </>
            )}
          </p>
        )}
      </div>

      {motivoBloqueio !== null && (
        <p role="alert" className="mt-3 rounded-md border border-amber-200 bg-amber-50 p-2 text-amber-900">
          {motivoBloqueio}
        </p>
      )}

      {atual?.erro && (
        <p role="alert" className="mt-3 rounded-md border border-red-200 bg-red-50 p-2 text-red-800">
          {atual.erro}
        </p>
      )}

      {url !== null && (
        <div className="mt-3 space-y-2">
          <label className="block">
            <span className="mb-1 block font-medium text-gray-700">Link compartilhável</span>
            <input
              ref={campoRef}
              type="text"
              readOnly
              value={url}
              onFocus={(e) => e.currentTarget.select()}
              className="w-full rounded-md border border-gray-300 bg-gray-50 px-2 py-1.5 font-mono text-xs text-gray-800"
            />
          </label>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={copiar}
              className="rounded-md border border-gray-300 bg-white px-3 py-1.5 font-medium text-gray-800 hover:bg-gray-50"
            >
              Copiar link
            </button>
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="rounded-md border border-gray-300 bg-white px-3 py-1.5 font-medium text-gray-800 hover:bg-gray-50"
            >
              Abrir em nova aba
            </a>
          </div>
          <p role="status" aria-live="polite" className={cn(mensagemCopia?.ok === false ? 'text-red-700' : 'text-green-800')}>
            {mensagemCopia ? (mensagemCopia.ok ? MSG_COPIADO : MSG_FALHA_COPIA) : ''}
          </p>
        </div>
      )}
    </section>
  )
}
