# Simulation AI-RAN fédérée

Trois sites radio simulés, Tanger, Rabat et Casablanca, apprennent ensemble à prévoir leur charge une heure à l'avance. Un serveur coordonne les tours.

## Lancer

Double-cliquer sur `Lancer la simulation.cmd`. Le navigateur s'ouvre sur http://127.0.0.1:8100. Garder la fenêtre noire ouverte. Ctrl+C pour arrêter.

La première utilisation sur un autre PC demande Python 3.10 ou plus et une connexion internet. Ensuite, tout fonctionne sans internet. Ne pas copier le dossier `.venv` vers un autre PC.

## Démonstration

Répéter avec un chronomètre. L'essai complet dure plus d'une minute, sans compter les explications. Si le temps manque, garder les étapes 1, 3 et 4. Garder la page visible à l'écran.

Utiliser les diapositives `Prévoir la charge du réseau mobile - AI-RAN (version simulation).pptx`, dans le dossier `deliverables`. Leurs chiffres sont ceux de cette simulation.

Avant de commencer, cliquer sur « Nouvel essai ».

1. **Le principe.** Cliquer sur « Lancer ». « Le modèle descend vers les sites, chaque site s'entraîne, puis les poids remontent. Les mesures restent sur le site. »
2. **Le calcul.** Après 3 ou 4 tours, cliquer sur « Pause ». Montrer « Le calcul FedAvg du dernier tour », juste sous le schéma. « C'est la méthode de notre diapositive 8. Casablanca a la moitié des exemples, donc son modèle compte pour moitié. »
3. **Une panne de site.** Cliquer sur « Lancer », puis sur « Coupé » sous Rabat. « Deux sites sur trois suffisent, l'entraînement continue. » La zone colorée du graphique signale les tours mesurés sans Rabat. Après deux ou trois tours, remettre Rabat sur « Normal ».
4. **Une panne du serveur.** Cliquer sur « Arrêter le serveur ». « Le programme s'arrête vraiment. Il redémarre et reprend sa dernière sauvegarde. » Dans « Supervision des services », son numéro de processus a changé. « Dans le cloud, Kubernetes jouerait ce rôle. »
5. **La prévision.** Attendre « Essai terminé », car les prévisions s'améliorent à chaque tour. Pendant l'attente, montrer « De la simulation au cloud », en bas de la page. Puis montrer le jour 5 à Casablanca, un soir de match. Comparer la charge réelle et les prévisions.
6. **L'effet des profils.** Choisir « Semblables », cocher « Sans pauses », puis « Nouvel essai » et « Lancer ». « Quand les sites se ressemblent, FedAvg dépasse les modèles locaux. Quand ils sont différents, il fait moins bien. »

## Résultats mesurés

RMSE en points de charge, sur 1 512 heures de test (504 par site), 2 époques par tour. Tanger dispose de 33 jours d'historique, Rabat de 66 et Casablanca de 99. Le fichier `resultats.csv` contient tous les chiffres.

| Profils | Méthode | Tour 10 | Tour 20 |
|---|---|---|---|
| Différents | Modèles locaux | 5,57 | 5,08 |
| Différents | FedAvg | 6,81 | 6,21 |
| Différents | FedProx, μ = 0,01 | 6,84 | 6,22 |
| Différents | FedProx, μ = 0,1 | 7,13 | 6,38 |
| Différents | Persistance | 7,01 | 7,01 |
| Semblables | Modèles locaux | 5,74 | 5,14 |
| Semblables | FedAvg | 5,43 | 4,83 |
| Semblables | Persistance | 6,28 | 6,28 |

FedProx n'apporte pas de gain ici.

**Deux versions des diapositives.** La « version simulation » reprend les résultats du tour 20 ci-dessus. La version « 15 diapositives » présente un essai précédent du groupe (6,51 / 9,88 / 10,91), avec d'autres données et un autre modèle. Dans cet essai, FedAvg faisait moins bien que la persistance. Ne pas mélanger les deux pendant la présentation.

**Volume échangé.** Sur 20 tours, les programmes échangent environ 560 ko de poids en JSON, contre environ 130 ko pour les trois fichiers de mesures. Le fédéré ne réduit donc pas le trafic ici : l'historique est court et les tours sont nombreux. Son avantage est de garder les mesures sur place.

## Questions possibles

- **FedAvg rattrape-t-il les modèles locaux avec plus de tours ?** Non, pas avec des sites différents. Après 100 tours, l'erreur est de 5,88 contre 4,46.
- **Le fédéré aide-t-il un site en particulier ?** Au tour 10, Tanger, qui a le moins d'historique, obtient 5,72 avec FedAvg et 5,99 seul. Au tour 20, l'écart a disparu (5,40 contre 5,38).
- **Pourquoi l'erreur monte-t-elle quand Rabat revient ?** Sans Rabat, le modèle s'est adapté aux deux autres sites. À son retour, l'erreur de Rabat compte de nouveau. Elle baisse dans les tours suivants.
- **Et une simple moyenne par heure ?** Elle donne 6,84. FedAvg la dépasse de peu au tour 10 (6,81) et nettement au tour 20 (6,21).

Les chiffres de cette partie viennent d'un calcul séparé, avec les mêmes fonctions et les mêmes réglages.

## Ce qui est réel et ce qui est simulé

| Réel | Simulé |
|---|---|
| Quatre programmes séparés qui échangent en HTTP | Le trafic radio, les villes et les matchs |
| L'entraînement SGD, la moyenne FedAvg, les erreurs | Le délai et la coupure des sites, déclenchés par bouton |
| L'arrêt et la reprise du serveur | Le cloud : tout tourne sur un seul PC |

- FedAvg est écrit directement en Python dans `modele.py`. Cette simulation n'utilise ni Flower, ni PyTorch, ni Docker, ni Streamlit, ni Kubernetes, ni TLS, ni PostgreSQL, ni Grafana.
- Le groupe avait aussi une maquette précédente avec Docker Compose, citée dans la version « 15 diapositives ». Cette simulation est un second prototype, plus simple à lancer.
- Le tableau « De la simulation au cloud » de la page associe chaque élément à son équivalent dans l'architecture cible.
- Le navigateur lit les courbes d'une journée directement sur le site. Le serveur reçoit les poids, le nombre d'exemples et les erreurs.

## Fichiers

| Fichier | Rôle |
|---|---|
| `donnees.py` | Crée les mesures de chaque site |
| `modele.py` | Réseau de neurones, SGD, FedProx et FedAvg |
| `site_radio.py` | Programme d'un site |
| `serveur.py` | Tours, quorum, sauvegarde |
| `tableau.html` | Tableau de bord |
| `lancer.py` | Démarre et relance les quatre programmes |
| `tester.py` | Vérifications automatiques |

Les mesures de chaque site sont dans `etat/<site>/mesures.csv`.

Pour vérifier la simulation, la lancer puis ouvrir un second terminal dans ce dossier. Le test efface l'essai en cours.

```powershell
.venv\Scripts\python -X utf8 tester.py
```
