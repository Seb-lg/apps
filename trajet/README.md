# Mon trajet

Page statique : tout le calcul se fait dans `index.html`.

| Donnée | Source |
| --- | --- |
| Adresses | Géoplateforme (IGN) |
| Itinéraire | Serveur public OSRM, une requête par seconde au plus |
| Prix des carburants | data.economie.gouv.fr, prix de plus de 30 jours ignorés |
| Curiosités | `lieux.json`, généré par `lieux.py` depuis Overture Maps |

Pour rafraîchir les curiosités : `pip install pyarrow && python3 lieux.py <version Overture>` (environ 3 minutes).

En local, passer par `python3 -m http.server` : ouvert en double-clic, le fichier ne peut pas lire `lieux.json`.

## Brancher un LLM local

Dans la page, « Mon LLM » : l'adresse d'un serveur compatible OpenAI (Ollama, vLLM, llama.cpp), terminée par `/v1`, et le nom du modèle. Ces réglages restent dans le navigateur. Le LLM lit la demande et choisit les arrêts dans la liste trouvée ; l'autonomie et les pleins restent calculés par la page.

- **HTTPS** : depuis GitHub Pages, le navigateur refuse un LLM en `http://` (sauf `localhost`). Il faut un certificat devant le LLM, ou servir cette page depuis le même serveur en HTTP.
- **CORS** : le LLM doit autoriser l'origine de la page. Avec Ollama : `OLLAMA_ORIGINS=https://seb-lg.github.io`.
