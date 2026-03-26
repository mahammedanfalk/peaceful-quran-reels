import { useEffect, useRef, useState } from 'react'

interface RecommendedVerse {
  surah: number
  start: number
  end: number
  title: string
  description: string
  tag?: string
}

const RECOMMENDED: RecommendedVerse[] = [
  { surah: 1,   start: 1,   end: 7,   title: "Al-Fatiha",          description: "The Opening — foundation of every prayer",       tag: "Surah 1" },
  { surah: 2,   start: 255, end: 255, title: "Ayatul Kursi",        description: "The greatest verse of the Quran",                tag: "2:255"   },
  { surah: 2,   start: 285, end: 286, title: "Last 2 of Al-Baqarah",description: "Allah does not burden a soul beyond its capacity", tag: "2:285-286" },
  { surah: 3,   start: 190, end: 191, title: "Signs in Creation",   description: "For people of understanding",                    tag: "3:190-191" },
  { surah: 13,  start: 28,  end: 28,  title: "Peace of Heart",      description: "In the remembrance of Allah hearts find rest",    tag: "13:28"  },
  { surah: 39,  start: 53,  end: 53,  title: "Do Not Despair",      description: "Do not despair of the mercy of Allah",            tag: "39:53"  },
  { surah: 55,  start: 1,   end: 13,  title: "Ar-Rahman",           description: "Which of the favours of your Lord would you deny?", tag: "55:1-13" },
  { surah: 65,  start: 3,   end: 3,   title: "Trust in Allah",      description: "Whoever relies on Allah, He is sufficient for him", tag: "65:3"  },
  { surah: 93,  start: 1,   end: 11,  title: "Ad-Duha",             description: "The Morning Light — hope after hardship",         tag: "93"     },
  { surah: 94,  start: 1,   end: 8,   title: "Ash-Sharh",           description: "With every hardship comes ease",                  tag: "94"     },
  { surah: 112, start: 1,   end: 4,   title: "Al-Ikhlas",           description: "Pure monotheism — equals one-third of the Quran", tag: "112"    },
  { surah: 113, start: 1,   end: 5,   title: "Al-Falaq",            description: "Protection and morning remembrance",              tag: "113"    },
  { surah: 114, start: 1,   end: 6,   title: "An-Nas",              description: "Protection from whispers of evil",                tag: "114"    },
]

interface Translation {
  id: string
  label: string
}

interface PreviewChunk {
  verse_number: number
  global_number: number
  verse_duration: number
  chunk_index: number
  arabic: string
  translation: string  // original from API
  custom: string       // editable copy
  default_start: number
  custom_start: number
}

interface Surah {
  number: number
  name: string           // Arabic name
  englishName: string
  numberOfAyahs: number
}

interface ProgressMsg {
  status: 'progress' | 'complete' | 'error' | 'ping'
  message?: string
  percent?: number
  job_id?: string
}

type VideoSource = 'local' | 'pexels' | 'greenscreen'

const NATURE_QUERIES = [
  'nature', 'forest', 'waterfall', 'ocean waves', 'mountains',
  'sunset sky', 'rain', 'river', 'clouds', 'flowers',
]

export default function App() {
  const [surahs, setSurahs]             = useState<Surah[]>([])
  const [surah, setSurah]               = useState(1)
  const [startVerse, setStartVerse]     = useState(1)
  const [endVerse, setEndVerse]         = useState(7)
  const [videoSource, setVideoSource]   = useState<VideoSource>('local')
  const [pexelsQuery, setPexelsQuery]   = useState('nature')
  const [pexelsEnabled, setPexelsEnabled] = useState(false)
  const [localVideos, setLocalVideos]   = useState<string[]>([])
  const [selectedVideo, setSelectedVideo] = useState<string>('random')

  const [translations, setTranslations]     = useState<Translation[]>([])
  const [translation, setTranslation]       = useState('en.sahih')
  const [englishFont, setEnglishFont]       = useState('Playfair Display')
  const [availableFonts, setAvailableFonts] = useState<string[]>([])
  const [includeBasmala, setIncludeBasmala] = useState(false)
  const [encodingProfile, setEncodingProfile] = useState('default')

  const [previewChunks, setPreviewChunks]   = useState<PreviewChunk[]>([])
  const [previewLoading, setPreviewLoading] = useState(false)
  const [previewError, setPreviewError]     = useState<string | null>(null)

  const [generating, setGenerating]     = useState(false)
  const [progress, setProgress]         = useState(0)
  const [progressMsg, setProgressMsg]   = useState('')
  const [jobId, setJobId]               = useState<string | null>(null)
  const [outputUrl, setOutputUrl]       = useState<string | null>(null)
  const [error, setError]               = useState<string | null>(null)

  const wsRef = useRef<WebSocket | null>(null)

  // Load surah list + health check on mount
  useEffect(() => {
    fetch('/api/surahs')
      .then(r => r.json())
      .then(d => setSurahs(d.surahs ?? []))
      .catch(() => {})

    fetch('/api/health')
      .then(r => r.json())
      .then(d => setPexelsEnabled(d.pexels_configured === true))
      .catch(() => {})

    fetch('/api/local-videos')
      .then(r => r.json())
      .then(d => setLocalVideos(d.videos ?? []))
      .catch(() => {})

    fetch('/api/translations')
      .then(r => r.json())
      .then(d => setTranslations(d.translations ?? []))
      .catch(() => {})

    fetch('/api/fonts')
      .then(r => r.json())
      .then(d => setAvailableFonts(d.fonts ?? []))
      .catch(() => {})
  }, [])

  const selectedSurah = surahs.find(s => s.number === surah)
  const maxVerse = selectedSurah?.numberOfAyahs ?? 286

  function buildCaption() {
    const name  = selectedSurah?.englishName ?? `Surah ${surah}`
    const ref   = startVerse === endVerse ? `${surah}:${startVerse}` : `${surah}:${startVerse}-${endVerse}`
    const title = `${name} | Quran ${ref} | Mishary Alafasy Recitation`
    const tags  = [
      '#Quran', '#QuranRecitation', '#Islam', '#MisharyAlafasy',
      '#IslamicReminder', '#QuranVerses', '#Alhamdulillah', '#SubhanAllah',
      '#PeacefulQuran', '#Deen', '#Muslim', '#QuranDaily', '#QuranQuotes',
      '#Ramadan', '#Shorts', '#Reels', '#TikTok',
    ].join(' ')
    const description =
      `🌿 ${name} — Quran ${ref}\n\nRecited by Sheikh Mishary Rashid Alafasy\n\n${tags}`
    return { title, description, tags }
  }

  async function handlePreview() {
    setPreviewError(null)
    setPreviewLoading(true)
    try {
      const res = await fetch('/api/preview-verses', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ surah, start_verse: startVerse, end_verse: endVerse,
          include_basmala: includeBasmala, translation }),
      })
      if (!res.ok) {
        const d = await res.json().catch(() => ({}))
        throw new Error(d.detail ?? `Server error ${res.status}`)
      }
      const data = await res.json()
      const flat: PreviewChunk[] = (data.verses ?? []).flatMap(
        (v: { verse_number: number; global_number: number; duration: number; chunks: { chunk_index: number; arabic: string; translation: string; default_start: number }[] }) =>
          v.chunks.map(c => ({
            verse_number: v.verse_number,
            global_number: v.global_number,
            verse_duration: v.duration,
            chunk_index: c.chunk_index,
            arabic: c.arabic,
            translation: c.translation,
            custom: c.translation,
            default_start: c.default_start,
            custom_start: c.default_start,
          }))
      )
      setPreviewChunks(flat)
    } catch (e) {
      setPreviewError(e instanceof Error ? e.message : 'Failed to load verses')
    } finally {
      setPreviewLoading(false)
    }
  }

  function handleSurahChange(n: number) {
    setSurah(n)
    setStartVerse(1)
    setEndVerse(Math.min(7, surahs.find(s => s.number === n)?.numberOfAyahs ?? 7))
  }

  async function handleGenerate() {
    setError(null)
    setOutputUrl(null)
    setProgress(0)
    setProgressMsg('Starting…')
    setGenerating(true)

    try {
      const res = await fetch('/api/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          surah,
          start_verse: startVerse,
          end_verse: endVerse,
          video_source: videoSource,
          pexels_query: pexelsQuery,
          include_basmala: includeBasmala,
          translation,
          selected_video: videoSource === 'local' && selectedVideo !== 'random' ? selectedVideo : null,
          english_font: englishFont,
          encoding_profile: encodingProfile,
          translation_overrides: previewChunks.length > 0
            ? Object.fromEntries(
                Object.entries(
                  previewChunks.reduce<Record<string, string[]>>((acc, c) => {
                    const k = String(c.verse_number)
                    if (!acc[k]) acc[k] = []
                    acc[k][c.chunk_index] = c.custom
                    return acc
                  }, {})
                )
              )
            : null,
          timing_overrides: previewChunks.length > 0
            ? Object.fromEntries(
                Object.entries(
                  previewChunks.reduce<Record<string, number[]>>((acc, c) => {
                    const k = String(c.verse_number)
                    if (!acc[k]) acc[k] = []
                    acc[k][c.chunk_index] = c.custom_start
                    return acc
                  }, {})
                )
              )
            : null,
        }),
      })

      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        throw new Error(data.detail ?? `Server error ${res.status}`)
      }

      const { job_id } = await res.json()
      setJobId(job_id)

      // Connect WebSocket for progress
      const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
      const ws = new WebSocket(`${protocol}://${window.location.host}/ws/${job_id}`)
      wsRef.current = ws

      ws.onmessage = (e) => {
        const msg: ProgressMsg = JSON.parse(e.data)
        if (msg.status === 'ping') return

        if (msg.status === 'progress') {
          setProgress(msg.percent ?? 0)
          setProgressMsg(msg.message ?? '')
        } else if (msg.status === 'complete') {
          setProgress(100)
          setProgressMsg('Reel generated!')
          setOutputUrl(`/api/output/${job_id}`)
          setGenerating(false)
        } else if (msg.status === 'error') {
          setError(msg.message ?? 'Unknown error')
          setGenerating(false)
        }
      }

      ws.onerror = () => {
        setError('WebSocket connection failed. Is the backend running?')
        setGenerating(false)
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to start generation')
      setGenerating(false)
    }
  }

  return (
    <>
      {/* ── Header ── */}
      <div className="header">
        <span className="header-icon">☽</span>
        <h1>Peaceful Quran Reels</h1>
        <p className="subtitle">Generate beautiful recitation reels with nature backgrounds</p>
      </div>

      {/* ── Error ── */}
      {error && (
        <div className="error-banner">
          <strong>Error:</strong> {error}
        </div>
      )}

      {/* ── Surah & Verse selection ── */}
      <div className="card">
        <div className="card-title">
          <span className="icon">📖</span>
          <h2>Verse Selection</h2>
        </div>

        <div className="field">
          <label>Surah</label>
          <select
            value={surah}
            onChange={e => handleSurahChange(Number(e.target.value))}
            disabled={generating}
          >
            {surahs.length === 0 && (
              <option value={1}>Loading surahs…</option>
            )}
            {surahs.map(s => (
              <option key={s.number} value={s.number}>
                {s.number}. {s.englishName} — {s.name} ({s.numberOfAyahs} verses)
              </option>
            ))}
          </select>
        </div>

        <div className="row">
          <div className="field">
            <label>From Verse</label>
            <input
              type="number"
              min={1}
              max={endVerse}
              value={startVerse}
              onChange={e => setStartVerse(Math.max(1, Math.min(endVerse, Number(e.target.value))))}
              disabled={generating}
            />
          </div>
          <div className="field">
            <label>To Verse</label>
            <input
              type="number"
              min={startVerse}
              max={maxVerse}
              value={endVerse}
              onChange={e => setEndVerse(Math.max(startVerse, Math.min(maxVerse, Number(e.target.value))))}
              disabled={generating}
            />
          </div>
        </div>

        {selectedSurah && (
          <p className="info-note">
            {selectedSurah.englishName} has {selectedSurah.numberOfAyahs} verses.
            Generating {endVerse - startVerse + 1} verse{endVerse - startVerse !== 0 ? 's' : ''}.
          </p>
        )}
      </div>

      {/* ── Background video source ── */}
      <div className="card">
        <div className="card-title">
          <span className="icon">🌿</span>
          <h2>Background Video</h2>
        </div>

        <div className="source-tabs">
          <button
            className={`source-tab ${videoSource === 'local' ? 'active' : ''}`}
            onClick={() => setVideoSource('local')}
            disabled={generating}
          >
            📁 My Local Videos
            {localVideos.length > 0 && ` (${localVideos.length})`}
          </button>
          <button
            className={`source-tab ${videoSource === 'pexels' ? 'active' : ''}`}
            onClick={() => setVideoSource('pexels')}
            disabled={generating}
          >
            🎬 Pexels HD
            {!pexelsEnabled && ' (API key needed)'}
          </button>
          <button
            className={`source-tab ${videoSource === 'greenscreen' ? 'active' : ''}`}
            onClick={() => setVideoSource('greenscreen')}
            disabled={generating}
          >
            🟩 Green Screen
          </button>
        </div>

        {videoSource === 'local' && (
          localVideos.length > 0 ? (
            <>
              <div className="field">
                <label>Background Clip</label>
                <select
                  value={selectedVideo}
                  onChange={e => setSelectedVideo(e.target.value)}
                  disabled={generating}
                >
                  <option value="random">🎲 Random (cycle through all {localVideos.length})</option>
                  {localVideos.map(v => (
                    <option key={v} value={v}>{v}</option>
                  ))}
                </select>
              </div>
              <p className="info-note">
                Found {localVideos.length} video{localVideos.length !== 1 ? 's' : ''} in
                <code style={{ color: 'var(--gold)', fontFamily: 'monospace', marginLeft: 4 }}>
                  assets/local_videos/
                </code>
              </p>
            </>
          ) : (
            <p className="info-note" style={{ color: 'var(--error)' }}>
              No videos found in <code style={{ fontFamily: 'monospace' }}>assets/local_videos/</code>.
              Add .mp4 files there or switch to Pexels.
            </p>
          )
        )}

        {videoSource === 'greenscreen' && (
          <p className="info-note">
            Exports with a solid <strong style={{ color: '#00ff00' }}>#00FF00</strong> background
            — ready for chroma key compositing in any video editor.
          </p>
        )}

        {videoSource === 'pexels' && (
          <>
            {!pexelsEnabled && (
              <div className="error-banner" style={{ marginBottom: 14 }}>
                Add your Pexels API key to <code>.env</code> (copy from <code>.env.example</code>).
              </div>
            )}
            <div className="field">
              <label>Nature Search Term</label>
              <select
                value={pexelsQuery}
                onChange={e => setPexelsQuery(e.target.value)}
                disabled={generating || !pexelsEnabled}
              >
                {NATURE_QUERIES.map(q => (
                  <option key={q} value={q}>{q.charAt(0).toUpperCase() + q.slice(1)}</option>
                ))}
              </select>
            </div>
            <p className="info-note">
              Portrait HD videos fetched from Pexels are cached locally after first download.
            </p>
          </>
        )}
      </div>

      {/* ── Recommended verses ── */}
      <div className="card">
        <div className="card-title">
          <span className="icon">✦</span>
          <h2>Recommended Verses</h2>
        </div>
        <p className="info-note" style={{ marginBottom: 16 }}>
          Tap any to auto-fill the form above.
        </p>
        <div className="rec-grid">
          {RECOMMENDED.map((r) => (
            <button
              key={`${r.surah}-${r.start}-${r.end}`}
              className="rec-card"
              disabled={generating}
              onClick={() => {
                setSurah(r.surah)
                setStartVerse(r.start)
                setEndVerse(r.end)
                window.scrollTo({ top: 0, behavior: 'smooth' })
              }}
            >
              <span className="rec-tag">{r.tag}</span>
              <span className="rec-title">{r.title}</span>
              <span className="rec-desc">{r.description}</span>
            </button>
          ))}
        </div>
      </div>

      {/* ── Translation selector ── */}
      <div className="card">
        <div className="card-title">
          <span className="icon">🌐</span>
          <h2>English Translation</h2>
        </div>
        <div className="field">
          <label>Translation</label>
          <select
            value={translation}
            onChange={e => setTranslation(e.target.value)}
            disabled={generating}
          >
            {translations.length === 0 ? (
              <option value="en.sahih">Sahih International</option>
            ) : (
              translations.map(t => (
                <option key={t.id} value={t.id}>{t.label}</option>
              ))
            )}
          </select>
        </div>

        <div className="field">
          <label>Translation Font</label>
          <select
            value={englishFont}
            onChange={e => setEnglishFont(e.target.value)}
            disabled={generating}
          >
            {(availableFonts.length > 0 ? availableFonts : ['Playfair Display']).map(f => (
              <option key={f} value={f}>{f}</option>
            ))}
          </select>
        </div>
      </div>

      {/* ── Verse preview & translation editor ── */}
      <div className="card">
        <div className="card-title">
          <span className="icon">✏️</span>
          <h2>Preview &amp; Edit Translations</h2>
        </div>
        <p className="info-note" style={{ marginBottom: 12 }}>
          Load chunks exactly as they appear in the video. Listen to the verse audio,
          then adjust each chunk's start time and edit translation text as needed.
          First chunk of each verse always starts at 0.0s.
        </p>
        <button
          className="source-tab"
          style={{ marginBottom: 14 }}
          disabled={generating || previewLoading}
          onClick={handlePreview}
        >
          {previewLoading ? 'Loading…' : previewChunks.length > 0 ? '↺ Reload chunks' : '👁 Load verse chunks'}
        </button>
        {previewError && (
          <p className="info-note" style={{ color: 'var(--error)', marginBottom: 8 }}>{previewError}</p>
        )}
        {previewChunks.map((c, idx) => {
          const isFirstChunk = c.chunk_index === 0
          const verseLabel = c.verse_number === 0 ? 'Bismillah' : String(c.verse_number)
          const chunksInVerse = previewChunks.filter(x => x.verse_number === c.verse_number).length
          return (
            <div key={`${c.verse_number}-${c.chunk_index}`} style={{ marginBottom: 24 }}>
              {/* Audio player — once per verse */}
              {isFirstChunk && (
                <div style={{
                  background: 'rgba(255,255,255,0.04)', border: '1px solid var(--border)',
                  borderRadius: 8, padding: '10px 12px', marginBottom: 12,
                }}>
                  <p style={{ fontSize: '0.75rem', color: 'var(--cream-dim)', marginBottom: 6 }}>
                    {surah}:{verseLabel} — {c.verse_duration.toFixed(2)}s total
                  </p>
                  <audio
                    src={`/api/audio/${c.global_number}`}
                    controls
                    style={{ width: '100%', height: 36, accentColor: 'var(--gold)' }}
                  />
                </div>
              )}

              {/* Chunk header: label + start-time control */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                <p style={{ fontSize: '0.75rem', color: 'var(--gold)', letterSpacing: '0.05em', margin: 0 }}>
                  {surah}:{verseLabel}{chunksInVerse > 1 ? ` — chunk ${c.chunk_index + 1}` : ''}
                </p>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span style={{ fontSize: '0.72rem', color: 'var(--cream-dim)' }}>start:</span>
                  {isFirstChunk ? (
                    <span style={{ fontSize: '0.82rem', color: 'var(--cream-dim)', minWidth: 44, textAlign: 'right' }}>0.00s</span>
                  ) : (
                    <>
                      <input
                        type="number"
                        value={c.custom_start}
                        step={0.1}
                        min={0}
                        max={c.verse_duration}
                        disabled={generating}
                        onChange={e => setPreviewChunks((prev: PreviewChunk[]) => prev.map((p: PreviewChunk, i: number) =>
                          i === idx ? { ...p, custom_start: parseFloat(e.target.value) || 0 } : p
                        ))}
                        style={{
                          width: 68, background: 'var(--card-bg)', border: '1px solid var(--border)',
                          borderRadius: 6, padding: '3px 6px', color: 'var(--cream)',
                          fontSize: '0.82rem', textAlign: 'right',
                        }}
                      />
                      <span style={{ fontSize: '0.72rem', color: 'var(--cream-dim)' }}>s</span>
                      {c.custom_start !== c.default_start && (
                        <button
                          title="Reset to default"
                          className="source-tab"
                          style={{ padding: '2px 6px', fontSize: '0.72rem' }}
                          onClick={() => setPreviewChunks((prev: PreviewChunk[]) => prev.map((p: PreviewChunk, i: number) =>
                            i === idx ? { ...p, custom_start: p.default_start } : p
                          ))}
                        >↺</button>
                      )}
                    </>
                  )}
                </div>
              </div>

              <p style={{
                fontFamily: 'serif', fontSize: '1.15rem', textAlign: 'right', direction: 'rtl',
                color: 'var(--cream)', lineHeight: 1.8, marginBottom: 8,
              }}>
                {c.arabic}
              </p>
              <textarea
                value={c.custom}
                rows={3}
                disabled={generating}
                onChange={e => setPreviewChunks((prev: PreviewChunk[]) => prev.map((p: PreviewChunk, i: number) =>
                  i === idx ? { ...p, custom: e.target.value } : p
                ))}
                style={{
                  width: '100%', boxSizing: 'border-box',
                  background: 'var(--card-bg)', border: '1px solid var(--border)',
                  borderRadius: 8, padding: '8px 12px', color: 'var(--cream)',
                  fontSize: '0.88rem', lineHeight: 1.6, resize: 'vertical',
                  fontFamily: 'inherit',
                }}
              />
              {c.custom !== c.translation && (
                <button
                  className="source-tab"
                  style={{ marginTop: 4, padding: '2px 10px', fontSize: '0.75rem' }}
                  onClick={() => setPreviewChunks((prev: PreviewChunk[]) => prev.map((p: PreviewChunk, i: number) =>
                    i === idx ? { ...p, custom: p.translation } : p
                  ))}
                >
                  Restore original
                </button>
              )}
            </div>
          )
        })}
      </div>

      {/* ── Basmala option ── */}
      {surah !== 9 && surah !== 1 && (
        <div className="card">
          <div className="card-title">
            <span className="icon">☽</span>
            <h2>Bismillah</h2>
          </div>
          <label style={{ display: 'flex', alignItems: 'center', gap: 12, cursor: generating ? 'not-allowed' : 'pointer', textTransform: 'none', letterSpacing: 0 }}>
            <input
              type="checkbox"
              checked={includeBasmala}
              onChange={e => setIncludeBasmala(e.target.checked)}
              disabled={generating}
              style={{ width: 18, height: 18, accentColor: 'var(--gold)', cursor: 'inherit' }}
            />
            <span style={{ fontSize: '0.95rem', color: 'var(--cream)' }}>
              Include Bismillah at the start
            </span>
          </label>
          <p className="info-note" style={{ marginTop: 10 }}>
            Prepends "Bismillah ir-Rahman ir-Raheem" as the opening verse.
          </p>
        </div>
      )}

      {/* ── Encoding profile ── */}
      <div className="card">
        <div className="card-title">
          <span className="icon">⚙️</span>
          <h2>Output Quality</h2>
        </div>
        <div className="field">
          <label>Encoding Profile</label>
          <select
            value={encodingProfile}
            onChange={e => setEncodingProfile(e.target.value)}
            disabled={generating}
          >
            <option value="default">Default — fast encode, CRF 20</option>
            <option value="recommended">Recommended — 12 Mbps · High profile · safe zones</option>
            <option value="2k">2K Portrait — 1440×2560 · 25 Mbps · High profile · safe zones</option>
          </select>
        </div>
        {encodingProfile === 'recommended' && (
          <p className="info-note">
            H.264 High · 12 Mbps target / 15 Mbps peak · AAC 48 kHz 128 kbps ·
            Text kept within TikTok / IG / Shorts safe zone (top 250 px and bottom 400 px margins).
            Encode will be slower.
          </p>
        )}
        {encodingProfile === '2k' && (
          <p className="info-note">
            1440×2560 portrait (QHD, 9:16) · H.264 High · 25 Mbps target / 30 Mbps peak ·
            AAC 48 kHz 192 kbps · Safe zones enabled · Font sizes scale up automatically.
            File will be significantly larger. Encode will be slower.
          </p>
        )}
      </div>

      {/* ── Generate button ── */}
      <button
        className="btn-generate"
        onClick={handleGenerate}
        disabled={
          generating ||
          (videoSource === 'pexels' && !pexelsEnabled) ||
          (videoSource === 'local' && localVideos.length === 0) ||
          endVerse < startVerse
        }
      >
        {generating ? 'Generating…' : '✦ Generate Reel'}
      </button>

      {/* ── Progress ── */}
      {generating && (
        <div className="card progress-section" style={{ marginTop: 20 }}>
          <div className="card-title">
            <span className="icon">⚙️</span>
            <h2>Generating</h2>
          </div>
          <div className="progress-bar-track">
            <div
              className={`progress-bar-fill${progress >= 87 && progress < 100 ? ' encoding' : ''}`}
              style={{ width: `${progress}%` }}
            />
          </div>
          <p className="progress-message">
            {progressMsg}
            {progress >= 87 && progress < 100 && (
              <span style={{ color: 'var(--cream-dim)', fontSize: '0.8rem', marginLeft: 8 }}>
                (FFmpeg is encoding — this is normal)
              </span>
            )}
            <span className="progress-pct">{progress}%</span>
          </p>
        </div>
      )}

      {/* ── Output ── */}
      {outputUrl && !generating && (() => {
        const { title, description } = buildCaption()
        return (
          <>
            <div className="card output-section" style={{ marginTop: 20 }}>
              <div className="success-badge">✓ Reel ready</div>
              <p className="subtitle" style={{ marginTop: 6 }}>
                Your peaceful reel has been generated. Preview below or download.
              </p>
              <video controls src={outputUrl} />
              <div>
                <a className="btn-download" href={outputUrl} download="peaceful_quran_reel.mp4">
                  ↓ Download Reel
                </a>
              </div>
            </div>

            {/* ── Caption suggestion ── */}
            <div className="card" style={{ marginTop: 20 }}>
              <div className="card-title">
                <span className="icon">✍️</span>
                <h2>Caption for IG / TikTok / YouTube</h2>
              </div>

              <div className="field" style={{ marginBottom: 14 }}>
                <label style={{ marginBottom: 6 }}>Title</label>
                <div style={{
                  background: 'var(--card-bg)', border: '1px solid var(--border)',
                  borderRadius: 8, padding: '10px 14px',
                  fontFamily: 'monospace', fontSize: '0.85rem',
                  color: 'var(--cream)', userSelect: 'all', wordBreak: 'break-word',
                }}>
                  {title}
                </div>
                <button
                  className="source-tab"
                  style={{ marginTop: 6, padding: '4px 14px', fontSize: '0.78rem' }}
                  onClick={() => navigator.clipboard.writeText(title)}
                >
                  Copy title
                </button>
              </div>

              <div className="field">
                <label style={{ marginBottom: 6 }}>Description &amp; Hashtags</label>
                <div style={{
                  background: 'var(--card-bg)', border: '1px solid var(--border)',
                  borderRadius: 8, padding: '10px 14px',
                  fontFamily: 'monospace', fontSize: '0.82rem',
                  color: 'var(--cream)', userSelect: 'all',
                  whiteSpace: 'pre-wrap', wordBreak: 'break-word',
                }}>
                  {description}
                </div>
                <button
                  className="source-tab"
                  style={{ marginTop: 6, padding: '4px 14px', fontSize: '0.78rem' }}
                  onClick={() => navigator.clipboard.writeText(description)}
                >
                  Copy description
                </button>
              </div>

              <p className="info-note" style={{ marginTop: 12 }}>
                Click any field to select all text, or use the copy buttons.
              </p>
            </div>
          </>
        )
      })()}
    </>
  )
}
