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

| Dossier | Contenu |
|---|---|
| [`simulation-kubernetes`](simulation-kubernetes/README.md) | **Version principale** : Docker, Kubernetes, Prometheus et Grafana |
| [`simulation-flower`](simulation-flower/README.md) | Même modèle, sans conteneurs, plus simple à lancer |
| [`simulation`](simulation/README.md) | Première version, avec d'autres données et d'autres résultats |
| [`deliverables`](deliverables) | Présentations, texte oral et [rapport (PDF)](deliverables/Rapport%20-%20Pr%C3%A9voir%20la%20charge%20du%20r%C3%A9seau%20mobile%20%28AI-RAN%29.pdf) |

## Lancer

Sous Windows, double-cliquer sur un seul de ces fichiers et garder la fenêtre ouverte. `Ctrl+C` arrête tout.

| Version | Fichier | Il faut | Tableau de bord |
|---|---|---|---|
| Kubernetes | `simulation-kubernetes/Kubernetes.cmd` | Ubuntu (WSL) avec Docker, kind et kubectl, environ 4 Go de mémoire libre | http://127.0.0.1:8301 |
| Sans conteneurs | `simulation-flower/Demarrer.cmd` | Python 3.13, environ 1,3 Go à télécharger | http://127.0.0.1:8201 |

Avec Kubernetes, la supervision Grafana est à l'adresse http://127.0.0.1:8302. L'installation est expliquée dans le [README de cette version](simulation-kubernetes/README.md#installation).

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
