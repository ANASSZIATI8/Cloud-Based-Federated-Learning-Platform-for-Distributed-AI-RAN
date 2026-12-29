"""Contrôleur : lance les sessions d'apprentissage et pilote les pannes de démonstration."""
import json
import os
import re
import socket
import sqlite3
import subprocess
import threading
import time
from contextlib import asynccontextmanager, closing
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

if "KUBERNETES_SERVICE_HOST" in os.environ:  # variable présente dans chaque pod
    import services_kubernetes as services
else:
    import services

SERVEUR, VILLES = services.SERVEUR, services.VILLES

ETAT = Path("/donnees")
COURANTE = ETAT / "session.json"
session = None  # réglages de la session en cours
evenements = []
probleme = "demarrage"  # « demarrage » avant la première lecture réussie, puis « reprise » si une lecture échoue
fin = threading.Event()
verrou = threading.Lock()  # une seule action à la fois sur la session
relances = {}  # nombre de relances déjà vues pour chaque conteneur
controle = 0.0  # heure du dernier contrôle de l'exécution


class Reglages(BaseModel):
    tours: int = Field(15, ge=1, le=50)
    mu: float = Field(0.0, ge=0, le=10)


def noter(texte, technique=False):
    """Ajoute une ligne au journal. Une ligne technique reste dans le journal, sans être affichée en haut de la page."""
    evenements.insert(0, {"heure": time.strftime("%H:%M:%S"), "texte": texte, "technique": technique})
    del evenements[60:]


def tours_faits(nom, table="tours"):
    try:
        # Lecture seule : c'est le serveur Flower qui crée la base
        base = sqlite3.connect(f"file:{ETAT}/suivi.db?mode=ro", uri=True, timeout=5)
        try:
            return base.execute(f"SELECT COALESCE(MAX(tour), 0) FROM {table} WHERE session = ?", [nom]).fetchone()[0]
        finally:
            base.close()
    except sqlite3.OperationalError:
        return 0  # aucune session n'a encore créé la base


def enregistrer():
    COURANTE.write_text(json.dumps(session), encoding="utf-8")


def flwr(*arguments):
    r = subprocess.run(["flwr", *arguments], capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    return r.stdout + r.stderr


def soumettre(s):
    """Envoie l'application au serveur Flower avec la commande « flwr run »."""
    config = (f'tours={s["tours"]} mu={float(s["mu"])} session="{s["nom"]}" '
              f'dossier="{ETAT}"')
    debut = services.demarrage(SERVEUR)
    texte = flwr("run", "application", "local", "--run-config", config, "--format", "json")
    trouve = re.search(r'"run-id": "?(\d+)', texte)
    if not trouve:
        raise RuntimeError(texte[-300:])
    s["run"], s["serveur"] = trouve[1], debut  # si « debut » change, le serveur a été relancé


def suivre_session():
    """Reprend la session après une panne, ou la déclare terminée."""
    global controle
    if session is None or session["fini"]:
        return
    debut = services.demarrage(SERVEUR)
    if debut is None:  # le serveur redémarre
        return
    if tours_faits(session["nom"], "notes") >= session["tours"]:
        session["fini"] = True
        enregistrer()
        noter("Session terminée.")
    elif session["serveur"] != debut:  # Docker a relancé le serveur : il a oublié cette session
        if services.age(debut) > 5:
            soumettre(session)
            enregistrer()
            controle = time.time()
            noter(f"Session reprise après le tour {tours_faits(session['nom'])}.")
    elif time.time() - controle > 10:
        controle = time.time()
        if '"finished:' in flwr("ls", "local", "--run-id", session["run"], "--format", "json"):
            # La note finale a pu arriver juste avant cette réponse
            if tours_faits(session["nom"], "notes") < session["tours"]:
                session["serveur"] = None  # exécution finie trop tôt : on la reprend


def noter_relances():
    """Docker relance les conteneurs en panne. On le constate avec leur nombre de relances."""
    for ligne in services.etat():
        nom, nombre = ligne["service"], ligne["relances"]
        if nombre > relances.get(nom, nombre):
            noter(f"{nom} : relancé automatiquement par {services.MOTEUR}.")
        relances[nom] = nombre


def attendre_serveur():
    """Attend que le serveur Flower accepte les connexions, 20 secondes au maximum."""
    for _ in range(40):
        try:
            if services.demarrage(SERVEUR):  # sinon, l'ancien pod peut encore répondre pendant qu'il s'arrête
                socket.create_connection(("superlink", 9091), timeout=1).close()
                return
        except OSError:
            pass
        time.sleep(0.5)


def boucle():
    global probleme
    while not fin.wait(1):
        try:
            with verrou:
                noter_relances()
                suivre_session()
            probleme = None
        except Exception as erreur:  # le contrôleur doit survivre à une panne
            probleme = probleme or "reprise"
            texte = f"Nouvel essai chaque seconde : {str(erreur)[-160:]}"
            if not evenements or evenements[0]["texte"] != texte:  # une seule ligne pour la même erreur
                noter(texte, technique=True)


@asynccontextmanager
async def vie(_):
    global session
    if COURANTE.exists():
        session = json.loads(COURANTE.read_text(encoding="utf-8"))
    fil = threading.Thread(target=boucle)
    fil.start()
    yield
    fin.set()
    fil.join()


app = FastAPI(title="Contrôleur AI-RAN", lifespan=vie)
# La carte est affichée par le tableau de bord (port 8301) et lit /carte ici (port 8300)
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:8301", "http://localhost:8301"], allow_methods=["GET"])


@app.get("/etat")
def lire_etat():
    return {"session": session, "tour": tours_faits(session["nom"]) if session else 0,
            "services": services.etat(), "evenements": evenements, "probleme": probleme, "moteur": services.MOTEUR}


@app.get("/metrics", response_class=PlainTextResponse)
def publier_mesures():
    """Les chiffres de la plateforme, au format de Prometheus : nom{etiquette="valeur"} nombre."""
    lignes = []

    def ajouter(nom, valeur, **etiquettes):
        texte = ",".join(f'{cle}="{v}"' for cle, v in etiquettes.items())
        lignes.append(f"airan_{nom}{{{texte}}} {valeur}")

    for s in services.etat():
        ajouter("programme_en_marche", int(s["etat"] == "En marche"), programme=s["service"])
        ajouter("programme_relances", s["relances"], programme=s["service"])
    ajouter("session_en_cours", int(session is not None and not session["fini"]))
    if session and (ETAT / "suivi.db").exists():
        methode = "FedProx" if session["mu"] else "FedAvg"
        ajouter("tour", tours_faits(session["nom"]), methode=methode)
        ajouter("tours_prevus", session["tours"], methode=methode)
        with closing(sqlite3.connect(f"file:{ETAT}/suivi.db?mode=ro", uri=True, timeout=5)) as base:
            tour = base.execute("SELECT tour, duree FROM tours WHERE session = ? ORDER BY tour DESC LIMIT 1", [session["nom"]]).fetchone()
            if tour:
                presentes = base.execute("SELECT COUNT(*) FROM participations WHERE session = ? AND tour = ?", [session["nom"], tour[0]]).fetchone()[0]
                ajouter("tour_duree_secondes", tour[1])
                ajouter("villes_participantes", presentes)
            # La base garde l'erreur quadratique : la racine donne la RMSE, en points de charge
            for ville, modele, local, persistance in base.execute(
                    "SELECT ville, modele, local, persistance FROM notes WHERE session = ? "
                    "AND tour = (SELECT MAX(tour) FROM notes WHERE session = ?)", [session["nom"], session["nom"]]):
                for nom, erreur in ((methode, modele), ("Modèles locaux", local), ("Persistance", persistance)):
                    ajouter("erreur_rmse", round(erreur ** 0.5, 3), ville=ville, methode=nom)
    return "\n".join(lignes) + "\n"


def lire_etape(ville):
    """Demande son étape au site. Un site coupé ne répond pas."""
    try:
        r = httpx.get(f"http://{ville.lower()}:9100/etape.txt", timeout=2)
        return r.text.split() if r.is_success else []
    except httpx.HTTPError:
        return []


@app.get("/carte")
def lire_carte():
    """L'étape de chaque site et sa part dans la dernière moyenne, pour la carte animée."""
    tour = tours_faits(session["nom"]) if session else 0
    en_cours = session is not None and not session["fini"]
    exemples = {}
    if tour:
        with closing(sqlite3.connect(ETAT / "suivi.db", timeout=5)) as base:
            exemples = dict(base.execute("SELECT ville, exemples FROM participations WHERE session = ? AND tour = ?", [session["nom"], tour]))
    etats = {l["service"]: l["etat"] for l in services.etat()}
    sites = {}
    for ville in VILLES:
        etape = "recoit" if en_cours else "repos"
        if etats[ville] == "Coupé":
            etape = "coupe"
        elif en_cours:
            lu = lire_etape(ville)
            if lu[:2] == [session["nom"], str(tour + 1)]:
                etape = lu[2]
        sites[ville] = {"etape": etape, "part": round(100 * exemples.get(ville, 0) / sum(exemples.values()), 1) if exemples else None}
    serveur = etats[SERVEUR] == "En marche"
    return {"en_cours": en_cours, "tour": tour, "tours": session["tours"] if session else 0,
            "methode": "FedProx" if session and session["mu"] else "FedAvg", "serveur": serveur, "sites": sites}


@app.get("/executions")
def compter_executions():
    """Nombre d'exécutions en cours sur le serveur Flower. Sert aux vérifications."""
    texte = flwr("ls", "local", "--format", "json")
    return sum(f'"status": "{s}"' in ligne for ligne in texte.splitlines() for s in ("pending", "starting", "running"))


@app.post("/sessions")
def lancer(reglages: Reglages):
    global session, controle
    with verrou:
        if session and not session["fini"]:
            raise HTTPException(409, "Une session est déjà en cours.")
        attendre_serveur()  # il vient peut-être de tomber
        nouvelle = {"nom": time.strftime("%Y%m%d-%H%M%S"), **reglages.model_dump(), "fini": False}
        try:
            soumettre(nouvelle)
        except Exception:
            raise HTTPException(503, "Le serveur Flower ne répond pas. Réessayez dans quelques secondes.")
        session, controle = nouvelle, time.time()
        enregistrer()
        noter(f"Session lancée : {reglages.tours} tours, {'FedProx' if reglages.mu else 'FedAvg'}.")
        return session


@app.post("/sessions/arret")
def arreter_session():
    with verrou:
        if not session or session["fini"]:
            raise HTTPException(409, "Aucune session en cours.")
        flwr("stop", session["run"], "local")
        session["fini"] = True
        enregistrer()
        noter("Session arrêtée par l'opérateur.")


@app.post("/sites/{ville}/{action}")
def piloter_site(ville: str, action: str):
    if ville not in VILLES or action not in ("couper", "rebrancher"):
        raise HTTPException(404, "Site ou action inconnus.")
    if action == "couper":
        services.couper(ville)
        noter(f"{ville} : site coupé.")
    else:
        services.demarrer(ville)
        noter(f"{ville} : site rebranché.")


@app.post("/panne")
def panne_serveur():
    noter("Panne provoquée : le serveur Flower est arrêté brutalement.")
    services.planter(SERVEUR)
