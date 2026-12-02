# Scénario de démonstration locale

Cette application est un prototype pédagogique : les profils, signalements, bacs,
coordonnées et règles de tri sont fictifs ou approximatifs. N'utilisez pas ces données
comme informations municipales vérifiées.

## Préparation

Suivre les commandes d'installation du [README](../README.md), puis lancer l'API
dans un terminal depuis `backend-api` :

```powershell
python -m app.seed
python -m uvicorn app.main:app --reload --port 8000
```

Dans un second terminal, depuis `frontend-mobile` :

```powershell
npm ci
npm test
npm run dev
```

Ouvrir :

- Espace citoyen : http://localhost:5173
- Dashboard municipal : http://localhost:8000/dashboard/
- Documentation de l'API : http://localhost:8000/docs
- Santé de l'API : http://localhost:8000/health

## Parcours suggéré

1. Sur l'accueil, présenter les statistiques, la progression et les données de démo.
2. Ouvrir **Tickets** et montrer le statut, la priorité et l'historique d'un signalement.
3. Ouvrir **Carte** et activer le mode GPS seulement si l'utilisateur accepte le partage
   de sa position. Sans GPS, la carte montre les équipements mais aucun itinéraire personnel.
4. Décrire un déchet, lancer l'analyse, puis envoyer un signalement fictif si nécessaire.
   L'action écrit dans la base SQLite locale.
5. Ouvrir le dashboard municipal pour filtrer les signalements et faire évoluer leur statut.

Le classificateur utilise l'heuristique locale tant qu'aucun modèle TFLite n'est installé.
Les en-têtes `X-Role` du dashboard servent uniquement à la démonstration et ne constituent
pas une authentification.

## Vérifications

- Backend : `python -m pytest -q tests` (depuis `backend-api`).
- Frontend : `npm test` et `npm run build` (depuis `frontend-mobile`).
- La CI GitHub exécute ces mêmes vérifications sur les branches `main` et les pull requests.

`python -m app.seed` ajoute les données de démo sans doublons. `python -m app.seed --reset`
supprime et recrée la base entière ; ne l'utiliser que si l'on souhaite repartir de zéro.
