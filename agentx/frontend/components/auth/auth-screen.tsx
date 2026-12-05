'use client'

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useEffect, useState, type FormEvent } from 'react'
import { ArrowRight, Scale, ShieldCheck } from 'lucide-react'
import { getCurrentUser, logIn, signUp } from '@/lib/auth'

type AuthMode = 'login' | 'signup'

export function AuthScreen({ mode }: { mode: AuthMode }) {
  const router = useRouter()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (getCurrentUser()) router.replace('/')
  }, [router])

  const isSignup = mode === 'signup'

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError('')
    setSubmitting(true)

    try {
      if (isSignup) {
        signUp({ name, email, password })
      } else {
        logIn({ email, password })
      }
      router.replace('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong. Please try again.')
      setSubmitting(false)
    }
  }

  return (
    <div className="auth-shell">
      <div className="auth-card">
        <div className="auth-brand">
          <div className="brand-mark">
            <Scale size={20} strokeWidth={1.7} />
          </div>
          <span className="brand-name">
            agent<span>x</span>
          </span>
        </div>

        <div className="auth-copy">
          <p className="eyebrow">
            <span className="live-dot" /> SECURE LEGAL WORKSPACE
          </p>
          <h1>{isSignup ? 'Create your account' : 'Welcome back'}</h1>
          <p>
            {isSignup
              ? 'Create an account to access your AgentX dashboard and start working with your legal AI workspace.'
              : 'Sign in to continue to your AgentX dashboard.'}
          </p>
        </div>

        <form className="auth-form" onSubmit={handleSubmit}>
          {isSignup && (
            <label className="auth-field">
              <span>Full name</span>
              <input
                type="text"
                autoComplete="name"
                value={name}
                onChange={event => setName(event.target.value)}
                placeholder="Jane Doe"
                required
              />
            </label>
          )}

          <label className="auth-field">
            <span>Email address</span>
            <input
              type="email"
              autoComplete="email"
              value={email}
              onChange={event => setEmail(event.target.value)}
              placeholder="you@example.com"
              required
            />
          </label>

          <label className="auth-field">
            <span>Password</span>
            <input
              type="password"
              autoComplete={isSignup ? 'new-password' : 'current-password'}
              value={password}
              onChange={event => setPassword(event.target.value)}
              placeholder={isSignup ? 'At least 8 characters' : 'Enter your password'}
              required
              minLength={8}
            />
          </label>

          {error && <p className="auth-error" role="alert">{error}</p>}

          <button type="submit" className="button-primary auth-submit" disabled={submitting}>
            {submitting ? 'Please wait...' : isSignup ? 'Create account' : 'Log in'}
            <ArrowRight size={15} />
          </button>
        </form>

        <p className="auth-switch">
          {isSignup ? (
            <>
              Already have an account? <Link href="/login">Log in</Link>
            </>
          ) : (
            <>
              Don&apos;t have an account? <Link href="/signup">Create one</Link>
            </>
          )}
        </p>

        <p className="auth-note">
          <ShieldCheck size={12} />
          Demo account stored locally on this device.
        </p>
      </div>
    </div>
  )
}
