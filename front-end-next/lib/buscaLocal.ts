/**
 * Busca local sobre itens já carregados. Funções puras, sem React, fetch ou DOM.
 */
import type { components } from '@/lib/api-types'

type LinhaContratoAtual = components['schemas']['LinhaContratoAtual']

/** Concatena os campos de texto relevantes de um contrato em uma única string de busca. */
export function textoBuscavel(contrato: LinhaContratoAtual): string {
  return [
    contrato.numero_original_contrato,
    contrato.nk_contrato,
    contrato.cod_processo,
    contrato.objeto,
    contrato.produto,
    contrato.nom_empresa,
    contrato.credores_pessoa_juridica,
    contrato.cnpjs_credores,
    contrato.desc_orgao,
    contrato.sigla_orgao,
    contrato.desc_tipo_contrato,
    contrato.desc_categoria_contrato,
    contrato.desc_modalidade_licitacao,
    contrato.status,
  ]
    .filter((v): v is string => typeof v === 'string' && v.length > 0)
    .join(' ')
}

/**
 * Filtra `itens` cujo texto contém `termo`, sem diferenciar maiúsculas/minúsculas (pt-BR).
 * Termo vazio (ou só espaços) devolve todos os itens.
 */
export function filtrarPorBusca<T>(itens: T[], termo: string, textoDe: (item: T) => string): T[] {
  const alvo = termo.trim().toLocaleLowerCase('pt-BR')
  if (alvo === '') return itens
  return itens.filter((item) => textoDe(item).toLocaleLowerCase('pt-BR').includes(alvo))
}
