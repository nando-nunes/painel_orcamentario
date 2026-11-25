'use client'

import { Component, type ErrorInfo, type ReactNode } from 'react'
import { EmptyState } from '@/lib/atoms'

type ErrorBoundaryProps = {
  children: ReactNode
}

type ErrorBoundaryState = {
  hasError: boolean
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false }

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true }
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('Erro não tratado na aplicação:', error, errorInfo)
  }

  render() {
    if (this.state.hasError) {
      return (
        <main className="flex min-h-screen items-center justify-center p-6">
          <EmptyState
            title="Não foi possível carregar esta página"
            description="Ocorreu um erro inesperado. Recarregue a página para tentar novamente."
            actionLabel="Recarregar"
            onAction={() => window.location.reload()}
            className="w-full max-w-2xl rounded-2xl bg-white shadow-sm ring-1 ring-slate-200"
          />
        </main>
      )
    }

    return this.props.children
  }
}
