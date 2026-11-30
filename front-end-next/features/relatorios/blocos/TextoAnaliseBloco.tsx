'use client'

import type { Bloco, RecorteGlobal } from '@/lib/relatorios'
import { CartaoBloco } from './CartaoBloco'

/**
 * Props no padrão dos blocos do design: recorte global, o bloco da especificação e o registro do
 * "Baixar PNG". Este bloco não consulta a API nem tem gráfico: `recorte` e `registrarPng` existem só
 * para manter o mesmo formato dos demais blocos e não são usados.
 */
export type TextoAnaliseBlocoProps = {
  recorte?: RecorteGlobal
  bloco: Extract<Bloco, { tipo: 'texto_analise' }>
  registrarPng?: (baixar: (() => void) | null) => void
}

/**
 * Bloco de texto livre (Requisitos 6.3, 10.13 e 13.7). `titulo` e `texto` entram no DOM como texto React,
 * sem `dangerouslySetInnerHTML` e sem interpretar HTML ou Markdown. As quebras de linha vêm do CSS
 * `whitespace-pre-wrap`.
 */
export function TextoAnaliseBloco({ bloco }: TextoAnaliseBlocoProps) {
  return (
    <CartaoBloco titulo={bloco.titulo} carregando={false}>
      <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-ink">{bloco.texto}</p>
    </CartaoBloco>
  )
}
