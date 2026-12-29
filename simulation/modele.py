"""Petit réseau de neurones : 7 entrées, 16 neurones cachés, 1 sortie."""
import numpy as np

ENTREES, CACHES = 7, 16
NB_POIDS = ENTREES * CACHES + CACHES + CACHES + 1  # 145


def initialiser():
    hasard = np.random.default_rng(7)
    return np.concatenate([
        hasard.normal(0, 0.4, ENTREES * CACHES),
        np.zeros(CACHES),
        hasard.normal(0, 0.2, CACHES),
        [0.3],
    ])


def separer(w):
    a = ENTREES * CACHES
    return w[:a].reshape(ENTREES, CACHES), w[a:a + CACHES], w[a + CACHES:-1], w[-1]


def prevoir(w, x):
    w1, b1, w2, b2 = separer(w)
    return np.tanh(x @ w1 + b1) @ w2 + b2


def gradient(w, x, y):
    """Gradient de la perte L = moyenne de (prévision - réel)²."""
    w1, b1, w2, b2 = separer(w)
    h = np.tanh(x @ w1 + b1)
    erreur = 2 * (h @ w2 + b2 - y) / len(y)
    retour = np.outer(erreur, w2) * (1 - h**2)
    return np.concatenate([(x.T @ retour).ravel(), retour.sum(0), h.T @ erreur, [erreur.sum()]])


def entrainer(w_global, x, y, epoques, pas, mu, graine):
    """SGD par petits lots. Avec mu > 0, on obtient FedProx."""
    hasard = np.random.default_rng(graine)
    w = w_global.copy()
    for _ in range(epoques):
        ordre = hasard.permutation(len(x))
        for debut in range(0, len(x), 32):
            lot = ordre[debut:debut + 32]
            w -= pas * (gradient(w, x[lot], y[lot]) + mu * (w - w_global))
    return w


def fedavg(modeles, effectifs):
    """Moyenne des modèles, pondérée par le nombre d'exemples."""
    total = sum(effectifs)
    return sum(n * w for w, n in zip(modeles, effectifs)) / total


def rmse(w, x, y):
    """Erreur en points de charge."""
    return 100 * float(np.sqrt(np.mean((prevoir(w, x) - y) ** 2)))
