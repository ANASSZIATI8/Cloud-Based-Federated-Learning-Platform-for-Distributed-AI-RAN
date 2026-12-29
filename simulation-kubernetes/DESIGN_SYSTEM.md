# Règles visuelles du tableau de bord

Une différence visible doit avoir un sens. Deux éléments de même rôle ont le même aspect.

## Couleurs

| Couleur | Sens | Où |
|---|---|---|
| `#c2410c` orange | FedAvg | Courbes |
| `#1f5fa8` bleu | FedProx dans les courbes, modèle commun sur la carte, blocs utilisés, action principale | Partout |
| `#2f855a` vert | Modèles locaux, site en marche | Courbes, carte |
| `#6b7280` gris | Persistance | Courbes |
| `#7c3aed` violet | Poids entraînés, et serveur qui calcule leur moyenne | Carte |
| `#9f1239` rouge | Panne ou manque : site coupé, serveur arrêté, blocs manquants, bouton de panne | Partout |
| `#1c2733` encre | Texte et charge réelle | Partout |

Le rouge est toujours accompagné d'un texte. Le thème est dans `.streamlit/config.toml`, les autres couleurs au début de `tableau.py` et dans le style de `carte.html`.

## Espaces et bordures

- Échelle : 4, 8, 16, 32 px. Streamlit met déjà 16 px entre les blocs.
- Toutes les rangées à deux colonnes utilisent `COLONNES`, pour que les titres soient alignés.
- Coins : 8 px, comme les boutons de Streamlit. Exception : 2 px pour les petites cases des blocs radio.
- Carte : le dessin est réduit d'un tiers à l'écran. Une marge de 16, un coin de 12 et un texte de 24 y donnent environ 11, 8 et 16 px.

## Texte

- Titre de la page 30 px, sections 22 px, texte 16 px, étiquettes et tableaux 14 px.
- Carte : noms 18 px, états 16 px (sur un écran large).
- Graphiques : axes 14 px, bulle au survol 15 px.

## Boutons

- Une seule action principale, en bleu plein : « Lancer une session ».
- La panne du serveur a un contour rouge, car elle interrompt vraiment le serveur.
- Les boutons qui agissent sur un élément de la carte sont juste sous la carte.

## Messages

- Les erreurs techniques vont dans le journal. En haut de la page, on dit ce qui se passe et quoi faire.
