'use client'
import { useEffect, useState } from 'react'
import { listarView, type RecursoView } from '@/lib/api'
import { gerarAnosDisponiveis } from '@/lib/anosExercicio'

export { JANELA_ANOS_EXERCICIO, gerarAnosDisponiveis } from '@/lib/anosExercicio'

export type ColunaAno = 'ano_exercicio' | 'ano_contrato'

/** Busca o maior valor de `coluna` via listarView(recurso, {}, { ordenar_por: [`-${coluna}`], limite: 1 }). */
export async function buscarAnoMaisRecente(recurso: RecursoView, coluna: ColunaAno): Promise<number | null> {
  const pagina = await listarView(recurso, {}, { ordenar_por: [`-${coluna}`], limite: 1 })
  const linha = pagina.itens[0] as Record<string, unknown> | undefined
  const valor = linha?.[coluna]
  return typeof valor === 'number' && Number.isFinite(valor) ? valor : null
}

export type AnoExercicioDisponivel = {
  anoMaisRecente: number | null
  /** Anos em ordem decrescente; vazio quando a descoberta falha ou não há linhas (a tela exibe só "Todos"). */
  anos: number[]
  /** `true` quando a descoberta terminou, com sucesso ou falha. Reinicia ao trocar de recurso/coluna. */
  pronto: boolean
}

type Resultado = { chave: string; anoMaisRecente: number | null }

/** Descobre o ano mais recente de `coluna` em `recurso` e gera a janela de anos do filtro. */
export function useAnoExercicioDisponivel(recurso: RecursoView, coluna: ColunaAno): AnoExercicioDisponivel {
  const chave = `${recurso}:${coluna}`
  const [resultado, setResultado] = useState<Resultado | null>(null)

  useEffect(() => {
    let active = true
    buscarAnoMaisRecente(recurso, coluna)
      .catch(() => null)
      .then((anoMaisRecente) => {
        if (active) setResultado({ chave, anoMaisRecente })
      })
    return () => {
      active = false
    }
  }, [recurso, coluna, chave])

  // `pronto` só vale para o resultado da chave atual: ao trocar de recurso volta a false sem render intermediário.
  const pronto = resultado?.chave === chave
  const anoMaisRecente = pronto ? resultado.anoMaisRecente : null
  const anos = anoMaisRecente === null ? [] : gerarAnosDisponiveis(anoMaisRecente)
  return { anoMaisRecente, anos, pronto }
}
