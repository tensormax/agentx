'use client'

import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { useRouter } from 'next/navigation'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  Activity, AlignLeft, ArrowUp, Bookmark, Check, ChevronDown, ChevronLeft,
  Copy, FileSearch, FileText, LayoutGrid, LogOut, Menu, MessageSquareText, Paperclip,
  Plus, Scale, ShieldCheck, Sparkles, X,
} from 'lucide-react'
import { getCurrentUser, getInitials, logOut, type StoredUser } from '@/lib/auth'

type Conversation = {
  id: string
  title: string
  matter_id: string | null
  created_at: string
  updated_at: string
}

type ChatMessage = {
  id: string
  conversation_id: string
  role: 'user' | 'assistant'
  content: string
  attachments: Record<string, unknown>
  agent_trace: { output_data?: Record<string, unknown> }
  created_at: string
}

type DocumentInfo = {
  filename?: string
  page_count?: number
  char_count?: number
}

type TaskResponse = {
  task_id: string
  status: string
  conversation_id?: string | null
  output_data?: Record<string, unknown> | null
  document?: DocumentInfo | null
}

type StagedAttachment = {
  file: File
  filename: string
  status: 'selected' | 'extracting' | 'extracted'
  pageCount?: number
  charCount?: number
}

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || ''

async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, options)
  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try {
      const body = await response.json()
      detail = body.detail || body.error || detail
    } catch { /* keep the status fallback */ }
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  return response.json() as Promise<T>
}

async function apiJson<T>(path: string, options: RequestInit = {}): Promise<T> {
  return apiFetch<T>(path, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
  })
}

const prompts = [
  {
    icon: FileSearch,
    title: 'Legal Research',
    text: 'Explore statutes, precedents, and legal principles.',
    sample: 'Research the applicable law and leading cases on fiduciary duties in conflicted transactions.',
  },
  {
    icon: FileText,
    title: 'Document Analysis',
    text: 'Analyze contracts, judgments, and documents.',
    sample: 'Analyze this document for key terms, risks, and missing protections.',
  },
  {
    icon: AlignLeft,
    title: 'Case Summary',
    text: 'Extract key arguments, facts, issues, and rulings.',
    sample: 'Summarize the key facts, issues, arguments, and ruling in this case.',
  },
  {
    icon: MessageSquareText,
    title: 'Ask a Legal Question',
    text: 'Get structured answers grounded in legal sources.',
    sample: 'What fiduciary duties do directors owe in a conflicted transaction?',
  },
]

function IconButton({ label, children, onClick, className = '' }: { label: string; children: React.ReactNode; onClick?: () => void; className?: string }) {
  return <button type="button" title={label} aria-label={label} onClick={onClick} className={`icon-button ${className}`}>{children}</button>
}

function isHistoryUnavailable(error: unknown) {
  return error instanceof Error && /chat history is not configured/i.test(error.message)
}

export function Workspace() {
  const router = useRouter()
  const [user, setUser] = useState<StoredUser | null>(null)
  const [showUserMenu, setShowUserMenu] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [message, setMessage] = useState('')
  const [attachment, setAttachment] = useState<StagedAttachment | null>(null)
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [copied, setCopied] = useState(false)
  const [historyAvailable, setHistoryAvailable] = useState<boolean | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const promptInput = useRef<HTMLTextAreaElement>(null)
  const inFlight = useRef(false)
  const userMenuRef = useRef<HTMLDivElement>(null)
  const localConversationId = useRef(`local-${Date.now()}`)

  useEffect(() => {
    setUser(getCurrentUser())
  }, [])

  useEffect(() => {
    if (!showUserMenu) return
    const handlePointerDown = (event: MouseEvent) => {
      if (!userMenuRef.current?.contains(event.target as Node)) {
        setShowUserMenu(false)
      }
    }
    document.addEventListener('mousedown', handlePointerDown)
    return () => document.removeEventListener('mousedown', handlePointerDown)
  }, [showUserMenu])

  const initials = getInitials(user?.name || 'User')
  const displayName = user?.name || 'User'
  const displayEmail = user?.email || ''

  const handleLogout = () => {
    logOut()
    router.replace('/login')
  }

  const loadMessages = useCallback(async (conversationId: string) => {
    try {
      const rows = await apiFetch<ChatMessage[]>(`/conversations/${conversationId}/messages`)
      setMessages(rows)
      setHistoryAvailable(true)
    } catch (err) {
      if (isHistoryUnavailable(err)) {
        setHistoryAvailable(false)
        return
      }
      setMessages([])
    }
  }, [])

  const refreshConversations = useCallback(async () => {
    try {
      setConversations(await apiFetch<Conversation[]>('/conversations'))
      setHistoryAvailable(true)
    } catch (err) {
      if (isHistoryUnavailable(err)) {
        setHistoryAvailable(false)
      }
      // History may be disabled; the rest of the workspace still works.
    }
  }, [])

  useEffect(() => {
    const stored = window.localStorage.getItem('agentx.activeConversationId')
    void refreshConversations().then(() => {
      if (stored) {
        setActiveConversationId(stored)
        void loadMessages(stored)
      }
    })
  }, [loadMessages, refreshConversations])

  useEffect(() => {
    if (activeConversationId) window.localStorage.setItem('agentx.activeConversationId', activeConversationId)
    else window.localStorage.removeItem('agentx.activeConversationId')
  }, [activeConversationId])

  const resetConversation = () => {
    setActiveConversationId(null)
    setMessages([])
    setMessage('')
    setAttachment(null)
    setError('')
    setSaved(false)
    setCopied(false)
    localConversationId.current = `local-${Date.now()}`
    requestAnimationFrame(() => promptInput.current?.focus())
  }

  const ensureConversation = useCallback(async (): Promise<string | null> => {
    if (historyAvailable === false) return null
    if (activeConversationId) return activeConversationId
    try {
      const created = await apiJson<Conversation>('/conversations', {
        method: 'POST',
        body: JSON.stringify({}),
      })
      setHistoryAvailable(true)
      setConversations(previous => [created, ...previous.filter(item => item.id !== created.id)])
      setActiveConversationId(created.id)
      setMessages([])
      return created.id
    } catch (err) {
      if (isHistoryUnavailable(err)) {
        setHistoryAvailable(false)
        return null
      }
      throw err
    }
  }, [activeConversationId, historyAvailable])

  const waitForTask = async (taskId: string) => {
    for (let attempt = 0; attempt < 300; attempt += 1) {
      const result = await apiFetch<TaskResponse>(`/tasks/${taskId}`)
      if (result.status === 'complete' || result.status === 'failed') return result
      await new Promise(resolve => window.setTimeout(resolve, 200))
    }
    throw new Error('The workflow took too long to finish.')
  }

  const stagePdf = (file: File) => {
    if (file.type !== 'application/pdf' && !file.name.toLowerCase().endsWith('.pdf')) {
      setError('Only PDF files can be attached.')
      return
    }
    setError('')
    setAttachment({ file, filename: file.name, status: 'selected' })
  }

  const submit = async (event?: FormEvent, prompt?: string, includeAttachment = true) => {
    event?.preventDefault()
    const text = (prompt ?? message).trim()
    const staged = includeAttachment ? attachment : null
    if ((!text && !staged) || inFlight.current) return
    inFlight.current = true
    setSending(true)
    setError('')
    const previousMessage = message
    setMessage('')
    const localConversation = activeConversationId || localConversationId.current
    const userMessage: ChatMessage = {
      id: `local-user-${Date.now()}`,
      conversation_id: localConversation,
      role: 'user',
      content: text || (staged ? `Analyze the attached document: ${staged.filename}` : ''),
      attachments: staged ? { filename: staged.filename } : {},
      agent_trace: {},
      created_at: new Date().toISOString(),
    }
    const historyWasAvailable = historyAvailable !== false
    try {
      const conversationId = await ensureConversation()
      const useServerHistory = historyAvailable !== false && conversationId !== null

      if (!useServerHistory) {
        setMessages(previous => [...previous, userMessage])
      }

      let submitted: TaskResponse
      if (staged) {
        setAttachment(current => current?.file === staged.file ? { ...current, status: 'extracting' } : current)
        const form = new FormData()
        form.append('file', staged.file)
        if (text) form.append('query', text)
        if (useServerHistory && conversationId) form.append('conversation_id', conversationId)
        submitted = await apiFetch<TaskResponse>('/tasks/upload', {
          method: 'POST',
          body: form,
        })
        setAttachment(current => current?.file === staged.file ? {
          ...current,
          status: 'extracted',
          filename: submitted.document?.filename || current.filename,
          pageCount: submitted.document?.page_count ?? current.pageCount,
          charCount: submitted.document?.char_count ?? current.charCount,
        } : current)
      } else {
        const payload: Record<string, unknown> = {
          input_data: { query: text },
        }
        if (useServerHistory && conversationId) payload.conversation_id = conversationId
        submitted = await apiJson<TaskResponse>('/tasks', {
          method: 'POST',
          body: JSON.stringify(payload),
        })
      }

      if (useServerHistory && conversationId) {
        await loadMessages(conversationId)
      }

      const result = await waitForTask(submitted.task_id)

      if (useServerHistory && conversationId) {
        await loadMessages(conversationId)
        await refreshConversations()
      } else {
        const output = (result.output_data || {}) as Record<string, unknown>
        const finalAnswer = typeof output.final_answer === 'string'
          ? output.final_answer
          : result.status === 'failed'
            ? 'The workflow failed. Please try again.'
            : 'No answer was returned.'
        const assistantMessage: ChatMessage = {
          id: `local-assistant-${Date.now()}`,
          conversation_id: localConversation,
          role: 'assistant',
          content: finalAnswer,
          attachments: {},
          agent_trace: { output_data: output },
          created_at: new Date().toISOString(),
        }
        setMessages(previous => [...previous, assistantMessage])
      }
      setAttachment(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not submit the request.')
      setMessage(previousMessage)
      if (historyAvailable === false && !historyWasAvailable) {
        setMessages(previous => previous.filter(item => item.id !== userMessage.id))
      }
      setAttachment(current => current?.status === 'extracting' ? { ...current, status: 'selected' } : current)
    } finally {
      inFlight.current = false
      setSending(false)
    }
  }

  const applySample = (sample: string) => {
    setMessage(sample)
    promptInput.current?.focus()
  }

  return (
    <div className="app-shell">
      {sidebarOpen && <aside className="sidebar">
        <div className="brand-row"><div className="brand-mark"><Scale size={19} strokeWidth={1.7} /></div><span className="brand-name">agent<span>x</span></span><IconButton label="Collapse sidebar" className="sidebar-collapse" onClick={() => setSidebarOpen(false)}><ChevronLeft size={16} /></IconButton></div>
        <div className="side-label">WORKSPACE</div>
        <nav className="primary-nav" aria-label="Main navigation">
          <button type="button" className="nav-item active"><LayoutGrid size={16} strokeWidth={1.8} /><span>AI Workspace</span></button>
        </nav>
        <div className="side-section"><div className="side-section-heading"><span>RECENT</span><button type="button" aria-label="New conversation" onClick={resetConversation}><Plus size={15} /></button></div>
          {conversations.map(conversation => <button className={`recent-item ${activeConversationId === conversation.id ? 'selected' : ''}`} key={conversation.id} type="button" onClick={async () => { setActiveConversationId(conversation.id); await loadMessages(conversation.id) }}><MessageSquareText size={14} /><span>{conversation.title}</span></button>)}
          {conversations.length === 0 && <button className="recent-item" type="button" onClick={resetConversation}><MessageSquareText size={14} /><span>No conversations yet</span></button>}
        </div>
        <div className="profile-row">
          <div className="avatar" title={displayName}>{initials}</div>
          <div className="profile-info">
            <strong>{displayName}</strong>
            {displayEmail && <small>{displayEmail}</small>}
          </div>
          <button type="button" className="sidebar-logout" aria-label="Log out" title="Log out" onClick={handleLogout}>
            <LogOut size={15} />
          </button>
        </div>
      </aside>}

      <main className="main-panel">
        <header className="topbar">
          <div className="topbar-left">{!sidebarOpen && <IconButton label="Expand sidebar" onClick={() => setSidebarOpen(true)}><Menu size={17} /></IconButton>}<div className="breadcrumb"><strong>AI Workspace</strong></div></div>
          <div className="topbar-actions">
            <span className="secure-label"><ShieldCheck size={13} /> PRIVILEGED & CONFIDENTIAL</span>
            <span className="topbar-divider" />
            <div className="user-menu-wrap" ref={userMenuRef}>
              <button
                type="button"
                className="top-avatar user-avatar-button"
                aria-label="Open user menu"
                aria-haspopup="menu"
                aria-expanded={showUserMenu}
                onClick={() => setShowUserMenu(value => !value)}
                title={displayName}
              >
                {initials}
              </button>
              {showUserMenu && (
                <div className="user-menu" role="menu">
                  <div className="user-menu-header">
                    <strong>{displayName}</strong>
                    {displayEmail && <small>{displayEmail}</small>}
                  </div>
                  <button type="button" className="user-menu-item" role="menuitem" onClick={handleLogout}>
                    <LogOut size={14} />
                    <span>Log out</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <section className="workspace-view">
          <div className="workspace-heading"><div><div className="eyebrow"><span className="live-dot" /> AGENTX WORKSPACE</div><h1>AI Workspace</h1><p>Your intelligent legal research companion.</p></div><div className="heading-actions"><button type="button" className="model-select"><Sparkles size={14} /> AgentX Legal <ChevronDown size={13} /></button><button type="button" className="button-primary" onClick={resetConversation}><Plus size={15} /> New conversation</button></div></div>
          <div className={`conversation-area ${messages.length ? 'has-conversation' : ''}`}>
            {error && <p className="answer-intro" style={{ color: '#b42318' }}>{error}</p>}
            {messages.length === 0 ? <div className="welcome-block"><div className="welcome-icon"><Scale size={23} strokeWidth={1.6} /></div><h2>Good morning. What are we<br className="desktop-break" /> working on?</h2><p>Research case law, analyze legal documents, and explore complex<br className="desktop-break" /> questions — with sources at every step.</p>
              <div className="prompt-grid">{prompts.map(({ icon: Icon, title, text, sample }) => <button type="button" className="prompt-card" key={title} onClick={() => applySample(sample)}><span className="prompt-icon"><Icon size={17} strokeWidth={1.7} /></span><span className="prompt-copy"><strong>{title}</strong><small>{text}</small></span><ArrowUp size={14} className="prompt-arrow" /></button>)}</div>
            </div> : <div className="chat-thread">
              {messages.map(item => item.role === 'user' ? (
                <div className="user-message" key={item.id}>
                  <div className="top-avatar" title={displayName}>{initials}</div>
                  <div>
                    <span className="message-label">YOU</span>
                    <p>{item.content}</p>
                    {Object.keys(item.attachments || {}).length > 0 && <small className="case-meta">Attachment: {String((item.attachments as Record<string, unknown>).filename || 'document')}</small>}
                  </div>
                </div>
              ) : (
                <div className="assistant-message" key={item.id}>
                  <div className="assistant-avatar"><Scale size={16} /></div>
                  <div className="answer-body">
                    <div className="answer-title-row">
                      <div>
                        <span className="message-label">AGENTX <span className="answer-status">· WORKFLOW RESPONSE</span></span>
                        <h3>AgentX analysis</h3>
                      </div>
                      <button className={`save-action ${saved ? 'saved' : ''}`} type="button" onClick={() => setSaved(!saved)}><Bookmark size={14} /> {saved ? 'Saved' : 'Save'}</button>
                    </div>
                    <div className="markdown-body answer-intro">
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        components={{
                          table: ({ node: _node, children, ...props }) => (
                            <div className="markdown-table-wrap"><table {...props}>{children}</table></div>
                          ),
                        }}
                      >
                        {item.content}
                      </ReactMarkdown>
                    </div>
                    <div className="source-heading"><span>AGENT HAND-OFFS</span><span>{Object.keys(item.agent_trace?.output_data || {}).filter(agent => agent !== 'final_answer').length} STEPS</span></div>
                    {Object.keys(item.agent_trace?.output_data || {}).filter(agent => agent !== 'final_answer').map(agent => <div className="inline-source" key={agent}><div className="source-mark"><Sparkles size={15} /></div><div><strong>{agent.replace(/_/g, ' ')}</strong><small>Completed in this workflow</small></div><Check size={14} /></div>)}
                    <div className="answer-actions">
                      <button type="button" onClick={() => { navigator.clipboard?.writeText(item.content); setCopied(true); window.setTimeout(() => setCopied(false), 1600) }}><Copy size={13} /> {copied ? 'Copied' : 'Copy'}</button>
                      <button type="button" disabled={sending} onClick={() => { const lastPrompt = messages.filter(message => message.role === 'user').slice(-1)[0]?.content; if (lastPrompt) void submit(undefined, lastPrompt, false) }}><Activity size={13} /> Regenerate</button>
                    </div>
                  </div>
                </div>
              ))}
            </div>}
            {sending && <div className="assistant-message loading-message"><div className="assistant-avatar"><Scale size={16} /></div><div className="answer-body"><p className="answer-intro">Running the multi-agent workflow…</p></div></div>}
            <form className="composer" onSubmit={submit}>
              {attachment && <div className="attachment-chip" role="status">
                <span className="attachment-icon"><FileText size={14} /></span>
                <span className="attachment-copy">
                  <strong title={attachment.filename}>{attachment.filename}</strong>
                  <small>
                    {attachment.status === 'extracted'
                      ? [
                          attachment.pageCount ? `${attachment.pageCount} pages` : null,
                          attachment.charCount ? `${attachment.charCount} chars` : null,
                        ].filter(Boolean).join(' · ') || 'Extracted'
                      : attachment.status === 'extracting'
                        ? 'Extracting text…'
                        : 'PDF selected'}
                  </small>
                </span>
                <button type="button" aria-label={`Remove ${attachment.filename}`} onClick={() => setAttachment(null)} disabled={sending}><X size={14} /></button>
              </div>}
              <textarea ref={promptInput} aria-label="Ask AgentX" rows={2} value={message} onChange={e => setMessage(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing && e.keyCode !== 229) { e.preventDefault(); void submit() } }} disabled={sending} placeholder="Ask AgentX anything about your legal research..." />
              <div className="composer-footer">
                <div className="composer-left">
                  <button type="button" className="attach-button" onClick={() => fileInput.current?.click()} disabled={sending}><Paperclip size={15} /><span>Attach</span></button>
                  <span className="composer-hint">Shift + Enter for a new line</span>
                </div>
                <button type="submit" className="send-button" disabled={sending || (!message.trim() && !attachment)} aria-label="Send message"><ArrowUp size={17} /></button>
              </div>
            </form>
            <p className="disclaimer"><ShieldCheck size={12} /> AI-generated responses are for informational purposes and should be independently verified.</p>
          </div>
        </section>

        <input ref={fileInput} type="file" accept=".pdf,application/pdf" className="sr-only" disabled={sending} onChange={e => { const file = e.target.files?.[0]; e.target.value = ''; if (file) stagePdf(file) }} />
      </main>
    </div>
  )
}
