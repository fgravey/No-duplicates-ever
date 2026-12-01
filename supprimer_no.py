#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""supprimer_no.py - supprime les fichiers marques keep=no dans un CSV de doublons
(produit par liste_doublons.py). Dry-run par defaut : --apply pour supprimer vraiment.
Securite : si un groupe n'a aucun keep=yes, le suggestion_keeper est conserve.

Usage :
  python3 supprimer_no.py doublons_XXX.csv            # voir ce qui serait supprime
  python3 supprimer_no.py doublons_XXX.csv --apply    # supprimer les 'no'
"""

import argparse
import csv
import os
import sys
from collections import defaultdict


def main():
    ap = argparse.ArgumentParser(description="Supprime les lignes keep=no d'un CSV de doublons (dry-run par defaut).")
    ap.add_argument("csv")
    ap.add_argument("--apply", action="store_true", help="supprime reellement (sinon dry-run)")
    args = ap.parse_args()

    with open(args.csv, encoding="utf-8-sig") as f:
        premiere = f.readline()
        delim = "\t" if "\t" in premiere else (";" if ";" in premiere else ",")
        f.seek(0)
        rows = list(csv.DictReader(f, delimiter=delim))

    par_groupe = defaultdict(list)
    for r in rows:
        par_groupe[r["groupe"]].append(r)

    a_supprimer = []
    for gid, rs in par_groupe.items():
        a_garder = [r for r in rs if r["keep"].strip().lower() == "yes"]
        if not a_garder:
            # securite : on garde toujours le suggestion_keeper du groupe
            sug = next((r for r in rs if r.get("suggestion_keeper", "").strip().lower() == "yes"), rs[0])
            a_garder = [sug]
        a_supprimer += [r for r in rs if r["keep"].strip().lower() == "no" and r not in a_garder]

    print(f"[*] {len(rows)} lignes, {sum(1 for r in rows if r['keep'].strip().lower()=='no')} marquees 'no'")
    print(f"[*] A supprimer : {len(a_supprimer)} fichiers")
    for r in a_supprimer[:10]:
        print("    -", r["chemin"])
    if len(a_supprimer) > 10:
        print("    ...")

    if not args.apply:
        print("[*] Dry-run : rien supprime. Relance avec --apply.")
        return 0

    ok = err = 0
    for r in a_supprimer:
        p = r["chemin"]
        try:
            if os.path.exists(p):
                os.remove(p)
                ok += 1
            else:
                err += 1
        except OSError as e:
            err += 1
            print("    ECHEC", p, e, file=sys.stderr)
    print(f"[*] Supprimes : {ok} OK, {err} absents/erreurs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
