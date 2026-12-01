#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""liste_doublons.py - Pour UNE racine : liste tous les doublons parfaits (hash identique)
et produit :
  - un CSV detaille (groupe, sha256, taille, keeper, tous les chemins)
  - un fichier texte "supprimer_sauf_keeper.txt" (un chemin par ligne, tous les
    exemplaires SAUF le keeper) pour supprimer en une commande, ex. :
        tr '\\n' '\\0' < supprimer_sauf_keeper.txt | xargs -0 rm -f --
Le script ne supprime RIEN. Le keeper choisi = le 1er fichier hors dossier de tri
(_DOUBLONS_A_TRIER etc.), sinon le 1er par ordre alpha. Verifie le CSV avant.

Usage :
  python3 liste_doublons.py "/Users/francoisgravey/Library/CloudStorage/OneDrive-unicaen.fr(2)"
  python3 liste_doublons.py RACINE --report-dir ~/Downloads/rapports_scan --include-empty
"""

import argparse
import re
import csv
import os
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dedup_scan import scanner_racine, charger_checkpoint, DOSSIERS_IGNORES


def main():
    ap = argparse.ArgumentParser(description="Liste les doublons parfaits d'une racine (CSV + liste de suppression). Ne supprime rien.")
    ap.add_argument("racine")
    ap.add_argument("--report-dir", default=os.path.expanduser("~/Downloads/rapports_scan"))
    ap.add_argument("--max-content", type=int, default=2 * 1024 * 1024 * 1024)
    ap.add_argument("--include-empty", action="store_true", help="inclure les fichiers vides (hash identique trivially)")
    ap.add_argument("--tout", action="store_true", help="scanner AUSSI les dossiers de tri (_DOUBLONS_A_TRIER, _A_METTRE_DE_COTE...)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4, help="threads de hachage (defaut: tous les coeurs)")
    args = ap.parse_args()

    racine = os.path.abspath(args.racine)
    if not os.path.isdir(racine):
        print("Racine introuvable :", racine, file=sys.stderr)
        return 1
    os.makedirs(args.report_dir, exist_ok=True)
    ckpt_path = os.path.join(args.report_dir, "checkpoint.tsv")
    ckpt = charger_checkpoint(ckpt_path)

    print(f"[*] Scan de {racine} (checkpoint: {len(ckpt)} entrees) ...")
    t0 = time.time()
    ckpt_f = open(ckpt_path, "a", encoding="utf-8")
    try:
        rows, erreurs = scanner_racine(racine, args.max_content, ckpt=ckpt, ckpt_fichier=ckpt_f, tout=args.tout, jobs=args.jobs)
    finally:
        ckpt_f.close()
    print(f"[*] {len(rows)} fichiers, {len(erreurs)} erreurs, en {time.time()-t0:.0f}s")

    groupes = defaultdict(list)
    for r in rows:
        if r["taille"] == 0 and not args.include_empty:
            continue
        groupes[r["sha256"]].append(r["chemin"])

    def est_tri(chemin):
        return any(seg in DOSSIERS_IGNORES for seg in chemin.split(os.sep))

    ts = time.strftime("%Y%m%d_%H%M%S")
    base = os.path.basename(racine.rstrip(os.sep)).replace(" ", "_")
    csv_path = os.path.join(args.report_dir, f"doublons_{base}_{ts}.tsv")
    csv_series = os.path.join(args.report_dir, f"series_generees_{base}_{ts}.tsv")

    n_groupes = n_fichiers = 0
    n_series = n_fichiers_series = 0
    fcsv = open(csv_path, "w", newline="", encoding="utf-8-sig")
    fser = open(csv_series, "w", newline="", encoding="utf-8-sig")
    w = csv.writer(fcsv, delimiter="\t")
    wser = csv.writer(fser, delimiter="\t")
    # keep : a remplir a la main (yes = garder, no = supprimer, vide = pas decide)
    w.writerow(["groupe", "sha256", "taille", "chemin", "keep", "suggestion_keeper", "note"])
    wser.writerow(["groupe", "sha256", "taille", "chemin", "note"])
    for i, (h, chemins) in enumerate(sorted(groupes.items()), 1):
            if len(chemins) < 2:
                continue
            chemins.sort()
            hors_tri = [c for c in chemins if not est_tri(c)]
            keeper = hors_tri[0] if hors_tri else chemins[0]
            taille = next((r["taille"] for r in rows if r["chemin"] == keeper), 0)
            # serie generee : meme dossier + noms identiques une fois les chiffres retires
            # (ex. Ec20210312.scfd.fasta_results.txt vs Ec20211003...) -> PAS de vrais
            # doublons (un fichier par souche), on pre-marque keep=yes pour TOUS
            meme_dossier = len({os.path.dirname(c) for c in chemins}) == 1
            def template(nom):
                i = nom.find(".")
                return nom[i:] if i >= 0 else nom
            squelettes = {template(os.path.basename(c)) for c in chemins}
            noms_differents = len({os.path.basename(c) for c in chemins}) > 1
            serie = meme_dossier and len(squelettes) == 1 and noms_differents
            if serie:
                n_series += 1
                n_fichiers_series += len(chemins)
                for c in chemins:
                    wser.writerow([i, h, taille, c, "serie_generee (un fichier par item, conservee)"])
                continue
            for c in chemins:
                w.writerow([i, h, taille, c, "", "yes" if c == keeper else "", ""])
            n_groupes += 1
            n_fichiers += len(chemins)

    fcsv.close(); fser.close()
    print(f"[*] {n_groupes} groupes de doublons parfaits, {n_fichiers} fichiers concernes")
    print(f"[*] dont {n_series} series generees ({n_fichiers_series} fichiers) mises a part, JAMAIS supprimees")
    print(f"[*] TSV a annoter (colonne keep : yes/no/rien) : {csv_path}")
    print(f"[*] Series generees (informatif, ne rien changer) : {csv_series}")
    print("[*] Apres annotation (colonne keep), supprimer les 'no' avec :")
    print(f"      python3 supprimer_no.py '{csv_path}'           # dry-run")
    print(f"      python3 supprimer_no.py '{csv_path}' --apply   # supprime vraiment")
    return 0


if __name__ == "__main__":
    sys.exit(main())
