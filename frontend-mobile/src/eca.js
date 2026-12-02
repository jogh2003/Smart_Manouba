// Moteur ECA (Événement–Condition–Action) avec hystérésis + délai de maintien (dwell) anti-clignotement.
// enter/exit = seuils distincts ; dwell = [ms avant activation, ms avant désactivation].
const pct = (x) => Math.round(x * 100)
export const RULES = {
  R1: { name: 'Bac absent / dépôt grave', dwell: [1500, 1500],
    enter: (c) => c.binDist > 50 || c.severity >= 0.65,
    exit: (c) => c.binDist <= 40 && c.severity < 0.55,
    why: (c) => c.binDist > 50
      ? `Aucun bac compatible disponible à moins de 50 m${isFinite(c.binDist) ? ` (le plus proche : ${c.binDist} m)` : ''}.`
      : `Gravité élevée détectée (${pct(c.severity)} %).` },
  R2: { name: 'Zone hotspot', dwell: [2000, 2000],
    enter: (c) => c.zoneStatus === 'hotspot', exit: (c) => c.zoneStatus !== 'hotspot',
    why: () => 'Zone sensible : dépôts récurrents. Consigne renforcée et priorité du signalement augmentée.' },
  R3: { name: 'Soleil / mobilité', dwell: [1500, 3000],
    enter: (c) => c.lux > 10000 || c.speed > 1.5, exit: (c) => c.lux < 7000 && c.speed < 0.8,
    why: (c) => `${c.lux > 10000 ? `Forte luminosité (${c.lux} lux)` : `Déplacement (${c.speed} m/s)`} : affichage simplifié, gros boutons, retour haptique/vocal.` },
  R4: { name: 'Confiance IA incertaine', dwell: [0, 0],
    enter: (c) => c.confidence != null && c.confidence < 0.70, exit: (c) => c.confidence == null || c.confidence >= 0.75,
    why: (c) => `L'IA hésite (${pct(c.confidence ?? 0)} %) : confirmez la catégorie avant enregistrement.` },
  R5: { name: 'Expertise utilisateur', dwell: [0, 0],
    enter: (c) => c.expertise !== 'intermediaire', exit: (c) => c.expertise === 'intermediaire',
    why: (c) => c.expertise === 'debutant' ? 'Profil débutant : pictogrammes et étapes détaillées.' : 'Profil expert : vue compacte directe.' },
  R6: { name: 'Mode dégradé réseau', dwell: [0, 3000],
    enter: (c) => c.network !== 'online', exit: (c) => c.network === 'online',
    why: (c) => `Réseau ou API ${c.network === 'offline' ? 'indisponible' : 'instable'} : signalements mis en file locale, synchronisation automatique au retour.` },
}
export const initState = () => Object.fromEntries(Object.keys(RULES).map((id) => [id, { active: false, pending: null, dismissed: false }]))

export function step(state, ctx, t) {
  const next = {}, events = []
  for (const [id, r] of Object.entries(RULES)) {
    const s = { ...state[id] }
    const want = s.active ? !r.exit(ctx) : r.enter(ctx)       // hystérésis : seuil d'entrée ≠ seuil de sortie
    if (want === s.active) s.pending = null
    else {
      if (!s.pending || s.pending.target !== want) s.pending = { target: want, since: t }
      if (t - s.pending.since >= r.dwell[want ? 0 : 1]) {       // maintien minimal avant bascule
        s.active = want; s.pending = null
        if (!want) s.dismissed = false                          // retour arrière réarmé à la sortie
        events.push({ t, id, type: want ? 'on' : 'off' })
      }
    }
    next[id] = s
  }
  return { state: next, events }
}
export const undoRule = (state, id) => ({ ...state, [id]: { ...state[id], dismissed: true } })  // contrôle utilisateur

// État d'interface déduit des règles actives
export function derive(on, ctx) {
  const hc = !!on.R3
  return { highContrast: hc, bigButtons: hc, synthetic: hc, showTop2: !!on.R4, hotspot: !!on.R2, reportCta: !!on.R1, offline: !!on.R6,
    density: hc ? 'compact' : on.R5 ? (ctx.expertise === 'debutant' ? 'detailed' : 'compact') : 'standard' }
}
