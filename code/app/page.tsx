'use client'

import { useEffect } from 'react'
import { useRouter } from 'next/navigation'

export default function Home() {
  const router = useRouter()

  useEffect(() => {
    const token = localStorage.getItem('authToken')
    
    if (token) {
      // User is logged in, redirect to diet form
      router.push('/diet-form')
    } else {
      // User not logged in, redirect to auth
      router.push('/auth')
    }
  }, [router])

  return <div>Redirecting...</div>
}