"""Vérifie la simulation ouverte : tours, quorum, panne du serveur, résultats."""
import csv
import time
from pathlib import Path

import requests

import donnees

S = "http://127.0.0.1:8100"


def post(chemin, corps):
    r = requests.post(S + chemin, json=corps, timeout=30)
    r.raise_for_status()


def etat():
    return requests.get(S + "/etat", timeout=5).json()


def attendre(condition, message, limite=60):
    fin = time.time() + limite
    while time.time() < fin:
        try:
            e = etat()
            if condition(e):
                return e
        except requests.RequestException:
            pass
        time.sleep(0.1)
    raise SystemExit("ÉCHEC : " + message)


def essai(profils="differents", mu=0.0, tours=20):
    post("/reinitialiser", {"profils": profils, "mu": mu, "tours": tours, "epoques": 2, "rapide": True})
    post("/action", {"action": "lancer"})
    return attendre(lambda e: e["tour"] == tours and not e["actif"] and len(e["historique"]) == tours, "essai non terminé")


def verifier(ok, message):
    if not ok:
        raise SystemExit("ÉCHEC : " + message)
    print("OK    " + message)


lignes = []
for profils in ("differents", "semblables"):
    for mu in (0.0, 0.01, 0.1):
        h = essai(profils, mu)["historique"]
        lignes.append([profils, mu] + [round(h[t - 1][c], 2) for t in (10, 20) for c in ("fedavg", "local", "persistance")])
with open(Path(__file__).parent / "resultats.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["profils", "mu", "federe_t10", "local_t10", "persistance_t10", "federe_t20", "local_t20", "persistance_t20"])
    w.writerows(lignes)
for l in lignes:
    print("     ", *l)

courbe = lambda e: [(l["fedavg"], l["local"]) for l in e["historique"]]
e = essai()
verifier(courbe(e) == courbe(essai()), "deux essais identiques donnent le même résultat")
c = e["calcul"]
moyenne = sum(l["exemples"] * l["poids"] for l in c["lignes"]) / sum(l["exemples"] for l in c["lignes"])
simple = sum(l["poids"] for l in c["lignes"]) / 3
verifier(abs(moyenne - c["resultat"]) < 1e-12 and abs(simple - c["resultat"]) > 1e-6, "FedAvg pondère selon le nombre d'exemples")

post("/reinitialiser", {"tours": 20, "rapide": True})
post("/sites/Casablanca/condition", {"condition": "coupe"})
post("/action", {"action": "un_tour"})
e = attendre(lambda e: e["tour"] == 1 and not e["actif"] and e["historique"], "tour à deux sites")
verifier(e["historique"][0]["agreges"] == ["Tanger", "Rabat"], "deux sites sur trois suffisent")
post("/sites/Rabat/condition", {"condition": "coupe"})
post("/action", {"action": "un_tour"})
e = attendre(lambda e: e["phase"] == "quorum", "quorum")
verifier(e["tour"] == 1, "un seul site ne suffit pas, le tour attend")
for nom in ("Rabat", "Casablanca"):
    post(f"/sites/{nom}/condition", {"condition": "normal"})
e = attendre(lambda e: len(e["historique"]) == 2, "reprise après quorum")
verifier(len(e["historique"][1]["agreges"]) == 3, "le tour reprend quand les sites reviennent")

post("/sites/Rabat/condition", {"condition": "lent"})
post("/action", {"action": "un_tour"})
e = attendre(lambda e: len(e["historique"]) == 3, "tour lent")
verifier(e["historique"][2]["duree"] >= 2 > e["historique"][1]["duree"], f"un site lent retarde tout le tour ({e['historique'][2]['duree']} s)")

# Même essai avec un arrêt brutal du serveur au milieu
reference = essai(tours=6)["historique"][5]["fedavg"]
post("/reinitialiser", {"tours": 6, "rapide": False})
post("/action", {"action": "lancer"})
attendre(lambda e: e["tour"] == 2, "deux tours")
post("/action", {"action": "crash"})
time.sleep(1)
e = attendre(lambda e: "redémarré" in " ".join(l["texte"] for l in e["journal"]), "redémarrage")
verifier(e["tour"] >= 1 and e["actif"], "le serveur reprend l'essai après un arrêt brutal")
e = attendre(lambda e: e["tour"] == 6 and len(e["historique"]) == 6, "fin après panne")
verifier([l["tour"] for l in e["historique"]] == [1, 2, 3, 4, 5, 6], "aucun tour ne manque après la panne")
verifier(abs(e["historique"][5]["fedavg"] - reference) < 1e-9, "le résultat final est le même qu'en l'absence de panne")
for i, nom in enumerate(donnees.SITES):
    verifier(requests.get(f"http://127.0.0.1:{8101 + i}/journee/4").json()["match"] == (nom == "Casablanca"), f"journée de test lue chez {nom}")
post("/reinitialiser", {})
print("Toutes les vérifications sont passées.")
