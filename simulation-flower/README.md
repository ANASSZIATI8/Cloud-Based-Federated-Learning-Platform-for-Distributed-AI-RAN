# Prévoir la charge radio avec Flower, en local

Trois villes entraînent un modèle commun qui prévoit la charge radio une heure à l'avance. Tout tourne sur un seul PC. Cette version est écrite de zéro. Elle n'utilise ni les données ni les chiffres des simulations précédentes. La carte animée et la réservation de blocs reprennent deux idées d'Atlas, ainsi que son tracé du Maroc (Natural Earth, domaine public).

## Lancer

Double-cliquer sur `Demarrer.cmd`. Le tableau de bord s'ouvre à l'adresse http://127.0.0.1:8201. Garder la fenêtre noire ouverte. `Ctrl+C` arrête tout.

La première utilisation sur un autre PC demande Python 3.13, internet et environ 1,3 Go. Ensuite, internet n'est plus nécessaire.

## Architecture

| Programme | Rôle | Port |
|---|---|---|
| Streamlit (`tableau.py`, `carte.html`) | Tableau de bord et carte animée | 8201 |
| FastAPI (`api.py`, `services.py`) | Lance les sessions, relance les programmes arrêtés | 8200 |
| Serveur Flower (SuperLink) | Transporte les modèles, exécute `server_app.py` | 9091 |
| Trois sites Flower (SuperNode) | Tanger, Rabat, Casablanca, exécutent `client_app.py` | 9101 à 9103 |

SQLite (`etat/suivi.db`) garde le suivi des tours. Le dernier modèle est dans `etat/modele_<session>.pt`. Chaque site garde ses mesures dans `etat/sites/<ville>/`.

## Un tour

1. Le serveur envoie le modèle commun aux sites.
2. Chaque site mesure l'erreur du modèle reçu, puis l'entraîne sur ses propres données.
3. Il renvoie les poids, le nombre d'exemples et les erreurs. Les mesures radio restent sur place.
4. FedAvg calcule la moyenne pondérée. Le serveur sauvegarde le modèle.

Un tour dure environ 12 secondes. Flower démarre un nouveau programme par site à chaque tour, et ce programme charge PyTorch. Une session de 10 tours prend environ deux minutes.

## Démonstration

Lancer une session de 10 tours environ deux minutes avant d'en parler.

Commencer par la phrase en haut de la page : « Le modèle voyage, les mesures restent sur chaque site. »

1. **La carte.** Points bleus : le modèle commun descend vers les villes. Cercle vert : la ville s'entraîne. Points orange : ses poids remontent. Les étapes viennent des vrais programmes. Chaque étape reste affichée au moins 1,3 seconde pour être visible.
2. **La courbe d'erreur.** « Le modèle commun fait vite mieux que la persistance, qui recopie la charge actuelle. » Lancer FedAvg, puis FedProx avec le même nombre de tours : la courbe affiche les deux méthodes.
3. **Une panne de site.** Cliquer sur « Couper Rabat ». Le lien devient rouge. Le serveur attend 40 secondes au maximum, puis continue avec deux villes. Rebrancher Rabat après un ou deux tours. Sur la courbe, une zone « mesure incomplète » remplace les points. Elle est décalée : elle commence et finit un tour plus tôt que l'absence, car les sites notent chaque modèle au début du tour suivant. Ne pas couper deux sites pendant la démonstration : la reprise prend environ une minute.
4. **Une panne du serveur.** Cliquer sur « Provoquer une panne du serveur Flower ». Le contrôleur relance le serveur et les sites, puis la session reprend au dernier modèle sauvegardé.
5. **La décision radio.** Casablanca, jour 10, 20 h : un événement commence. La persistance réserve trop peu de blocs. Le modèle prévoit la hausse et il manque moins de blocs. Montrer ensuite le bilan sur trois semaines.

## Décision radio

La charge est la part des 100 blocs radio (PRB) utilisés dans la cellule. La règle est la même pour toutes les méthodes : prévision arrondie au bloc supérieur, plus 5 blocs de marge. Une alerte apparaît à partir de 70 % de charge prévue. La marge et le seuil sont des choix du groupe, à régler dans `tableau.py`. Une marge plus grande évite plus de manques, mais laisse plus de blocs inutilisés. La réservation est calculée. Elle ne pilote aucune antenne.

## Résultats

RMSE en points de charge, après 15 tours, sur trois semaines de test. Moyenne de 5 essais avec des départs différents. Plus bas, c'est mieux.

| Méthode | Tanger (4 semaines d'historique) | Rabat (8) | Casablanca (12) | Ensemble |
|---|---|---|---|---|
| Persistance | 7,78 | 7,45 | 7,82 | 7,69 |
| FedProx, μ = 0,1 | 4,38 | 4,62 | 4,33 | 4,45 |
| FedAvg | 4,76 | 4,19 | 3,40 | 4,16 |
| FedProx, μ = 0,01 | 4,07 | 3,95 | 3,40 | 3,82 |
| Données réunies (référence) | 3,52 | 3,34 | 3,29 | 3,39 |
| Modèles locaux | 3,50 | 3,12 | 3,18 | 3,28 |
| **Régression linéaire locale** | **3,24** | **3,03** | **3,00** | **3,09** |

- FedAvg réduit l'erreur de la persistance de 46 %, FedProx avec μ = 0,01 de 50 %.
- FedProx avec μ = 0,01 fait mieux que FedAvg sur l'ensemble, surtout à Tanger. Avec μ = 0,1, il fait moins bien. Le tableau de bord propose seulement 0,01. Après 10 tours, l'écart avec FedAvg est encore faible.
- Un seul modèle commun reste moins précis que les modèles locaux, car les villes sont différentes. Cette version n'adapte pas le modèle commun à chaque ville.
- **Une régression linéaire locale fait mieux que tous les réseaux de neurones ici.** Nos données synthétiques sont régulières et peu nombreuses. Le projet montre donc comment fonctionne l'apprentissage fédéré. Il ne prouve pas qu'un réseau de neurones est nécessaire pour ces données.

`comparer.py` refait ce tableau sans passer par Flower, en deux minutes environ. Arrêter la plateforme avant, pour garder assez de mémoire. `tester.py` vérifie que Flower donne le même résultat que ce calcul.

## Limites

- Les mesures sont synthétiques. Les villes, les activités et les événements sont inventés.
- Le tableau de bord lit les prévisions directement dans le dossier de chaque site. C'est possible parce que tout est sur le même PC.
- Tout tourne sur un seul PC, sans chiffrement TLS et sans authentification des sites.
- Docker, Kubernetes, la chaîne CI/CD, PostgreSQL, Prometheus et Grafana ne sont pas utilisés. Ils font partie de l'architecture cible.
- Flower 1.47 échange en HTTP ici. L'architecture cible prévoit TLS.
- Les diapositives v4 présentent encore l'adaptation locale (3,23), retirée de cette version.

## Vérifier

Avec la plateforme en marche et sans session en cours, dans un second terminal (environ 8 minutes). On peut aussi lancer une seule partie, par exemple `tester.py sans_panne`.

```powershell
.venv\Scripts\python -X utf8 tester.py
```
