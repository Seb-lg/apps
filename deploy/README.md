# Héberger les applis sur le k3s maison

nginx sert le dépôt, et un conteneur git-sync le récupère toutes les minutes depuis `main`.
Pas d'image à construire : un push sur `main` est en ligne environ une minute après.
Le LLM est relayé sous `/llm/`, à la même adresse que le site.
Le trafic en direct du planificateur (`/trajet/infos-route.json`) passe par `trajet/serveur.py`,
lancé dans un conteneur Python du même pod. Il lui faut un accès HTTPS sortant vers tipi.bison-fute.gouv.fr.

## 1. Déployer le site

```bash
# remplace apps.maison par ton nom dans ingress.yaml, puis :
kubectl apply -k deploy/
kubectl -n apps get pods        # attendre 2/2 Running
```

Test immédiat, sans DNS : `curl -k -H 'Host: apps.maison' https://<IP_DU_SERVEUR>/`

## 2. HTTPS avec ta propre autorité de certification

```bash
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/latest/download/cert-manager.yaml
kubectl -n cert-manager rollout status deploy/cert-manager-webhook
kubectl apply -f deploy/cluster/ca-issuer.yaml
kubectl -n cert-manager get secret maison-ca -o jsonpath='{.data.ca\.crt}' | base64 -d > maison-ca.crt
```

Installe `maison-ca.crt` sur tes laptops et ton téléphone (certificat racine de confiance).
Le certificat du site est créé tout seul grâce à l'annotation de `ingress.yaml`.

## 3. Brancher le LLM

Le LLM tourne dans LM Studio, hors du cluster. Dans LM Studio, active « Serve on Local Network ».
Dans `llm.yaml`, mets l'IP LAN de la machine LM Studio (même si c'est le serveur lui-même), puis décommente
`- llm.yaml` dans `kustomization.yaml` et relance `kubectl apply -k deploy/`.

Dans le planificateur, onglet « Mon LLM » : adresse `https://apps.maison/llm/v1`.

## Plus tard

Argo CD pourra suivre ce dossier `deploy/` directement : plus besoin de `kubectl apply`.
