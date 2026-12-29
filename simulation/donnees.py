"""Mesures radio synthétiques : une ligne par heure pour chaque site."""
import csv
import numpy as np

SITES = ["Tanger", "Rabat", "Casablanca"]
JOURS = 120
JOURS_TEST = 21  # les 21 derniers jours, soit 504 heures par site
# Jours d'historique avant le test : Tanger est la station la plus récente
JOURS_HISTORIQUE = {"Tanger": 33, "Rabat": 66, "Casablanca": 99}

# Heures de pointe de chaque site : (heure, hauteur, largeur)
PROFILS = {
    "Tanger": [(13, 25, 3.0), (19, 38, 2.5)],      # port et sorties en fin de journée
    "Rabat": [(10, 50, 2.5), (15, 38, 2.5)],       # bureaux et administrations
    "Casablanca": [(12, 22, 3.0), (21, 45, 2.5)],  # loisirs en soirée
}


def generer(site, profils="differents"):
    """Renvoie un tableau de colonnes : charge, débit, téléphones, match."""
    numero = SITES.index(site)
    hasard = np.random.default_rng(42 + numero)
    pics = PROFILS[site if profils == "differents" else "Tanger"]
    lignes = []
    ecart = 0.0
    for t in range(JOURS * 24):
        jour, heure = divmod(t, 24)
        charge = 15.0
        for centre, hauteur, largeur in pics:
            ecart_heures = min(abs(heure - centre), 24 - abs(heure - centre))  # 23 h est proche de 0 h
            charge += hauteur * np.exp(-(ecart_heures**2) / (2 * largeur**2))
        if jour % 7 in (5, 6):
            charge *= 0.8  # week-end
        # Un match tous les 7 jours à Casablanca, de 20 h à 22 h
        match = float(site == "Casablanca" and jour % 7 == 5 and 20 <= heure <= 22)
        charge += 30 * match
        # L'écart à la moyenne dure plusieurs heures
        ecart = 0.7 * ecart + hasard.normal(0, 4)
        charge = float(np.clip(charge + ecart, 2, 100))
        telephones = max(0, round(charge * 0.55 + hasard.normal(0, 2)))
        debit = max(0.0, charge * 0.75 + hasard.normal(0, 3))
        lignes.append((charge, debit, telephones, match))
    # Chaque site garde seulement les jours depuis son installation
    return np.array(lignes)[-(JOURS_HISTORIQUE[site] + JOURS_TEST) * 24:]


def exemples(mesures):
    """Entrées à l'heure t et charge à prévoir à l'heure t+1."""
    t = np.arange(1, len(mesures) - 1)
    heure_prevue = 2 * np.pi * ((t + 1) % 24) / 24
    x = np.column_stack([
        mesures[t, 0] / 100,       # charge actuelle
        mesures[t - 1, 0] / 100,   # charge une heure avant
        mesures[t, 1] / 100,       # débit
        mesures[t, 2] / 100,       # téléphones
        np.sin(heure_prevue),
        np.cos(heure_prevue),
        mesures[t + 1, 3],         # match prévu au calendrier
    ])
    y = mesures[t + 1, 0] / 100
    debut_test = len(mesures) - JOURS_TEST * 24
    est_test = t + 1 >= debut_test
    return x[~est_test], y[~est_test], x[est_test], y[est_test]


def ecrire_csv(mesures, chemin):
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["jour", "heure", "charge_pct", "debit_mbps", "telephones", "match"])
        for t, (charge, debit, telephones, match) in enumerate(mesures):
            w.writerow([t // 24, t % 24, round(charge, 1), round(debit, 1), int(telephones), int(match)])
