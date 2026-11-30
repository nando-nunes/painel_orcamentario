'use client'

import type { ReactNode } from 'react'
import { ErroApi } from '@/components/ErroApi'
import { Btn, DownloadIcon } from '@/lib/atoms'
import { cardShadow, cn } from '@/lib/ui'
import type { TabelaApoioDados } from '../opcoes/execucaoOrcamentaria'

/**
 * Classes de impressão (a tarefa 10.2 escreve o `@media print` global e pode mirar nestas classes):
 * - `relatorio-cartao`: o cartão inteiro de um bloco.
 * - `relatorio-cartao-acoes`: a barra de ações (botão "Baixar PNG"), que não deve sair na impressão.
 * - `relatorio-tabela-apoio`: o `<details>` da Tabela_Apoio. Nenhuma regra de impressão deve abri-lo
 *   (Requisito 8.17): ele sai como está na tela, fechado por padrão.
 * O cartão usa `break-inside-avoid` para não ser cortado entre duas páginas.
 */

type CartaoBlocoProps = {
  titulo: string
  carregando: boolean
  /** Erro da consulta do bloco. Quando presente, só o `ErroApi` aparece no lugar do conteúdo (Requisito 7.1 e 7.5). */
  erro?: unknown
  /** Verdadeiro quando a série não tem valores numéricos: mostra "Sem dados para exibir" (Requisito 8.16). */
  semDados?: boolean
  /** Tabela_Apoio com texto já formatado (`formatBRL`, `formatPercent` ou "—"). Este componente não calcula valores. */
  tabela?: TabelaApoioDados
  /** Presente só no modo de leitura e quando há gráfico com dados. Omitido em erro, carregamento e sem dados. */
  onBaixarPng?: () => void
  /** Avisos e notas do bloco, exibidos como texto React. */
  avisos?: readonly string[]
  /** Gráfico ou conteúdo principal do bloco. */
  children?: ReactNode
  className?: string
}

/** Cartão comum de um bloco do relatório: título, estados, "Baixar PNG", avisos e Tabela_Apoio. */
export function CartaoBloco({
  titulo,
  carregando,
  erro,
  semDados = false,
  tabela,
  onBaixarPng,
  avisos,
  children,
  className,
}: CartaoBlocoProps) {
  const emErro = erro !== undefined && erro !== null
  const comConteudo = !emErro && !carregando && !semDados
  const mostrarBaixarPng = comConteudo && onBaixarPng !== undefined
  const mostrarAvisos = !emErro && !carregando && avisos !== undefined && avisos.length > 0

  return (
    <section
      aria-label={titulo}
      aria-busy={carregando && !emErro}
      className={cn('relatorio-cartao break-inside-avoid rounded-xl bg-white p-5', cardShadow, className)}
    >
      <div className="flex items-start justify-between gap-3">
        <h3 className="min-w-0 flex-1 font-archivo text-base font-bold leading-snug text-ink">{titulo}</h3>
        {mostrarBaixarPng && (
          <div className="relatorio-cartao-acoes shrink-0 print:hidden">
            <Btn type="button" variant="ghost" size="sm" onClick={onBaixarPng} aria-label={`Baixar PNG: ${titulo}`}>
              <DownloadIcon className="size-3.5" />
              Baixar PNG
            </Btn>
          </div>
        )}
      </div>

      <div className="mt-3">
        {emErro ? (
          <ErroApi erro={erro} />
        ) : carregando ? (
          <p role="status" className="py-8 text-center text-sm text-ink-soft">
            Carregando…
          </p>
        ) : semDados ? (
          <p className="py-8 text-center text-sm text-ink-soft">Sem dados para exibir</p>
        ) : (
          children
        )}
      </div>

      {mostrarAvisos && (
        <ul className="mt-3 space-y-1 text-xs text-ink-soft">
          {avisos.map((aviso, indice) => (
            <li key={indice}>{aviso}</li>
          ))}
        </ul>
      )}

      {comConteudo && tabela && <TabelaApoio titulo={titulo} tabela={tabela} />}
    </section>
  )
}

/**
 * Tabela_Apoio: `<details>` nativo, sem o atributo `open` (fechado por padrão, na tela e na impressão).
 * O `<summary>` nativo já responde a Enter e Espaço e é lido por leitores de tela (Requisitos 8.14 e 8.17).
 */
function TabelaApoio({ titulo, tabela }: { titulo: string; tabela: TabelaApoioDados }) {
  return (
    <details className="relatorio-tabela-apoio mt-3">
      <summary className="cursor-pointer text-sm text-ink-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2">
        Ver dados em tabela
      </summary>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full text-sm">
          <caption className="sr-only">Dados do gráfico: {titulo}</caption>
          <thead>
            <tr className="border-b border-line text-left text-xs font-semibold text-muted">
              {tabela.colunas.map((coluna, indice) => (
                <th key={indice} scope="col" className={cn('px-2 py-1.5', indice > 0 && 'text-right')}>
                  {coluna}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {tabela.linhas.map((linha, indiceLinha) => (
              <tr key={indiceLinha} className="border-b border-line last:border-0">
                {linha.map((celula, indiceCelula) => (
                  <td key={indiceCelula} className={cn('px-2 py-1.5 text-ink', indiceCelula > 0 && 'text-right tabular-nums')}>
                    {celula}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}
