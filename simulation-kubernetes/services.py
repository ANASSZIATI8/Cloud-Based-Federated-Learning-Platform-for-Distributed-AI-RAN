"""Lit l'état des conteneurs et les pilote, par l'API de Docker."""
import time
from datetime import datetime

import httpx

MOTEUR = "Docker"
SERVEUR = "Serveur Flower"
VILLES = ["Tanger", "Rabat", "Casablanca"]
CONTENEURS = {SERVEUR: "airan-superlink", "Contrôleur": "airan-controleur", "Tableau de bord": "airan-tableau",
              **{v: f"airan-{v.lower()}" for v in VILLES}}

docker = httpx.Client(transport=httpx.HTTPTransport(uds="/var/run/docker.sock"), base_url="http://docker", timeout=30)


def lire(nom):
    r = docker.get(f"/containers/{CONTENEURS[nom]}/json")
    r.raise_for_status()
    return r.json()


def demarrage(nom):
    """Heure du dernier démarrage. Elle change quand Docker relance le conteneur."""
    return lire(nom)["State"]["StartedAt"]


def age(debut):
    return time.time() - datetime.fromisoformat(debut).timestamp()


def demarrer(nom):
    docker.post(f"/containers/{CONTENEURS[nom]}/start").raise_for_status()


def couper(nom):
    """Arrêt brutal. Docker ne relance pas un conteneur arrêté volontairement."""
    docker.post(f"/containers/{CONTENEURS[nom]}/stop", params={"t": 0}).raise_for_status()


def planter(nom):
    """Tue les programmes à l'intérieur du conteneur : pour Docker, c'est une vraie panne, donc il le relance."""
    avant = demarrage(nom)
    r = docker.post(f"/containers/{CONTENEURS[nom]}/exec", json={"Cmd": ["sh", "-c", "kill -9 -1"]})
    r.raise_for_status()
    docker.post(f"/exec/{r.json()['Id']}/start", json={"Detach": True}).raise_for_status()
    for _ in range(50):
        if demarrage(nom) != avant:
            return
        time.sleep(0.2)
    raise RuntimeError(f"{nom} n'a pas été relancé par Docker.")


def etat():
    lignes = []
    for nom in CONTENEURS:
        c = lire(nom)
        s = c["State"]
        marche = s["Running"] and not s["Restarting"]
        lignes.append({"service": nom, "etat": "En marche" if marche else "Coupé" if s["Status"] == "exited" else "Arrêté",
                       "conteneur": CONTENEURS[nom], "secondes": round(age(s["StartedAt"])) if marche else None,
                       "relances": c["RestartCount"], "demarrage": s["StartedAt"]})
    return lignes
