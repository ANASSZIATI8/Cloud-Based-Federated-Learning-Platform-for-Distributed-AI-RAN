# Plateforme d'apprentissage fédéré pour AI-RAN

Trois villes, Tanger, Rabat et Casablanca, entraînent ensemble un modèle qui prévoit la charge du réseau mobile une heure à l'avance. **Le modèle voyage, les mesures restent sur chaque site.**

Projet de groupe du Master DevOps et Cloud Computing. L'architecture est pensée pour le cloud, mais tout tourne en local, sur un seul PC. Les mesures radio sont synthétiques.

## Fonctionnement d'un tour

1. Le serveur envoie le modèle commun aux trois villes.
2. Chaque ville l'entraîne sur ses propres mesures.
3. Elle renvoie seulement les poids du modèle, le nombre d'exemples et les erreurs.
4. Le serveur calcule la moyenne pondérée (FedAvg), sauvegarde le modèle, puis recommence.

Si une ville tombe en panne, l'entraînement continue avec les deux autres. Si le serveur tombe, il redémarre et reprend au dernier modèle sauvegardé.

## Contenu

Toute l'application est dans [`simulation-kubernetes`](simulation-kubernetes/README.md) : son README explique les pods, les pannes, la supervision et les vérifications.

| Élément | Rôle |
|---|---|
| `application/` | Le modèle, le serveur et les sites Flower |
| `api.py` | Le contrôleur : lance les sessions et provoque les pannes |
| `tableau.py`, `carte.html` | Le tableau de bord et la carte animée |
| `k8s/`, `kind.yaml` | Le déploiement sur Kubernetes |
| `compose.yaml`, `Dockerfile` | Les images et la version Docker Compose |
| `supervision/` | Prometheus et Grafana |

À chaque push qui modifie l'application, GitHub Actions construit les images, lance un entraînement de 3 tours, le compare au calcul direct et contrôle les fichiers Kubernetes.

## Lancer

Sous Windows, il faut Ubuntu (WSL) avec Docker, kind et kubectl, et environ 4 Go de mémoire libre. L'installation est expliquée dans le [README de l'application](simulation-kubernetes/README.md#installation).

1. Double-cliquer sur `simulation-kubernetes/Kubernetes.cmd` et garder la fenêtre ouverte.
2. Ouvrir le tableau de bord : http://127.0.0.1:8301
3. Ouvrir la supervision Grafana : http://127.0.0.1:8302/d/airan?kiosk
4. Voir les sources de Prometheus : http://127.0.0.1:8303/targets

`Ctrl+C` arrête tout. `Demarrer.cmd` lance une version plus légère avec Docker Compose, sans Grafana. Ne pas lancer les deux en même temps.

## Technologies

Flower, PyTorch (GRU), FastAPI, Streamlit, SQLite, Docker, Kubernetes (kind), Prometheus, Grafana.

## Résultats

Erreur de prévision (RMSE, en points de charge) sur trois semaines de test, après 15 tours, moyenne de 5 essais. Plus bas, c'est mieux.

| Méthode | Erreur |
|---|---|
| Persistance (recopier la charge actuelle) | 7,69 |
| FedAvg | 4,16 |
| FedProx, μ = 0,01 | 3,82 |
| Données réunies (référence) | 3,39 |
| Modèles locaux | 3,28 |
| Régression linéaire locale | 3,09 |

Le modèle commun réduit l'erreur de la persistance de 46 % avec FedAvg et de 50 % avec FedProx, sans partager les mesures. Les modèles locaux et la régression linéaire restent meilleurs ici : les villes sont différentes et les données sont simples. Le projet montre donc comment fonctionne l'apprentissage fédéré, pas qu'il est toujours le plus précis.

## Limites

- Données synthétiques, un seul PC, un seul nœud Kubernetes.
- Pas de chiffrement TLS ni d'authentification des sites.
- La réservation des blocs radio est calculée. Elle ne pilote aucune antenne.
