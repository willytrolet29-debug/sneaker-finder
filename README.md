# SNEAKFLIP — version finale du projet

Application web de suivi d'annonces sneakers avec tableau de bord, calculateur de marge, import CSV et synchronisation JSON pour flux autorisés.

## Lancer en local

```bash
python -m venv .venv
source .venv/bin/activate  # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
export ADMIN_TOKEN="remplace-par-un-secret-aleatoire"
uvicorn app.main:app --reload
```
Ouvre http://127.0.0.1:8000

## Déploiement Render

1. Pousse le contenu du dépôt GitHub (le dossier `app/` doit être à la racine du dépôt).
2. Sur Render, crée ou conserve un service **Docker**.
3. Définis `ADMIN_TOKEN` comme variable secrète (Render peut en générer une).
4. Définis `DATA_DIR=/data` et monte un disque persistant sur `/data`.
5. Déploie. Le contrôle de santé est `/health`.

## Import CSV

Depuis la section « Importer » de l'interface, sélectionne un CSV et saisis ton `ADMIN_TOKEN`. Colonnes obligatoires : `title`, `buy_price`.

Colonnes facultatives : `source`, `source_id`, `brand`, `size`, `condition`, `url`, `image_url`, `shipping`, `fees`, `resale_price`.

Exemple :

```csv
title,brand,size,buy_price,shipping,fees,resale_price,source,source_id
Air Jordan 1 Retro High,Jordan,42,85,6,4,145,csv,aj1-001
```

## Synchronisation JSON

Endpoint `POST /api/sync/json`, authentification `Authorization: Bearer ADMIN_TOKEN`.

```json
{
  "items": [
    {
      "source": "mon_flux_autorise",
      "source_id": "ref-123",
      "title": "Air Jordan 1 Retro High",
      "brand": "Jordan",
      "size": "42",
      "buy_price": 85,
      "shipping": 6,
      "fees": 4,
      "resale_price": 145,
      "url": "https://exemple.com/annonce"
    }
  ]
}
```

`source_id` permet la mise à jour/déduplication d'une annonce au lieu de créer un doublon. Le connecteur doit être un flux ou une API pour lesquels tu disposes d'une autorisation.

## API

- `GET /health` — santé du service
- `GET /api/config` — configuration publique non secrète
- `GET /api/listings?q=&brand=&min_profit=&sort=profit|roi|newest`
- `GET /api/stats`
- `POST /api/listings` — ajout manuel (admin)
- `DELETE /api/listings/{id}` — suppression (admin)
- `POST /api/import/csv` — import CSV (admin)
- `POST /api/sync/json` — synchronisation JSON (admin)

## Sécurité et limites à connaître

- Ne partage jamais `ADMIN_TOKEN`, et ne le colle pas dans un dépôt public.
- Les annonces et estimations proviennent des données que tu importes. Le site ne récupère pas automatiquement les annonces Vinted/Leboncoin.
- N'utilise que des API, exports ou flux pour lesquels tu as une autorisation. Pas de contournement de protections ni de scraping contraire aux conditions des plateformes.
- Le bénéfice net est une estimation simple : prix de revente moins achat, livraison et frais renseignés. Les frais non renseignés et la fiscalité ne sont pas estimés.
- Avant une exploitation commerciale publique, complète les mentions légales, politique de confidentialité et coordonnées de l'éditeur selon ta situation. Ne publie pas de coordonnées fictives.

## Structure

```text
app/
  main.py
  static/
    index.html
    style.css
    app.js
Dockerfile
render.yaml
requirements.txt
```
