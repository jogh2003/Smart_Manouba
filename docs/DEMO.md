# Scénario de démonstration locale

> **Démo pédagogique uniquement.** Les profils, signalements, bacs, coordonnées et règles
> sont fictifs ou approximatifs. Les rôles `X-Role` sont simulés et ne constituent pas une
> authentification ; ne pas exposer l'application au réseau public.

Cette application est un prototype pédagogique : les profils, signalements, bacs,
coordonnées et règles de tri sont fictifs ou approximatifs. N'utilisez pas ces données
comme informations municipales vérifiées.

## Préparation

Suivre les commandes d'installation du [README](../README.md), puis lancer l'API
dans un terminal depuis `backend-api` :

```powershell
python -m app.seed
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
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
   de sa position. La géolocalisation n'est pas sollicitée tant que le contrôle GPS est
   désactivé. Sans GPS, la carte montre les équipements mais aucun itinéraire personnel.
4. Décrire un déchet, lancer l'analyse, puis envoyer un signalement fictif si nécessaire.
   L'action écrit dans la base SQLite locale.
5. Ouvrir le dashboard municipal pour filtrer les signalements et faire évoluer leur statut.
6. Dans **Carte**, utiliser « Simuler des conditions ECA (démo) » pour présenter les règles
   de hotspot, luminosité, vitesse, accessibilité et perte réseau. Les valeurs de luminosité
   et vitesse simulées sont identifiées comme telles dans l'interface.
7. Utiliser **Photos IA** pour ajouter des images d'entraînement : choisir une seule catégorie,
   sélectionner une ou plusieurs photos, puis confirmer les droits d'utilisation et l'absence
   de données personnelles. Le serveur local retire les métadonnées EXIF, convertit les images
   en JPEG et détecte les doublons. Les originaux ne sont pas envoyés vers GitHub.

Le classificateur utilise l'heuristique locale tant qu'aucun modèle TFLite entraîné n'est installé.
La collecte ne crée pas automatiquement le modèle : les étiquettes doivent être contrôlées,
les 11 catégories suffisamment représentées et les performances évaluées sur des images
indépendantes avant tout remplacement de l'heuristique.
Les en-têtes `X-Role` du dashboard servent uniquement à la démonstration et ne constituent
pas une authentification.
Le serveur Vite et l'API sont liés à `127.0.0.1`, et le CORS de l'API n'autorise que les
origines locales du frontend. Les fonds OpenStreetMap restent chargés depuis Internet.

## Entraînement IA optionnel

Le [README](../README.md) décrit le pipeline d'entraînement et les commandes de génération
locale. Les images Diffusers sont stockées séparément des photos réelles et ne servent jamais
à l'évaluation. La génération CPU peut être très lente ; le poste de démonstration ne contient
pas encore de corpus d'images ni de modèle entraîné.

## Vérifications

- Backend : `python -m pytest -q tests` (depuis `backend-api`).
- Frontend : `npm test` et `npm run build` (depuis `frontend-mobile`).
- La CI GitHub exécute ces mêmes vérifications sur les branches `main` et les pull requests.

`python -m app.seed` ajoute les données de démo sans doublons. `python -m app.seed --reset`
supprime et recrée la base entière ; ne l'utiliser que si l'on souhaite repartir de zéro.
