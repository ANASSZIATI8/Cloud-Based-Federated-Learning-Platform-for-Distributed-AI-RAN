# Atlas AI-RAN | Guide de démonstration

## Lancement

Décompresser le dossier et conserver les fichiers ensemble. Avec Node.js 22 installé, ouvrir « Lancer Atlas.cmd » sous Windows ou lancer `node atlas-server.cjs` dans ce dossier. Ouvrir http://127.0.0.1:8787/ et garder le terminal ouvert. Fermer avec Ctrl+C. Aucun paquet npm à installer.

Le badge « Services HTTP » indique que le coordinateur et les trois stations tournent dans quatre processus distincts. Le navigateur orchestre les étapes. Le serveur conserve le modèle et réalise FedAvg. Chaque site génère ses observations et entraîne son réseau local. Les services utilisent HTTP et JSON sur une machine. Les volumes affichés comptent les paramètres float32 hors encodage et télémétrie.

En secours, ouvrir Atlas-AI-RAN.html directement dans Chrome. Le navigateur utilise trois Web Workers. Ce mode autonome reproduit les calculs et les scénarios. Pour démontrer les échanges entre services, utiliser le lanceur.

## Démo en 90 secondes

1. **0 à 20 s** — Choisir le match à Casablanca et la vitesse ×8. « Trois stations veulent prévoir le débit du prochain quart d’heure. Chacune entraîne une copie du modèle sur son historique. Le coordinateur fait une moyenne pondérée des paramètres reçus. »
2. **20 à 45 s** — Lancer et montrer le graphique de Casablanca. « Le match ajoute jusqu’à 400 spectateurs. La courbe du trafic dépasse la capacité réservée. Le modèle réagit au pic avec retard. » Montrer le déficit, en Mbit/s.
3. **45 à 70 s** — Revenir au réseau normal, cliquer sur « Bloquer une réponse » puis lancer. Ouvrir le journal des échanges. « Casablanca reçoit le modèle mais sa réponse arrive trop tard. Après 900 ms, deux réponses suffisent. Au tour suivant, Casablanca reçoit la nouvelle version. »
4. **70 à 90 s** — Ouvrir l’étude sur six jours. « La fédération permet de collaborer tout en gardant les historiques sur chaque site. Ici, reprendre le dernier débit donne une erreur de 3,53 Mbit/s contre 5,64 pour FedAvg. Pour ce réseau simulé, je garderais la méthode simple et je testerais le modèle sur des traces réelles avant déploiement. »

## Question du professeur sur la capacité

Au tour 10 du match, ouvrir « Expérience radio » pour Casablanca. Comparer les canaux faible et bon. Avec 100 blocs de 0,18 MHz, un canal à 2 bit/s/Hz plafonne à 36 Mbit/s. À 6 bit/s/Hz il atteint 108 Mbit/s. La demande reste la même. Le tableau sépare le débit perdu faute de blocs réservés de celui que même 100 blocs ne pourraient servir. Ce calcul alternatif conserve la prévision du modèle et remplace les paliers du tableau principal par des blocs entiers.

## Vérifications depuis un second terminal

- `node test-radio.cjs` vérifie 6 321 combinaisons de prévisions, demandes et efficacités spectrales. Au tour 10 du match, le canal faible laisse 62,76 Mbit/s de demande non servie même avec les 100 blocs. Sur le bon canal, FedAvg réserve 90 blocs et le déficit évitable tombe à 1,56 Mbit/s.
- `node test-atlas.cjs` vérifie les versions, le rejet des agrégations répétées, le coefficient 896, le délai, la déconnexion et la règle de réservation sur le serveur lancé.
- `node pannes.cjs` crée ses propres processus sur des ports libres. Il arrête chaque station après diffusion, contrôle la poursuite à deux puis le retour à trois. Il vérifie aussi le blocage sous le quorum. Il arrête uniquement ses propres processus. Un site redémarré recrée ses données synthétiques et reprend la version globale. Il rejoue ses étapes locales sauvegardées pour retrouver son modèle témoin. Le test tue aussi le coordinateur après l’entraînement du tour 7 et vérifie le calcul de la version 7 après redémarrage.
- `node etude.cjs` régénère etude.csv. Les identifiants 0, 1 et 2 correspondent à Tanger, Rabat et Casablanca. forecast désigne FedAvg, localForecast le modèle privé et persistence la dernière observation. Chaque ligne résume 96 quarts d’heure. Les colonnes deficit et spare mesurent la demande non servie et la capacité inutilisée. Les valeurs intégrées au tableau HTML sont celles de l’étude fournie.
- `docker compose up` est une option de déploiement à quatre conteneurs, après arrêt du lanceur local. Arrêter avec `docker compose down`. Configuration fournie sans essai du moteur Docker.

## Portée

Le trafic est synthétique. Les prévisions et les erreurs sont calculées. La réservation par paliers représente une décision simplifiée de gestion de capacité. Aucun réseau 5G réel ni cloud public ne participe. Les paramètres et des métriques de trafic circulent entre services. Une protection formelle des données nécessiterait des mécanismes complémentaires. Chaque service enregistre ses étapes dans un répertoire distinct de atlas-lab-v3 sous le dossier temporaire du système, ou dans son volume Compose. Les sessions inactives expirent après 30 minutes. La reprise entre étapes suppose de garder le même identifiant de session et le stockage local. Recharger la page démarre un nouvel essai. Un arrêt en cours de requête peut exiger de relancer la démonstration.

