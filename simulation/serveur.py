"""Serveur cloud : il distribue le modèle, agrège les poids et suit les tours."""
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import donnees
import modele

URLS = {nom: f"http://127.0.0.1:{8101 + i}" for i, nom in enumerate(donnees.SITES)}
QUORUM = 2   # nombre minimal de sites pour agréger
DELAI = 4    # secondes avant d'abandonner une réponse
PAS = 0.05   # pas de SGD
ICI = Path(__file__).parent
SAUVEGARDE = ICI / "etat" / "serveur.json"

app = FastAPI(title="Serveur fédéré")
verrou = threading.Lock()
verrou_fichier = threading.Lock()
reveil = threading.Event()
DEPART = time.time()


class Reglages(BaseModel):
    tours: int = Field(20, ge=1, le=50)
    epoques: int = Field(2, ge=1, le=5)
    mu: float = Field(0, ge=0, le=1)
    profils: str = Field("differents", pattern="^(differents|semblables)$")
    rapide: bool = False


class Action(BaseModel):
    action: str


class Condition(BaseModel):
    condition: str


def etat_initial(reglages):
    return {
        "essai": time.time_ns(), "reglages": reglages, "poids": modele.initialiser().tolist(),
        "tour": 0, "objectif": 0, "phase": "attente", "historique": [], "calcul": None,
        "octets": 0, "journal": [], "sites": {n: "attente" for n in URLS},
    }


etat = etat_initial(Reglages().model_dump())


def noter(texte):
    etat["journal"] = [{"heure": time.strftime("%H:%M:%S"), "texte": texte}] + etat["journal"][:59]


def sauver():
    with verrou_fichier:
        tmp = SAUVEGARDE.with_suffix(".tmp")
        tmp.write_text(json.dumps(etat), encoding="utf-8")
        tmp.replace(SAUVEGARDE)


def phase(nom, duree=0.7):
    etat["phase"] = nom
    if not etat["reglages"]["rapide"]:
        time.sleep(duree)


def appeler(nom, chemin, corps):
    """Envoie une requête JSON à un site. Renvoie None si le site ne répond pas."""
    texte = json.dumps(corps)
    try:
        r = requests.post(URLS[nom] + chemin, data=texte, timeout=DELAI,
                          headers={"Content-Type": "application/json"})
        r.raise_for_status()
        return r.json(), len(texte) + len(r.content)
    except requests.RequestException:
        return None, 0


def appeler_tous(chemin, corps):
    with ThreadPoolExecutor(len(URLS)) as groupe:
        envois = {n: groupe.submit(appeler, n, chemin, corps) for n in URLS}
        resultats = {n: e.result() for n, e in envois.items()}
    etat["octets"] += sum(taille for _, taille in resultats.values())
    return {n: r for n, (r, _) in resultats.items() if r is not None}


def faire_un_tour():
    """Un tour complet. Renvoie False si le quorum n'est pas atteint."""
    debut = time.time()
    reglages, tour = etat["reglages"], etat["tour"] + 1

    etat["sites"] = {n: "attente" for n in URLS}
    phase("distribution")
    phase("entrainement")
    reponses = appeler_tous("/entrainer", {
        "tour": tour, "poids": etat["poids"], "epoques": reglages["epoques"], "pas": PAS, "mu": reglages["mu"]})
    etat["sites"] = {n: "recu" if n in reponses else "absent" for n in URLS}
    for n in URLS:
        if n not in reponses:
            noter(f"Tour {tour} : {n} n'a pas répondu.")
    if len(reponses) < QUORUM:
        etat["phase"] = "quorum"
        noter(f"Tour {tour} replanifié : {len(reponses)} réponse(s), il en faut {QUORUM}.")
        return False

    phase("remontee")
    phase("agregation", 0.4)
    modeles = [np.array(r["poids"]) for r in reponses.values()]
    effectifs = [r["exemples"] for r in reponses.values()]
    nouveau = modele.fedavg(modeles, effectifs)
    etat["phase"] = "evaluation"
    mesures = appeler_tous("/evaluer", {"poids": nouveau.tolist()})
    if not mesures:
        noter(f"Tour {tour} replanifié : aucun site n'a pu évaluer le modèle.")
        return False
    total = sum(m["exemples"] for m in mesures.values())
    ligne = {"tour": tour, "agreges": list(reponses), "evalues": list(mesures),
             "duree": round(time.time() - debut, 2)}
    for cle in ("fedavg", "local", "persistance"):
        ligne[cle] = float(np.sqrt(sum(m["exemples"] * m[cle] ** 2 for m in mesures.values()) / total))

    # Le tour est validé en une fois : un arrêt avant ce point refait le tour entier.
    with verrou_fichier:
        etat["calcul"] = {
            "tour": tour, "resultat": float(nouveau[0]),
            "lignes": [{"site": n, "exemples": r["exemples"], "poids": r["poids"][0]} for n, r in reponses.items()]}
        etat["historique"].append(ligne)
        etat["poids"], etat["tour"] = nouveau.tolist(), tour
    noter(f"Tour {tour} terminé avec {', '.join(reponses)}.")
    phase("attente", 0.3)
    return True


def boucle():
    while True:
        reveil.wait()
        reveil.clear()
        while etat["tour"] < etat["objectif"]:
            try:
                with verrou:
                    reussi = faire_un_tour()
                    sauver()
            except Exception as erreur:
                noter(f"Erreur pendant le tour : {erreur}")
                reussi = False
            time.sleep(0.02 if reussi else 2)
        etat["phase"] = "attente"


@app.get("/")
def page():
    return FileResponse(ICI / "tableau.html", headers={"Cache-Control": "no-store"})


@app.get("/etat")
def lire_etat():
    return {k: v for k, v in etat.items() if k != "poids"} | {
        "actif": etat["tour"] < etat["objectif"], "nb_poids": modele.NB_POIDS, "quorum": QUORUM}


@app.get("/sites")
def lire_sites():
    def sante(nom):
        try:
            return requests.get(URLS[nom] + "/sante", timeout=1).json()
        except requests.RequestException:
            return {"condition": "arrete"}
    with ThreadPoolExecutor(len(URLS)) as groupe:
        sites = dict(zip(URLS, groupe.map(sante, URLS)))
    return {"sites": sites, "serveur": {"pid": os.getpid(), "secondes": round(time.time() - DEPART)}}


@app.post("/action")
def agir(d: Action):
    if d.action == "lancer":
        if etat["tour"] >= etat["reglages"]["tours"]:
            raise HTTPException(409, "Essai terminé. Cliquez sur « Nouvel essai ».")
        etat["objectif"] = etat["reglages"]["tours"]
    elif d.action == "un_tour":
        etat["objectif"] = min(max(etat["objectif"], etat["tour"] + 1), 50)
    elif d.action == "pause":
        etat["objectif"] = etat["tour"]
    elif d.action == "crash":
        # Le processus s'arrête vraiment. lancer.py le relance.
        threading.Timer(0.2, os._exit, [1]).start()
    else:
        raise HTTPException(400, "Action inconnue")
    sauver()
    reveil.set()
    return {"ok": True}


@app.post("/reinitialiser")
def reinitialiser(reglages: Reglages):
    global etat
    etat["objectif"] = 0
    with verrou:
        # On vérifie tous les sites avant d'en modifier un seul.
        absents = [n for n, s in lire_sites()["sites"].items() if s["condition"] == "arrete"]
        if not absents:
            prets = appeler_tous("/reinitialiser", {"profils": reglages.profils})
            absents = [n for n in URLS if n not in prets]
        if absents:
            raise HTTPException(503, f"Site injoignable : {', '.join(absents)}. Réessayez dans quelques secondes.")
        etat = etat_initial(reglages.model_dump())
        noter("Nouvel essai. Tous les modèles repartent des mêmes poids.")
        sauver()
    return {"ok": True}


@app.post("/sites/{nom}/condition")
def condition(nom: str, d: Condition):
    if nom not in URLS or d.condition not in ("normal", "lent", "coupe"):
        raise HTTPException(400, "Demande inconnue")
    if appeler(nom, "/condition", d.model_dump())[0] is None:
        raise HTTPException(503, f"{nom} est injoignable")
    noter({"normal": f"{nom} : réseau normal.", "lent": f"{nom} : 1 s de délai ajoutée.",
           "coupe": f"{nom} : connexion coupée."}[d.condition])
    return {"ok": True}


if __name__ == "__main__":
    SAUVEGARDE.parent.mkdir(exist_ok=True)
    if SAUVEGARDE.exists():
        etat = json.loads(SAUVEGARDE.read_text(encoding="utf-8"))
        noter(f"Serveur redémarré. Reprise de la sauvegarde du tour {etat['tour']}.")
        etat["phase"] = "attente"
    threading.Thread(target=boucle, daemon=True).start()
    reveil.set()
    uvicorn.run(app, host="127.0.0.1", port=8100, log_level="warning")
