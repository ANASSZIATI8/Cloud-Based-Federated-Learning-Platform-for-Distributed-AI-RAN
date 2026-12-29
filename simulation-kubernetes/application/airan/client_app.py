"""Programme exécuté par Flower sur chaque site. Les mesures ne quittent pas ce programme."""
from pathlib import Path

import numpy as np
import torch
from flwr.app import ArrayRecord, ConfigRecord, Context, Message, MetricRecord, RecordDict
from flwr.clientapp import ClientApp

from airan.donnees import FENETRE, VILLES, generer, preparer
from airan.modele import creer, entrainer, prevoir

app = ClientApp()


def ouvrir_site(context):
    """Lit les mesures du site dans son propre dossier. Les crée la première fois."""
    ville = context.node_config["ville"]
    dossier = Path(context.node_config["dossier"])
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / "mesures.csv"
    if not fichier.exists():
        np.savetxt(fichier, generer(ville), delimiter=",", fmt="%.4f", header="charge,heure,jour,evenement", comments="")
    mesures = np.loadtxt(fichier, delimiter=",", skiprows=1, dtype=np.float32)
    return ville, dossier, preparer(mesures)


def ouvrir_modeles(message, context, dossier):
    """Le modèle commun arrive dans le message. Le modèle local de comparaison reste sur le site."""
    commun, local = creer(), creer()
    commun.load_state_dict(message.content["arrays"].to_torch_state_dict())
    fichier = dossier / f"local_{context.run_config['session']}.pt"
    if fichier.exists():
        local.load_state_dict(torch.load(fichier, weights_only=True))
    return commun, local, fichier


def noter_modeles(dossier, donnees, commun, local, mu):
    """Mesure l'erreur de chaque méthode sur les trois semaines de test."""
    x_test, y_test = donnees[1]
    previsions = {"persistance": x_test[:, FENETRE - 1], "local": prevoir(local, x_test), "modele": prevoir(commun, x_test)}
    # Courbes gardées sur place, pour l'opérateur du site
    noms = ["reel", "persistance", "local", "fedprox" if mu else "fedavg", "evenement"]
    np.savetxt(dossier / "previsions.csv", 100 * np.stack([y_test, *previsions.values(), x_test[:, -1]], axis=1),
               delimiter=",", fmt="%.2f", header=",".join(noms), comments="")
    # Le site renvoie l'erreur quadratique : le serveur peut en faire une moyenne exacte
    return {nom: float(np.mean((100 * (p - y_test)) ** 2)) for nom, p in previsions.items()}


def annoncer(dossier, context, tour, etape):
    """Écrit l'étape en cours, pour la carte du tableau de bord."""
    (dossier / "etape.txt").write_text(f"{context.run_config['session']} {tour} {etape}", encoding="utf-8")


@app.train()
def visite(message: Message, context: Context):
    """Un tour : noter le modèle reçu, l'entraîner, puis renvoyer ses poids."""
    ville, dossier, donnees = ouvrir_site(context)
    reglages, tour = context.run_config, message.content["config"]["server-round"]
    commun, local, fichier = ouvrir_modeles(message, context, dossier)
    erreurs = noter_modeles(dossier, donnees, commun, local, reglages["mu"]) if tour > 1 else {}

    annoncer(dossier, context, tour, "entraine")
    x, y = donnees[0]
    graine = 10 * tour + VILLES.index(ville)
    entrainer(commun, x, y, reglages["epoques"], reglages["pas"], graine, reglages["mu"])
    entrainer(local, x, y, reglages["epoques"], reglages["pas"], graine)
    torch.save(local.state_dict(), fichier)
    annoncer(dossier, context, tour, "envoie")
    contenu = RecordDict({"arrays": ArrayRecord(commun.state_dict()),
                          "metrics": MetricRecord({"num-examples": len(y), **erreurs}),
                          "site": ConfigRecord({"ville": ville})})
    return Message(content=contenu, reply_to=message)


@app.evaluate()
def note_finale(message: Message, context: Context):
    """Après le dernier tour, noter le modèle final."""
    ville, dossier, donnees = ouvrir_site(context)
    commun, local, _ = ouvrir_modeles(message, context, dossier)
    erreurs = noter_modeles(dossier, donnees, commun, local, context.run_config["mu"])
    contenu = RecordDict({"metrics": MetricRecord({"num-examples": len(donnees[1][1]), **erreurs}),
                          "site": ConfigRecord({"ville": ville})})
    return Message(content=contenu, reply_to=message)
