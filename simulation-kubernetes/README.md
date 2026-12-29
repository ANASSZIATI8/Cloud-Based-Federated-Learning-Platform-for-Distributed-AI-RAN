# La simulation dans Docker et Kubernetes

Trois villes entraînent un modèle commun avec Flower. Chaque programme tourne dans son propre conteneur. Tout reste sur ce PC, sans cloud.

- **Docker** met un programme et tout ce qu'il lui faut dans une image. Un conteneur est une image en marche.
- **Kubernetes** fait tourner les conteneurs dans des pods. On lui donne l'état voulu (« 1 pod pour Rabat »), et il s'en rapproche tout seul.

## Lancer

| Fichier | Ce qu'il lance |
|---|---|
| `Kubernetes.cmd` | La version Kubernetes, à utiliser pour la démonstration |
| `Demarrer.cmd` | La version Docker Compose, plus légère |

Une seule à la fois : elles utilisent les mêmes ports. Le tableau de bord est à l'adresse http://127.0.0.1:8301. Le premier lancement de Kubernetes télécharge aussi Prometheus et Grafana (environ 470 Mo). Garder la fenêtre ouverte, puis `Ctrl+C` pour arrêter. Les données restent pour la prochaine fois.

Prévoir environ 4 Go de mémoire libre : fermer Chrome, VS Code et les autres applications lourdes avant de lancer. Lancer la plateforme bien avant la présentation.

## Pods

| Pod | Rôle | Volume |
|---|---|---|
| `superlink` | Serveur Flower | `central` |
| `tanger`, `rabat`, `casablanca` | Un site Flower par ville | un volume par ville |
| `controleur` | FastAPI, port 8300 | `central` |
| `tableau` | Streamlit, port 8301 | `central`, en lecture seule |
| `prometheus` | Collecte et garde les chiffres pendant 7 jours, port 8303 | `prometheus` |
| `grafana` | Affiche les chiffres, port 8302 | aucun |

| Fichier de `k8s/` | Objets Kubernetes |
|---|---|
| `01-base.yaml` | Namespace `airan`, et droits du contrôleur (Role) |
| `02-volumes.yaml` | Volumes persistants (PersistentVolumeClaim) |
| `03-superlink.yaml` | Deployment et Service du serveur Flower |
| `04-villes.yaml` | Un Deployment et un Service par ville, et la règle réseau (NetworkPolicy) |
| `05-controleur.yaml`, `06-tableau.yaml` | Deployment et Service, ouverts sur ce PC (NodePort) |
| `07-supervision.yaml` | Prometheus et Grafana |

- **Deployment** : garde le nombre de pods demandé.
- **Service** : donne une adresse fixe à un pod, même quand le pod est remplacé.
- **NetworkPolicy** : deux villes ne peuvent pas se parler.
- Les mesures d'une ville ne sont montées dans aucun autre pod. Le site donne seulement ses prévisions (avec la charge réelle des trois semaines de test) et son étape en cours.
- Le tableau « Ce qui voyage, ce qui reste » montre la taille des envois de chaque ville, mesurée par le serveur Flower à leur arrivée (environ 6 ko par tour).

## Pannes

| Bouton | Ce qui se passe dans Kubernetes |
|---|---|
| Couper Rabat | Le Deployment passe à 0 pod. Rabat ne revient pas tout seul. |
| Rebrancher Rabat | Le Deployment repasse à 1 pod. |
| Provoquer une panne du serveur | Le pod est supprimé. Le Deployment demande toujours 1 pod, donc Kubernetes en crée un autre. Les villes se reconnectent et le contrôleur reprend la session au dernier modèle sauvegardé. |

## Supervision

Avec la version Kubernetes, Grafana est à l'adresse http://127.0.0.1:8302. Ajouter `/d/airan?kiosk` pour l'afficher sans menu. Pas de mot de passe : on peut regarder, pas modifier.

Le tableau de bord Streamlit sert à **agir** (lancer, couper) et à expliquer le modèle. Grafana sert à **surveiller** dans le temps.

1. Le contrôleur publie ses chiffres sur http://127.0.0.1:8300/metrics (tour, erreur, villes présentes, état des programmes). Kubernetes publie la mémoire et le processeur de chaque pod.
2. Prometheus les lit toutes les 5 secondes et garde l'historique.
3. Grafana interroge Prometheus et dessine les courbes de `supervision/airan.json`.

Prometheus a aussi sa propre page, http://127.0.0.1:8303. `/targets` montre ses deux sources, « UP » quand la lecture fonctionne. Dans « Query », essayer `airan_erreur_rmse`, `airan_villes_participantes` ou `airan_programme_en_marche`.

Un site coupé apparaît en rouge. Une panne du serveur dure environ 2 secondes, moins que l'intervalle de lecture : elle apparaît comme un trait vertical « relancé par Kubernetes ». Prometheus lit seulement des erreurs et des compteurs, jamais les mesures radio des villes.

| Fichier de `supervision/` | Rôle |
|---|---|
| `prometheus.yml` | Où lire les chiffres |
| `source.yaml`, `tableaux.yaml` | Relient Grafana à Prometheus et au tableau de bord |
| `airan.json` | Les panneaux de Grafana |

Les couleurs, espaces et tailles de texte du tableau de bord sont expliqués dans [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md).

## Commandes utiles

Dans un second terminal, avec la version Kubernetes en marche :

```powershell
wsl -d Ubuntu -u root kubectl get pods
wsl -d Ubuntu -u root kubectl get deployments,services,pvc
wsl -d Ubuntu -u root kubectl logs deploy/rabat --tail=20
wsl -d Ubuntu -u root kubectl delete pod -l app=superlink
```

La dernière provoque la même panne que le bouton.

## Vérifier

Sans session en cours. Kubernetes (choisir une vérification avec `args` dans le fichier) :

```powershell
wsl -d Ubuntu -u root kubectl delete job tester --ignore-not-found
wsl -d Ubuntu -u root kubectl apply -f k8s/verification/tester.yaml
wsl -d Ubuntu -u root kubectl logs -f job/tester
```

Docker : `wsl -d Ubuntu -u root docker compose run --rm tester`

Vérifié le 27 décembre 2026 :

| Vérification | Docker | Kubernetes |
|---|---|---|
| Même résultat que le calcul direct (3 tours) | écart 0,0000 | écart 0,0000 |
| Rabat coupé, puis rebranché | l'entraînement continue avec deux villes | idem |
| Serveur arrêté pendant une session de 6 tours | session finie 35 s après | session finie 33 s après |
| Session lancée 0, 0,2 et 1 s après une panne | une seule exécution | une seule exécution |
| Deux villes perdues | non testé | le tour attend, puis repart 63 s après leur retour |
| Pod du contrôleur supprimé pendant une session | non testé | la session continue, sans doublon |
| Une ville contacte une autre ville | bloqué | bloqué |

Avec le cluster déjà créé, le démarrage prend entre une et deux minutes.

## Installation

Dans Ubuntu (WSL) : `docker.io`, `docker-buildx` et `docker-compose-v2` (paquets Ubuntu), `kind` 0.33.0 et `kubectl` 1.38.0 dans `/usr/local/bin`. Le cluster `airan` est un conteneur Docker (Kubernetes 1.37). Docker démarre à la première utilisation, pas avec Ubuntu.

Pour supprimer le cluster et ses données : `wsl -d Ubuntu -u root kind delete cluster --name airan`

## Limites

- Un seul nœud, sur un seul PC. Si le PC tombe, tout tombe. Un vrai déploiement aurait plusieurs machines.
- Un seul pod Flower : pendant sa panne, l'entraînement attend.
- Pas de TLS ni d'authentification des sites. Données synthétiques.
- Avec Docker Compose, le contrôleur a tous les droits sur Docker (`docker.sock`). Avec Kubernetes, il peut seulement lister et supprimer les pods et changer leur nombre, dans son namespace.
