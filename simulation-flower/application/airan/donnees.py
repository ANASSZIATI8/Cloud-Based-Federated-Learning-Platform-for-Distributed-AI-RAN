"""Crée les mesures radio synthétiques d'une ville et les prépare pour le modèle."""
import numpy as np

VILLES = ["Tanger", "Rabat", "Casablanca"]
SEMAINES_HISTORIQUE = {"Tanger": 4, "Rabat": 8, "Casablanca": 12}
SEMAINES_TEST = 3
FENETRE = 24  # le modèle lit les 24 dernières heures

# Part de chaque activité dans le trafic de la ville : maison, bureau, loisirs
ACTIVITES = {
    "Tanger": (0.45, 0.20, 0.35),
    "Rabat": (0.25, 0.60, 0.15),
    "Casablanca": (0.30, 0.35, 0.35),
}


def pointe(heure, centre, force):
    """Courbe sur 24 heures avec un maximum à l'heure « centre »."""
    return np.exp(force * (np.cos(2 * np.pi * (heure - centre) / 24) - 1))


def generer(ville):
    """Renvoie charge (%), heure, jour de semaine et événement, une ligne par heure."""
    alea = np.random.default_rng(100 + VILLES.index(ville))
    jours = 7 * (SEMAINES_HISTORIQUE[ville] + SEMAINES_TEST)
    maison, bureau, loisirs = ACTIVITES[ville]
    lignes, bruit = [], 0.0
    for jour in range(jours):
        semaine = jour % 7
        weekend = semaine >= 5
        niveau = alea.normal(1, 0.08)  # certains jours sont plus chargés
        evenement = alea.random() < 0.12  # match ou concert annoncé, de 20 h à 22 h
        for heure in range(24):
            demande = (maison * pointe(heure, 21, 3)
                       + bureau * pointe(heure, 11, 4) * (0.25 if weekend else 1)
                       + loisirs * pointe(heure, 18, 3) * (1.4 if weekend else 1))
            en_cours = evenement and 20 <= heure <= 22
            bruit = 0.7 * bruit + alea.normal(0, 0.04)
            demande = 0.10 + 1.6 * niveau * demande + (0.6 if en_cours else 0) + bruit
            charge = 100 * (1 - np.exp(-max(demande, 0.01)))  # la cellule sature vers 100 %
            lignes.append((charge, heure, semaine, float(en_cours)))
    return np.array(lignes, dtype=np.float32)


def preparer(mesures):
    """Transforme les mesures en exemples : 24 h passées et calendrier -> heure suivante."""
    charge = mesures[:, 0] / 100
    cibles = np.arange(FENETRE, len(mesures))
    passe = np.stack([charge[i - FENETRE:i] for i in cibles])
    angle = 2 * np.pi * mesures[cibles, 1] / 24
    calendrier = np.stack([np.sin(angle), np.cos(angle), mesures[cibles, 2] >= 5, mesures[cibles, 3]], axis=1)
    test = SEMAINES_TEST * 7 * 24
    x = np.concatenate([passe, calendrier], axis=1).astype(np.float32)
    y = charge[cibles].astype(np.float32)
    return (x[:-test], y[:-test]), (x[-test:], y[-test:])
