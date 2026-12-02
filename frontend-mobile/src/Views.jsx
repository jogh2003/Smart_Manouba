import { useEffect, useRef, useState } from 'react'

export function DashboardView({ kpis, openMap, profile }) {
  const status = kpis?.by_status || {}
  const evolution = kpis?.evolution || []
  const max = Math.max(1, ...evolution.flatMap((d) => [d.created, d.resolved]))
  return <div className="view-stack">
    <section className="hero"><div><small>MON IMPACT</small><h2>Bonjour, {profile?.name || 'Citoyen'}</h2><p>{profile?.expertise || 'débutant'} · {profile?.sorts_count || 0} tris</p></div><button className="primary-btn" onClick={openMap}>Voir la carte GPS</button></section>
    <div className="kpi-grid">
      <article><strong>{profile?.sorts_count || 0}</strong><span>Tris</span></article>
      <article><strong>{profile?.tickets || 0}</strong><span>Signalements</span></article>
      <article><strong>{profile?.resolved_reports || 0}</strong><span>Résolus</span></article>
      <article><strong>{kpis?.critical_open || 0}</strong><span>Critiques ouverts</span></article>
    </div>
    <section className="panel"><h3>Progression du niveau</h3><Progress value={profile?.sorts_count || 0}/></section>
    <section className="panel"><h3>Signalements de la ville</h3><div className="city-row"><div><b>{kpis?.total || 0}</b><span>total</span></div><div><b>{kpis?.resolution_rate_pct || 0}%</b><span>résolution</span></div><div><b>{kpis?.hotspot_clusters || 0}</b><span>clusters</span></div></div></section>
    <section className="panel"><h3>Créés / résolus sur 14 jours</h3><div className="chart">{evolution.map((d) => <div className="bar-group" key={d.date} title={d.date}><i className="created" style={{height:`${d.created/max*90}px`}}/><i className="resolved" style={{height:`${d.resolved/max*90}px`}}/></div>)}</div></section>
    <section className="panel"><h3>Répartition</h3><div className="chips-list">{Object.entries(kpis?.by_category || {}).map(([k,v]) => <span key={k}>{k} <b>{v}</b></span>)}</div><div className="chips-list">{Object.entries(kpis?.by_zone || {}).map(([k,v]) => <span key={k}>{k} <b>{v}</b></span>)}</div></section>
  </div>
}

function Progress({ value }) {
  const target = value >= 30 ? 30 : value >= 10 ? 30 : 10
  const start = value >= 30 ? 30 : value >= 10 ? 10 : 0
  const pct = Math.min(100, Math.round((value-start)/(target-start)*100))
  return <div className="progress"><div style={{width:`${pct}%`}}/><small>{value} / {target} tris</small></div>
}

export function TicketsView({ tickets, onRefresh }) {
  useEffect(() => { const id=setInterval(onRefresh,10000); return()=>clearInterval(id)}, [onRefresh])
  if (!tickets.length) return <div className="empty"><b>Aucun ticket pour le moment</b><p>Vos signalements apparaîtront ici.</p></div>
  return <div className="view-stack"><div className="view-title"><h2>Mes tickets</h2><button className="ghost-btn" onClick={onRefresh}>Actualiser</button></div>{tickets.map((t)=><article className="ticket-card" key={t.id}><div><span className="ticket-status">{t.status_label}</span><h3>#{t.id} · {t.category_label || t.category}</h3><p>{t.description || t.zone}</p></div><div className="ticket-badges"><b>{t.priority?.label}</b><span>{t.priority?.score}/100</span></div><TicketHistory events={t.events}/></article>)}</div>
}

function TicketHistory({ events }) {
  return <details><summary>Historique</summary><div className="timeline">{(events||[]).map((e,i)=><p key={i}><b>{e.to}</b><small>{e.note || ''} · {new Date(e.at).toLocaleString('fr-FR')}</small></p>)}</div></details>
}

export function ProfileView({ profile, onSort }) {
  const [busy,setBusy]=useState(false)
  const sort=async()=>{setBusy(true);await onSort();setBusy(false)}
  return <div className="view-stack profile"><div className="profile-avatar">{(profile?.name||'C').charAt(0)}</div><h2>{profile?.name || 'Citoyen'}</h2><span className="expertise">{profile?.expertise || 'débutant'}</span>
    <div className="profile-stat"><div><b>{profile?.sorts_count || 0}</b><span>Tris validés</span></div><div><b>{profile?.reports_count || 0}</b><span>Signalements</span></div></div>
    <button className="sort-btn" disabled={busy} onClick={sort}>♻️ J’ai trié</button>
    <section className="panel"><h3>Progression</h3><Progress value={profile?.sorts_count || 0}/><p>10 tris : intermédiaire · 30 tris : expert</p></section>
  </div>
}

export function DatasetCollectionView({ stats, loading, busy, error, onCollect }) {
  const [category, setCategory] = useState('')
  const [files, setFiles] = useState([])
  const [usageConfirmed, setUsageConfirmed] = useState(false)
  const [privacyConfirmed, setPrivacyConfirmed] = useState(false)
  const [notice, setNotice] = useState('')
  const fileInput = useRef(null)
  const categories = stats?.categories || []

  useEffect(() => {
    if (!category && categories.length) setCategory(categories[0].code)
  }, [category, categories])

  async function submit(event) {
    event.preventDefault()
    if (!files.length || !category || !usageConfirmed || !privacyConfirmed) {
      setNotice('Choisissez une catégorie, des photos et confirmez les deux points de contrôle.')
      return
    }
    if (files.length > 20) {
      setNotice('Sélectionnez au maximum 20 photos par lot.')
      return
    }
    try {
      const result = await onCollect(files, category, usageConfirmed, privacyConfirmed)
      const added = `${result.added} image(s) enregistrée(s)`
      const duplicate = result.duplicates ? `, ${result.duplicates} doublon(s) ignoré(s)` : ''
      setNotice(`${added}${duplicate} · total local : ${result.total}`)
      setFiles([])
      setUsageConfirmed(false)
      setPrivacyConfirmed(false)
      if (fileInput.current) fileInput.current.value = ''
    } catch (error) {
      setNotice(error.message || 'Échec de l’enregistrement des images.')
    }
  }

  return <div className="view-stack collection-view">
    <div className="view-title"><h2>Collecte des images IA</h2></div>
    <section className="panel collection-intro">
      <strong>Contribution locale au jeu d’entraînement</strong>
      <p>Les images restent sur cette machine. Chaque photo doit montrer clairement un seul déchet correspondant à la catégorie choisie.</p>
      <small>N’ajoutez pas de visages, plaques, adresses ou images sans autorisation. Les images et leurs métadonnées EXIF ne sont pas publiées dans GitHub.</small>
    </section>
    <form className="panel collection-form" onSubmit={submit}>
      <label>Catégorie à annoter
        <select value={category} onChange={(event) => setCategory(event.target.value)} disabled={loading || !categories.length} required>
          {categories.map((item) => <option key={item.code} value={item.code}>{item.label} · {item.count} image(s)</option>)}
        </select>
      </label>
      <label>Photos (JPEG, PNG ou WEBP, 8 Mo maximum par image)
        <input ref={fileInput} type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={(event) => setFiles(Array.from(event.target.files || []))} />
      </label>
      <p className="collection-selection">{files.length ? `${files.length} photo(s) sélectionnée(s)` : 'Aucune photo sélectionnée'}</p>
      <label className="collection-check">
        <input type="checkbox" checked={usageConfirmed} onChange={(event) => setUsageConfirmed(event.target.checked)} />
        J’ai le droit d’utiliser ces images pour entraîner ce modèle.
      </label>
      <label className="collection-check">
        <input type="checkbox" checked={privacyConfirmed} onChange={(event) => setPrivacyConfirmed(event.target.checked)} />
        Les images ne contiennent pas de personnes identifiables ni d’informations privées.
      </label>
      <button className="sort-btn" type="submit" disabled={busy || loading || !files.length}>
        {busy ? 'Enregistrement local…' : `Ajouter ${files.length || ''} image(s)`}
      </button>
      {notice && <p className="collection-notice" role="status">{notice}</p>}
      {error && <p className="collection-error" role="alert">{error}</p>}
    </form>
    <section className="panel collection-progress">
      <h3>État du jeu de données</h3>
      {loading && <p>Chargement des statistiques…</p>}
      {stats && <>
        <p><strong>{stats.total}</strong> image(s) locale(s), répartie(s) par catégorie :</p>
        <div className="collection-counts">{categories.map((item) => <div key={item.code}>
          <span>{item.label}</span><b>{item.count}</b>
        </div>)}</div>
      </>}
    </section>
  </div>
}
