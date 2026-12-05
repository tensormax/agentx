export type StoredUser = {
  name: string
  email: string
  password: string
  createdAt: string
}

const USERS_KEY = 'agentx.users'
const SESSION_KEY = 'agentx.currentUserEmail'

function canUseStorage() {
  return typeof window !== 'undefined' && typeof window.localStorage !== 'undefined'
}

function readUsers(): StoredUser[] {
  if (!canUseStorage()) return []
  try {
    const raw = window.localStorage.getItem(USERS_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? (parsed as StoredUser[]) : []
  } catch {
    return []
  }
}

function writeUsers(users: StoredUser[]) {
  if (!canUseStorage()) return
  window.localStorage.setItem(USERS_KEY, JSON.stringify(users))
}

function normalizeEmail(email: string) {
  return email.trim().toLowerCase()
}

export function getCurrentUser(): StoredUser | null {
  if (!canUseStorage()) return null
  const email = window.localStorage.getItem(SESSION_KEY)
  if (!email) return null
  const user = readUsers().find(item => normalizeEmail(item.email) === normalizeEmail(email))
  return user ?? null
}

export function signUp(input: { name: string; email: string; password: string }) {
  const name = input.name.trim().replace(/\s+/g, ' ')
  const email = normalizeEmail(input.email)
  const password = input.password

  if (name.length < 2) throw new Error('Please enter your full name.')
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new Error('Please enter a valid email address.')
  if (password.length < 8) throw new Error('Password must be at least 8 characters.')

  const users = readUsers()
  if (users.some(user => normalizeEmail(user.email) === email)) {
    throw new Error('An account with this email already exists. Please log in.')
  }

  const user: StoredUser = {
    name,
    email,
    password,
    createdAt: new Date().toISOString(),
  }
  users.push(user)
  writeUsers(users)
  window.localStorage.setItem(SESSION_KEY, email)
  return user
}

export function logIn(input: { email: string; password: string }) {
  const email = normalizeEmail(input.email)
  const password = input.password
  const user = readUsers().find(item => normalizeEmail(item.email) === email)

  if (!user || user.password !== password) {
    throw new Error('Incorrect email or password.')
  }

  window.localStorage.setItem(SESSION_KEY, email)
  return user
}

export function logOut() {
  if (!canUseStorage()) return
  window.localStorage.removeItem(SESSION_KEY)
}

export function getInitials(name: string) {
  const parts = name
    .trim()
    .split(/\s+/)
    .filter(Boolean)

  if (parts.length === 0) return 'U'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase()
}
