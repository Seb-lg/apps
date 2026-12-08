# Mes applis

Petites applis web perso, hébergées gratuitement sur GitHub Pages.

- Accueil : https://seb-lg.github.io/apps/
- Chaque appli : `https://seb-lg.github.io/apps/<dossier>/`

## Ajouter une appli

1. Créer un dossier avec un nom court, sans espace (ex. `courses`), et y mettre un `index.html`.
2. Ajouter une entrée dans `apps.json` :

   ```json
   {
     "id": "courses",
     "name": "Liste de courses",
     "description": "Une phrase sur le problème que l'appli règle.",
     "emoji": "🛒",
     "tags": ["maison"]
   }
   ```

   `id` doit être exactement le nom du dossier. `emoji` et `tags` sont facultatifs.
3. Commit et push sur `main`. L'appli est en ligne en une minute environ.

## Règles simples

- Une appli = un dossier, autonome (son HTML, CSS et JS dedans ou via CDN).
- Pas de secret ni de clé API privée dans le code : tout est public. Si une appli en a besoin un jour, passer sur Cloudflare Pages (avec Functions) ou ajouter un petit back-end à part.
- Tester en local : `python3 -m http.server` à la racine, puis ouvrir http://localhost:8000.
