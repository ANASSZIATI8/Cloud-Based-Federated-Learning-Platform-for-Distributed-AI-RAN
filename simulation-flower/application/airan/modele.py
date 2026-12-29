"""Le modèle PyTorch, son entraînement et la mesure de son erreur."""
import numpy as np
import torch
from torch import nn

from airan.donnees import FENETRE


class Prevision(nn.Module):
    """Un GRU lit les 24 dernières heures, puis deux couches prévoient la variation."""

    def __init__(self):
        super().__init__()
        self.gru = nn.GRU(input_size=1, hidden_size=16, batch_first=True)
        self.sortie = nn.Sequential(nn.Linear(16 + 4, 16), nn.ReLU(), nn.Linear(16, 1))

    def forward(self, x):
        passe, calendrier = x[:, :FENETRE], x[:, FENETRE:]
        _, etat = self.gru(passe.unsqueeze(-1))
        variation = self.sortie(torch.cat([etat[0], calendrier], dim=1))[:, 0]
        return passe[:, -1] + variation


def creer(graine=0):
    torch.manual_seed(graine)
    return Prevision()


def entrainer(modele, x, y, epoques, pas, graine, mu=0.0):
    """Petits lots de 32 exemples avec Adam. Avec mu > 0, on ajoute la pénalité FedProx."""
    torch.set_num_threads(1)
    melange = torch.Generator().manual_seed(graine)
    x, y = torch.from_numpy(x), torch.from_numpy(y)
    depart = [p.detach().clone() for p in modele.parameters()]
    optimiseur = torch.optim.Adam(modele.parameters(), lr=pas)
    for _ in range(epoques):
        for lot in torch.randperm(len(x), generator=melange).split(32):
            optimiseur.zero_grad()
            perte = nn.functional.mse_loss(modele(x[lot]), y[lot])
            if mu:
                perte = perte + mu / 2 * sum(((p - d) ** 2).sum() for p, d in zip(modele.parameters(), depart))
            perte.backward()
            optimiseur.step()


def prevoir(modele, x):
    with torch.no_grad():
        return modele(torch.from_numpy(x)).numpy()


def rmse(prevision, y):
    """Erreur typique, en points de charge."""
    return float(100 * np.sqrt(np.mean((prevision - y) ** 2)))
