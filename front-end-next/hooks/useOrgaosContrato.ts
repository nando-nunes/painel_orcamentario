'use client'

import { useEffect, useState } from 'react'
import { listarView } from '@/lib/api'
import { agruparOrgaos, type OpcaoOrgao } from '@/lib/opcoesFiltro'

const LIMITE_POR_PAGINA = 1000
const MAX_PAGINAS = 5

export type UseOrgaosContratoResult = {
  orgaos: OpcaoOrgao[]
  /** Vira true ao fim da carga, inclusive em falha ou resposta vazia. */
  pronto: boolean
}

/**
 * Carrega os órgãos de catalogo_orgao_unidade (até 5 páginas de 1000 linhas)
 * e devolve uma opção por cod_orgao. Falhas resultam em lista vazia, sem bloquear a tela.
 */
export function useOrgaosContrato(): UseOrgaosContratoResult {
  const [orgaos, setOrgaos] = useState<OpcaoOrgao[]>([])
  const [pronto, setPronto] = useState(false)

  useEffect(() => {
    let ativo = true

    const carregar = async () => {
      try {
        const linhas: Awaited<ReturnType<typeof listarView<'catalogo_orgao_unidade'>>>['itens'] = []
        for (let pagina = 0; pagina < MAX_PAGINAS; pagina += 1) {
          const resposta = await listarView(
            'catalogo_orgao_unidade',
            {},
            {
              limite: LIMITE_POR_PAGINA,
              deslocamento: pagina * LIMITE_POR_PAGINA,
              incluir_total: true,
              ordenar_por: ['desc_orgao'],
            },
          )
          linhas.push(...resposta.itens)
          const total = resposta.total ?? 0
          if (resposta.itens.length === 0 || linhas.length >= total) break
        }
        if (ativo) setOrgaos(agruparOrgaos(
          linhas.map((l) => ({ cod_orgao: l.cod_orgao ?? null, desc_orgao: l.desc_orgao ?? null })),
        ))
      } catch {
        if (ativo) setOrgaos([])
      } finally {
        if (ativo) setPronto(true)
      }
    }

    void carregar()
    return () => {
      ativo = false
    }
  }, [])

  return { orgaos, pronto }
}
