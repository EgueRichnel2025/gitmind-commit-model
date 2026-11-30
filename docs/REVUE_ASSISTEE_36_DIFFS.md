# Pré-évaluation assistée des 36 commits multi-fichiers

Date : 2026-11-30
Source des prédictions : `artifacts/evaluation/supervision_strategies_pilot500_146.json`
Source des diffs : six shards du split validation de `commit_chronicle_f4_repaired`
Tokenizer : `Salesforce/codet5-small`, révision `b1ee9570c289f21b5922b9c768a1ce12957bf968`

## Statut et méthode

Les 36 commits multi-fichiers ont été examinés avec leur diff reconstruit, le message de référence et les deux générations. Les diffs complets sont conservés localement dans `~/Téléchargements/REVUE_GITMIND_36_DIFFS_LOCAUX.md` et dans un pack aveugle `~/Téléchargements/REVUE_GITMIND_36_DIFFS_AVEUGLE.md`. Les diffs bruts ne sont pas ajoutés au dépôt public.

Les six shards validation utilisés par le manifeste local ont été lus. Vérifications : 146/146 commit IDs présents ; références, compteurs de fichiers/fenêtres et longueurs de tokens conformes au JSON d'évaluation ; reconstruction exacte des `commit_input_ids` par rapport au manifeste local pour 146/146 ; fenêtres historiques sélectionnées conformes au manifeste local pour 146/146. Le SHA du manifeste local reste différent du SHA déclaré par Colab, donc l'identité binaire du manifeste initial n'est pas prouvée, même si les contrôles de contenu disponibles concordent.

Une pré-notation a été réalisée par l'assistant, sur une échelle 1–5 (5 = meilleur) : fidélité au diff, pertinence, spécificité, factualité et absence de répétition. Ce n'est **pas** une évaluation humaine indépendante, ni une mesure de vérité terrain. Elle sert à identifier les tendances et à préparer une revue par un évaluateur humain.

## Résultat de la pré-notation

| Critère (1–5) | Fenêtre historique | Commit complet |
|---|---:|---:|
| Fidélité au diff | **2,17** | 2,00 |
| Pertinence | **2,25** | 2,06 |
| Spécificité | **2,56** | 2,47 |
| Factualité | **2,69** | 2,31 |
| Absence de répétition | **4,22** | 4,14 |
| Moyenne des cinq critères | **2,78** | 2,59 |

Comparaison du score composite par commit : historique meilleur dans 14 cas, égalité dans 10 cas, commit complet meilleur dans 12 cas. Ces nombres sont des jugements exploratoires de l'assistant, sans intervalle de confiance ni prétention à une validation humaine.

## Cas particulièrement informatifs

- **Commit complet nettement meilleur — MF-007** : le diff modifie `package.json` et `package-lock.json` de `0.20.1` à `0.20.2`. La sortie complète « Update version to 0.20.2 » est précise ; la sortie historique ne cite que `package-lock.json` et répète.
- **Historique nettement meilleur — MF-003** : le diff publie SES `0.10.3` dans `NEWS.md` et `package.json`. La sortie historique « Update version to 0.10.3 » est correcte ; la sortie complète invente `SES.md`.
- **Historique nettement meilleur — MF-022** : le diff ajoute le flag expérimental `TiledLargeMap` et son getter/setter. L'historique le nomme correctement ; le commit complet parle d'un bug dans `ReadOnlyGameSettings.java`.
- **Commit complet meilleur — MF-016** : le diff rétablit l'accès à l'élément racine d'un composant enfant via `getEl`. La sortie complète mentionne `Component.getEl` et child component, même si la formulation est négative et maladroite ; l'historique ne donne que les chemins de fixtures.
- **Échec des deux — MF-004** : le diff commente la validation des rôles dans Auth et ajoute une durée de démarrage. Aucune génération ne décrit l'intention ; la sortie complète répète un identifiant de journalisation sans rapport.
- **Répétition sévère — MF-008, MF-017, MF-026** : les sorties reproduisent plusieurs fois les mêmes noms de tests/fichiers au lieu de condenser les changements.
- **Égalité mais faible — MF-024, MF-025, MF-032** : les deux conditions produisent la même sortie générique, souvent un simple nom de fichier, sans décrire l'effet du changement.

## Interprétation

1. La pré-notation ne soutient pas l'hypothèse que le contexte complet améliore généralement les messages sur ces 36 commits. La fenêtre historique obtient une moyenne légèrement supérieure sur les cinq critères exploratoires.
2. Le contexte complet peut aider quand le signal utile est réparti entre fichiers (ex. MF-007, MF-016), mais peut aussi introduire des éléments non pertinents ou répétés (ex. MF-004, MF-015, MF-026).
3. Les deux stratégies restent faibles : les moyennes sont proches de 2,5/5 et plusieurs prédictions sont des noms de fichiers, des descriptions incomplètes ou des répétitions.
4. Les scores automatiques globaux légèrement meilleurs du commit complet sur ROUGE-L/SacreBLEU ne se traduisent pas ici par une meilleure appréciation qualitative préliminaire. Cela illustre la limite du recouvrement lexical comme substitut à la qualité sémantique.
5. Cette annotation a été réalisée par le même assistant qui synthétise l'expérience ; elle peut être biaisée. Elle ne remplace pas une notation indépendante et aveugle.

## Décision provisoire

- Garder la fenêtre historique comme baseline de supervision.
- Conserver commit-level comme piste à tester, sans lui attribuer de supériorité.
- Ne pas lancer d'entraînement supplémentaire sur cette seule pré-notation.
- Faire remplir le pack aveugle `REVUE_GITMIND_36_DIFFS_AVEUGLE.md` par un évaluateur humain indépendant. Le fichier `paired_human_review_36_key.csv` reste séparé et ne doit être ouvert qu'après notation.
- Après la revue indépendante, rapprocher les évaluations humaines des métriques automatiques et décider si une nouvelle stratégie de supervision mérite un pilote d'entraînement.

## Artefacts

- Pré-notation détaillée : `artifacts/evaluation/paired_assistant_review_36.csv`.
- Formulaire CSV A/B : `artifacts/evaluation/paired_human_review_36_blind.csv`.
- Clé A/B : locale uniquement, `artifacts/evaluation/paired_human_review_36_key.csv`.
- Pack de revue aveugle avec diffs : `~/Téléchargements/REVUE_GITMIND_36_DIFFS_AVEUGLE.md`.
