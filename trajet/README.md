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

Le plus simple est de servir le LLM à la même adresse que le site, par exemple sous `/llm/` : on met alors `/llm/v1` dans « Mon LLM », sans réglage CORS ni souci de HTTP/HTTPS. Le proxy doit retirer le préfixe `/llm` et accepter des réponses lentes (jusqu'à 3 minutes).

Si le LLM est à une autre adresse :

- **HTTPS** : une page en `https://` ne peut pas appeler un LLM en `http://` (sauf `localhost`).
- **CORS** : le LLM doit autoriser l'origine de la page. Avec Ollama : `OLLAMA_ORIGINS=https://adresse-du-site`.

« Partir de ma position » ne marche qu'en HTTPS (ou sur `localhost`), c'est une règle des navigateurs.
