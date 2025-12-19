# -*- coding: utf-8 -*-
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import argparse

if sys.platform == 'win32':
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'ignore')


ELEMENTS = ["avatar", "badges", "score", "timer", "progress", "ranking"]


def _norm_label(x: str) -> str:
    """
    Normalise les etiquettes des index et colonnes des matrices PLS en supprimant les espaces,
    guillemets et en uniformisant la casse. Gere specifiquement les variations de motivation
    (MIVar, MEVar, amotVar) et les dimensions de motivation initiale (MI, ME, amotI) pour
    assurer la coherence entre tous les fichiers CSV charges.
    """
    s = str(x).strip().strip('"').strip("'")
    s_low = s.lower()
    if s_low == "amotvar" or s_low == "amotvar ":
        return "amotVar"
    if s_low == "mivar":
        return "MIVar"
    if s_low == "mevar":
        return "MEVar"
    if s_low == "amoti":
        return "amotI"
    if s_low == "mi":
        return "MI"
    if s_low == "me":
        return "ME"
    return s


def load_pls_matrix(path: str | Path) -> pd.DataFrame:
    """
    Charge une matrice PLS depuis un fichier CSV en utilisant le separateur point-virgule.
    Normalise automatiquement les index et colonnes pour assurer la coherence des noms.
    Retourne un DataFrame avec la premiere colonne comme index et les etiquettes normalisees.
    """
    df = pd.read_csv(path, sep=";", index_col=0)
    df.index = [_norm_label(i) for i in df.index]
    df.columns = [_norm_label(c) for c in df.columns]
    return df


def mask_by_pvalue(coefs: pd.DataFrame, pvals: pd.DataFrame, alpha: float) -> pd.DataFrame:
    """
    Applique un masque de significativite statistique aux coefficients PLS en mettant a zero
    tous les coefficients dont la p-value associee est superieure ou egale au seuil alpha.
    Aligne automatiquement les index et colonnes entre les deux matrices avant d'appliquer
    le masque. Cette fonction permet de ne conserver que les influences statistiquement significatives.
    """
    coefs = coefs.copy()
    pvals = pvals.copy()
    coefs = coefs.loc[pvals.index, pvals.columns]
    return coefs.where(pvals < alpha, other=0.0)


def predict_variations(coefs_sig: pd.DataFrame, profile: pd.Series) -> pd.Series:
    """
    Predit les variations de motivation (MIVar, MEVar, amotVar) en multipliant la matrice des
    coefficients significatifs par le vecteur de profil de l'eleve. Utilise l'algebre matricielle
    pour calculer l'impact predit du profil sur chaque dimension de motivation. Aligne automatiquement
    les variables communes entre le profil et les coefficients avant le calcul.
    """
    common = coefs_sig.columns.intersection(profile.index)
    if len(common) == 0:
        raise ValueError("Aucune variable commune entre profil et matrices PLS.")
    M = coefs_sig[common].astype(float).values
    x = profile[common].astype(float).values
    y = M @ x
    out = pd.Series(y, index=coefs_sig.index)
    for k in ["MIVar", "MEVar", "amotVar"]:
        if k not in out.index:
            out[k] = 0.0
    return out[["MIVar", "MEVar", "amotVar"]]


def objective_score(variations: pd.Series, w_mi=1.0, w_me=1.0, w_amot=1.0) -> float:
    """
    Calcule le score objectif global pour un element de jeu base sur les variations de motivation
    predites. La fonction objectif du TP vise a maximiser la motivation intrinseque (MI) et
    extrinseque (ME) tout en minimisant l'amotivation. Les poids permettent d'ajuster l'importance
    relative de chaque dimension. Un score eleve indique un element favorable pour l'eleve.
    """
    return float(w_mi * variations["MIVar"] + w_me * variations["MEVar"] - w_amot * variations["amotVar"])


@dataclass
class AffinityResult:
    element: str
    score: float
    pred_MIVar: float
    pred_MEVar: float
    pred_amotVar: float


def affinity_vector(pls_folder: str | Path, profile: pd.Series, alpha: float) -> pd.DataFrame:
    """
    Calcule le vecteur d'affinite complet pour les 6 elements de jeu en fonction d'un profil
    eleve donne (HEXAD ou Motivation). Pour chaque element, charge les matrices PLS, applique
    le masque de significativite statistique, predit les variations de motivation et calcule
    le score objectif. Retourne un DataFrame trie par score decroissant contenant tous les
    details des predictions pour chaque element.
    """
    pls_folder = Path(pls_folder)
    rows = []

    for el in ELEMENTS:
        coefs_path = pls_folder / f"{el}PathCoefs.csv"
        pvals_path = pls_folder / f"{el}pVals.csv"

        coefs = load_pls_matrix(coefs_path)
        pvals = load_pls_matrix(pvals_path)

        coefs_sig = mask_by_pvalue(coefs, pvals, alpha=alpha)
        pred = predict_variations(coefs_sig, profile)
        score = objective_score(pred)

        rows.append(
            AffinityResult(
                element=el,
                score=score,
                pred_MIVar=float(pred["MIVar"]),
                pred_MEVar=float(pred["MEVar"]),
                pred_amotVar=float(pred["amotVar"]),
            ).__dict__
        )

    df = pd.DataFrame(rows).sort_values("score", ascending=False).reset_index(drop=True)
    return df


def minmax(s: pd.Series) -> pd.Series:
    """
    Normalise une serie de valeurs numeriques entre 0 et 1 en appliquant la transformation
    min-max. Si toutes les valeurs sont identiques, retourne une serie de 1. Cette normalisation
    est essentielle pour combiner equitablement les scores d'affinite HEXAD et Motivation qui
    peuvent avoir des echelles differentes.
    """
    s = s.astype(float)
    if np.isclose(s.max(), s.min()):
        return pd.Series(np.ones(len(s)), index=s.index)
    return (s - s.min()) / (s.max() - s.min())


def combine_affinities(hexad_vec: pd.DataFrame, motiv_vec: pd.DataFrame, w_hexad: float = 0.5, w_motiv: float = 0.5) -> pd.DataFrame:
    """
    Fusionne les deux vecteurs d'affinite HEXAD et Motivation en un seul vecteur final.
    Normalise d'abord les scores de chaque vecteur entre 0 et 1, puis calcule une moyenne
    ponderee selon les poids specifies. Par defaut, accorde une importance egale aux deux
    profils (50-50). Retourne un DataFrame trie par score final decroissant avec les details
    des scores intermediaires.
    """
    df = hexad_vec[["element", "score"]].merge(
        motiv_vec[["element", "score"]],
        on="element",
        suffixes=("_hexad", "_motiv")
    )
    df["s_hexad"] = minmax(df["score_hexad"])
    df["s_motiv"] = minmax(df["score_motiv"])
    df["score_final"] = w_hexad * df["s_hexad"] + w_motiv * df["s_motiv"]
    return df.sort_values("score_final", ascending=False).reset_index(drop=True)


def load_students(user_stats_csv: str | Path) -> pd.DataFrame:
    """
    Charge le fichier CSV contenant les donnees de tous les eleves. Nettoie automatiquement
    les noms de colonnes en supprimant les espaces pour eviter les erreurs d'acces. Ce fichier
    contient les profils HEXAD, les motivations initiales et finales, ainsi que les variations
    observees pour chaque eleve.
    """
    df = pd.read_csv(user_stats_csv, sep=";")
    df.columns = df.columns.str.strip()
    return df


def extract_hexad_profile(student_row: pd.Series) -> pd.Series:
    """
    Extrait le profil HEXAD d'un eleve a partir de sa ligne dans le DataFrame des eleves.
    Le profil HEXAD comprend 6 dimensions de joueur : achiever, player, socialiser, freeSpirit,
    disruptor et philanthropist. Retourne une Serie indexee par ces dimensions avec les valeurs
    numeriques correspondantes.
    """
    cols = ["achiever", "player", "socialiser", "freeSpirit", "disruptor", "philanthropist"]
    return student_row[cols].astype(float)


def extract_motivation_initial_profile(student_row: pd.Series) -> pd.Series:
    """
    Extrait et agrege le profil de motivation initiale d'un eleve. La motivation intrinseque (MI)
    est calculee comme la moyenne de ses trois sous-dimensions (connaissance, accomplissement,
    stimulation). La motivation extrinseque (ME) est la moyenne de identification, introjection
    et regulation externe. L'amotivation (amotI) est prise directement. Retourne une Serie
    avec les trois dimensions agregeees MI, ME et amotI.
    """
    mico = float(student_row["micoI"])
    miac = float(student_row["miacI"])
    mist = float(student_row["mistI"])
    meid = float(student_row["meidI"])
    mein = float(student_row["meinI"])
    mere = float(student_row["mereI"])
    amotI = float(student_row["amotI"])

    MI = (mico + miac + mist) / 3.0
    ME = (meid + mein + mere) / 3.0
    return pd.Series({"MI": MI, "ME": ME, "amotI": amotI})


def analyze_student(user_id: str, data_dir: Path, alpha: float = 0.1, w_hexad: float = 0.5, w_motiv: float = 0.5):
    """
    Effectue l'analyse complete d'un eleve specifie par son identifiant. Charge les donnees,
    extrait ses profils HEXAD et Motivation, calcule les deux vecteurs d'affinite, les combine
    en un vecteur final et affiche tous les resultats. Sauvegarde egalement les trois vecteurs
    dans des fichiers CSV pour documentation. Cette fonction centralise tout le workflow du TP
    pour un eleve donne.
    """
    df = load_students(data_dir / "userStats.csv")

    if user_id not in set(df["User"]):
        raise SystemExit(f"User inconnu: {user_id}")

    row = df.loc[df["User"] == user_id].iloc[0]

    hexad_profile = extract_hexad_profile(row)
    motiv_profile = extract_motivation_initial_profile(row)

    print(f"\n{'='*70}")
    print(f"ANALYSE DE L'ELEVE: {user_id}")
    print(f"{'='*70}")
    print(f"\nElement actuel: {row['GameElement']}")
    
    print(f"\nProfil HEXAD:")
    for dim, val in hexad_profile.items():
        print(f"  {dim:15s}: {val:6.1f}")
    
    print(f"\nMotivation Initiale:")
    for dim, val in motiv_profile.items():
        print(f"  {dim:15s}: {val:6.2f}")

    vec_hexad = affinity_vector(data_dir / "Hexad", hexad_profile, alpha=alpha)
    vec_motiv = affinity_vector(data_dir / "Motivation", motiv_profile, alpha=alpha)

    final = combine_affinities(vec_hexad, vec_motiv, w_hexad=w_hexad, w_motiv=w_motiv)

    print(f"\n{'='*70}")
    print("VECTEUR D'AFFINITE HEXAD")
    print(f"{'='*70}")
    print(vec_hexad[["element", "score"]].to_string(index=False))

    print(f"\n{'='*70}")
    print("VECTEUR D'AFFINITE MOTIVATION")
    print(f"{'='*70}")
    print(vec_motiv[["element", "score"]].to_string(index=False))

    print(f"\n{'='*70}")
    print("COMBINAISON FINALE")
    print(f"{'='*70}")
    print(final[["element", "score_final", "s_hexad", "s_motiv"]].to_string(index=False))

    reco = final.loc[0, "element"]
    print(f"\n{'='*70}")
    print(f"RECOMMANDATION FINALE: {reco.upper()}")
    print(f"{'='*70}")

    out_dir = Path("outputs")
    out_dir.mkdir(exist_ok=True)
    vec_hexad.to_csv(out_dir / f"{user_id}_affinity_hexad.csv", index=False)
    vec_motiv.to_csv(out_dir / f"{user_id}_affinity_motivation.csv", index=False)
    final.to_csv(out_dir / f"{user_id}_affinity_combined.csv", index=False)
    
    print(f"\nFichiers sauvegardes dans: {out_dir}/")


def batch_analysis(data_dir: Path, alpha: float = 0.1, w_hexad: float = 0.5, w_motiv: float = 0.5, n_students: int = 5):
    """
    Effectue une analyse groupee sur plusieurs eleves pour evaluer le taux de correspondance
    entre les elements actuellement affectes et ceux recommandes par le systeme. Calcule les
    recommandations pour n_students eleves, compare avec leurs affectations actuelles et affiche
    un tableau recapitulatif. Cette fonction permet d'evaluer globalement la performance du
    systeme de recommandation.
    """
    df = load_students(data_dir / "userStats.csv")
    
    print(f"\n{'='*70}")
    print(f"ANALYSE GROUPEE - {n_students} premiers eleves")
    print(f"{'='*70}")
    
    print(f"\n{'Eleve':<15} {'Actuel':<12} {'Recommande':<12} {'Match':<8}")
    print("-" * 60)
    
    match_count = 0
    for idx in range(min(n_students, len(df))):
        row = df.iloc[idx]
        user_id = row["User"]
        
        hexad_profile = extract_hexad_profile(row)
        motiv_profile = extract_motivation_initial_profile(row)
        
        vec_hexad = affinity_vector(data_dir / "Hexad", hexad_profile, alpha=alpha)
        vec_motiv = affinity_vector(data_dir / "Motivation", motiv_profile, alpha=alpha)
        final = combine_affinities(vec_hexad, vec_motiv, w_hexad=w_hexad, w_motiv=w_motiv)
        
        reco = final.loc[0, "element"]
        actual = row["GameElement"]
        is_match = (actual == reco)
        
        if is_match:
            match_count += 1
        
        match_symbol = "OK" if is_match else "  "
        print(f"{user_id:<15} {actual:<12} {reco:<12} {match_symbol:<8}")
    
    print("-" * 60)
    match_rate = (match_count / n_students) * 100
    print(f"\nTaux de correspondance: {match_rate:.1f}%")
    print("\nNote: Un taux faible est normal car l'affectation initiale etait aleatoire.")


def main():
    """
    Point d'entree principal du programme. Parse les arguments de ligne de commande pour
    determiner le mode d'execution (analyse individuelle ou groupee), les parametres alpha
    et les poids de combinaison. Orchestre l'execution complete du systeme de recommandation
    selon les options specifiees.
    """
    parser = argparse.ArgumentParser(description="Systeme de recommandation - Gamification adaptative")
    parser.add_argument("--user", help="Identifiant eleve pour analyse individuelle (ex: elevebf01)")
    parser.add_argument("--batch", action="store_true", help="Mode analyse groupee")
    parser.add_argument("--n_students", type=int, default=5, help="Nombre d'eleves pour analyse groupee")
    parser.add_argument("--alpha", type=float, default=0.1, help="Seuil p-value (par defaut 0.1)")
    parser.add_argument("--w_hexad", type=float, default=0.5, help="Poids HEXAD dans combinaison (0-1)")
    parser.add_argument("--w_motiv", type=float, default=0.5, help="Poids Motivation dans combinaison (0-1)")
    parser.add_argument("--data_dir", default="data", help="Dossier contenant les donnees")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    
    print("="*70)
    print("SYSTEME DE RECOMMANDATION - GAMIFICATION ADAPTATIVE")
    print("Projet LudiMoodle - TP EIAH")
    print("="*70)
    print(f"\nParametres:")
    print(f"  Alpha (seuil p-value): {args.alpha}")
    print(f"  Poids HEXAD: {args.w_hexad}")
    print(f"  Poids Motivation: {args.w_motiv}")
    
    if args.batch:
        batch_analysis(data_dir, alpha=args.alpha, w_hexad=args.w_hexad, 
                      w_motiv=args.w_motiv, n_students=args.n_students)
    elif args.user:
        analyze_student(args.user, data_dir, alpha=args.alpha, 
                       w_hexad=args.w_hexad, w_motiv=args.w_motiv)
    else:
        print("\nErreur: Specifier --user <id> ou --batch")
        print("Exemples:")
        print("  python script.py --user elevebf01")
        print("  python script.py --batch --n_students 10")
        print("  python script.py --user elevebf01 --alpha 0.5 --w_hexad 0.6")


if __name__ == "__main__":
    main()
