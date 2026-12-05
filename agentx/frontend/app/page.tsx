'use client'

import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { Workspace } from '@/components/agentx/workspace'
import { getCurrentUser } from '@/lib/auth'

export default function Home() {
  const router = useRouter()
  const [ready, setReady] = useState(false)

  useEffect(() => {
    const user = getCurrentUser()
    if (!user) {
      router.replace('/login')
      return
    }
    setReady(true)
  }, [router])

  if (!ready) {
    return <div className="auth-loading" aria-label="Loading" />
  }

  return <Workspace />
}
