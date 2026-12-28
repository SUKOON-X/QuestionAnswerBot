import { useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent, ReactNode } from 'react'
import './App.css'

type Message = { role: 'user' | 'assistant'; content: string }
type Chat = { id: string; messages: Message[]; title: string }

const icons: Record<string, ReactNode> = {
  logo: <><path d="M12 2.5 20 7v10l-8 4.5L4 17V7z"/><path d="m8 9 4-2.3L16 9v5l-4 2.3L8 14z"/></>,
  plus: <path d="M12 5v14M5 12h14"/>,
  chat: <path d="M20 11a8 8 0 0 1-8 8H5l1.5-4A8 8 0 1 1 20 11Z"/>,
  send: <><path d="M12 19V5"/><path d="m6 11 6-6 6 6"/></>,
  menu: <><path d="M4 7h16M4 12h16M4 17h16"/></>,
  spark: <><path d="m12 2 2.4 7.6L22 12l-7.6 2.4L12 22l-2.4-7.6L2 12l7.6-2.4z"/></>,
}

function Icon({ name, size = 20 }: { name: string; size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{icons[name]}</svg>
}

const examples = [
  'Explain how photosynthesis works',
  'Help me plan a productive week',
  'What causes the northern lights?',
]

function App() {
  const [chats, setChats] = useState<Chat[]>([])
  const [active, setActive] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [sidebar, setSidebar] = useState(false)
  const bottom = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const current = chats.find(chat => chat.id === active)
  const messages = current?.messages ?? []

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [chats, pending, error])

  function newChat() {
    setActive(null)
    setDraft('')
    setError('')
    setSidebar(false)
    input.current?.focus()
  }

  async function send(text: string) {
    const content = text.trim()
    if (!content || pending) return
    const id = active ?? crypto.randomUUID()
    const next: Message[] = [...messages, { role: 'user', content }]
    setChats(previous => active
      ? previous.map(chat => chat.id === id ? { ...chat, messages: next } : chat)
      : [{ id, title: content.slice(0, 38), messages: next }, ...previous])
    setActive(id)
    setDraft('')
    setError('')
    setPending(true)
    try {
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: next.slice(-40) }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Unable to get an answer.')
      if (typeof data.answer !== 'string') throw new Error('Unexpected response from the server.')
      setChats(previous => previous.map(chat => chat.id === id
        ? { ...chat, messages: [...next, { role: 'assistant', content: data.answer }] } : chat))
    } catch (err) {
      setError(err instanceof Error && err.message !== 'Failed to fetch'
        ? err.message : 'Cannot reach the server. Check that the backend is running.')
    } finally {
      setPending(false)
      input.current?.focus()
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    void send(draft)
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      void send(draft)
    }
  }

  return <div className="app-shell">
    {sidebar && <button className="scrim" aria-label="Close sidebar" onClick={() => setSidebar(false)} />}
    <aside className={sidebar ? 'sidebar open' : 'sidebar'}>
      <div className="brand"><span className="brand-icon"><Icon name="logo" size={25}/></span><span>Question Bot</span></div>
      <button className="new-chat" onClick={newChat} disabled={pending}><Icon name="plus" size={18}/> New chat</button>
      <div className="history-label">Chat history</div>
      <nav className="history" aria-label="Chat history">
        {chats.length === 0 && <p className="empty-history">Your chats will appear here.</p>}
        {chats.map(chat => <button key={chat.id} disabled={pending} className={active === chat.id ? 'history-item selected' : 'history-item'} onClick={() => { setActive(chat.id); setError(''); setDraft(''); setSidebar(false) }}>
          <Icon name="chat" size={17}/><span>{chat.title}</span>
        </button>)}
      </nav>
      <div className="sidebar-foot"><span className="status-dot"/> Text workspace</div>
    </aside>
    <main className="main">
      <header className="topbar">
        <button className="menu-button" aria-label="Open sidebar" onClick={() => setSidebar(true)}><Icon name="menu"/></button>
        <span>General assistant</span>
        <span className="mode-tag"><span className="status-dot"/> Text only</span>
      </header>
      <div className="conversation">
        {messages.length === 0 ? <section className="welcome">
          <div className="welcome-icon"><Icon name="spark" size={30}/></div>
          <h1>What can I help with?</h1>
          <p>Ask a question and get a clear, text-based answer.</p>
          <div className="suggestions">{examples.map(example => <button key={example} onClick={() => void send(example)}><Icon name="chat" size={17}/>{example}</button>)}</div>
        </section> : <div className="messages" aria-live="polite">
          {messages.map((message, index) => <article key={index} className={`message ${message.role}`}>
            <div className="avatar">{message.role === 'assistant' ? <Icon name="spark" size={18}/> : 'U'}</div>
            <div className="message-body"><div className="speaker">{message.role === 'assistant' ? 'Question Bot' : 'You'}</div><div className="message-text">{message.content}</div></div>
          </article>)}
          {pending && <div className="pending">Generating answer…</div>}
          {error && <div className="error" role="alert">{error}</div>}
          <div ref={bottom}/>
        </div>}
      </div>
      <div className="composer-area">
        <form className="composer" onSubmit={submit}>
          <textarea ref={input} value={draft} onChange={event => setDraft(event.target.value)} onKeyDown={onKeyDown} placeholder="Ask a question" aria-label="Your question" rows={2} maxLength={12000} disabled={pending}/>
          <button type="submit" className="send" disabled={!draft.trim() || pending} aria-label="Send question"><Icon name="send" size={21}/></button>
        </form>
        <p className="disclaimer">Answers may be inaccurate. Check important information.</p>
      </div>
    </main>
  </div>
}

export default App
