"""Tableau de bord Streamlit. Il passe par le contrôleur pour agir et lit le suivi des tours."""
import sqlite3
from contextlib import closing

import altair as alt
import numpy as np
import pandas as pd
import requests
import streamlit as st

from services import ETAT, ICI, SERVEUR, VILLES

API = "http://127.0.0.1:8200"
NOMS = {"fedavg": "FedAvg", "fedprox": "FedProx", "local": "Modèles locaux", "persistance": "Persistance"}
COULEURS = {"FedAvg": "#c2410c", "FedProx": "#1f5fa8", "Modèles locaux": "#2f855a", "Persistance": "#6b7280", "Charge réelle": "#1c2733"}

BLOCS = 100  # blocs radio (PRB) d'une cellule ; la charge est la part de blocs utilisés
MARGE = 5    # blocs réservés en plus de la prévision
ALERTE = 70  # charge prévue, en %, à partir de laquelle l'opérateur est prévenu

st.set_page_config(page_title="AI-RAN fédéré", layout="wide")


def appeler(chemin, **corps):
    try:
        r = requests.post(API + chemin, json=corps or None, timeout=60)
        if not r.ok:
            st.toast(r.json()["detail"])
    except requests.RequestException:
        st.toast("Le contrôleur ne répond pas.")


def lire(requete, *valeurs):
    try:
        with closing(sqlite3.connect(ETAT / "suivi.db", timeout=5)) as base:
            return pd.read_sql_query(requete, base, params=valeurs)
    except (sqlite3.Error, pd.errors.DatabaseError):
        return pd.DataFrame()


def bulles(donnees, colonne):
    """Le texte affiché au survol. Pour une journée, chaque prévision est suivie de son écart avec la charge réelle."""
    valeurs = donnees.pivot(index=colonne, columns="Méthode", values="Valeur")
    texte = pd.DataFrame(index=valeurs.index)
    if "Charge réelle" in valeurs:
        reel = valeurs.pop("Charge réelle")
        texte["Charge réelle"] = [f"{v:.1f} %" for v in reel]
        for nom in [n for n in COULEURS if n in valeurs]:
            texte[nom] = [f"{v:.1f} %  (écart {abs(v - r):.1f})" for v, r in zip(valeurs[nom], reel)]
    else:
        for nom in [n for n in COULEURS if n in valeurs]:
            texte[nom] = ["–" if pd.isna(v) else f"{v:.2f}" for v in valeurs[nom]]
    return texte.map(lambda t: t.replace(".", ",")).reset_index()


def courbes(donnees, x, titre_x, titre_y, domaine=None, absents=(), hauteur=290):
    """Une courbe par méthode, avec sa couleur fixe. Une valeur vide coupe la courbe."""
    colonne = donnees[x[:-2]]
    marge = 0.4 if domaine is None else 0
    limites = [float(colonne.min()) - marge, float(colonne.max()) + marge]
    presentes = [n for n in COULEURS if n in set(donnees["Méthode"])]
    lignes = alt.Chart(donnees).mark_line(strokeWidth=2.5, point=domaine is None).encode(
        x=alt.X(x, title=titre_x, axis=alt.Axis(tickMinStep=1, labelAngle=0, format="d"),
                scale=alt.Scale(domain=limites, nice=False)),
        y=alt.Y("Valeur:Q", title=titre_y, scale=alt.Scale(domain=domaine) if domaine else alt.Scale(zero=True)),
        color=alt.Color("Méthode:N", scale=alt.Scale(domain=presentes, range=[COULEURS[n] for n in presentes]),
                        legend=alt.Legend(orient="top", title=None)))
    if absents:
        zones = alt.Chart(pd.DataFrame({"debut": [t - 0.4 for t in absents], "fin": [t + 0.4 for t in absents],
                                        "tour": absents, "texte": "mesure incomplète"}))
        fond = zones.mark_rect(color="#f3d9c9", opacity=0.6).encode(x=alt.X("debut:Q", title=titre_x, scale=alt.Scale(domain=limites, nice=False)), x2="fin:Q")
        texte = zones.mark_text(angle=270, fontSize=13, color="#1c2733").encode(x="tour:Q", y=alt.value(80), text="texte:N")
        lignes = alt.layer(fond, lignes, texte)

    # Au survol : un trait vertical, un point sur chaque courbe et toutes les valeurs dans une seule bulle
    survol = alt.selection_point(fields=[x[:-2]], nearest=True, on="pointerover", clear="pointerout", empty=False)
    points = alt.Chart(donnees.dropna()).mark_circle(size=90, opacity=1).encode(
        x=x, y="Valeur:Q", color="Méthode:N").transform_filter(survol)
    bulle = bulles(donnees, x[:-2])
    trait = alt.Chart(bulle).mark_rule(color="#1c2733", strokeWidth=1.5).encode(
        x=x, opacity=alt.condition(survol, alt.value(0.6), alt.value(0)),
        tooltip=[alt.Tooltip(x, title=titre_x, format="d")] + [alt.Tooltip(f"{n}:N") for n in bulle.columns[1:]]).add_params(survol)
    return alt.layer(lignes, points, trait).properties(height=hauteur).configure_axis(
        labelFontSize=14, titleFontSize=14, gridColor="#e5e9ef").configure_legend(labelFontSize=14)


st.html("<style>.block-container{padding-top:2.2rem} h1{font-size:1.9rem!important;padding:0!important}"
        "#vg-tooltip-element,#vg-tooltip-element td{font-size:15px!important}</style>")
st.title("Prévoir la charge radio avec l'apprentissage fédéré")
st.markdown("**1.** Le modèle descend vers les sites → **2.** Chaque site l'entraîne → **3.** Les poids remontent → "
            "**4.** FedAvg fait la moyenne. **Les mesures restent sur chaque site.**")


def erreurs_session(session):
    """Erreur de l'ensemble à chaque tour, puis erreur par ville au dernier tour complet."""
    notes = lire("SELECT * FROM notes WHERE session = ?", session)
    if notes.empty:
        return None, None
    # Moyenne des erreurs quadratiques, puis racine : chaque ville a le même nombre d'heures de test
    colonnes = {"modele": "FedProx" if notes["mu"][0] else "FedAvg", "local": NOMS["local"], "persistance": NOMS["persistance"]}
    notes = notes.rename(columns=colonnes)
    methodes = list(colonnes.values())
    rmse = np.sqrt(notes.groupby("tour")[methodes].mean())
    rmse[notes.groupby("tour")["ville"].count() < len(VILLES)] = np.nan  # mesure incomplète
    rmse = rmse.reindex(range(1, rmse.index.max() + 1))
    if rmse["Persistance"].isna().all():
        return rmse, None
    dernier = rmse.dropna().index[-1]
    villes = np.sqrt(notes[notes["tour"] == dernier].set_index("ville")[methodes].loc[VILLES])
    villes.loc["Ensemble"] = rmse.loc[dernier]
    return rmse, villes


def autre_methode(session):
    """La dernière session du même nombre de tours, terminée avec l'autre méthode."""
    trouve = lire("SELECT session FROM notes WHERE tour = ? AND (mu > 0) = ? "
                  "AND session NOT IN (SELECT session FROM notes WHERE tour > ?) "
                  "GROUP BY session HAVING COUNT(*) = 3 ORDER BY session DESC LIMIT 1",
                  session["tours"], int(session["mu"] == 0), session["tours"])
    return trouve["session"][0] if len(trouve) else None


@st.fragment(run_every=2)
def suivi():
    try:
        e = requests.get(API + "/etat", timeout=5).json()
    except requests.RequestException:
        st.error("Le contrôleur ne répond pas. Relancez « Demarrer.cmd ».")
        return
    session, tour = e["session"], e["tour"]
    en_cours = session is not None and not session["fini"]
    services = {s["service"]: s for s in e["services"]}

    a, b, c, d = st.columns([1, 1.4, 1, 1], vertical_alignment="bottom")
    tours = a.selectbox("Tours", [5, 10, 15], index=1, disabled=en_cours)
    mu = b.selectbox("Méthode", [0.0, 0.01], format_func=lambda m: "FedProx (μ = 0,01)" if m else "FedAvg", disabled=en_cours)
    c.button("Lancer une session", type="primary", disabled=en_cours, width="stretch", on_click=appeler,
             args=["/sessions"], kwargs={"tours": tours, "mu": mu})
    d.button("Arrêter la session", disabled=not en_cours, width="stretch", on_click=appeler, args=["/sessions/arret"])

    if session is None:
        st.info("Aucune session. Choisissez une méthode, puis lancez une session.")
    else:
        texte = f"{'FedProx' if session['mu'] else 'FedAvg'}, tour {tour} sur {session['tours']}"
        st.progress(min(tour / session["tours"], 1.0), texte + (" : Flower entraîne les sites" if en_cours else " : session terminée"))

    parts = lire("SELECT ville FROM participations WHERE session = ? AND tour = ?", session["nom"], tour) if session else pd.DataFrame()
    coupes = [s["service"] for s in e["services"] if s["etat"] == "Coupé"]
    if en_cours and coupes:
        if len(coupes) > 1:
            st.warning("Il faut au moins deux sites. Le tour attend leur retour.")
        elif not parts.empty and coupes[0] not in set(parts["ville"]):
            st.warning(f"{coupes[0]} est absent. L'entraînement continue avec deux sites sur trois.")
        else:
            st.warning(f"En attente de {coupes[0]}, 40 secondes au maximum. Ensuite, le tour continue avec deux sites.")
    # Les relances des sites restent dans le journal, pour garder ici les événements principaux
    principaux = [v for v in e["evenements"] if not ("relancé" in v["texte"] and v["texte"].startswith(tuple(VILLES)))]
    if principaux:
        st.markdown("  ·  ".join(f"**{v['heure']}** {v['texte']}" for v in principaux[:3]))

    gauche, droite = st.columns([1.25, 1])
    with gauche:
        st.subheader("Échanges entre les villes et le serveur")
        st.iframe(ICI / "carte.html", height=335)
        for colonne, ville in zip(st.columns(3), VILLES):
            coupe = services[ville]["etat"] == "Coupé"
            colonne.button(f"{'Rebrancher' if coupe else 'Couper'} {ville}", key=ville, width="stretch", on_click=appeler,
                           args=[f"/sites/{ville}/{'rebrancher' if coupe else 'couper'}"])

    rmse, villes = erreurs_session(session["nom"]) if session else (None, None)
    with droite:
        st.subheader("Erreur de prévision à une heure")
        if rmse is None:
            st.write("La première mesure arrive pendant le deuxième tour, quand les sites notent le modèle reçu.")
        elif villes is None:
            st.write("Un site a manqué à chaque tour. La courbe commencera quand les trois sites auront répondu.")
        else:
            absents = rmse.index[rmse["Persistance"].isna()].tolist()
            legende = "Plus bas, c'est mieux."
            autre = autre_methode(session)
            if autre:
                autre_rmse, autre_villes = erreurs_session(autre)
                nom = autre_rmse.columns[0]
                rmse = rmse.reindex(autre_rmse.index).assign(**{nom: autre_rmse[nom]})
                if len(absents) == 0 and rmse[rmse.columns[0]].notna().all():
                    villes.insert(1, nom, autre_villes[nom])
                legende += f" {nom} : dernière session terminée."
            longue = rmse.rename_axis("tour").reset_index().melt("tour", var_name="Méthode", value_name="Valeur")
            st.altair_chart(courbes(longue, "tour:Q", "Tour", "RMSE, en points", absents=absents), width="stretch")
            st.caption(legende)
        st.button("Provoquer une panne du serveur Flower", width="stretch", on_click=appeler, args=["/panne"],
                  disabled=services[SERVEUR]["etat"] != "En marche")

    gauche, droite = st.columns([1, 1.25])
    with gauche:
        st.subheader("Erreur par ville")
        if villes is None:
            st.write("Le tableau apparaît avec la courbe.")
        else:
            st.table(villes.map(lambda v: f"{v:.2f}".replace(".", ",")).rename_axis("Ville"))
    with droite:
        st.subheader("Programmes")
        table = pd.DataFrame(e["services"])
        table["secondes"] = table["secondes"].map(lambda s: "–" if pd.isna(s) else f"{int(s) // 60} min {int(s) % 60:02d} s")
        table["processus"] = table["processus"].map(lambda p: "–" if pd.isna(p) else str(int(p)))
        table.columns = ["Programme", "État", "Processus", "Démarré depuis", "Relances"]
        st.dataframe(table, hide_index=True, width="stretch")
        with st.expander("Journal des événements"):
            st.dataframe(pd.DataFrame(e["evenements"], columns=["heure", "texte"]).rename(columns={"heure": "Heure", "texte": "Événement"}),
                         hide_index=True, width="stretch", column_config={"Heure": st.column_config.Column(width=70)})


suivi()


def reserver(prevision):
    """La décision : la prévision arrondie au bloc supérieur, plus la marge."""
    return np.minimum(BLOCS, np.ceil(prevision) + MARGE).astype(int)


# Fond et bordure de chaque type de bloc. Un bloc non réservé est une case vide.
CASES = {"utilisé": ("#1f5fa8", "#1f5fa8"), "réservé mais libre": ("#6cc08b", "#6cc08b"),
         "manquant": ("#c2410c", "#c2410c"), "non réservé": ("#ffffff", "#aab4bf")}


def case(etat, style):
    fond, bord = CASES[etat]
    return f'<span style="{style};box-sizing:border-box;border-radius:2px;background:{fond};border:1.5px solid {bord}"></span>'


def grille(titre, reserves, utiles):
    """Les 100 blocs de la cellule : utilisés, réservés sans être utilisés, manquants."""
    etats = ["utilisé" if b < min(reserves, utiles) else "réservé mais libre" if b < reserves
             else "manquant" if b < utiles else "non réservé" for b in range(BLOCS)]
    cases = "".join(case(etat, "height:15px") for etat in etats)
    manque = utiles - reserves
    bilan = f"<b style='color:#c2410c'>il manque {manque} blocs</b>" if manque > 0 else f"{-manque} blocs libres"
    return (f'<div style="margin-bottom:14px"><b>{titre}</b> : {reserves} réservés, {bilan}'
            f'<div style="display:grid;grid-template-columns:repeat(25,1fr);gap:3px;margin-top:6px">{cases}</div></div>')


def legende_blocs():
    noms = "".join(f'<span style="white-space:nowrap">{case(nom, "display:inline-block;width:14px;height:14px;vertical-align:-2px")} {nom}</span>' for nom in CASES)
    return f'<div style="display:flex;flex-wrap:wrap;gap:4px 18px;font-size:15px;color:#35475a">{noms}</div>'


@st.fragment(run_every=5)
def journee():
    st.subheader("De la prévision à la décision radio")
    a, b, c = st.columns(3)
    ville = a.selectbox("Site", VILLES, index=2)
    jour = b.slider("Jour de test", 1, 21, 10)
    heure = c.slider("Heure à préparer", 0, 23, 20)
    fichier = ETAT / "sites" / ville / "previsions.csv"
    try:
        tout = pd.read_csv(fichier)
    except (FileNotFoundError, pd.errors.EmptyDataError, PermissionError):
        st.write("Les courbes apparaissent après le premier tour.")
        return
    modele = next((c for c in ("fedprox", "fedavg") if c in tout), None)
    if modele is None or "adapte" in tout or len(tout) < 21 * 24:
        st.write("Lancez une session pour calculer les prévisions.")
        return
    p = tout.iloc[24 * (jour - 1):24 * jour].reset_index(drop=True)
    ligne = p.iloc[heure]
    utiles = int(np.ceil(ligne["reel"]))

    gauche, droite = st.columns([1.25, 1])
    with gauche:
        courbe = p[["reel", modele, "persistance"]].rename(columns={**NOMS, "reel": "Charge réelle"})
        courbe["Heure"] = range(len(courbe))
        longue = courbe.melt("Heure", var_name="Méthode", value_name="Valeur")
        st.altair_chart(courbes(longue, "Heure:Q", "Heure", "Charge, en %", domaine=[0, 100], hauteur=340), width="stretch")
        evenement = pd.read_csv(fichier.with_name("mesures.csv"))["evenement"].iloc[-21 * 24:].iloc[24 * (jour - 1):24 * jour].any()
        if evenement:
            st.write("Ce jour-là, un événement est annoncé de 20 h à 22 h.")
    with droite:
        st.markdown(f"**Pour {heure} h, {NOMS[modele]} prévoit {f'{ligne[modele]:.1f}'.replace('.', ',')} % de charge.** La cellule a finalement besoin de {utiles} blocs sur {BLOCS}.")
        if ligne[modele] >= ALERTE:
            st.warning(f"Alerte : charge élevée prévue à {heure} h. L'opérateur a une heure pour préparer la cellule.")
        st.html(grille(NOMS[modele], int(reserver(ligne[modele])), utiles)
                + grille("Persistance", int(reserver(ligne["persistance"])), utiles)
                + legende_blocs())
    st.markdown(f"**Bilan à {ville} sur les trois semaines de test**")
    besoin = np.ceil(tout["reel"])
    bilan = []
    for nom, reserves in ((NOMS[modele], reserver(tout[modele])), ("Persistance", reserver(tout["persistance"])), ("Tout réserver", BLOCS)):
        manque = besoin - reserves
        bilan.append((nom, f"{100 * (manque > 0).mean():.1f} %", f"{manque.max():.0f}" if manque.max() > 0 else "0", f"{(-manque).clip(lower=0).mean():.1f}"))
    st.table(pd.DataFrame(bilan, columns=["Décision fondée sur", "Heures où il manque des blocs", "Plus grand manque (blocs)", "Blocs libres par heure"])
             .map(lambda t: t.replace(".", ",")).set_index("Décision fondée sur"))
    st.caption(f"Règle : prévision + {MARGE} blocs de marge. Une cellule de {BLOCS} blocs (PRB), où la charge est la part de blocs utilisés. "
               "La réservation est calculée, elle ne pilote aucune antenne.")


journee()
