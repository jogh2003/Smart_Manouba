const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const j = async (p, o) => {
  const response = await fetch(BASE + p, o)
  if (!response.ok) {
    let message = `Erreur HTTP ${response.status}`
    if (response.headers.get('content-type')?.includes('application/json')) {
      const body = await response.json()
      if (typeof body?.detail === 'string') message = body.detail
    }
    throw new Error(message)
  }
  return response.json()
}
const post = (p, b) => j(p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) })
export const api = {
  health: () => j('/health'),
  datasetStats: () => j('/dataset/stats'),
  collectDatasetImage: (formData) => j('/dataset/images', { method: 'POST', body: formData }),
  zones: () => j('/zones'), bins: () => j('/bins'), rules: (id) => j('/rules?zone_id=' + id),
  env: (lat, lng, category) => j(`/context/environment?lat=${lat}&lng=${lng}${category ? `&category=${category}` : ''}`),
  classify: (fd) => j('/classify', { method: 'POST', body: fd }),
  ticket: (b) => post('/tickets', b), sync: (items) => post('/tickets/sync', { items }),
  tickets: (params = '') => j('/tickets' + params), kpis: () => j('/stats/kpis'), hotspots: () => j('/stats/hotspots'),
  profile: (id) => j('/users/' + id), registerSort: (id) => j('/users/' + id + '/sort', { method: 'POST' }),
}
export const FALLBACK_ZONES = [
  ['manouba-centre', 'Manouba Centre', 36.8089, 10.0972, false], ['denden', 'Den Den', 36.816, 10.108, false],
  ['campus', 'Campus de la Manouba', 36.819, 10.062, false], ['douar-hicher', 'Douar Hicher', 36.818, 10.085, true],
  ['oued-ellil', 'Oued Ellil', 36.827, 10.044, true], ['mornaguia', 'Mornaguia', 36.783, 10.01, false],
].map(([code, name, lat, lng, h], i) => ({ id: i + 1, code, name, center: { lat, lng }, is_hotspot: h }))

export function fileToB64(file, max = 800) {   // réduit la photo avant envoi
  return new Promise((res) => {
    const img = new Image()
    img.onload = () => {
      const k = Math.min(1, max / Math.max(img.width, img.height)), c = document.createElement('canvas')
      c.width = img.width * k; c.height = img.height * k
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height)
      res(c.toDataURL('image/jpeg', 0.7).split(',')[1])
    }
    img.src = URL.createObjectURL(file)
  })
}
// Repli local si l'API est injoignable (démo 100 % hors ligne)
export function localClassify(text, conf) {
  const t = text.toLowerCase(), cat = /bouteille|plastique|sachet/.test(t) ? 'plastique' : /carton|papier/.test(t) ? 'papier_carton' : 'tout_venant'
  const second = cat === 'plastique' ? 'verre' : 'plastique'
  return { engine: 'local', category: cat, label_fr: cat, confidence: conf, top2: [{ category: cat, label_fr: cat, prob: conf }, { category: second, label_fr: second, prob: +(1 - conf).toFixed(2) }],
    severity: { score: /dépôt|tas|gravats/.test(t) ? 0.75 : 0.35, level: 'moyenne' } }
}
