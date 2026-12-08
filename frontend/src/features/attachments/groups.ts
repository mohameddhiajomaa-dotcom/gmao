/** Bloc 3.3 (E59) : groupe de types de documents ; libellé `documents.groups.<key>`. Un groupe
 *  sans types reçoit tous les types non classés ailleurs. */
export type DocumentGroup = { key: string; kinds: string[] };

/** Groupes de la fiche machine : Technique, Sécurité, Automate, Autres. */
export const MACHINE_DOCUMENT_GROUPS: DocumentGroup[] = [
  {
    key: "technical",
    kinds: [
      "MANUAL",
      "DATASHEET",
      "DRAWING",
      "ELECTRICAL_DIAGRAM",
      "PNEUMATIC_DIAGRAM",
      "HYDRAULIC_DIAGRAM",
      "CATALOGUE",
      "PHOTO",
      "NAMEPLATE",
    ],
  },
  { key: "safety", kinds: ["RISK_ASSESSMENT", "CE_CERTIFICATE", "CERTIFICATE"] },
  { key: "plc", kinds: ["PLC_BACKUP"] },
  { key: "other", kinds: [] },
];
