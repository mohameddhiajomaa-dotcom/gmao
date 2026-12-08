# Bloc 3 « Fiche machine » — conception (en cours)

Retours de l'utilisateur du 2026-11-17 (7 blocs ; bloc 3 après le bloc 2). Réponses de l'utilisateur recueillies le 2026-11-17 ; conception à terminer et à faire valider avant les plans.

## Validé

1. **Sécurité (HSE)** sur la fiche machine (« d'accord passer prochaine partie ») : risques (liste de valeurs + commentaire), EPI obligatoires, points de consignation ordonnés (énergie et endroit), habilitations exigées, permis de travail exigé, analyse des risques en document. Recopiés dans chaque nouvel OT de la machine (DI, préventif, création directe) ; l'OT garde sa copie si la fiche change ensuite. Modification : responsable, méthodes (et un rôle HSE s'il existe).
2. **Localisation** : chemin lisible et cliquable (« Usine de Sfax › Bâtiment A › Ligne E1 »), machines voisines, bouton « Déplacer » visible, déplacements en frise ; le plan d'usine reste au lot 19.
3. **Changer de machine** (point non précisé par l'utilisateur) : recherche rapide en tête de la fiche pour passer à une autre machine.
4. **Centre de coût** : champ de la machine (centres de coût de son site), repris par ses OT pour l'imputation.
5. **Documents** : types regroupés (Technique, Sécurité, Automate), bouton « Ajouter un document » visible pour qui peut modifier la machine ; l'analyse des risques apparaît aussi dans la partie Sécurité.
6. **Onglet « Gamme de maintenance »** (nom donné par l'utilisateur), dans l'ordre demandé (« commencer par l'échéancier puis les autres ») :
   - ① **Échéancier** des plans de la machine et de ses composants ;
   - ② **Actions** de chaque gamme : action, **métier** (jamais un nom de personne), **outillage** (nouveau dans les gammes, liste d'outils des OT), temps estimé, priorité, **fenêtre en jours**.

## Fenêtre d'opportunité (réponse de l'utilisateur du 2026-11-17)

> « Si la panne survient [dans la fenêtre de] l'échéancier, le système te recommande de réaliser l'intervention préventive dans cette période pour cette machine (en réalité ce n'est pas une recommandation, c'est réellement plus économique). Si tu acceptes, le système te demande avant si tu veux garder le même plan de maintenance ou le changer : si tu travailles avec un ancrage, est-ce que tu veux garder le même jour ou le modifier. Le plus important : que tu gardes l'ancrage dans la planification. »

Conséquences pour la conception :

- **Détection** : un correctif créé (ou une DI convertie) sur une machine dont une action préventive (machine ou composant) arrive à échéance dans sa fenêtre déclenche un **encadré bien visible** sur l'OT : « Intervention préventive à réaliser maintenant — PM-PR-400-1 Visite mensuelle, échéance le 01/12 (dans 5 j). La faire pendant cet arrêt évite un second arrêt. [Réaliser pendant cet OT] ». Ce n'est pas une simple suggestion discrète : c'est l'action attendue, mais elle reste un choix (rien n'est ajouté d'office).
- **À l'acceptation**, une fenêtre demande comment traiter le plan :
  - **Garder l'ancrage** *(choix par défaut, mis en avant)* : l'échéance avancée compte comme réalisée ; la suivante reste sur le calendrier d'origine (plan « Date fixe » : 01/12 fait le 26/11 → prochaine le 01/01 ; plan « Depuis la dernière réalisation » : la suivante se calcule depuis la date d'échéance d'origine, pas depuis la réalisation anticipée).
  - **Recaler sur cette réalisation** : la suivante part de la date réelle (26/11 → 26/12) et la date d'ancrage du plan est déplacée ; le changement est journalisé sur le plan.
- **Effet** : les tâches, le kit de pièces, l'outillage et les compétences de la gamme sont ajoutés à l'OT correctif ; à sa clôture, l'échéance préventive est marquée réalisée par cet OT (l'OT préventif déjà généré pour cette échéance, s'il existe et n'est pas commencé, est annulé avec le motif « réalisé pendant OT-… »).
- **Marge** (précisions de l'utilisateur du 2026-11-17 : « 2 jours pour un mois, 4 jours pour 3 mois avant ; sinon ce sera inefficace de réaliser un préventif un mois avant quand son échéancier est de deux mois » ; « ce sont des données qu'il insère dans la partie gamme de maintenance, dans la partie machine, onglet à ajouter (Gamme de maintenance) ») :
  - la marge est une **donnée saisie par l'utilisateur**, en jours avant l'échéance, pour chaque plan (chaque périodicité) de la machine, dans l'onglet **« Gamme de maintenance »** de la fiche machine (nom de l'onglet donné par l'utilisateur) ;
  - elle dépend de la périodicité du plan, pas de l'action : une même gamme sert à des plans de périodicités différentes ;
  - vide = pas de fenêtre d'opportunité pour ce plan ; à la création d'un plan, la case est vide (pas de valeur imposée) ; exemples de l'utilisateur affichés en aide : « 2 j pour un plan mensuel, 4 j pour un plan trimestriel » ;
  - contrôle : la marge doit rester inférieure à la périodicité (sinon refus), et un avertissement s'affiche au-delà de 15 % de la périodicité ;
  - la marge ne s'applique qu'**avant** l'échéance ; une échéance **en retard** déclenche toujours l'encadré ;
  - plan sur compteur : marge saisie dans l'unité du compteur (ex. 25 h pour un plan toutes les 500 h).

## Reste à décider avant les plans

- Rien de bloquant ; découpage proposé : **3.1** Sécurité (HSE) et reprise dans les OT ; **3.2** Onglet « Gamme de maintenance » (échéancier, actions, outillage, marge saisie) et fenêtre d'opportunité ; **3.3** Centre de coût, localisation, documents, recherche rapide.
