"""Serveur Flower : FedAvg, suivi dans SQLite et sauvegarde du modèle à chaque tour."""
import math
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import torch
from flwr.app import ArrayRecord, ConfigRecord, Context
from flwr.serverapp import Grid, ServerApp
from flwr.serverapp.strategy import FedAvg

from airan.modele import creer

app = ServerApp()
QUORUM = 2
ATTENTE = 40  # secondes avant de continuer sans un site muet
METHODES = ["persistance", "local", "modele"]
TABLES = """
CREATE TABLE IF NOT EXISTS participations (session, tour, ville, exemples, PRIMARY KEY (session, tour, ville));
CREATE TABLE IF NOT EXISTS notes (session, tour, ville, mu, persistance, local, modele, PRIMARY KEY (session, tour, ville));
CREATE TABLE IF NOT EXISTS envois (session, tour, ville, poids, octets, PRIMARY KEY (session, tour, ville));
CREATE TABLE IF NOT EXISTS tours (session, tour, duree, PRIMARY KEY (session, tour));
"""


class FedAvgSuivi(FedAvg):
    """Le FedAvg de Flower. On ajoute seulement le suivi, la sauvegarde et la reprise."""

    def __init__(self, session, mu, dossier, depart, dernier):
        super().__init__(min_train_nodes=QUORUM, min_evaluate_nodes=QUORUM, min_available_nodes=QUORUM)
        self.session, self.mu, self.dossier, self.depart, self.dernier = session, mu, dossier, depart, dernier

    def ecrire(self, table, lignes):
        if lignes:
            trous = ",".join("?" * len(lignes[0]))
            with closing(sqlite3.connect(self.dossier / "suivi.db", timeout=10)) as base, base:
                base.executemany(f"INSERT OR REPLACE INTO {table} VALUES ({trous})", lignes)

    def ecrire_erreurs(self, tour, contenus):
        self.ecrire("notes", [(self.session, tour, c["site"]["ville"], self.mu, *(c["metrics"][m] for m in METHODES))
                                for c in contenus if "modele" in c["metrics"]])

    def configure_train(self, server_round, arrays, config, grid):
        self.debut = time.time()
        self.envoi = (server_round, arrays, config, grid)
        return super().configure_train(server_round + self.depart, arrays, config, grid)

    def aggregate_train(self, server_round, replies):
        replies, tour = list(replies), server_round + self.depart
        contenus = [r.content for r in replies if not r.has_error()]
        while len(contenus) < QUORUM:  # trop de sites perdus : on renvoie le même modèle et on refait le tour
            grid = self.envoi[-1]
            replies = list(grid.send_and_receive(self.configure_train(*self.envoi), timeout=ATTENTE))
            contenus = [r.content for r in replies if not r.has_error()]
        self.ecrire_erreurs(tour - 1, contenus)  # le modèle reçu par les sites vient du tour précédent
        self.ecrire("participations", [(self.session, tour, c["site"]["ville"], c["metrics"]["num-examples"]) for c in contenus])
        # Taille de tout ce que chaque site vient d'envoyer : poids, erreurs, nombre d'exemples et nom
        self.ecrire("envois", [(self.session, tour, c["site"]["ville"], sum(math.prod(a.shape) for a in c["arrays"].values()),
                                sum(partie.count_bytes() for partie in c.values())) for c in contenus])
        arrays, metriques = super().aggregate_train(server_round, replies)
        provisoire = self.dossier / "modele.tmp"
        torch.save({"tour": tour, "poids": arrays.to_torch_state_dict()}, provisoire)
        provisoire.replace(self.dossier / f"modele_{self.session}.pt")
        self.ecrire("tours", [(self.session, tour, round(time.time() - self.debut, 1))])
        return arrays, metriques

    def configure_evaluate(self, server_round, arrays, config, grid):
        tour = server_round + self.depart
        return super().configure_evaluate(tour, arrays, config, grid) if tour == self.dernier else []

    def aggregate_evaluate(self, server_round, replies):
        replies = list(replies)
        self.ecrire_erreurs(server_round + self.depart, [r.content for r in replies if not r.has_error()])
        return super().aggregate_evaluate(server_round, replies)


@app.main()
def main(grid: Grid, context: Context):
    reglages = context.run_config
    session, dossier, tours = reglages["session"], Path(reglages["dossier"]), reglages["tours"]
    with closing(sqlite3.connect(dossier / "suivi.db", timeout=10)) as base:
        base.executescript(TABLES)
    modele, depart = creer(), 0
    fichier = dossier / f"modele_{session}.pt"
    if fichier.exists():  # reprise après une panne
        sauvegarde = torch.load(fichier, weights_only=True)
        modele.load_state_dict(sauvegarde["poids"])
        depart = sauvegarde["tour"]
    strategie = FedAvgSuivi(session, reglages["mu"], dossier, depart, tours)
    poids = ArrayRecord(modele.state_dict())
    if depart < tours:
        strategie.start(grid, poids, num_rounds=tours - depart, timeout=ATTENTE)
    else:  # panne juste avant la note finale : il manque seulement cette étape
        messages = strategie.configure_evaluate(0, poids, ConfigRecord(), grid)
        strategie.aggregate_evaluate(0, grid.send_and_receive(messages, timeout=ATTENTE))
