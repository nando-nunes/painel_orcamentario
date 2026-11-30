'use client'

import { Component, type ErrorInfo, type ReactNode } from 'react'
import { CartaoBloco } from './CartaoBloco'

type BlocoBoundaryProps = {
  titulo: string
  /** Quando muda, o boundary tenta renderizar os filhos de novo (por exemplo, ao editar o bloco na pré-visualização). */
  resetKey?: string | number
  children: ReactNode
}

type BlocoBoundaryState = {
  erro: Error | null
}

const MENSAGEM_FALHA = 'Ocorreu uma falha ao exibir este bloco. Os demais blocos do relatório não foram afetados.'

/**
 * Isola a exceção de renderização de um bloco (Requisito 7.4): o fallback aparece só no cartão desse bloco
 * e os irmãos, que ficam em outros `BlocoBoundary`, continuam exibidos. O erro de dados (Requisito 7.1 a 7.3)
 * é tratado pelo próprio bloco. Cada bloco da lista deve ter o seu `BlocoBoundary`.
 */
export class BlocoBoundary extends Component<BlocoBoundaryProps, BlocoBoundaryState> {
  state: BlocoBoundaryState = { erro: null }

  static getDerivedStateFromError(erro: unknown): BlocoBoundaryState {
    return { erro: erro instanceof Error ? erro : new Error(String(erro)) }
  }

  componentDidCatch(erro: Error, info: ErrorInfo) {
    console.error(`Falha ao renderizar o bloco "${this.props.titulo}":`, erro, info)
  }

  componentDidUpdate(anterior: BlocoBoundaryProps) {
    if (this.state.erro && anterior.resetKey !== this.props.resetKey) this.setState({ erro: null })
  }

  render() {
    if (this.state.erro) {
      // Mensagem fixa: o texto da exceção interna não é exibido ao usuário.
      return <CartaoBloco titulo={this.props.titulo} carregando={false} erro={new Error(MENSAGEM_FALHA)} />
    }
    return this.props.children
  }
}
