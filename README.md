# Smart Manouba — Tri des déchets (étapes 1 et 2)
```bash
cd backend-api
python -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt
python -m app.seed                # enrichit la base sans supprimer les données existantes
# python -m app.seed --reset      # réinitialise toutes les données (destructif)
uvicorn app.main:app --reload --port 8000
```
Docs interactives : http://localhost:8000/docs — Tests : `python -m pytest -q tests`
Staff (changement de statut) : en-têtes `X-Role: agent_collecte`, `X-User-Id: u-agent-1`.
Le seed ajoute 36 signalements, 12 bacs et 4 profils fictifs identifiés « Démo » ; il peut être relancé sans créer de doublons.
Coordonnées et règles de tri : données de démonstration à valider.

## Démonstration locale

Pour lancer l'interface citoyenne et le dashboard municipal, suivre le
[scénario de démonstration](docs/DEMO.md). L'interface citoyenne se lance dans un second
terminal avec `cd frontend-mobile`, `npm ci`, puis `npm run dev`. Le dashboard est servi
par l'API à l'adresse http://localhost:8000/dashboard/.

## Tests

- Backend : `python -m pytest -q tests` depuis `backend-api`.
- Frontend : `npm test` puis `npm run build` depuis `frontend-mobile`.
- La CI GitHub exécute ces tests et le build sur les pull requests.
