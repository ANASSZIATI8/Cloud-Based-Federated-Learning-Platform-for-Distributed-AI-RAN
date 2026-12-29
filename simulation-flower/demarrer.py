"""Démarre toute la plateforme sur ce PC, puis ouvre le tableau de bord."""
import os
import socket
import sys
import threading
import time
import webbrowser

import uvicorn

PORTS = [8200, 8201, 9091, 9101, 9102, 9103]


def occupe(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def ouvrir():
    while not occupe(8201):
        time.sleep(0.5)
    webbrowser.open("http://127.0.0.1:8201")


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    pris = [p for p in PORTS if occupe(p)]
    if pris:
        sys.exit(f"Ports déjà utilisés : {pris}. La simulation est peut-être déjà ouverte : http://127.0.0.1:8201")
    print("Tableau de bord : http://127.0.0.1:8201\nGarder cette fenêtre ouverte. Ctrl+C pour tout arrêter.", flush=True)
    if "--sans-navigateur" not in sys.argv:
        threading.Thread(target=ouvrir, daemon=True).start()
    uvicorn.run("api:app", host="127.0.0.1", port=8200, log_level="warning")
