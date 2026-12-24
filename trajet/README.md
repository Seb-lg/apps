# Mon trajet

Page statique : tout le calcul se fait dans `index.html`.

| Donnée | Source |
| --- | --- |
| Adresses | Géoplateforme (IGN) |
| Itinéraire | Serveur public OSRM, une requête par seconde au plus |
| Prix des carburants | data.economie.gouv.fr, prix de plus de 30 jours ignorés |
| Curiosités | `lieux.json`, généré par `lieux.py` depuis Overture Maps |
| Restaurants et horaires | OpenStreetMap en direct, via public.opendatasoft.com. Un tiers environ des fiches ont des horaires |

Pour rafraîchir les curiosités : `pip install pyarrow && python3 lieux.py <version Overture>` (environ 3 minutes).

En local, passer par `python3 -m http.server` : ouvert en double-clic, le fichier ne peut pas lire `lieux.json`.

## Brancher un LLM local

Dans la page, « Mon LLM » : l'adresse d'un serveur compatible OpenAI (LM Studio, Ollama, vLLM, llama.cpp), terminée par `/v1`, et le nom du modèle. Ces réglages restent dans le navigateur.

Le LLM agit avec des outils (appel de fonctions) que la page exécute : `planifier_trajet`, `chercher_restaurants`, `chercher_lieux`, `chercher_stations`, `ajouter_arret`, `retirer_arret`. La route, l'autonomie, les pleins et les horaires restent calculés par la page. Pour ajouter un outil, compléter l'objet `TOOLS` dans `index.html`.

Le modèle doit savoir appeler des outils, avec un contexte d'au moins 16 000 tokens (réglage « Context Length » au chargement du modèle dans LM Studio).

Le plus simple est de servir le LLM à la même adresse que le site, par exemple sous `/llm/` : on met alors `/llm/v1` dans « Mon LLM », sans réglage CORS ni souci de HTTP/HTTPS. Le proxy doit retirer le préfixe `/llm` et accepter des réponses lentes (jusqu'à 3 minutes).

Si le LLM est à une autre adresse :

- **HTTPS** : une page en `https://` ne peut pas appeler un LLM en `http://` (sauf `localhost`).
- **CORS** : le LLM doit autoriser l'origine de la page. Avec LM Studio : activer « Enable CORS » dans les réglages du serveur (ou `lms server start --cors`), adresse `http://localhost:1234/v1`. Sans ce réglage, son journal affiche `'messages' field is required`. Avec Ollama : `OLLAMA_ORIGINS=https://adresse-du-site`.

« Partir de ma position » ne marche qu'en HTTPS (ou sur `localhost`), c'est une règle des navigateurs.
