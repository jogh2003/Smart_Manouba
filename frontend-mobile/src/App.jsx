import { useEffect, useRef, useState } from 'react'
import { RULES, initState, step, undoRule, derive } from './eca'
import { api, FALLBACK_ZONES, fileToB64, localClassify } from './api'
import MapView from './MapView.jsx'
import { DashboardView, TicketsView, ProfileView } from './Views.jsx'

const BIN_DIST = { disponible: 20, plein: 120, absent: Infinity }   // bac compatible disponible le plus proche (m)
const Q_KEY = 'sm_queue'
const loadQ = () => { try { return JSON.parse(localStorage.getItem(Q_KEY) || '[]') } catch { return [] } }

export default function App() {
  const [zones, setZones] = useState(FALLBACK_ZONES)
  const [sim, setSimState] = useState({ zone: 'manouba-centre', hotspot: false, lux: 3000, speed: 0, bins: 'disponible',
    force: true, conf: 0.85, offline: false, expertise: 'debutant', realGps: false })
  const set = (p) => setSimState((s) => ({ ...s, ...p }))
  const [intent, setIntent] = useState('trier')
  const [file, setFile] = useState(null), [text, setText] = useState('')
  const [result, setResult] = useState(null)            // résultat IA (+ validated)
  const [rules, setRules] = useState({})                // règles locales par zone
  const [ticket, setTicket] = useState(null), [toast, setToast] = useState('')
  const [queue, setQueue] = useState(loadQ), [log, setLog] = useState([])
  const [drawer, setDrawer] = useState(false), [preview, setPreview] = useState('adapted')
  const eng = useRef(initState()), [, bump] = useState(0)

  const zone = zones.find((z) => z.code === sim.zone) || zones[0]
  const ctx = { expertise: sim.expertise, lux: sim.lux, speed: sim.speed, network: sim.offline ? 'offline' : 'online',
    zoneStatus: sim.hotspot ? 'hotspot' : 'normal', binDist: BIN_DIST[sim.bins], severity: result?.severity.score ?? 0,
    confidence: result && !result.validated ? result.confidence : null }
  const ctxRef = useRef(ctx); ctxRef.current = ctx

  // ---- boucle ECA : à chaque changement de contexte + tick 400 ms (pour les délais de maintien)
  const run = () => {
    const r = step(eng.current, ctxRef.current, Date.now()); eng.current = r.state
    if (r.events.length) { setLog((l) => [...r.events.map((e) => ({ ...e, txt: `${e.id} ${e.type === 'on' ? 'activée' : 'désactivée'} – ${RULES[e.id].name}` })), ...l].slice(0, 25)); bump((v) => v + 1) }
  }
  const key = JSON.stringify(ctx)
  useEffect(run, [key])
  useEffect(() => { const id = setInterval(run, 400); return () => clearInterval(id) }, [])

  const on = {}
  for (const id of Object.keys(RULES)) on[id] = preview === 'adapted' && eng.current[id].active && !eng.current[id].dismissed
  const ui = derive(on, ctx)
  const undo = (id) => { eng.current = undoRule(eng.current, id); bump((v) => v + 1) }

  // ---- données backend (avec repli local)
  useEffect(() => { api.zones().then((z) => setZones(z.map((x) => ({ ...x })))).catch(() => {}) }, [])
  useEffect(() => {
    set({ hotspot: zone.is_hotspot })
    api.env(zone.center.lat, zone.center.lng).then((e) => set({ hotspot: e.hotspot.is_hotspot, bins: e.bins.availability })).catch(() => {})
    api.rules(zone.id).then((r) => setRules((p) => ({ ...p, [zone.id]: Object.fromEntries(r.map((x) => [x.category, x])) }))).catch(() => {})
  }, [sim.zone, zones.length])

  // ---- synchronisation automatique de la file (R6) quand le réseau revient (R6 désactivée)
  useEffect(() => {
    if (queue.length && ctx.network === 'online' && !eng.current.R6.active) {
      api.sync(queue).then((r) => { const ok = new Set(r.results.filter((x) => x.ok).map((x) => x.client_uuid)); keepQ(queue.filter((q) => !ok.has(q.client_uuid))); setToast(`✅ ${r.synced} signalement(s) synchronisé(s)`) }).catch(() => {})
    }
  }, [queue.length, ctx.network, eng.current.R6.active])
  const keepQ = (q) => { setQueue(q); localStorage.setItem(Q_KEY, JSON.stringify(q)) }

  const feedback = (msg) => { if (ui.highContrast) { navigator.vibrate?.(200); window.speechSynthesis?.speak(new SpeechSynthesisUtterance(msg)) } }

  // ---- actions
  async function analyse() {
    setTicket(null); setToast('')
    const fd = new FormData(); if (file) fd.append('image', file); fd.append('text', text)
    if (sim.force) fd.append('force_confidence', sim.conf)
    let r; try { if (sim.offline) throw 0; r = await api.classify(fd) } catch { r = localClassify(text, sim.force ? sim.conf : 0.8) }
    setResult({ ...r, validated: r.confidence >= 0.7 }); feedback('Analyse terminée')
  }
  const choose = (cat) => { setResult((r) => ({ ...r, category: cat, validated: true })); feedback('Catégorie confirmée') }

  async function report() {
    const pos = sim.realGps && navigator.geolocation ? await new Promise((ok) => navigator.geolocation.getCurrentPosition((p) => ok({ lat: p.coords.latitude, lng: p.coords.longitude }), () => ok(zone.center))) : zone.center
    const body = { client_uuid: crypto.randomUUID(), user_id: 'u-citoyen-1', lat: pos.lat, lng: pos.lng, description: text,
      image_b64: file ? await fileToB64(file) : null, category: result?.category, second_category: result?.top2?.[1]?.category,
      confidence: result?.confidence, user_validated: !!result?.validated, severity_score: result?.severity.score, severity_level: result?.severity.level,
      force_hotspot: sim.hotspot, created_at_client: new Date().toISOString() }
    if (!body.category) delete body.category
    if (sim.offline || eng.current.R6.active) { keepQ([...queue, body]); setToast(`📥 Hors ligne : signalement mis en file (${queue.length + 1} en attente)`); feedback('Signalement en file'); return }
    try { setTicket(await api.ticket(body)); feedback('Signalement envoyé') } catch { keepQ([...queue, body]); setToast('📥 API injoignable : mis en file') }
  }

  const rule = result && (rules[zone.id]?.[result.category] || { bin_label: 'Bac adapté', pictogram: '♻️', instruction_short: 'Suivre la consigne locale.', steps: [] })
  const top2 = result?.top2 || []

  return (
    <div className={`app ${ui.highContrast ? 'hc' : ''}`}>
      <header><b>Smart Manouba</b> · Tri<span className="zone">{zone.name}{sim.hotspot ? ' ⚠️' : ''}</span>
        <button className="ghost" onClick={() => setPreview(preview === 'adapted' ? 'standard' : 'adapted')}>{preview === 'adapted' ? 'Voir standard' : 'Voir adapté'}</button></header>

      <div className="chips">{Object.keys(RULES).map((id) => <span key={id} className={`chip ${on[id] ? 'on' : ''}`} title={RULES[id].name}>{id}</span>)}
        {queue.length > 0 && <span className="chip on">📥 {queue.length}</span>}<span className="chip">{preview === 'adapted' ? 'AVANT ▸ APRÈS' : 'AVANT (standard)'}</span></div>

      {/* R2 : alerte hotspot */}
      {ui.hotspot && <Banner id="R2" ctx={ctx} undo={undo} tone="warn" title="⚠️ Zone sensible" />}
      {ui.offline && <Banner id="R6" ctx={ctx} undo={undo} tone="info" title="📴 Mode dégradé" />}
      {on.R3 && <Banner id="R3" ctx={ctx} undo={undo} tone="info" title="☀️ Affichage simplifié" undoLabel="Affichage standard" />}
      {on.R5 && <Banner id="R5" ctx={ctx} undo={undo} tone="info" title="👤 Vue adaptée" undoLabel="Changer de vue" compact />}

      <nav className="tabs">{['trier', 'signaler'].map((t) => <button key={t} className={intent === t ? 'sel' : ''} onClick={() => setIntent(t)}>{t === 'trier' ? '♻️ Trier' : '📣 Signaler'}</button>)}</nav>

      <section className="card">
        <label className="btn big file">📷 Photographier / choisir<input type="file" accept="image/*" capture="environment" hidden onChange={(e) => setFile(e.target.files[0])} /></label>
        {file && <small>📎 {file.name}</small>}
        {!ui.synthetic && <input className="txt" placeholder="Description (ex. bouteille en plastique, dépôt anarchique…)" value={text} onChange={(e) => setText(e.target.value)} />}
        <button className="btn primary big" onClick={analyse}>🔍 Analyser</button>
      </section>

      {result && (
        <section className="card">
          {/* R4 : confiance incertaine */}
          {ui.showTop2 ? (
            <div><Banner id="R4" ctx={ctx} undo={undo} tone="warn" title="🤔 Confirmez" undoLabel="Annuler" />
              <div className="row">{top2.map((c) => <button key={c.category} className="btn big" onClick={() => choose(c.category)}>{c.label_fr}<small> {Math.round(c.prob * 100)} %</small></button>)}</div></div>
          ) : (
            <div>
              <h2>{rule.pictogram} {result.label_fr}{!ui.synthetic && <small> · confiance {Math.round(result.confidence * 100)} %</small>}</h2>
              {/* R5 / R3 : densité d'information */}
              {ui.density === 'detailed' && <><p><b>{rule.bin_label}</b></p><ol>{(rule.steps.length ? rule.steps : ['Suivre la consigne locale']).map((s) => <li key={s}>{s}</li>)}</ol></>}
              {ui.density === 'standard' && <><p><b>{rule.bin_label}</b></p><p>{rule.instruction_short}</p></>}
              {ui.density === 'compact' && <p><b>→ {rule.bin_label}</b>{!ui.synthetic && ` — ${rule.instruction_short}`}</p>}
              {ui.hotspot && !ui.synthetic && <p className="note">{rule.reinforced_note || 'Zone sensible : ne rien laisser au sol.'}</p>}
            </div>)}
          {/* R1 : bac absent / dépôt grave */}
          {ui.reportCta && !ui.showTop2 && <div className="cta"><Banner id="R1" ctx={ctx} undo={undo} tone="warn" title="🚨 Signalement recommandé" undoLabel="Masquer" />
            <button className="btn danger big" onClick={report}>📣 Signaler en 1 tap{ui.hotspot ? ' (priorité ↑)' : ''}</button></div>}
        </section>)}

      {intent === 'signaler' && !ui.reportCta && !ui.showTop2 && <button className="btn danger big" onClick={report}>📣 Créer un signalement</button>}
      {toast && <div className="toast" onClick={() => setToast('')}>{toast}</div>}
      {ticket && <section className="card ok"><b>Ticket #{ticket.id}</b> · {ticket.status_label}<br />Priorité <b>{ticket.priority.label}</b> ({ticket.priority.score}/100){ticket.in_hotspot && ' · boost hotspot'}{ticket.no_bin && ' · aucun bac proche'}</section>}

      <button className="fab" onClick={() => setDrawer(!drawer)}>⚙️ Simulation</button>
      {drawer && <Simulator sim={sim} set={set} zones={zones} eng={eng.current} log={log} on={on} />}
    </div>
  )
}

function Banner({ id, ctx, undo, tone, title, undoLabel = 'Retour arrière', compact }) {
  return <div className={`banner ${tone}`}><div><b>{title}</b>{!compact && <small> {id}</small>}<br /><span>Pourquoi : {RULES[id].why(ctx)}</span></div>
    <button className="ghost" onClick={() => undo(id)}>↩ {undoLabel}</button></div>
}

function Simulator({ sim, set, zones, eng, log, on }) {
  const R = (label, el) => <label className="sim">{label}{el}</label>
  return (
    <aside className="drawer"><h3>Panneau de simulation</h3>
      {R('Zone', <select value={sim.zone} onChange={(e) => set({ zone: e.target.value })}>{zones.map((z) => <option key={z.code} value={z.code}>{z.name}</option>)}</select>)}
      {R('Hotspot', <input type="checkbox" checked={sim.hotspot} onChange={(e) => set({ hotspot: e.target.checked })} />)}
      {R(`Luminosité : ${sim.lux} lux`, <input type="range" min="0" max="30000" step="500" value={sim.lux} onChange={(e) => set({ lux: +e.target.value })} />)}
      {R(`Vitesse : ${sim.speed} m/s`, <input type="range" min="0" max="4" step="0.1" value={sim.speed} onChange={(e) => set({ speed: +e.target.value })} />)}
      {R('Bacs à proximité', <select value={sim.bins} onChange={(e) => set({ bins: e.target.value })}><option value="disponible">disponible</option><option value="plein">plein</option><option value="absent">absent</option></select>)}
      {R('Forcer confiance IA', <input type="checkbox" checked={sim.force} onChange={(e) => set({ force: e.target.checked })} />)}
      {R(`Confiance : ${sim.conf}`, <input type="range" min="0.3" max="0.99" step="0.01" value={sim.conf} onChange={(e) => set({ conf: +e.target.value })} />)}
      {R('Mode hors ligne', <input type="checkbox" checked={sim.offline} onChange={(e) => set({ offline: e.target.checked })} />)}
      {R('Expertise', <select value={sim.expertise} onChange={(e) => set({ expertise: e.target.value })}><option value="debutant">débutant</option><option value="intermediaire">intermédiaire</option><option value="expert">expert</option></select>)}
      {R('GPS réel', <input type="checkbox" checked={sim.realGps} onChange={(e) => set({ realGps: e.target.checked })} />)}
      <h4>État des règles</h4>
      {Object.keys(RULES).map((id) => <div key={id}>{eng[id].active ? '🟢' : '⚪'} {id} {RULES[id].name}{eng[id].pending ? ' ⏳' : ''}{eng[id].dismissed ? ' ↩' : ''}</div>)}
      <h4>Journal</h4><div className="log">{log.map((l, i) => <div key={i}>{new Date(l.t).toLocaleTimeString()} {l.txt}</div>)}</div>
    </aside>)
}
