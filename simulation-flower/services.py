"""Démarre les programmes de la plateforme et relance ceux qui tombent en panne."""
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ICI = Path(__file__).parent
ETAT = ICI / "etat"
SCRIPTS = Path(sys.executable).parent
VILLES = ["Tanger", "Rabat", "Casablanca"]
SERVEUR = "Serveur Flower"

ENV = {**os.environ, "PYTHONUTF8": "1", "FLWR_HOME": str(ETAT / "flower"),
       "FLWR_TELEMETRY_ENABLED": "0",
       "FLWR_SUPEREXEC_TASK_POLL_INTERVAL": "0.1", "PATH": f"{SCRIPTS}{os.pathsep}{os.environ['PATH']}"}

COMMANDES = {
    SERVEUR: [SCRIPTS / "flower-superlink", "--insecure", "--host", "127.0.0.1", "--port", "9091",
              "--disable-runtime-dependency-installation"],  # sinon Flower réinstalle PyTorch à chaque session
    "Tableau de bord": [sys.executable, "-m", "streamlit", "run", ICI / "tableau.py", "--server.port", "8201",
                        "--server.address", "127.0.0.1", "--server.headless", "true",
                        "--browser.gatherUsageStats", "false"],
}
for i, ville in enumerate(VILLES):
    dossier = (ETAT / "sites" / ville).as_posix()
    COMMANDES[ville] = [SCRIPTS / "flower-supernode", "--insecure", "--superlink", "127.0.0.1:9091",
                        "--host", "127.0.0.1", "--port", str(9101 + i),
                        "--node-config", f'ville="{ville}" dossier="{dossier}"']

processus, depuis, relances, coupes = {}, {}, {}, set()
verrou = threading.RLock()


def demarrer(nom):
    with verrou:
        journal = open(ETAT / "journaux" / f"{nom}.log", "a", encoding="utf-8")
        processus[nom] = subprocess.Popen([str(c) for c in COMMANDES[nom]], cwd=ICI, env=ENV,
                                          stdout=journal, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        journal.close()
        depuis[nom] = time.time()


def arreter(nom):
    """Arrêt brutal du programme et de ses sous-programmes."""
    with verrou:
        if processus[nom].poll() is None:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(processus[nom].pid)], capture_output=True)
            processus[nom].wait(10)


def demarrer_tout():
    (ETAT / "journaux").mkdir(parents=True, exist_ok=True)
    (ETAT / "flower").mkdir(exist_ok=True)
    (ETAT / "flower" / "config.toml").write_text(
        '[superlink]\ndefault = "local"\n\n[superlink.local]\naddress = "127.0.0.1:9091"\ninsecure = true\n')
    for nom in COMMANDES:
        relances[nom] = 0
        demarrer(nom)


def surveiller():
    """Relance les programmes arrêtés. Renvoie les noms des programmes relancés."""
    noms = []
    with verrou:
        for nom in COMMANDES:
            if nom not in coupes and processus[nom].poll() is not None:
                demarrer(nom)
                relances[nom] += 1
                noms.append(nom)
    return noms


def etat():
    with verrou:
        return [{"service": n, "etat": "Coupé" if n in coupes else "En marche" if p.poll() is None else "Arrêté",
                 "processus": p.pid if p.poll() is None else None,
                 "secondes": round(time.time() - depuis[n]) if p.poll() is None else None,
                 "relances": relances[n]} for n, p in processus.items()]
