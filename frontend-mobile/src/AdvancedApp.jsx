import { useEffect, useRef, useState } from 'react'
import MapView from './MapView.jsx'
import { DashboardView, DatasetCollectionView, TicketsView, ProfileView } from './Views.jsx'
import { api, FALLBACK_ZONES, fileToB64, localClassify } from './api'
import { watchPosition, nearestCompatibleBin } from './gps'
import { derive, initState, RULES, step, undoRule } from './eca'

const USER_ID = 'u-citoyen-1'
const Q_KEY = 'sm_queue'
const loadQueue = () => {
  try {
    return JSON.parse(localStorage.getItem(Q_KEY) || '[]')
  } catch {
    return []
  }
}

export default function AdvancedApp() {
  const [view, setView] = useState('dashboard')
  const [zones, setZones] = useState(FALLBACK_ZONES)
  const [bins, setBins] = useState([])
  const [tickets, setTickets] = useState([])
  const [kpis, setKpis] = useState(null)
  const [profile, setProfile] = useState(null)
  const [queue, setQueue] = useState(loadQueue)
  const [realGps, setRealGps] = useState(false)
  const [position, setPosition] = useState(null)
  const [gpsError, setGpsError] = useState('')
  const [category, setCategory] = useState('')
  const [result, setResult] = useState(null)
  const [text, setText] = useState('')
  const [file, setFile] = useState(null)
  const [rules, setRules] = useState([])
  const [toast, setToast] = useState('')
  const [offline, setOffline] = useState(!navigator.onLine)
  const [apiUnavailable, setApiUnavailable] = useState(false)
  const [simZone, setSimZone] = useState('manouba-centre')
  const [selectedBin, setSelectedBin] = useState(null)
  const [dataReady, setDataReady] = useState(false)
  const [demoLux, setDemoLux] = useState(0)
  const [demoSpeed, setDemoSpeed] = useState(0)
  const [ruleLog, setRuleLog] = useState([])
  const [datasetStats, setDatasetStats] = useState(null)
  const [datasetLoading, setDatasetLoading] = useState(false)
  const [datasetBusy, setDatasetBusy] = useState(false)
  const [datasetError, setDatasetError] = useState('')

  const engine = useRef(initState())
  const contextRef = useRef(null)

  const refreshAll = async () => {
    const [health, profileResult, kpisResult, ticketsResult] = await Promise.allSettled([
      api.health(),
      api.profile(USER_ID),
      api.kpis(),
      api.tickets(`?user_id=${USER_ID}`),
    ])
    setApiUnavailable(health.status === 'rejected')
    if (profileResult.status === 'fulfilled') setProfile(profileResult.value)
    if (kpisResult.status === 'fulfilled') setKpis(kpisResult.value)
    if (ticketsResult.status === 'fulfilled') setTickets(ticketsResult.value)
  }

  async function refreshDatasetStats() {
    setDatasetLoading(true)
    setDatasetError('')
    try {
      const stats = await api.datasetStats()
      setDatasetStats(stats)
      return stats
    } catch {
      setDatasetError('Statistiques de collecte indisponibles · vérifiez que l’API locale fonctionne.')
      return null
    } finally {
      setDatasetLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    Promise.all([api.zones(), api.bins()])
      .then(([nextZones, nextBins]) => {
        if (!active) return
        setZones(nextZones)
        setBins(nextBins)
        setDataReady(true)
      })
      .catch(() => {
        if (active) {
          setApiUnavailable(true)
          setToast('API indisponible · données de démonstration limitées')
        }
      })
    refreshAll()
    const id = window.setInterval(refreshAll, 10000)
    return () => {
      active = false
      window.clearInterval(id)
    }
  }, [])

  useEffect(() => {
    const on = () => setOffline(!navigator.onLine)
    const off = () => setOffline(!navigator.onLine)
    window.addEventListener('online', on)
    window.addEventListener('offline', off)
    return () => {
      window.removeEventListener('online', on)
      window.removeEventListener('offline', off)
    }
  }, [])

  useEffect(() => {
    if (view === 'collection') refreshDatasetStats()
  }, [view])

  useEffect(() => {
    if (!realGps) {
      setPosition(null)
      setGpsError('')
      return undefined
    }
    setGpsError('')
    return watchPosition(setPosition, setGpsError)
  }, [realGps])

  useEffect(() => {
    if (!position) return
    api.env(position.lat, position.lng, result?.category)
      .then((environment) => {
        const detectedZone = zones.find((item) => item.id === environment.zone?.id)
        if (detectedZone) setSimZone(detectedZone.code)
        setRules(environment.rules || [])
      })
      .catch(() => setToast('Contexte local indisponible · les règles ECA restent actives'))
  }, [position, result?.category, zones])

  const keepQueue = (nextQueue) => {
    setQueue(nextQueue)
    localStorage.setItem(Q_KEY, JSON.stringify(nextQueue))
  }

  useEffect(() => {
    if (offline || !queue.length) return undefined
    let active = true
    let notified = false
    const sync = async () => {
      try {
        const response = await api.sync(queue)
        if (!active) return
        const succeeded = new Set(response.results.filter((item) => item.ok).map((item) => item.client_uuid))
        const remaining = queue.filter((item) => !succeeded.has(item.client_uuid))
        if (remaining.length !== queue.length) keepQueue(remaining)
        if (response.synced) {
          setToast(`✅ ${response.synced} signalement(s) synchronisé(s)`)
          refreshAll()
        }
      } catch {
        if (active && !notified) {
          setToast('API injoignable · les signalements restent en file locale')
          notified = true
        }
      }
    }
    sync()
    const id = window.setInterval(sync, 15000)
    return () => {
      active = false
      window.clearInterval(id)
    }
  }, [offline, queue])

  const zone = zones.find((item) => item.code === simZone) || zones[0]
  const effectiveCategory = result?.category || category
  const decisionPosition = position || zone?.center
  const decisionBin = decisionPosition
    ? nearestCompatibleBin(decisionPosition, bins, effectiveCategory)
    : null
  const context = {
    expertise: profile?.expertise || 'debutant',
    lux: demoLux,
    speed: realGps ? (position?.speed || 0) : demoSpeed,
    network: offline || apiUnavailable ? 'offline' : 'online',
    zoneStatus: zone?.is_hotspot ? 'hotspot' : 'normal',
    binDist: !dataReady ? 0 : decisionBin?.distance ?? Infinity,
    severity: result?.severity?.score || 0,
    confidence: result && !result.validated ? result.confidence : null,
  }
  contextRef.current = context

  useEffect(() => {
    const evaluate = () => {
      const { state, events } = step(engine.current, contextRef.current, Date.now())
      engine.current = state
      if (!events.length) return
      setRuleLog((current) => [...events, ...current].slice(0, 20))
      for (const event of events) {
        if (event.id !== 'R3' || event.type !== 'on') continue
        if (typeof navigator.vibrate === 'function') navigator.vibrate([120, 60, 120])
        if ('speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined') {
          window.speechSynthesis.cancel()
          window.speechSynthesis.speak(new SpeechSynthesisUtterance('Mode confort activé'))
        }
      }
    }
    evaluate()
    const id = window.setInterval(evaluate, 400)
    return () => window.clearInterval(id)
  }, [])

  const activeRules = Object.keys(RULES).filter((id) => engine.current[id].active && !engine.current[id].dismissed)
  const ui = derive(Object.fromEntries(activeRules.map((id) => [id, true])), context)
  const nearest = position ? nearestCompatibleBin(position, bins, effectiveCategory) : null
  const nav = [
    ['dashboard', '🏠', 'Accueil'],
    ['map', '🗺️', 'Carte'],
    ['tickets', '📋', 'Tickets'],
    ['profile', '👤', 'Profil'],
    ['collection', '📸', 'Photos IA'],
  ]

  async function analyse() {
    const formData = new FormData()
    if (file) formData.append('image', file)
    formData.append('text', text)
    let classification
    try {
      if (offline) throw new Error('offline')
      classification = await api.classify(formData)
    } catch {
      classification = localClassify(text, 0.8)
    }
    setResult({ ...classification, validated: classification.confidence >= 0.7 })
    setCategory(classification.category)
  }

  function chooseCategory(candidate) {
    setResult((current) => current && ({
      ...current,
      category: candidate.category,
      label_fr: candidate.label_fr,
      validated: true,
    }))
    setCategory(candidate.category)
    setToast(`Catégorie confirmée : ${candidate.label_fr}`)
  }

  async function report() {
    if (result && result.confidence < 0.7 && !result.validated) {
      setToast('Confirmez une catégorie proposée avant le signalement')
      return
    }
    const pos = position || zone?.center
    if (!pos) {
      setToast('Position indisponible')
      return
    }
    const body = {
      client_uuid: crypto.randomUUID(),
      user_id: USER_ID,
      lat: pos.lat,
      lng: pos.lng,
      description: text,
      image_b64: file ? await fileToB64(file) : null,
      category: result?.category,
      confidence: result?.confidence,
      user_validated: !!result?.validated,
      severity_score: result?.severity?.score,
      severity_level: result?.severity?.level,
      created_offline: offline,
      created_at_client: new Date().toISOString(),
    }
    if (!body.category) delete body.category
    if (offline) {
      keepQueue([...queue, body])
      setToast(`📥 Hors ligne · ${queue.length + 1} en attente`)
      return
    }
    try {
      const ticket = await api.ticket(body)
      setToast(`Ticket #${ticket.id} créé · priorité ${ticket.priority?.label}`)
      refreshAll()
    } catch {
      keepQueue([...queue, body])
      setToast('📥 API injoignable · signalement mis en file')
    }
  }

  async function registerSort() {
    try {
      const nextProfile = await api.registerSort(USER_ID)
      setProfile(nextProfile)
      setToast(`Profil mis à jour · ${nextProfile.expertise}`)
    } catch {
      setToast('Impossible d’enregistrer le tri')
    }
  }

  async function uploadDatasetImages(files, selectedCategory, usageConfirmed, privacyConfirmed) {
    setDatasetBusy(true)
    let added = 0
    let duplicates = 0
    let total = datasetStats?.total || 0
    try {
      for (const image of files) {
        const formData = new FormData()
        formData.append('category', selectedCategory)
        formData.append('usage_confirmed', String(usageConfirmed))
        formData.append('privacy_confirmed', String(privacyConfirmed))
        formData.append('image', image)
        const response = await api.collectDatasetImage(formData)
        total = response.total
        if (response.duplicate) duplicates += 1
        else added += 1
      }
      await refreshDatasetStats()
      return { added, duplicates, total }
    } catch (error) {
      await refreshDatasetStats()
      const completed = added + duplicates
      if (completed) {
        throw new Error(`${completed} image(s) traitée(s) avant l’erreur : ${error.message}`)
      }
      throw error
    } finally {
      setDatasetBusy(false)
    }
  }

  function dismissRule(id) {
    engine.current = undoRule(engine.current, id)
    setRuleLog((current) => [...current])
  }

  const engineLabel = result?.engine === 'tflite'
    ? 'Modèle TensorFlow Lite'
    : result?.engine === 'local' || result?.engine === 'heuristic'
      ? 'Heuristique locale (démo)'
      : 'Classification'

  return <div className={`advanced-app${ui.highContrast ? ' high-contrast' : ''}`}>
    <header className="app-header">
      <div><small>SMART MANOUBA · DÉMO LOCALE</small><h1>Mon espace citoyen</h1></div>
    <span className={`network${offline || apiUnavailable ? ' offline' : ''}`}>
      {offline ? 'Hors ligne' : apiUnavailable ? 'API indisponible' : 'En ligne'}
    </span>
    </header>
    {toast && <button className="toast" onClick={() => setToast('')} role="status">{toast}</button>}
    {activeRules.length > 0 && <section className="eca-alerts" aria-label="Conseils contextuels" aria-live="polite">
      {activeRules.map((id) => <article className="eca-alert" key={id}>
        <div><strong>{RULES[id].name}</strong><p>{RULES[id].why(context)}</p></div>
        <button className="ghost-btn" onClick={() => dismissRule(id)} aria-label={`Masquer la règle ${id}`}>Masquer</button>
      </article>)}
    </section>}
    <main className="app-content">
      {view === 'dashboard' && <DashboardView kpis={kpis} profile={profile} openMap={() => setView('map')} />}
      {view === 'tickets' && <TicketsView tickets={tickets} onRefresh={refreshAll} />}
      {view === 'profile' && <ProfileView profile={profile} onSort={registerSort} />}
      {view === 'collection' && <DatasetCollectionView
        stats={datasetStats}
        loading={datasetLoading}
        busy={datasetBusy}
        error={datasetError}
        onCollect={uploadDatasetImages}
      />}
      {view === 'map' && <>
        <section className="gps-panel">
          <label className="gps-toggle">
            <input type="checkbox" checked={realGps} onChange={(event) => setRealGps(event.target.checked)} />
            🛰️ Activer le GPS réel (partage avec l’API locale)
          </label>
          {position && <div><b>Position live</b> · précision {Math.round(position.accuracy || 0)} m · vitesse {position.speed == null ? '—' : `${(position.speed * 3.6).toFixed(1)} km/h`}{gpsError && <span className="gps-error"> · {gpsError}</span>}</div>}
          {gpsError && !position && <div className="gps-error">{gpsError}</div>}
          <details className="eca-simulator">
            <summary>Simuler des conditions ECA (démo)</summary>
            <label>Zone de démonstration
              <select value={simZone} disabled={realGps} onChange={(event) => setSimZone(event.target.value)}>
                {zones.map((item) => <option key={item.code} value={item.code}>{item.name}{item.is_hotspot ? ' · hotspot' : ''}</option>)}
              </select>
            </label>
            <label>Luminosité simulée : {demoLux.toLocaleString('fr-FR')} lux
              <input type="range" min="0" max="20000" step="500" value={demoLux} onChange={(event) => setDemoLux(Number(event.target.value))} />
            </label>
            {!realGps && <label>Vitesse simulée : {demoSpeed.toFixed(1)} m/s
              <input type="range" min="0" max="4" step="0.1" value={demoSpeed} onChange={(event) => setDemoSpeed(Number(event.target.value))} />
            </label>}
            <small>La luminosité et, sans GPS réel, la vitesse sont simulées pour la présentation.</small>
            {ruleLog.length > 0 && <ol className="eca-log">{ruleLog.slice(0, 8).map((event) => <li key={`${event.t}-${event.id}-${event.type}`}>{event.id} · {event.type === 'on' ? 'activée' : 'désactivée'}</li>)}</ol>}
          </details>
        </section>
        <MapView position={realGps ? position : null} bins={bins} tickets={tickets} zones={zones} category={effectiveCategory} selectedBin={selectedBin} onSelectBin={setSelectedBin} />
        <section className="compose-card">
          <h3>Analyser et signaler</h3>
          <input className="txt" value={text} onChange={(event) => setText(event.target.value)} placeholder="Décrivez le déchet…" />
          <label className="upload-btn">📷 Ajouter une photo<input type="file" accept="image/*" hidden onChange={(event) => setFile(event.target.files[0] || null)} /></label>
          <div className="action-row">
            <button onClick={analyse}>Analyser</button>
            <button className="report" onClick={report}>📣 Signaler</button>
          </div>
          {result && <div className="analysis">
            <b>{result.label_fr || result.category}</b> · {Math.round((result.confidence || 0) * 100)}%
            <span> · {engineLabel}</span>
            {rules.length > 0 && <span> · règles locales disponibles</span>}
          </div>}
          {ui.showTop2 && result && <section className="validation-prompt">
            <strong>Vérifiez la catégorie proposée</strong>
            <p>La confiance est faible : choisissez la catégorie correcte pour continuer.</p>
            <div>{result.top2?.slice(0, 2).map((candidate) => <button key={candidate.category} onClick={() => chooseCategory(candidate)}>
              {candidate.label_fr || candidate.category} · {Math.round(candidate.prob * 100)}%
            </button>)}</div>
          </section>}
          {nearest && <p className="nearest-bin">Bac compatible le plus proche : {nearest.name} · {Math.round(nearest.distance)} m</p>}
          {ui.reportCta && <div className="eca-recommendation">
            <strong>Signalement recommandé</strong>
            <p>La proximité ou la gravité justifie de transmettre ce dépôt à la municipalité.</p>
            <button onClick={report}>Créer le signalement</button>
          </div>}
        </section>
      </>}
    </main>
    <nav className="bottom-nav">{nav.map(([id, icon, label]) => <button key={id} className={view === id ? 'active' : ''} onClick={() => setView(id)}><span>{icon}</span><small>{label}</small></button>)}</nav>
  </div>
}
