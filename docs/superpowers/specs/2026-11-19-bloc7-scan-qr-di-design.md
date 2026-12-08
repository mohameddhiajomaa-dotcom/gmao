# Bloc 7 « Scan du QR code dans la demande d'intervention » — conception

Lancé le 2026-11-19 (« lancer le bloc 7 »), même règle : tout développer, trancher, bilan à la fin.

## Intention (demande d'origine du 2026-11-17)

« Pour les demandes, à côté de machine, ajouter une partie où je peux scanner le code QR de la machine et le nom s'affiche automatiquement. »

## Ce qui existe

- Chaque machine a un QR code imprimé (planches d'étiquettes, lot 3) qui contient l'adresse de sa fiche (`…/assets/<id>`).
- `GET /scan/?code=` reconnaît cette adresse, un code de machine, une étiquette d'article ou d'emplacement (lot 8).
- La fiche machine a déjà « Signaler un problème » : la DI s'ouvre avec la machine remplie et la source « QR » (cas où l'appareil photo du téléphone ouvre l'adresse du QR).
- Le formulaire « Nouvelle demande » n'a qu'une recherche de machine par texte.

## Mes choix (à vérifier au retour)

1. Un bouton **« Scanner le QR code »** à côté du champ Machine de la nouvelle DI ouvre une fenêtre avec l'appareil photo arrière ; dès qu'un QR est lu, la fenêtre se ferme, la machine est remplie et son nom s'affiche (« Machine reconnue : PR-400 · Presse 400 t »), le téléphone vibre brièvement.
2. Lecture : l'API du navigateur `BarcodeDetector` quand elle existe (Chrome, Android), sinon la bibliothèque **jsQR** (iPhone, Firefox) sur les images de la caméra.
3. Sans caméra, caméra refusée ou page non sécurisée (la caméra exige HTTPS, sauf sur `localhost`) : un message clair et un **champ de saisie** du code de la machine (ou d'une douchette), validé par « Entrée ».
4. Un QR qui n'est pas celui d'une machine (article, emplacement) : « Ce code n'est pas celui d'une machine » ; un code inconnu ou d'une machine hors de vos sites : « Code inconnu ».
5. Une DI remplie par scan est enregistrée avec la source **« QR code »** (comme depuis la fiche machine).
6. Le même bouton est ajouté au formulaire « Nouvel OT » (même champ Machine), car le besoin est le même sur le terrain.

## Découpage

Un seul plan : 7.1 « Scanner de QR code » (écart E69).

## Non-objectifs

Pas de lecture de codes-barres 1D, pas de lampe torche, pas de mode hors ligne.
