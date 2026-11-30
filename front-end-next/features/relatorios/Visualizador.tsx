'use client'

import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { useEffect, useState } from 'react'
import { decodificarRelatorio } from '@/lib/relatoriosCodec'
import { validarLimites, validarRelatorioSpec, versaoDoSpec, type RelatorioSpec } from '@/lib/relatorios'
import { RelatorioView } from './RelatorioView'

type Leitura =
  | { tipo: 'valido'; spec: RelatorioSpec }
  | { tipo: 'invalido' }
  | { tipo: 'versao' }

/** Leitura já concluída para um valor específico de `r`. */
type LeituraDoLink = { r: string; leitura: Leitura }

const estiloBotao =
  'inline-flex items-center rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-bold text-ink-soft transition-colors hover:border-brand hover:text-brand'

/**
 * Decodifica e valida o parâmetro `r` (Requirement 10). Nenhuma chamada à API acontece aqui:
 * só um link válido chega a `RelatorioView`, que é quem consulta os dados.
 * Qualquer falha de decodificação, descompressão, JSON, validação ou limite vira link inválido.
 */
async function lerLink(r: string): Promise<Leitura> {
  let bruto: unknown
  try {
    bruto = await decodificarRelatorio(r)
  } catch {
    return { tipo: 'invalido' }
  }

  const spec = validarRelatorioSpec(bruto)
  if (spec === null) {
    const versao = versaoDoSpec(bruto)
    return versao !== null && versao !== 1 ? { tipo: 'versao' } : { tipo: 'invalido' }
  }

  // Limites de contagem e de tamanho, inclusive o da URL completa (Requirements 10.7 e 10.8).
  const limites = validarLimites(spec, window.location.href)
  if (!limites.ok) return { tipo: 'invalido' }

  return { tipo: 'valido', spec }
}

/** Fallback do `<Suspense>` da página `/relatorios/ver`. */
export function VisualizadorCarregando() {
  return (
    <p role="status" className="rounded-lg border border-line bg-white p-4 text-sm text-ink-soft">
      Carregando relatório…
    </p>
  )
}

function AvisoLink({ titulo, detalhe }: { titulo: string; detalhe: string }) {
  return (
    <section role="alert" className="space-y-3 rounded-lg border border-line bg-white p-5">
      <h1 className="font-archivo text-xl font-bold text-ink">{titulo}</h1>
      <p className="text-sm text-ink-soft">{detalhe}</p>
      <Link href="/relatorios" className={estiloBotao}>
        Abrir o construtor
      </Link>
    </section>
  )
}

export function Visualizador() {
  const searchParams = useSearchParams()
  const r = searchParams.get('r') ?? ''
  const [lido, setLido] = useState<LeituraDoLink | null>(null)

  useEffect(() => {
    if (r === '') return
    let cancelado = false
    void lerLink(r).then((leitura) => {
      if (!cancelado) setLido({ r, leitura })
    })
    return () => {
      cancelado = true
    }
  }, [r])

  // `r` ausente ou vazio: link inválido sem decodificar nem consultar a API (Requirement 10.2).
  const leitura: Leitura | null = r === '' ? { tipo: 'invalido' } : lido !== null && lido.r === r ? lido.leitura : null

  if (leitura === null) return <VisualizadorCarregando />

  if (leitura.tipo === 'versao') {
    return (
      <AvisoLink
        titulo="Versão do link não suportada"
        detalhe="Este link foi criado com uma versão de relatório que este painel não reconhece."
      />
    )
  }

  if (leitura.tipo === 'invalido') {
    return (
      <AvisoLink
        titulo="Link inválido"
        detalhe="O link do relatório está ausente, incompleto ou foi alterado. Peça um novo link ou monte um relatório no construtor."
      />
    )
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-end gap-2 print:hidden">
        <button type="button" onClick={() => window.print()} className={estiloBotao}>
          Imprimir / Salvar PDF
        </button>
        <Link href={`/relatorios?r=${encodeURIComponent(r)}`} className={estiloBotao}>
          Editar uma cópia
        </Link>
      </div>
      <RelatorioView spec={leitura.spec} modo="leitura" />
    </div>
  )
}
