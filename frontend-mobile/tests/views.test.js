import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { Script } from 'node:vm'
import { after, before, test } from 'node:test'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import react from '@vitejs/plugin-react'
import { createServer } from 'vite'

let vite
let views
let eca

before(async () => {
  vite = await createServer({
    configFile: false,
    root: process.cwd(),
    plugins: [react()],
    server: { middlewareMode: true },
    appType: 'custom',
    logLevel: 'silent',
  })
  views = await vite.ssrLoadModule('/src/Views.jsx')
  eca = await vite.ssrLoadModule('/src/eca.js')
})

after(async () => {
  if (vite) await vite.close()
})

test('citizen dashboard renders profile and city indicators', () => {
  const html = renderToStaticMarkup(React.createElement(views.DashboardView, {
    profile: { name: 'Citoyen Démo', expertise: 'debutant', sorts_count: 3, tickets: 2, resolved_reports: 1 },
    kpis: {
      total: 50,
      resolution_rate_pct: 30,
      critical_open: 6,
      hotspot_clusters: 5,
      by_category: { plastique: 6 },
      by_zone: { 'Manouba Centre': 8 },
      evolution: [{ date: '2026-12-01', created: 3, resolved: 1 }],
    },
    openMap: () => {},
  }))

  assert.match(html, /Bonjour, Citoyen Démo/)
  assert.match(html, /Signalements de la ville/)
  assert.match(html, /30%/)
  assert.match(html, /Manouba Centre/)
})

test('ticket list renders a report and its history', () => {
  const html = renderToStaticMarkup(React.createElement(views.TicketsView, {
    tickets: [{
      id: 501,
      status_label: 'En traitement',
      category_label: 'Plastique',
      description: '[Démo] Bouteilles près du marché',
      priority: { label: 'haute', score: 72 },
      events: [{ to: 'signale', note: 'Signalement fictif', at: '2026-12-01T10:00:00' }],
    }],
    onRefresh: () => {},
  }))

  assert.match(html, /#501 · Plastique/)
  assert.match(html, /Bouteilles près du marché/)
  assert.match(html, /Signalement fictif/)
})

test('AI image collection view explains consent and renders annotated categories', () => {
  const html = renderToStaticMarkup(React.createElement(views.DatasetCollectionView, {
    stats: { total: 4, categories: [{ code: 'plastique', label: 'Plastique', count: 4 }] },
    loading: false,
    busy: false,
    error: '',
    onCollect: async () => ({ added: 1, duplicates: 0, total: 5 }),
  }))

  assert.match(html, /Collecte des images IA/)
  assert.match(html, /droit d’utiliser ces images/)
  assert.match(html, /informations privées/)
  assert.match(html, /Plastique · 4 image/)
})

test('municipal dashboard is present and its inline JavaScript parses', async () => {
  const file = new URL('../../dashboard-web/index.html', import.meta.url)
  const html = await readFile(file, 'utf8')
  const inlineScripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)]

  for (const id of ['map', 'chart', 'f-status', 'f-category', 'f-zone']) {
    assert.ok(html.includes(`id="${id}"`), `dashboard should contain #${id}`)
  }
  assert.ok(inlineScripts.length > 0, 'dashboard should include its application script')
  for (const [, source] of inlineScripts) {
    assert.doesNotThrow(() => new Script(source), 'dashboard JavaScript should be syntactically valid')
  }
  assert.match(html, /Démo locale/)
})

test('ECA uncertainty asks for category confirmation, then clears after validation', () => {
  const context = {
    binDist: 0,
    severity: 0,
    confidence: 0.55,
    expertise: 'intermediaire',
    lux: 0,
    speed: 0,
    network: 'online',
    zoneStatus: 'normal',
  }
  const first = eca.step(eca.initState(), context, 1000)
  assert.ok(first.state.R4.active)
  assert.equal(eca.derive({ R4: true }, context).showTop2, true)

  const validated = eca.step(first.state, { ...context, confidence: null }, 1100)
  assert.equal(validated.state.R4.active, false)
  assert.ok(validated.events.some((event) => event.id === 'R4' && event.type === 'off'))
})

test('ECA hotspot and network rules honor activation and recovery delays', () => {
  const context = {
    binDist: 0,
    severity: 0,
    confidence: null,
    expertise: 'intermediaire',
    lux: 0,
    speed: 0,
    network: 'offline',
    zoneStatus: 'hotspot',
  }
  const initial = eca.step(eca.initState(), context, 1000)
  assert.equal(initial.state.R2.active, false)
  assert.equal(initial.state.R6.active, true)

  const hotspotActive = eca.step(initial.state, context, 3000)
  assert.equal(hotspotActive.state.R2.active, true)

  const reconnecting = eca.step(hotspotActive.state, { ...context, zoneStatus: 'normal', network: 'online' }, 3100)
  assert.equal(reconnecting.state.R2.active, true)
  assert.equal(reconnecting.state.R6.active, true)
  const recovered = eca.step(reconnecting.state, { ...context, zoneStatus: 'normal', network: 'online' }, 6200)
  assert.equal(recovered.state.R2.active, false)
  assert.equal(recovered.state.R6.active, false)
})
