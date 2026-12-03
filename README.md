# SNEAKFLIP PUBLIC — package de lancement

Version publique préparée : site vitrine premium, catalogue réel (vide au départ), API, SQLite persistante, import CSV protégé, pages légales modèles, Docker et Blueprint Render.

## Lancer en local
```bash
cp .env.example .env
# remplace ADMIN_TOKEN par une chaîne aléatoire de 32 caractères minimum
docker compose up --build
```
Ouvre http://localhost:8000. Contrôle `/health`.

## Déploiement Render
1. Pousse le contenu du dossier dans un dépôt GitHub privé.
2. Dans Render, crée un nouveau Blueprint et connecte le dépôt.
3. Vérifie le plan Starter, le disque persistant `/data` et la variable `ADMIN_TOKEN` générée.
4. Déploie. Render fournit une URL `onrender.com`; ajoute ensuite ton domaine dans les réglages et configure les DNS.
5. Contrôle `/health`, les pages légales, puis teste l'import CSV.
Render documente le déploiement Docker et les disques persistants : https://render.com/docs/docker et https://render.com/docs/disks

## Importer des annonces
Depuis l'API, utiliser un client HTTP :
`POST /api/import/csv` avec `Authorization: Bearer <ADMIN_TOKEN>` et un multipart `file`.
Colonnes CSV : `name,size,price,resale,fees,source,url,condition,location,notes,id`
Les séparateurs virgule, point-virgule et tabulation sont détectés.

## API
- `GET /api/listings?q=&source=&size=&max_price=&min_margin=`
- `GET /api/stats`
- `GET /health`
- `POST /api/import/csv` (Bearer ADMIN_TOKEN)
- `POST /api/listings` (Bearer ADMIN_TOKEN)
- `POST /api/sync/json` (Bearer ADMIN_TOKEN)
- `DELETE /api/listings/{id}` (Bearer ADMIN_TOKEN)

## Obligatoire avant d'ouvrir au public
- Remplacer tous les champs `[À COMPLÉTER]` des mentions légales, de la confidentialité et des CGU.
- Faire vérifier les documents selon le statut de l'éditeur et les traitements réellement mis en place.
- Configurer le nom de domaine, l'adresse de contact et les sauvegardes.
- Si l'activité consiste à acheter pour revendre de façon habituelle, vérifier les obligations d'entreprise, fiscales, comptables et de consommation applicables en France.
- Faire valider les flux de données par chaque plateforme ou fournisseur. Vinted interdit les bots/scraping/crawling sans autorisation. Ne pas automatiser l'accès aux annonces de tiers en contournant ses protections.
- Aucun compte utilisateur n'est collecté par cette version ; les favoris restent locaux dans le navigateur.

## Statut de la collecte
L'application ne prétend pas disposer d'un flux Vinted/Leboncoin. Elle reçoit des annonces via import autorisé ou un connecteur tiers autorisé. Le point d'intégration `/api/sync/json` est disponible pour un job de synchronisation hébergé séparément. N'ajoute pas de flux ou de contenu sans droits suffisants.
