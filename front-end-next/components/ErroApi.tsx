import { ApiError } from '@/lib/api'

type ErroApiProps = {
  erro: unknown
  className?: string
}

/** Mostra o título e o detalhe de um erro da API (problema RFC 9457). */
export function ErroApi({ erro, className }: ErroApiProps) {
  const titulo = erro instanceof ApiError ? erro.title : 'Não foi possível carregar os dados'
  const detalhe = erro instanceof ApiError ? erro.detail : erro instanceof Error ? erro.message : null

  return (
    <div role="alert" className={className ?? 'rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800'}>
      <p className="font-semibold">{titulo}</p>
      {detalhe && <p className="mt-1">{detalhe}</p>}
    </div>
  )
}
