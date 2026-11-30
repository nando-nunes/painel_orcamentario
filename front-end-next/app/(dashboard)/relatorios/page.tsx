import { Suspense } from 'react'
import { Construtor, ConstrutorCarregando } from '@/features/relatorios/Construtor'
// O contêiner repete o padrão de largura/padding das demais telas do painel (max-w-[1440px]).
// `Construtor` usa `useSearchParams`; o <Suspense> permite o prerender estático da rota.
export default function Page() {
  return (
    <div className="mx-auto w-full max-w-[1440px] px-4 pb-10 pt-6 sm:px-6 lg:px-8">
      <Suspense fallback={<ConstrutorCarregando />}>
        <Construtor />
      </Suspense>
    </div>
  )
}
