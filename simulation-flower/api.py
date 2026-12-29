"""Contrôleur : lance les sessions d'apprentissage et pilote les pannes de démonstration."""
import json
import re
import socket
import sqlite3
import subprocess
import threading
import time
from contextlib import asynccontextmanager, closing

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import services
from services import ETAT, ICI, SCRIPTS, SERVEUR, VILLES

COURANTE = ETAT / "session.json"
session = None  # réglages de la session en cours
evenements = []
fin = threading.Event()
verrou = threading.Lock()  # une seule action à la fois sur la session
a_reprendre = False
controle = 0.0  # heure du dernier contrôle de l'exécution


class Reglages(BaseModel):
    tours: int = Field(15, ge=1, le=50)
    mu: float = Field(0.0, ge=0, le=10)


def noter(texte):
    evenements.insert(0, {"heure": time.strftime("%H:%M:%S"), "texte": texte})
    del evenements[60:]


def tours_faits(nom, table="tours"):
    try:
        base = sqlite3.connect(ETAT / "suivi.db", timeout=5)
        try:
            return base.execute(f"SELECT COALESCE(MAX(tour), 0) FROM {table} WHERE session = ?", [nom]).fetchone()[0]
        finally:
            base.close()
    except sqlite3.OperationalError:
        return 0  # aucune session n'a encore créé la base


def enregistrer():
    COURANTE.write_text(json.dumps(session), encoding="utf-8")


def flwr(*arguments):
    r = subprocess.run([str(SCRIPTS / "flwr"), *arguments], capture_output=True, text=True,
                       encoding="utf-8", env=services.ENV, timeout=60)
    return r.stdout + r.stderr


def soumettre(s):
    """Envoie l'application au serveur Flower avec la commande « flwr run »."""
    config = (f'tours={s["tours"]} mu={float(s["mu"])} session="{s["nom"]}" '
              f'dossier="{ETAT.as_posix()}"')
    texte = flwr("run", str(ICI / "application"), "local", "--run-config", config, "--format", "json")
    trouve = re.search(r'"run-id": "?(\d+)', texte)
    if not trouve:
        raise RuntimeError(texte[-300:])
    s["run"] = trouve[1]


def suivre_session():
    """Reprend la session après une panne, ou la déclare terminée."""
    global a_reprendre, controle
    if session is None or session["fini"]:
        a_reprendre = False
        return
    if tours_faits(session["nom"], "notes") >= session["tours"]:
        session["fini"], a_reprendre = True, False
        enregistrer()
        noter("Session terminée.")
    elif a_reprendre and time.time() - services.depuis[SERVEUR] > 5:
        soumettre(session)
        enregistrer()
        a_reprendre, controle = False, time.time()
        noter(f"Session reprise après le tour {tours_faits(session['nom'])}.")
    elif not a_reprendre and time.time() - controle > 10:
        controle = time.time()
        if '"finished:' in flwr("ls", "local", "--run-id", session["run"], "--format", "json"):
            # La note finale a pu arriver juste avant cette réponse
            a_reprendre = tours_faits(session["nom"], "notes") < session["tours"]


def relancer_programmes():
    """À appeler avec le verrou. Renvoie vrai si le serveur Flower vient d'être relancé."""
    relances = services.surveiller()
    for nom in relances:
        noter(f"{nom} : programme relancé automatiquement.")
    return SERVEUR in relances


def attendre_serveur():
    """Attend que le serveur Flower accepte les connexions, 20 secondes au maximum."""
    for _ in range(40):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", 9091)) == 0:
                return
        time.sleep(0.5)


def boucle():
    global a_reprendre
    while not fin.wait(1):
        try:
            with verrou:
                a_reprendre = relancer_programmes() or a_reprendre
                suivre_session()
        except Exception as erreur:  # le contrôleur doit survivre à une panne
            noter(f"Nouvel essai dans une seconde : {str(erreur)[-160:]}")


@asynccontextmanager
async def vie(_):
    global session, a_reprendre
    services.demarrer_tout()
    if COURANTE.exists():
        session = json.loads(COURANTE.read_text(encoding="utf-8"))
        a_reprendre = not session["fini"]
    fil = threading.Thread(target=boucle)
    fil.start()
    yield
    fin.set()
    fil.join()
    for nom in services.COMMANDES:
        services.arreter(nom)


app = FastAPI(title="Contrôleur AI-RAN", lifespan=vie)
# La carte est affichée par le tableau de bord (port 8201) et lit /carte ici (port 8200)
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:8201", "http://localhost:8201"], allow_methods=["GET"])


@app.get("/etat")
def lire_etat():
    return {"session": session, "tour": tours_faits(session["nom"]) if session else 0,
            "services": services.etat(), "evenements": evenements}


@app.get("/carte")
def lire_carte():
    """L'étape de chaque site et sa part dans la dernière moyenne, pour la carte animée."""
    tour = tours_faits(session["nom"]) if session else 0
    en_cours = session is not None and not session["fini"]
    exemples = {}
    if tour:
        with closing(sqlite3.connect(ETAT / "suivi.db", timeout=5)) as base:
            exemples = dict(base.execute("SELECT ville, exemples FROM participations WHERE session = ? AND tour = ?", [session["nom"], tour]))
    sites = {}
    for ville in VILLES:
        etape = "recoit" if en_cours else "repos"
        fichier = ETAT / "sites" / ville / "etape.txt"
        if ville in services.coupes:
            etape = "coupe"
        elif en_cours and fichier.exists():
            lu = fichier.read_text(encoding="utf-8").split()
            if lu[:2] == [session["nom"], str(tour + 1)]:
                etape = lu[2]
        sites[ville] = {"etape": etape, "part": round(100 * exemples.get(ville, 0) / sum(exemples.values()), 1) if exemples else None}
    serveur = services.processus[SERVEUR].poll() is None
    return {"en_cours": en_cours, "tour": tour, "tours": session["tours"] if session else 0,
            "methode": "FedProx" if session and session["mu"] else "FedAvg", "serveur": serveur, "sites": sites}


@app.post("/sessions")
def lancer(reglages: Reglages):
    global session, a_reprendre, controle
    with verrou:
        if session and not session["fini"]:
            raise HTTPException(409, "Une session est déjà en cours.")
        relancer_programmes()  # le serveur vient peut-être de tomber
        attendre_serveur()
        nouvelle = {"nom": time.strftime("%Y%m%d-%H%M%S"), **reglages.model_dump(), "fini": False}
        try:
            soumettre(nouvelle)
        except Exception:
            raise HTTPException(503, "Le serveur Flower ne répond pas. Réessayez dans quelques secondes.")
        session, a_reprendre, controle = nouvelle, False, time.time()
        enregistrer()
        noter(f"Session lancée : {reglages.tours} tours, {'FedProx' if reglages.mu else 'FedAvg'}.")
        return session


@app.post("/sessions/arret")
def arreter_session():
    global a_reprendre
    with verrou:
        if not session or session["fini"]:
            raise HTTPException(409, "Aucune session en cours.")
        flwr("stop", session["run"], "local")
        session["fini"], a_reprendre = True, False
        enregistrer()
        noter("Session arrêtée par l'opérateur.")


@app.post("/sites/{ville}/{action}")
def piloter_site(ville: str, action: str):
    if ville not in VILLES or action not in ("couper", "rebrancher"):
        raise HTTPException(404, "Site ou action inconnus.")
    if action == "couper" and ville not in services.coupes:
        services.coupes.add(ville)
        services.arreter(ville)
        noter(f"{ville} : site coupé.")
    if action == "rebrancher" and ville in services.coupes:
        services.demarrer(ville)
        services.coupes.discard(ville)
        noter(f"{ville} : site rebranché.")


@app.post("/panne")
def panne_serveur():
    services.arreter(SERVEUR)
    noter("Panne provoquée : le serveur Flower est arrêté brutalement.")
