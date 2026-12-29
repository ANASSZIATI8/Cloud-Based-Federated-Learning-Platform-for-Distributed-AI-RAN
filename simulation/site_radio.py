"""Un site radio : il garde ses mesures et entraîne les modèles localement."""
import os
import sys
import threading
import time
from pathlib import Path

import numpy as np
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import donnees
import modele

NOM = sys.argv[1]
PORT = 8101 + donnees.SITES.index(NOM)
DOSSIER = Path(__file__).parent / "etat" / NOM.lower()
MODELE_LOCAL = DOSSIER / "modele_local.npz"

app = FastAPI(title=f"Site de {NOM}")
# Le tableau de bord lit les courbes directement ici, sans passer par le serveur.
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:8100"], allow_methods=["GET"])
verrou = threading.Lock()
DEPART = time.time()


class Site:
    condition = "normal"  # normal, lent ou coupe

    def preparer(self, profils):
        self.profils = profils
        self.mesures = donnees.generer(NOM, profils)
        self.x, self.y, self.x_test, self.y_test = donnees.exemples(self.mesures)
        donnees.ecrire_csv(self.mesures, DOSSIER / "mesures.csv")

    def nouveau(self, profils):
        self.preparer(profils)
        self.local = modele.initialiser()  # modèle entraîné seul, pour comparer
        self.recu = self.local.copy()      # dernier modèle global reçu
        self.tour = 0
        self.sauver()

    def sauver(self):
        tmp = DOSSIER / "tmp.npz"
        np.savez(tmp, local=self.local, recu=self.recu, tour=self.tour, profils=self.profils)
        tmp.replace(MODELE_LOCAL)

    def charger(self):
        f = np.load(MODELE_LOCAL)
        self.preparer(str(f["profils"]))
        self.local, self.recu, self.tour = f["local"], f["recu"], int(f["tour"])


site = Site()


class Depart(BaseModel):
    profils: str


class Condition(BaseModel):
    condition: str


class Entrainement(BaseModel):
    tour: int
    poids: list[float]
    epoques: int
    pas: float
    mu: float


class Evaluation(BaseModel):
    poids: list[float]


def reseau():
    """Applique la condition réseau choisie dans le tableau de bord."""
    if site.condition == "coupe":
        raise HTTPException(503, "Site hors ligne")
    if site.condition == "lent":
        time.sleep(1)


@app.get("/sante")
def sante():
    return {"site": NOM, "condition": site.condition, "tour": site.tour, "profils": site.profils,
            "pid": os.getpid(), "secondes": round(time.time() - DEPART)}


@app.post("/condition")
def changer_condition(d: Condition):
    if d.condition not in ("normal", "lent", "coupe"):
        raise HTTPException(400, "Condition inconnue")
    site.condition = d.condition
    return sante()


@app.post("/reinitialiser")
def reinitialiser(d: Depart):
    if d.profils not in ("differents", "semblables"):
        raise HTTPException(400, "Profils inconnus")
    with verrou:
        site.condition = "normal"
        site.nouveau(d.profils)
    return sante()


@app.post("/entrainer")
def entrainer(d: Entrainement):
    reseau()
    with verrou:
        graine = d.tour * 10 + donnees.SITES.index(NOM)
        w = modele.entrainer(np.array(d.poids), site.x, site.y, d.epoques, d.pas, d.mu, graine)
        # Même nombre d'époques pour le modèle local, une seule fois par tour.
        if d.tour > site.tour:
            site.local = modele.entrainer(site.local, site.x, site.y, d.epoques, d.pas, 0, graine)
            site.tour = d.tour
            site.sauver()
    # Seuls les poids et le nombre d'exemples quittent le site.
    return {"poids": w.tolist(), "exemples": len(site.x)}


@app.post("/evaluer")
def evaluer(d: Evaluation):
    reseau()
    with verrou:
        site.recu = np.array(d.poids)
        site.sauver()
        return {
            "exemples": len(site.y_test),
            "fedavg": modele.rmse(site.recu, site.x_test, site.y_test),
            "local": modele.rmse(site.local, site.x_test, site.y_test),
            "persistance": 100 * float(np.sqrt(np.mean((site.x_test[:, 0] - site.y_test) ** 2))),
        }


@app.get("/journee/{jour}")
def journee(jour: int):
    """Courbes d'un jour de test, lues par le navigateur de l'opérateur."""
    if site.condition == "coupe":
        raise HTTPException(503, "Site hors ligne")
    if not 0 <= jour < donnees.JOURS_TEST:
        raise HTTPException(400, "Jour inconnu")
    with verrou:
        lignes = slice(jour * 24, jour * 24 + 24)
        x = site.x_test[lignes]
        return {
            "match": bool(x[:, 6].any()),
            "reel": (100 * site.y_test[lignes]).round(1).tolist(),
            "fedavg": (100 * modele.prevoir(site.recu, x)).round(1).tolist(),
            "local": (100 * modele.prevoir(site.local, x)).round(1).tolist(),
            "persistance": (100 * x[:, 0]).round(1).tolist(),
        }


if __name__ == "__main__":
    DOSSIER.mkdir(parents=True, exist_ok=True)
    if MODELE_LOCAL.exists():
        site.charger()
    else:
        site.nouveau("differents")
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
