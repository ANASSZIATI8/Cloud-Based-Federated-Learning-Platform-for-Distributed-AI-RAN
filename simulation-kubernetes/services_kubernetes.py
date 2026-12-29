"""Lit l'état des pods et les pilote, par l'API de Kubernetes. Mêmes fonctions que services.py pour Docker."""
import time
from datetime import datetime
from pathlib import Path

import httpx

MOTEUR = "Kubernetes"
SERVEUR = "Serveur Flower"
VILLES = ["Tanger", "Rabat", "Casablanca"]
DEPLOIEMENTS = {SERVEUR: "superlink", "Contrôleur": "controleur", "Tableau de bord": "tableau",
                **{v: v.lower() for v in VILLES}}

# Kubernetes donne à chaque pod une identité et un certificat, dans ce dossier
IDENTITE = Path("/var/run/secrets/kubernetes.io/serviceaccount")
kube = httpx.Client(base_url="https://kubernetes.default.svc", verify=str(IDENTITE / "ca.crt"), timeout=10)
connus, remplaces = {}, {}  # dernier pod vu pour chaque programme, et nombre de pods remplacés


def appeler(methode, chemin, **options):
    # Le jeton est relu à chaque fois, car Kubernetes le renouvelle
    entetes = {"Authorization": "Bearer " + (IDENTITE / "token").read_text(), **options.pop("headers", {})}
    r = kube.request(methode, chemin, headers=entetes, **options)
    r.raise_for_status()
    return r.json()


def lire_pods():
    """Le pod actuel de chaque programme. Un pod en cours d'arrêt ne compte pas."""
    pods = {}
    for pod in appeler("GET", "/api/v1/namespaces/airan/pods")["items"]:
        if "deletionTimestamp" not in pod["metadata"]:
            pods[pod["metadata"]["labels"].get("app")] = pod
    return pods


def debut_conteneur(pod):
    """Heure de démarrage du conteneur, ou None s'il ne tourne pas."""
    conteneurs = pod["status"].get("containerStatuses") if pod else None
    return conteneurs[0]["state"].get("running", {}).get("startedAt") if conteneurs else None


def demarrage(nom):
    return debut_conteneur(lire_pods().get(DEPLOIEMENTS[nom]))


def age(debut):
    return time.time() - datetime.fromisoformat(debut).timestamp()


def regler_copies(nom, nombre):
    """Change le nombre de pods demandé. Kubernetes crée ou supprime les pods pour l'atteindre."""
    appeler("PATCH", f"/apis/apps/v1/namespaces/airan/deployments/{DEPLOIEMENTS[nom]}/scale",
            json={"spec": {"replicas": nombre}}, headers={"Content-Type": "application/merge-patch+json"})


def demarrer(nom):
    connus.pop(nom, None)  # un site rebranché n'est pas une panne
    regler_copies(nom, 1)


def couper(nom):
    regler_copies(nom, 0)


def planter(nom):
    """Supprime le pod sans prévenir. Le Deployment demande toujours 1 pod, donc Kubernetes en crée un autre."""
    pod = lire_pods()[DEPLOIEMENTS[nom]]["metadata"]["name"]
    appeler("DELETE", f"/api/v1/namespaces/airan/pods/{pod}", params={"gracePeriodSeconds": 0})


def etat():
    pods = lire_pods()
    demandes = {d["metadata"]["name"]: d["spec"]["replicas"]
                for d in appeler("GET", "/apis/apps/v1/namespaces/airan/deployments")["items"]}
    lignes = []
    for nom, deploiement in DEPLOIEMENTS.items():
        pod, coupe = pods.get(deploiement), demandes.get(deploiement) == 0
        debut = None if coupe else debut_conteneur(pod)
        if debut:
            nom_pod = pod["metadata"]["name"]
            if connus.get(nom, nom_pod) != nom_pod:
                remplaces[nom] = remplaces.get(nom, 0) + 1
            connus[nom] = nom_pod
        relances = remplaces.get(nom, 0) + (pod["status"]["containerStatuses"][0]["restartCount"] if debut else 0)
        lignes.append({"service": nom, "etat": "Coupé" if coupe else "En marche" if debut else "Arrêté",
                       "conteneur": pod["metadata"]["name"] if debut else "–",
                       "secondes": round(age(debut)) if debut else None, "relances": relances, "demarrage": debut})
    return lignes
