'use client'

import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { cn } from '@/lib/ui'

export type ToastVariant = 'success' | 'error' | 'info'

export type ToastOptions = {
  message: string
  variant?: ToastVariant
}

type ToastItem = ToastOptions & {
  id: number
  variant: ToastVariant
}

type ToastContextValue = {
  toast: (options: ToastOptions) => void
  success: (message: string) => void
  error: (message: string) => void
  info: (message: string) => void
  dismiss: (id: number) => void
}

const ToastContext = createContext<ToastContextValue | null>(null)

const toastStyles: Record<ToastVariant, { container: string; icon: string; label: string }> = {
  success: { container: 'border-emerald-200 bg-emerald-50 text-emerald-950', icon: 'bg-emerald-600', label: 'Sucesso' },
  error: { container: 'border-red-200 bg-red-50 text-red-950', icon: 'bg-red-600', label: 'Erro' },
  info: { container: 'border-blue-200 bg-blue-50 text-blue-950', icon: 'bg-brand', label: 'Informação' },
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([])

  const dismiss = useCallback((id: number) => {
    setToasts((current) => current.filter((toast) => toast.id !== id))
  }, [])

  const toast = useCallback(({ message, variant = 'info' }: ToastOptions) => {
    setToasts((current) => [...current, { id: Date.now() + Math.random(), message, variant }])
  }, [])

  useEffect(() => {
    const timers = toasts.map(({ id }) => window.setTimeout(() => dismiss(id), 5_000))
    return () => timers.forEach(window.clearTimeout)
  }, [toasts, dismiss])

  const value = useMemo<ToastContextValue>(() => ({
    toast,
    dismiss,
    success: (message) => toast({ message, variant: 'success' }),
    error: (message) => toast({ message, variant: 'error' }),
    info: (message) => toast({ message, variant: 'info' }),
  }), [dismiss, toast])

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="pointer-events-none fixed bottom-5 right-5 z-50 flex w-[min(24rem,calc(100vw-2.5rem))] flex-col gap-3" aria-live="polite" aria-atomic="true">
        {toasts.map((item) => {
          const style = toastStyles[item.variant]
          return (
            <div key={item.id} role="status" className={cn('pointer-events-auto flex items-start gap-3 rounded-xl border p-4 shadow-lg', style.container)}>
              <span className={cn('mt-1.5 size-2 shrink-0 rounded-full', style.icon)} aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <p className="text-xs font-bold uppercase tracking-wide">{style.label}</p>
                <p className="mt-0.5 text-sm leading-5">{item.message}</p>
              </div>
              <button type="button" onClick={() => dismiss(item.id)} className="-mr-1 -mt-1 rounded p-1 text-current/60 hover:bg-black/5 hover:text-current" aria-label="Fechar notificação">
                <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" /></svg>
              </button>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast(): ToastContextValue {
  const context = useContext(ToastContext)
  if (!context) throw new Error('useToast deve ser usado dentro de ToastProvider.')
  return context
}
