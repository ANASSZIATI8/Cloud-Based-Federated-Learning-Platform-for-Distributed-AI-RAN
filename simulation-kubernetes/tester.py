"""Vérifie la plateforme en marche. Durée : environ 8 minutes. À lancer sans session en cours :
docker compose run --rm tester [nom de la vérification]
"""
import sqlite3
import sys
import time
from contextlib import closing

import numpy as np
import requests

from comparer import creer, essai

API = "http://controleur:8300"


def verifier(condition, texte):
    print("OK   " if condition else "ÉCHEC", texte, flush=True)
    if not condition:
        sys.exit(1)


def etat():
    return requests.get(API + "/etat", timeout=10).json()


def attendre(condition, limite):
    debut = time.time()
    while time.time() - debut < limite:
        if condition(etat()):
            return time.time() - debut
        time.sleep(0.5)
    verifier(False, f"rien après {limite} s : {etat()['evenements'][:4]}")


def lire(requete, nom):
    with closing(sqlite3.connect("/donnees/suivi.db")) as base:
        return base.execute(requete, [nom]).fetchall()


def lancer(tours):
    r = requests.post(API + "/sessions", json={"tours": tours}, timeout=60)
    verifier(r.ok, f"session de {tours} tours lancée")
    return r.json()["nom"]


def sans_panne():
    nom = lancer(3)
    attendre(lambda e: e["session"]["fini"], 150)
    mesure = dict(lire("SELECT ville, modele FROM notes WHERE session = ? AND tour = 3", nom))
    attendu = {ligne["ville"]: ligne["fedavg"] for ligne in essai(0, tours=3)}
    ecart = max(abs(np.sqrt(mesure[v]) - attendu[v]) for v in attendu)
    verifier(ecart < 0.02, f"Flower donne le même résultat que le calcul direct (écart {ecart:.4f} point)")
    envois = [poids for poids, in lire("SELECT poids FROM envois WHERE session = ?", nom)]
    attendus = sum(p.numel() for p in creer().parameters())
    verifier(envois == [attendus] * 9, f"à chaque tour, chaque ville envoie les {attendus} poids du modèle")


def avec_pannes():
    nom = lancer(6)
    attendre(lambda e: e["tour"] >= 1, 120)
    requests.post(API + "/sites/Rabat/couper", timeout=20)
    attendre(lambda e: e["tour"] >= 3, 150)
    requests.post(API + "/sites/Rabat/rebrancher", timeout=20)
    attendre(lambda e: e["tour"] >= 4, 120)
    ancien = etat()["services"][0]["demarrage"]
    requests.post(API + "/panne", timeout=20)
    attendre(lambda e: e["services"][0]["demarrage"] not in (None, ancien), 20)
    verifier(True, "le serveur Flower redémarre seul")
    duree = attendre(lambda e: e["session"]["fini"], 240)
    print(f"      fin de la session {duree:.0f} s après la panne")
    presents = dict(lire("SELECT tour, COUNT(*) FROM participations WHERE session = ? GROUP BY tour", nom))
    verifier(sorted(presents) == [1, 2, 3, 4, 5, 6], "les six tours sont faits malgré la panne du serveur")
    verifier(2 in presents.values(), "l'entraînement continue avec deux sites sur trois")
    verifier(max(presents[5], presents[6]) == 3, "Rabat participe de nouveau après son retour")


def deux_sites_perdus():
    nom = lancer(3)
    attendre(lambda e: e["tour"] >= 1, 120)
    for ville in ("Rabat", "Tanger"):
        requests.post(f"{API}/sites/{ville}/couper", timeout=20)
    time.sleep(20)
    verifier(etat()["tour"] == 1, "un seul site ne suffit pas, le tour attend")
    for ville in ("Rabat", "Tanger"):
        requests.post(f"{API}/sites/{ville}/rebrancher", timeout=20)
    duree = attendre(lambda e: e["tour"] >= 2, 150)
    print(f"      tour suivant {duree:.0f} s après le retour des sites")
    attendre(lambda e: e["session"]["fini"], 120)
    presents = lire("SELECT tour, COUNT(*) FROM participations WHERE session = ? GROUP BY tour", nom)
    verifier([t for t, _ in presents] == [1, 2, 3], "aucun tour ne manque")


def executions():
    """Nombre d'exécutions en cours sur le serveur Flower."""
    return requests.get(API + "/executions", timeout=60).json()


def panne_du_serveur():
    ancien = etat()["services"][0]["demarrage"]
    requests.post(API + "/panne", timeout=20)
    attendre(lambda e: e["services"][0]["demarrage"] not in (None, ancien), 20)


def clics_inhabituels():
    lancer(3)
    attendre(lambda e: e["tour"] >= 1, 120)
    panne_du_serveur()
    verifier(requests.post(API + "/sessions/arret", timeout=60).ok, "session arrêtée juste après une panne")
    time.sleep(15)
    verifier(executions() == 0, "elle ne reprend pas toute seule")
    for delai in (0, 0.2, 1):
        requests.post(API + "/panne", timeout=20)
        time.sleep(delai)
        lancer(1)
        time.sleep(8)
        verifier(executions() == 1, f"lancée {delai} s après une panne, elle n'est pas doublée")
        attendre(lambda e: e["session"]["fini"], 120)


if __name__ == "__main__":
    # Sans argument, tout est vérifié. Sinon : python tester.py sans_panne
    verifications = {f.__name__: f for f in (sans_panne, avec_pannes, deux_sites_perdus, clics_inhabituels)}
    for nom_verification in sys.argv[1:] or verifications:
        verifications[nom_verification]()
    print("Toutes les vérifications sont passées.")
