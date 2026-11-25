import type { Metadata } from 'next'
import { Archivo, IBM_Plex_Sans, Inter } from 'next/font/google'
import './globals.css'
import { Providers } from './providers'

const fontArchivo = Archivo({
  subsets: ['latin'],
  variable: '--font-archivo',
})

const fontPlex = IBM_Plex_Sans({
  weight: ['400', '500', '600', '700'],
  subsets: ['latin'],
  variable: '--font-plex',
})

const fontInter = Inter({
  subsets: ['latin'],
  variable: '--font-inter',
})

export const metadata: Metadata = {
  title: 'Painel Execução Orçamentária',
  description: 'Streamline design implementation planning with an intuitive interface that helps teams organize and execute Figma designs efficiently.',
  robots: { index: false }
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-BR" className={`${fontArchivo.variable} ${fontPlex.variable} ${fontInter.variable}`}>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  )
}
