# Smart Manouba — Tri des déchets : spécification (Étape 1)

## 1. Arborescence
```
smart-manouba-tri/
├── docs/                     ARCHITECTURE.md, DEMO.md (scénario de démo locale)
├── backend-api/              FastAPI + SQLite
│   ├── app/main.py           routes REST
│   ├── app/models.py         modèle de données SQLAlchemy
│   ├── app/schemas.py        schémas d'entrée Pydantic
│   ├── app/seed.py           données Manouba (zones, règles, bacs, tickets)
│   ├── app/services/         geo, priority, hotspots, context
│   └── tests/test_smoke.py
├── ai-service/               classification (heuristique + TFLite optionnel)
│   ├── ai_service/{labels,heuristic,tflite_backend,service}.py
│   ├── app.py                micro-service HTTP optionnel
│   └── models/               déposer waste_mobilenet.tflite ici
├── frontend-mobile/          étape 3 (app citoyenne + moteur ECA + simulateur)
└── dashboard-web/            étape 4 (Leaflet + KPIs + workflow)
```

## 2. Modèle de contexte unifié (JSON)
```json
{
  "user":     {"id": "u-citoyen-1", "role": "citoyen|agent_collecte|admin_municipal",
               "expertise": "debutant|intermediaire|expert", "intent": "trier|signaler",
               "history": {"sorts_count": 2, "reports_count": 0}},
  "platform": {"device": "mobile", "camera": true, "gps": {"lat": 36.8089, "lng": 10.0972, "accuracy_m": 8},
               "sensors": {"ambient_lux": 12000, "speed_mps": 0.4}, "battery_pct": 76,
               "network": "online|weak|offline"},
  "environment": {"zone": {"code": "manouba-centre", "name": "Manouba Centre", "status": "normal|hotspot"},
                  "local_rule": {"category": "plastique", "bin_label": "...", "instruction_short": "...", "steps": []},
                  "bins": {"availability": "disponible|plein|absent", "radius_m": 50, "nearest_compatible_available": {}},
                  "waste": {"category": "plastique", "confidence": 0.82,
                            "top2": [{"category": "plastique", "prob": 0.82}, {"category": "verre", "prob": 0.1}],
                            "severity": {"score": 0.4, "level": "faible|moyenne|elevee"}}},
  "adaptation": {"active_rules": ["R3"], "ui_mode": "standard|high_contrast", "density": "detailed|compact",
                 "explanations": [{"rule": "R3", "text": "...", "undo": true}]}
}
```
`/context/environment` (backend) fournit le bloc `environment` ; `user`, `platform` et `adaptation` sont gérés côté client (étape 3).

## 3. Modèle de données (SQLite)
| Table | Champs clés |
|---|---|
| zones | code, name, center_lat/lng, radius_m, is_hotspot, hotspot_reason |
| local_rules | zone_id, category, bin_label, pictogram, instruction_short, steps(JSON), reinforced_note |
| bins | zone_id, name, lat, lng, accepted_categories(JSON), status (disponible/plein/hors_service), fill_level |
| users | id, role, expertise, sorts_count, reports_count |
| tickets | client_uuid (idempotence), category, second_category, category_confidence, user_validated, severity_score/level, lat/lng, zone_id, status (signale→en_traitement→resolu), no_bin, in_hotspot, priority_score/label/breakdown, created_offline, timestamps |
| ticket_events | ticket_id, from_status, to_status, actor, note, at |

Priorité (0–100) = 40 % gravité + 20 % danger catégorie + 15 % bac absent/plein + 15 % hotspot + 10 % récurrence (tickets ouverts à ≤150 m). Libellés : ≥70 critique, ≥50 haute, ≥30 moyenne, sinon faible.
Hotspot = zone marquée hotspot OU cluster d'au moins 3 tickets ouverts dans 150 m sur 30 jours.

## 4. Table des règles ECA
| ID | Événement | Condition | Action | Hystérésis (anti-clignotement) | Explication affichée | Retour arrière |
|---|---|---|---|---|---|---|
| R1 | Résultat IA ou changement de position/état des bacs | gravité élevée (≥0.65) OU aucun bac compatible disponible à <50 m | Proposer en 1 tap un ticket priorisé Smart Manouba | Active si le bac compatible disponible le plus proche est à >50 m, se désactive à ≤40 m ; gravité : entrée ≥0.65, sortie <0.55 ; maintien 1,5 s | « Aucun bac adapté à moins de 50 m : signalez en 1 tap » | Bouton « Masquer » (pas de re-proposition 60 s) |
| R2 | Mise à jour GPS | position dans une zone/cluster hotspot | Alerte zone sensible, consigne renforcée, priorité du signalement augmentée | Entrée dans le rayon, sortie à +30 m ; maintien min. 10 s | « Zone sensible : dépôts récurrents, consigne renforcée » | « Ne plus alerter ici » |
| R3 | Capteur luminosité / mobilité | lux > 10 000 OU vitesse > 1,5 m/s | Mode fort contraste, gros boutons, texte synthétique, retour haptique/vocal | Entrée lux > 10 000, sortie < 7 000 ; vitesse entrée > 1,5, sortie < 0,8 m/s ; maintien min. 3 s | « Soleil/déplacement détecté : affichage simplifié » | Interrupteur « Affichage standard » |
| R4 | Fin de classification IA | confiance < 0,70 | Afficher les 2 catégories probables, validation rapide avant enregistrement | Entrée < 0,70, sortie ≥ 0,75 | « L'IA hésite (xx %) : confirmez la catégorie » | « Choisir une autre catégorie » / annuler |
| R5 | Ouverture de l'écran de tri / changement de profil | expertise = débutant → pictogrammes + étapes ; expert → vue compacte | Adapter la densité d'information | Pas de bascule en cours de session (promotion débutant→intermédiaire à 10 tris, évaluée au démarrage) | « Vue détaillée adaptée à votre niveau » | « Changer de vue » |
| R6 | Changement d'état réseau | réseau faible ou hors ligne | Signalement en file locale, synchronisation automatique au retour | Entrée immédiate ; sortie après 2 pings OK consécutifs sur ≥3 s | « Hors ligne : signalement mis en file (n en attente) » | « Envoyer maintenant » / annuler un élément de la file |

Résolution de conflits : R3 prévaut sur R5 pour la densité d'affichage (texte synthétique) ; R2 renforce R1 (priorité) sans la remplacer ; R6 ne bloque jamais R4 (la validation se fait localement).
Toutes les règles sont journalisées (règle, déclencheur, horodatage) pour la démonstration.

## 5. API (extraits)
`GET /context/environment?lat&lng&category` · `POST /classify` · `POST /tickets` · `POST /tickets/sync` · `GET /tickets` · `PATCH /tickets/{id}/status` (en-tête `X-Role`) · `GET /stats/kpis` · `GET /stats/hotspots` · `GET /zones` · `GET /rules?zone_id` · `GET /bins`
