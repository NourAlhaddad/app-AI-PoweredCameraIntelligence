import { useEffect, useRef, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import './App.css'

const API = 'http://localhost:8000'

type User = { id: number; email: string; display_name: string }
type MediaItem = { id: number; kind: string; filename: string; caption?: string; analysis_status: string; created_at: string }
type Camera = { id: number; name: string; location: string; source_type: string; status: string }
type Dashboard = {
  stats: { cameras: number; online: number; images: number; videos: number; detections: number }
  events: Array<{ id: number; event_type: string; description: string; severity: string }>
  recent: MediaItem[]
}

const nav = [
  ['Overview', 'grid'], ['Live Cameras', 'video'], ['Devices', 'camera'],
  ['Image Library', 'image'], ['Video Library', 'film'], ['AI Assistant', 'spark'],
  ['Events', 'timeline'], ['Analytics', 'chart'], ['Privacy', 'shield'],
]

function Icon({ name }: { name: string }) {
  const icons: Record<string, string> = {
    grid: '▦', video: '◉', camera: '▣', image: '▧', film: '▶',
    spark: '✦', timeline: '≡', chart: '▥', shield: '◈', search: '⌕',
  }
  return <span className="icon">{icons[name] || '•'}</span>
}

function App() {
  const [token, setToken] = useState(localStorage.getItem('visionai_token') || '')
  const [user, setUser] = useState<User | null>(null)
  const [active, setActive] = useState('Overview')
  const [dashboard, setDashboard] = useState<Dashboard | null>(null)
  const [media, setMedia] = useState<MediaItem[]>([])
  const [cameras, setCameras] = useState<Camera[]>([])
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login')
  const [uploading, setUploading] = useState(false)
  const [query, setQuery] = useState('')
  const [chat, setChat] = useState<Array<{ role: 'user' | 'ai'; text: string }>>([
    { role: 'ai', text: 'Ask me about your images, videos, or connected cameras.' },
  ])
  const [message, setMessage] = useState('')
  const [cameraActive, setCameraActive] = useState(false)
  const videoRef = useRef<HTMLVideoElement>(null)
  const streamRef = useRef<MediaStream | null>(null)

  const headers = (): HeadersInit => token ? { Authorization: `Bearer ${token}` } : {}

  async function api(path: string, options: RequestInit = {}) {
    const response = await fetch(`${API}${path}`, {
      ...options,
      headers: { ...headers(), ...(options.headers || {}) },
    })
    if (response.status === 401) {
      localStorage.removeItem('visionai_token')
      setToken('')
      throw new Error('Authentication required')
    }
    if (!response.ok) {
      const body = await response.json().catch(() => ({ detail: response.statusText }))
      throw new Error(body.detail || 'Request failed')
    }
    return response.json()
  }

  async function refresh() {
    if (!token) return
    const [dash, allMedia, allCameras] = await Promise.all([
      api('/api/dashboard'), api('/api/media'), api('/api/cameras'),
    ])
    setDashboard(dash)
    setMedia(allMedia)
    setCameras(allCameras)
  }

  useEffect(() => { refresh().catch(() => undefined) }, [token])

  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const payload = {
      email: String(form.get('email')),
      password: String(form.get('password')),
      ...(authMode === 'register' ? { display_name: String(form.get('name') || 'VisionAI User') } : {}),
    }
    try {
      const result = await fetch(`${API}/api/auth/${authMode}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }).then(async response => {
        if (!response.ok) throw new Error((await response.json()).detail)
        return response.json()
      })
      localStorage.setItem('visionai_token', result.token)
      setToken(result.token)
      setUser(result.user)
    } catch (error) {
      alert(error instanceof Error ? error.message : 'Authentication failed')
    }
  }

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (!file) return
    setUploading(true)
    const form = new FormData()
    form.append('file', file)
    try {
      await api('/api/media/upload', { method: 'POST', body: form })
      await refresh()
    } catch (error) {
      alert(error instanceof Error ? error.message : 'Upload failed')
    } finally {
      setUploading(false)
      event.target.value = ''
    }
  }

  async function search(event: FormEvent) {
    event.preventDefault()
    try { setMedia(await api(`/api/search?q=${encodeURIComponent(query)}`)) } catch (error) { alert(String(error)) }
  }

  async function sendAssistant(event: FormEvent) {
    event.preventDefault()
    if (!message.trim()) return
    const text = message.trim()
    setChat(current => [...current, { role: 'user', text }])
    setMessage('')
    try {
      const result = await api('/api/assistant', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text }),
      })
      setChat(current => [...current, { role: 'ai', text: result.answer }])
    } catch (error) {
      setChat(current => [...current, { role: 'ai', text: error instanceof Error ? error.message : 'Unable to answer.' }])
    }
  }

  async function startCamera() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' }, audio: false })
      streamRef.current = stream
      if (videoRef.current) videoRef.current.srcObject = stream
      await api('/api/cameras', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: 'Browser Camera', location: 'Mobile device', source_type: 'mobile' }),
      })
      await refresh()
      setCameraActive(true)
    } catch (error) {
      alert(error instanceof Error ? error.message : 'Camera access was denied')
    }
  }

  function stopCamera() {
    streamRef.current?.getTracks().forEach(track => track.stop())
    streamRef.current = null
    setCameraActive(false)
    if (videoRef.current) videoRef.current.srcObject = null
  }

  if (!token) {
    return (
      <main className="auth-shell">
        <section className="auth-brand">
          <div className="brand-mark">V</div>
          <h1>Vision<span>AI</span></h1>
          <p>Transform visual information into searchable, understandable intelligence.</p>
        </section>
        <section className="auth-card">
          <h2>{authMode === 'login' ? 'Welcome back' : 'Create your workspace'}</h2>
          <form onSubmit={authenticate}>
            {authMode === 'register' && <label>Full name<input name="name" required placeholder="Alex Morgan" /></label>}
            <label>Email address<input name="email" type="email" required placeholder="you@example.com" /></label>
            <label>Password<input name="password" type="password" required minLength={6} placeholder="••••••••" /></label>
            <button className="primary" type="submit">{authMode === 'login' ? 'Sign in' : 'Create account'}</button>
          </form>
          <button className="text-button" onClick={() => setAuthMode(authMode === 'login' ? 'register' : 'login')}>
            {authMode === 'login' ? 'New to VisionAI? Create account' : 'Already registered? Sign in'}
          </button>
        </section>
      </main>
    )
  }

  const stats = dashboard?.stats

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark">V</div><strong>Vision<span>AI</span></strong></div>
        <nav>
          {nav.map(([label, icon]) => (
            <button key={label} className={active === label ? 'active' : ''} onClick={() => setActive(label)}>
              <Icon name={icon} /><span>{label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div className="avatar">{user?.display_name?.[0] || 'U'}</div>
          <button onClick={() => { localStorage.removeItem('visionai_token'); setToken('') }}>Sign out</button>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div><p className="eyebrow">Workspace</p><h1>{active}</h1></div>
          <label className="upload-button">
            {uploading ? 'Analyzing…' : '+ Upload media'}
            <input type="file" accept="image/*,video/*" onChange={upload} disabled={uploading} />
          </label>
        </header>

        {active === 'Overview' && (
          <div className="content">
            <section className="stat-grid">
              {[
                ['Connected cameras', stats?.cameras || 0, 'camera', `${stats?.online || 0} online`],
                ['Images analyzed', stats?.images || 0, 'image', 'Image library'],
                ['Videos analyzed', stats?.videos || 0, 'film', 'Video library'],
                ['Objects detected', stats?.detections || 0, 'grid', 'Across media'],
              ].map(([label, value, icon, detail]) => (
                <article className="stat-card" key={String(label)}>
                  <div className="stat-icon"><Icon name={String(icon)} /></div>
                  <div><p>{label}</p><strong>{value}</strong><small>{detail}</small></div>
                </article>
              ))}
            </section>
            <section className="overview-grid">
              <article className="panel live-panel">
                <div className="panel-head"><div><p className="eyebrow">Live</p><h2>Camera feed</h2></div><button onClick={() => setActive('Live Cameras')}>View all</button></div>
                <div className="feed-placeholder"><Icon name="video" /><span>{cameras.length ? `${cameras.length} camera source${cameras.length > 1 ? 's' : ''} registered` : 'No live camera connected'}</span></div>
              </article>
              <article className="panel">
                <div className="panel-head"><div><p className="eyebrow">Activity</p><h2>Recent events</h2></div></div>
                <div className="event-list">
                  {(dashboard?.events.length ? dashboard.events : [{ id: 0, event_type: 'Ready', description: 'Upload media or connect a camera to begin.', severity: 'info' }]).map(event => (
                    <div className="event-row" key={event.id}><span className={`status-dot ${event.severity}`}></span><div><strong>{event.event_type}</strong><p>{event.description}</p></div></div>
                  ))}
                </div>
              </article>
            </section>
          </div>
        )}

        {(active === 'Image Library' || active === 'Video Library') && (
          <div className="content">
            <form className="searchbar" onSubmit={search}><Icon name="search" /><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search objects, scenes, labels, or filenames…" /><button>Search</button></form>
            <section className="library-grid">
              {media.filter(item => active === 'Image Library' ? item.kind === 'image' : item.kind === 'video').map(item => (
                <article className="media-card" key={item.id}>
                  <div className="media-thumb"><Icon name={item.kind === 'image' ? 'image' : 'film'} /></div>
                  <div><h3>{item.filename}</h3><p>{item.caption || `${item.analysis_status} analysis`}</p><small>{new Date(item.created_at).toLocaleString()}</small></div>
                </article>
              ))}
            </section>
            {!media.some(item => active === 'Image Library' ? item.kind === 'image' : item.kind === 'video') && <div className="empty-state"><Icon name={active === 'Image Library' ? 'image' : 'film'} /><h2>Nothing here yet</h2><p>Upload a {active === 'Image Library' ? 'photo' : 'video'} to add it to the library.</p></div>}
          </div>
        )}

        {active === 'Live Cameras' && (
          <div className="content live-layout">
            <article className="panel camera-stage">
              <video ref={videoRef} autoPlay playsInline muted />
              {!cameraActive && <div className="camera-empty"><Icon name="video" /><h2>Start a camera session</h2><p>Browser camera access is used only after you explicitly enable it.</p></div>}
            </article>
            <div className="camera-actions"><button className="primary" onClick={startCamera}>Start camera</button><button onClick={stopCamera}>Stop camera</button></div>
          </div>
        )}

        {active === 'Devices' && (
          <div className="content">
            <section className="library-grid">
              {cameras.map(camera => (
                <article className="camera-card" key={camera.id}><div className="camera-card-icon"><Icon name="camera" /></div><div><h3>{camera.name}</h3><p>{camera.location}</p><small>{camera.source_type.toUpperCase()} · {camera.status}</small></div></article>
              ))}
            </section>
            {!cameras.length && <div className="empty-state"><Icon name="camera" /><h2>No devices configured</h2><p>Enable the browser camera or add an authorized IP/RTSP source.</p></div>}
          </div>
        )}

        {active === 'AI Assistant' && (
          <div className="content assistant-layout">
            <section className="chat-panel">
              <div className="chat-list">
                {chat.map((item, index) => <div className={`chat-row ${item.role}`} key={index}><div className="chat-avatar">{item.role === 'ai' ? 'V' : 'U'}</div><p>{item.text}</p></div>)}
              </div>
              <form className="chat-input" onSubmit={sendAssistant}><input value={message} onChange={e => setMessage(e.target.value)} placeholder="Ask about your visual data…" /><button>Send</button></form>
            </section>
          </div>
        )}

        {['Events', 'Analytics', 'Privacy'].includes(active) && (
          <div className="content"><div className="empty-state"><Icon name={active === 'Privacy' ? 'shield' : 'timeline'} /><h2>{active}</h2><p>Authorized activity and configuration controls will appear here as processing data is recorded.</p></div></div>
        )}
      </main>
    </div>
  )
}

export default App
