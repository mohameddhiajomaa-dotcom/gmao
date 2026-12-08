"""Tri des 141 défauts reportés : verdict par numéro de ligne de minors.tsv."""
import csv, sys

V = {}
def put(verdict, ids, note=""):
    for i in ids:
        V[i] = (verdict, note)

# À corriger — A : règles et intégrité (backend)
put("A", [43, 14, 19, 50, 54, 135, 131, 134, 60, 70, 96, 47, 49, 37, 31, 38, 10, 15, 69, 55, 121, 2])
# À corriger — B : interface
put("B", [1, 4, 80, 5, 22, 81, 26, 44, 62, 63, 65, 67, 101, 104, 112, 139, 140, 6, 72])
# À corriger — C : performance
put("C", [7, 141, 51, 46, 100, 103, 74, 130, 132])
# Pistes d'amélioration (fonctions absentes, pas des défauts)
put("PISTE", [16, 21, 29, 30, 32, 33, 34, 40, 45, 73, 77, 82, 87, 88, 89, 93, 94, 106, 107, 108, 110, 111, 114,
              115, 116, 117, 118, 119, 120, 123, 124, 125, 127, 136, 13, 25, 109, 3, 68, 20])
# Déjà corrigé depuis
put("FAIT", [128], "échéancier d'un plan livré au lot 16.2")
# À trancher (décision métier)
put("DECISION", [12, 91, 95, 90, 71, 113, 137, 129, 48, 98, 84, 85])
# Accepté (justifié, documenté)
for i in range(1, 142):
    V.setdefault(i, ("ACCEPTE", ""))

rows = list(csv.reader(open(sys.argv[1], encoding="utf-8"), delimiter="\t"))
for index, (lot, text) in enumerate(rows, start=1):
    verdict, note = V[index]
    print(f"{index}\t{verdict}\t{lot}\t{text}\t{note}")
