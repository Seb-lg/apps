# Mon trajet

Page statique : tout le calcul se fait dans `index.html`.

| Donnée | Source |
| --- | --- |
| Adresses | Géoplateforme (IGN) |
| Itinéraire | Serveur public OSRM, une requête par seconde au plus |
| Prix des carburants | data.economie.gouv.fr, prix de plus de 30 jours ignorés |
| Bornes de recharge | Base nationale IRVE consolidée, via public.opendatasoft.com |
| Températures | Open-Meteo, 15 jours au plus, ou saisies à la main |
| Curiosités | `lieux.json`, généré par `lieux.py` depuis Overture Maps |
| Restaurants et horaires | OpenStreetMap en direct, via public.opendatasoft.com. Un tiers environ des fiches ont des horaires |

Pour rafraîchir les curiosités : `pip install pyarrow && python3 lieux.py <version Overture>` (environ 3 minutes).

En local, passer par `python3 -m http.server` : ouvert en double-clic, le fichier ne peut pas lire `lieux.json`.

## Utilisation

Une destination suffit : le dernier départ et le dernier véhicule sont repris. Les autres réglages sont dans des sections repliées, résumées sur leur ligne.

- **Véhicules** : nom, énergies, consos, pleins, recharge, marge et app de navigation, enregistrés dans le navigateur (`localStorage`), donc propres à chaque appareil et à chaque adresse du site.
- **Navigation** : Google Maps et Plans prennent tout le trajet. Le lien Waze n'accepte qu'une destination, sans étapes : la page le signale au moment du choix.

## Carburants

- **Deux énergies** : n'importe quelle paire, chacune avec son réservoir. La page choisit, kilomètre par kilomètre, la moins chère selon sa conso et son prix. La marge est gardée sur la seconde (jamais sur la batterie d'un hybride). C'est un calcul, pas un avis sur ce que le moteur accepte.
- **Électricité** : la page choisit les bornes et le niveau de charge à chaque arrêt, pour le moins d'argent et de temps (une heure compte 18 €, le branchement 5 min). La puissance admise suit une courbe type : pleine jusqu'à 40 %, 35 % à 80 %, 10 % à 100 % (`accept`). Le Type 2 reste constant.
- **Prix de la recharge** : la base IRVE a peu de tarifs, et ils sont rarement lisibles. Le calcul prend donc un prix unique, saisi dans la fiche du véhicule. Le tarif déclaré est affiché quand il est clair.
- **Adresses des bornes** : certaines ne correspondent pas aux coordonnées. La commune affichée vient des coordonnées, et l'adresse est masquée si son département est différent.
- **Froid** : le conseil dépend du carburant, de la date et de la température mini attendue. Gazole d'hiver jusqu'à −15 °C, « grand froid » jusqu'à −20 °C ; mélange de GPL d'hiver d'octobre à mars environ. Les prix publics ne disent pas quelle qualité vend une station. Les seuils sont dans `coldAdvice`.

## Brancher un LLM local

Dans la page, « Demander à mon LLM », puis « Réglages » : l'adresse d'un serveur compatible OpenAI (LM Studio, Ollama, vLLM, llama.cpp), terminée par `/v1`, et le nom du modèle. Ces réglages restent dans le navigateur.

Le LLM agit avec des outils (appel de fonctions) que la page exécute : `planifier_trajet`, `chercher_restaurants`, `chercher_lieux`, `chercher_stations`, `ajouter_arret`, `retirer_arret`. La route, l'autonomie, les pleins et les horaires restent calculés par la page. Pour ajouter un outil, compléter l'objet `TOOLS` dans `index.html`.

Le modèle doit savoir appeler des outils, avec un contexte d'au moins 16 000 tokens (réglage « Context Length » au chargement du modèle dans LM Studio).

Le plus simple est de servir le LLM à la même adresse que le site, par exemple sous `/llm/` : on met alors `/llm/v1` dans « Réglages », sans réglage CORS ni souci de HTTP/HTTPS. Le proxy doit retirer le préfixe `/llm` et accepter des réponses lentes (jusqu'à 3 minutes).

Si le LLM est à une autre adresse :

- **HTTPS** : une page en `https://` ne peut pas appeler un LLM en `http://` (sauf `localhost`).
- **CORS** : le LLM doit autoriser l'origine de la page. Avec LM Studio : activer « Enable CORS » dans les réglages du serveur (ou `lms server start --cors`), adresse `http://localhost:1234/v1`. Sans ce réglage, son journal affiche `'messages' field is required`. Avec Ollama : `OLLAMA_ORIGINS=https://adresse-du-site`.

« Partir de ma position » ne marche qu'en HTTPS (ou sur `localhost`), c'est une règle des navigateurs.
