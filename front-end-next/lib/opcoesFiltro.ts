export type OpcaoOrgao = { cod_orgao: string; desc_orgao: string }

/**
 * Agrupa linhas de catalogo_orgao_unidade por cod_orgao, devolvendo uma opção por órgão.
 * desc_orgao é a do primeiro registro não nulo encontrado para o cod_orgao; linhas sem cod_orgao são ignoradas.
 * Ordena por desc_orgao (localeCompare pt-BR). Função pura.
 */
export function agruparOrgaos(
  linhas: { cod_orgao: string | null; desc_orgao: string | null }[],
): OpcaoOrgao[] {
  const porCodigo = new Map<string, string | null>()
  for (const { cod_orgao, desc_orgao } of linhas) {
    if (cod_orgao === null || cod_orgao === undefined || cod_orgao === '') continue
    if (!porCodigo.has(cod_orgao) || (porCodigo.get(cod_orgao) == null && desc_orgao != null)) {
      porCodigo.set(cod_orgao, desc_orgao)
    }
  }
  return Array.from(porCodigo, ([cod_orgao, desc]) => ({
    cod_orgao,
    // Órgão sem nenhuma descrição: usa o código para a opção continuar selecionável.
    desc_orgao: desc ?? cod_orgao,
  })).sort((a, b) => a.desc_orgao.localeCompare(b.desc_orgao, 'pt-BR'))
}
