import { useEffect, useRef, useState } from 'react'
import MapView from './MapView.jsx'
import { DashboardView, TicketsView, ProfileView } from './Views.jsx'
import { api, FALLBACK_ZONES, fileToB64, localClassify } from './api'
import { watchPosition, nearestCompatibleBin } from './gps'

const USER_ID='u-citoyen-1', Q_KEY='sm_queue'
const loadQueue=()=>{try{return JSON.parse(localStorage.getItem(Q_KEY)||'[]')}catch{return []}}

export default function AdvancedApp(){
  const [view,setView]=useState('dashboard')
  const [zones,setZones]=useState(FALLBACK_ZONES),[bins,setBins]=useState([]),[tickets,setTickets]=useState([]),[kpis,setKpis]=useState(null)
  const [profile,setProfile]=useState(null),[queue,setQueue]=useState(loadQueue)
  const [realGps,setRealGps]=useState(false),[position,setPosition]=useState(null),[gpsError,setGpsError]=useState('')
  const [category,setCategory]=useState(''),[result,setResult]=useState(null),[text,setText]=useState(''),[file,setFile]=useState(null)
  const [rules,setRules]=useState([]),[toast,setToast]=useState(''),[offline,setOffline]=useState(!navigator.onLine)
  const [simZone,setSimZone]=useState('manouba-centre'),[selectedBin,setSelectedBin]=useState(null)

  const refreshAll=async()=>{await Promise.all([api.profile(USER_ID).then(setProfile).catch(()=>{}),api.kpis().then(setKpis).catch(()=>{}),api.tickets(`?user_id=${USER_ID}`).then(setTickets).catch(()=>{})])}

  useEffect(()=>{Promise.all([api.zones(),api.bins(),api.profile(USER_ID),api.kpis(),api.tickets(`?user_id=${USER_ID}`)]).then(([z,b,p,k,t])=>{setZones(z);setBins(b);setProfile(p);setKpis(k);setTickets(t)}).catch(()=>{});refreshAll();const id=setInterval(refreshAll,10000);return()=>clearInterval(id)},[])
  useEffect(()=>{const on=()=>setOffline(!navigator.onLine),off=()=>setOffline(!navigator.onLine);window.addEventListener('online',on);window.addEventListener('offline',off);return()=>{window.removeEventListener('online',on);window.removeEventListener('offline',off)}},[])

  useEffect(()=>{if(!realGps)return watchPosition((p)=>setPosition(p),(e)=>setGpsError(e));setGpsError('');const stop=watchPosition((p)=>setPosition(p),(e)=>setGpsError(e));return stop},[realGps])

  useEffect(()=>{if(!position)return;api.env(position.lat,position.lng,result?.category).then((e)=>{const z=zones.find(x=>x.id===e.zone?.id);if(z)setSimZone(z.code);setRules(e.rules||[]) }).catch(()=>{})},[position,result?.category,zones])

  useEffect(()=>{if(!offline||!queue.length)return;api.sync(queue).then((r)=>{const ok=new Set(r.results.filter(x=>x.ok).map(x=>x.client_uuid));const remaining=queue.filter(x=>!ok.has(x.client_uuid));setQueue(remaining);localStorage.setItem(Q_KEY,JSON.stringify(remaining));if(r.synced)setToast(`✅ ${r.synced} signalement(s) synchronisé(s)`);refreshAll()}).catch(()=>{})},[offline])

  const keepQueue=(q)=>{setQueue(q);localStorage.setItem(Q_KEY,JSON.stringify(q))}
  const zone=zones.find(z=>z.code===simZone)||zones[0]

  async function analyse(){
    const fd=new FormData();if(file)fd.append('image',file);fd.append('text',text)
    let r;try{if(offline)throw 0;r=await api.classify(fd)}catch{r=localClassify(text,.8)}
    setResult({...r,validated:r.confidence>=.7});setCategory(r.category)
  }
  async function report(){
    const pos=position||zone?.center;if(!pos){setToast('Position indisponible');return}
    const body={client_uuid:crypto.randomUUID(),user_id:USER_ID,lat:pos.lat,lng:pos.lng,description:text,image_b64:file?await fileToB64(file):null,category:result?.category,confidence:result?.confidence,user_validated:!!result?.validated,severity_score:result?.severity?.score,severity_level:result?.severity?.level,created_offline:offline,created_at_client:new Date().toISOString()}
    if(!body.category)delete body.category
    if(offline){keepQueue([...queue,body]);setToast(`📥 Hors ligne · ${queue.length+1} en attente`);return}
    try{const t=await api.ticket(body);setToast(`Ticket #${t.id} créé · priorité ${t.priority?.label}`);refreshAll()}catch{keepQueue([...queue,body]);setToast('📥 API injoignable · mis en file')}
  }
  async function registerSort(){try{const p=await api.registerSort(USER_ID);setProfile(p);setToast(`Profil mis à jour · ${p.expertise}`)}catch{setToast('Impossible d’enregistrer le tri')}}

  const nearest=position?nearestCompatibleBin(position,bins,result?.category||category):null
  const nav=[['dashboard','🏠','Accueil'],['map','🗺️','Carte'],['tickets','📋','Tickets'],['profile','👤','Profil']]
  return <div className="advanced-app">
    <header className="app-header"><div><small>SMART MANOUBA</small><h1>Mon espace citoyen</h1></div><span className={`network ${offline?'offline':''}`}>{offline?'Hors ligne':'En ligne'}</span></header>
    {toast&&<button className="toast" onClick={()=>setToast('')}>{toast}</button>}
    <main className="app-content">
      {view==='dashboard'&&<DashboardView kpis={kpis} profile={profile} openMap={()=>setView('map')}/>}
      {view==='tickets'&&<TicketsView tickets={tickets} onRefresh={refreshAll}/>}
      {view==='profile'&&<ProfileView profile={profile} onSort={registerSort}/>}
      {view==='map'&&<><section className="gps-panel"><label className="gps-toggle"><input type="checkbox" checked={realGps} onChange={e=>setRealGps(e.target.checked)} />🛰️ Mode réel (GPS + profil)</label>{position&&<div><b>Position live</b> · précision {Math.round(position.accuracy||0)} m · vitesse {position.speed==null?'—':(position.speed*3.6).toFixed(1)+' km/h'}{gpsError&&<span className="gps-error"> · {gpsError}</span>}</div>}</section>
        <MapView position={realGps?position:null} bins={bins} tickets={tickets} zones={zones} category={category||result?.category} selectedBin={selectedBin} onSelectBin={setSelectedBin}/>
        <section className="compose-card"><h3>Analyser et signaler</h3><input className="txt" value={text} onChange={e=>setText(e.target.value)} placeholder="Décrivez le déchet…"/><label className="upload-btn">📷 Ajouter une photo<input type="file" accept="image/*" hidden onChange={e=>setFile(e.target.files[0])}/></label><div className="action-row"><button onClick={analyse}>Analyser</button><button className="report" onClick={report}>📣 Signaler</button></div>{result&&<div className="analysis"><b>{result.label_fr||result.category}</b> · {Math.round((result.confidence||0)*100)}% {rules.length>0&&<span>· règles locales disponibles</span>}</div>}</section>
      </>}
    </main>
    <nav className="bottom-nav">{nav.map(([id,icon,label])=> <button key={id} className={view===id?'active':''} onClick={()=>setView(id)}><span>{icon}</span><small>{label}</small></button>)}</nav>
  </div>
}
