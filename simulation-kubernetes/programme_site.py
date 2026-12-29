"""Programme d'un conteneur de site : lance le SuperNode et donne deux fichiers au tableau de bord.

Les mesures (mesures.csv) et les modèles locaux ne sont jamais servis.
"""
import os
import subprocess
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

DOSSIER = "/donnees"
PUBLICS = ("/previsions.csv", "/etape.txt")


class Fichiers(SimpleHTTPRequestHandler):
    def __init__(self, *arguments):
        super().__init__(*arguments, directory=DOSSIER)

    def send_head(self):
        if self.path not in PUBLICS:
            return self.send_error(404)
        return super().send_head()

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    serveur = ThreadingHTTPServer(("0.0.0.0", 9100), Fichiers)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    # Le SuperNode s'arrête quand le serveur redémarre. Ce n'est pas une panne du site : il se reconnecte.
    while True:
        subprocess.call(["flower-supernode", "--insecure", "--superlink", "superlink:9091",
                         "--node-config", f'ville="{os.environ["VILLE"]}" dossier="{DOSSIER}"'])
        time.sleep(1)
