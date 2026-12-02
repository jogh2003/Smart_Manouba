# Smart Manouba — Démonstration locale de tri des déchets

> **Démo pédagogique uniquement.** Les profils, signalements, bacs, coordonnées et règles
> sont fictifs ou approximatifs. Les rôles `X-Role` sont simulés, sans authentification
> réelle : ne pas exposer cette application sur un réseau public.

```bash
cd backend-api
python -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt
python -m app.seed                # enrichit la base sans supprimer les données existantes
# python -m app.seed --reset      # réinitialise toutes les données (destructif)
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Docs interactives : http://localhost:8000/docs — Tests : `python -m pytest -q tests`
Staff (changement de statut) : en-têtes `X-Role: agent_collecte`, `X-User-Id: u-agent-1`.
Le seed ajoute 36 signalements, 12 bacs et 4 profils fictifs identifiés « Démo » ; il peut être relancé sans créer de doublons.
Coordonnées et règles de tri : données de démonstration à valider.

L'API CORS n'accepte que les origines locales `localhost:5173` et `127.0.0.1:5173`.
Les scripts `dev` et `preview` du frontend écoutent uniquement sur `127.0.0.1`.
Les fonds cartographiques OpenStreetMap nécessitent une connexion Internet et le navigateur
contacte leur service pour charger les tuiles.

Le moteur ECA est relié à l'application citoyenne. La section « Simuler des conditions ECA »
permet de présenter les scénarios de zone, luminosité et vitesse ; ces valeurs ne proviennent
pas de capteurs de luminosité du navigateur. La géolocalisation réelle reste désactivée tant
que l'utilisateur n'active pas explicitement son contrôle.

La classification reste heuristique tant qu'un modèle TFLite compatible n'a pas été entraîné
et installé. L'onglet « Photos IA » permet de constituer localement un jeu d'images annotées
pour les 11 catégories. Les fichiers collectés sont privés à la machine et exclus de Git.
Un modèle ne sera fiable qu'après collecte, contrôle des étiquettes et évaluation sur des
images distinctes de celles utilisées pour l'entraînement.

## Démonstration locale

Pour lancer l'interface citoyenne et le dashboard municipal, suivre le
[scénario de démonstration](docs/DEMO.md). L'interface citoyenne se lance dans un second
terminal avec `cd frontend-mobile`, `npm ci`, puis `npm run dev`. Le dashboard est servi
par l'API à l'adresse http://localhost:8000/dashboard/.

## Tests

- Backend : `python -m pytest -q tests` depuis `backend-api`.
- Frontend : `npm test` puis `npm run build` depuis `frontend-mobile`.
- La CI GitHub exécute ces tests et le build sur les pull requests.
