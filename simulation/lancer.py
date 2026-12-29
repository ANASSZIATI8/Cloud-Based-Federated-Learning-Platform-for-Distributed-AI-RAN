"""Démarre le serveur et les trois sites, puis relance ceux qui s'arrêtent."""
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ICI = Path(__file__).parent
SERVICES = {
    "Tanger": (8101, ["site_radio.py", "Tanger"]),
    "Rabat": (8102, ["site_radio.py", "Rabat"]),
    "Casablanca": (8103, ["site_radio.py", "Casablanca"]),
    "Serveur": (8100, ["serveur.py"]),
}


def port_ouvert(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def demarrer(nom):
    return subprocess.Popen([sys.executable, *SERVICES[nom][1]], cwd=ICI)


def main():
    occupes = [str(p) for p, _ in SERVICES.values() if port_ouvert(p)]
    if occupes:
        sys.exit(f"Port déjà utilisé : {', '.join(occupes)}. La simulation est peut-être déjà ouverte.")
    processus = {nom: demarrer(nom) for nom in SERVICES}
    try:
        limite = time.time() + 40
        while not all(port_ouvert(p) for p, _ in SERVICES.values()):
            if time.time() > limite:
                sys.exit("Un service n'a pas démarré. Lisez les messages ci-dessus.")
            time.sleep(0.3)
        print("Simulation prête : http://127.0.0.1:8100")
        print("Gardez cette fenêtre ouverte. Ctrl+C pour arrêter.", flush=True)
        if "--sans-navigateur" not in sys.argv:
            webbrowser.open("http://127.0.0.1:8100")
        while True:
            for nom, p in processus.items():
                if p.poll() is not None:
                    print(f"{nom} s'est arrêté. Redémarrage dans 2 secondes.", flush=True)
                    time.sleep(2)
                    processus[nom] = demarrer(nom)
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("Arrêt de la simulation.")
    finally:
        for p in processus.values():
            p.terminate()


if __name__ == "__main__":
    main()
