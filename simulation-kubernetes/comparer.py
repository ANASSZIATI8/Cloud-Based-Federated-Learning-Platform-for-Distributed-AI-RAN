"""Compare toutes les méthodes avec les mêmes données et les mêmes réglages. Écrit resultats.csv.

Règles : 15 tours, 1 époque par tour, pas de 0,003 pour tous les réseaux de neurones.
Le modèle « centralisé » réunit volontairement les données : il sert seulement de référence.
"""
import copy
import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ICI = Path(__file__).parent
sys.path.insert(0, str(ICI / "application"))
import numpy as np

from airan.donnees import FENETRE, VILLES, generer, preparer
from airan.modele import creer, entrainer, prevoir, rmse

TOURS, EPOQUES, PAS = 15, 1, 0.003
COLONNES = ["persistance", "lineaire", "local", "fedavg", "fedprox_0.01", "fedprox_0.1", "centralise"]


def federer(donnees, graine, tours, mu=0.0):
    """FedAvg (ou FedProx si mu > 0) calculé directement, sans Flower."""
    tailles = [len(y) for (_, y), _ in donnees]
    commun = creer(graine)
    for tour in range(1, tours + 1):
        etats = []
        for i, ((x, y), _) in enumerate(donnees):
            copie = copy.deepcopy(commun)
            entrainer(copie, x, y, EPOQUES, PAS, 1000 * graine + 10 * tour + i, mu)
            etats.append(copie.state_dict())
        commun.load_state_dict({c: sum(n * e[c] for n, e in zip(tailles, etats)) / sum(tailles) for c in etats[0]})
    return commun


def seul(x, y, graine, tours, i):
    """Entraîne un modèle sans échange, pendant le même nombre de tours."""
    modele = creer(graine)
    for tour in range(1, tours + 1):
        entrainer(modele, x, y, EPOQUES, PAS, 1000 * graine + 10 * tour + i)
    return modele


def regression(x, y, x_test):
    """Régression linéaire locale (ridge) : 24 h passées, événement, et une colonne par heure et type de jour."""
    def colonnes(x):
        sinus, cosinus, weekend = x[:, FENETRE], x[:, FENETRE + 1], x[:, FENETRE + 2]
        heure = np.eye(24)[np.round(np.arctan2(sinus, cosinus) * 24 / (2 * np.pi)).astype(int) % 24]
        return np.c_[x[:, :FENETRE], x[:, -1], heure, heure * weekend[:, None]]
    a = colonnes(x)
    return colonnes(x_test) @ np.linalg.solve(a.T @ a + 0.1 * np.eye(a.shape[1]), a.T @ y)


def essai(graine, tours=TOURS):
    donnees = [preparer(generer(v)) for v in VILLES]
    tout_x, tout_y = (np.concatenate([d[0][k] for d in donnees]) for k in (0, 1))
    commun = federer(donnees, graine, tours)
    prox_1, prox_2 = (federer(donnees, graine, tours, mu) for mu in (0.01, 0.1))
    central = seul(tout_x, tout_y, graine, tours, 9)
    lignes = []
    for i, ville in enumerate(VILLES):
        (x, y), (x_test, y_test) = donnees[i]
        previsions = [x_test[:, FENETRE - 1], regression(x, y, x_test), prevoir(seul(x, y, graine, tours, i), x_test),
                      *(prevoir(m, x_test) for m in (commun, prox_1, prox_2, central))]
        lignes.append({"graine": graine, "ville": ville, **{c: rmse(p, y_test) for c, p in zip(COLONNES, previsions)}})
    return lignes


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as groupe:
        lignes = [l for essais in groupe.map(essai, range(5)) for l in essais]
    with open(ICI / "resultats.csv", "w", newline="", encoding="utf-8") as f:
        sortie = csv.DictWriter(f, lignes[0])
        sortie.writeheader()
        sortie.writerows([{c: round(v, 3) if isinstance(v, float) else v for c, v in l.items()} for l in lignes])
    print(f"{'':12}" + "".join(f"{c:>15}" for c in COLONNES))
    for ville in VILLES + ["Ensemble"]:
        t = np.array([[l[c] for c in COLONNES] for l in lignes if ville in (l["ville"], "Ensemble")])
        t = np.sqrt((t.reshape(5, -1, len(COLONNES)) ** 2).mean(axis=1))  # même nombre d'heures de test par ville
        print(f"{ville:12}" + "".join(f"{m:9.2f} ±{s:4.2f}" for m, s in zip(t.mean(0), t.std(0))))
