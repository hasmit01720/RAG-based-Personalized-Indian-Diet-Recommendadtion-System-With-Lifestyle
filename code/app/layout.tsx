import type { Metadata } from 'next'
import { Geist, Geist_Mono } from 'next/font/google'
import { Analytics } from '@vercel/analytics/next'
import './globals.css'

const _geist = Geist({ subsets: ["latin"] });
const _geistMono = Geist_Mono({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: 'NutriWise - Personalized Indian Diet Plans',
  description: 'Get personalized Indian diet recommendations based on your lifestyle and health profile. Track nutrition, plan meals, and achieve your health goals with intelligent meal planning.',
  generator: 'v0.app',
  icons: {
    icon: '/icon.svg',
  },
  keywords: ['diet', 'nutrition', 'Indian food', 'health', 'meal planning', 'wellness'],
  viewport: 'width=device-width, initial-scale=1, maximum-scale=5',
}

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode
}>) {
  return (
    <html lang="en">
      <head>
        <meta name="theme-color" content="#d97706" />
      </head>
      <body className={`font-sans antialiased`}>
        {children}
        <Analytics />
      </body>
    </html>
  )
}
