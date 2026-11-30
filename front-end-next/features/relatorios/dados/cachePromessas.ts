// Cache de promessas com TTL, sem React, sem `lib/api` e sem `hooks/useApi`, para o Node
// carregar o arquivo nos scripts de verificação (Property 14).
//
// Regras (Requisitos 5.9, 5.19, 5.20 e 5.21):
//   - entrada pendente nunca expira: a contagem do TTL só começa na resolução;
//   - entrada resolvida com idade menor que `ttlMs` é reaproveitada; com idade igual ou maior,
//     é descartada e refeita na chamada seguinte de `obter`;
//   - entrada rejeitada sai do cache na hora, sem esperar o TTL;
//   - a expiração é preguiçosa (verificada em `obter`): não há `setTimeout` nem `setInterval`,
//     então nada precisa ser limpo na desmontagem.

/** Tempo de validade de uma entrada resolvida: 5 minutos. */
export const TTL_CACHE_MS = 5 * 60 * 1000

/** `resolvidaEm` é `null` enquanto a promessa está pendente. */
type Entrada = { promessa: Promise<unknown>; resolvidaEm: number | null }

export type CachePromessas = {
  /**
   * Devolve a promessa da chave. Se há entrada pendente ou resolvida dentro do TTL, reaproveita;
   * senão executa `buscar` e guarda a nova promessa como pendente.
   */
  obter<T>(chave: string, buscar: () => Promise<T>): Promise<T>
}

/** Fábrica com relógio injetável, para o cache ser verificado sem React nem rede. */
export function criarCachePromessas(
  agora: () => number = Date.now,
  ttlMs: number = TTL_CACHE_MS,
): CachePromessas {
  const mapa = new Map<string, Entrada>()

  return {
    obter<T>(chave: string, buscar: () => Promise<T>): Promise<T> {
      const existente = mapa.get(chave)
      if (existente) {
        if (existente.resolvidaEm === null || agora() - existente.resolvidaEm < ttlMs) {
          return existente.promessa as Promise<T>
        }
        // Resolvida há `ttlMs` ou mais: expira e a requisição é refeita (Req 5.19).
        mapa.delete(chave)
      }

      let promessa: Promise<T>
      try {
        promessa = buscar()
      } catch (erro) {
        // `buscar` que lança de forma síncrona vira rejeição e não deixa entrada no cache.
        return Promise.reject(erro)
      }

      const entrada: Entrada = { promessa, resolvidaEm: null }
      // A comparação com `mapa.get(chave) === entrada` impede que o retorno de uma promessa
      // antiga marque ou apague uma entrada mais nova da mesma chave.
      promessa.then(
        () => {
          if (mapa.get(chave) === entrada) entrada.resolvidaEm = agora()
        },
        () => {
          // Rejeitada sai na hora (Req 5.20).
          if (mapa.get(chave) === entrada) mapa.delete(chave)
        },
      )
      mapa.set(chave, entrada)
      return promessa
    },
  }
}
