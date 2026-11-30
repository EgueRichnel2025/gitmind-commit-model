# Comparaison des stratégies de supervision — préparation du pilote

Date : 2026-11-30
Branche : phase/f4-data-preprocessing
Dataset : CommitChronicle F4 repaired, révision 5fd076e67b812a9f3d1999e5e40f71715f84bb51
Tokenizer : Salesforce/codet5-small, snapshot local épinglé, vocabulaire 32 100
Budget source : 512 tokens ; overlap historique : 32 tokens

## Objectif

Comparer, sur les mêmes commits :

- **Historique** : une entrée par fenêtre de fichier, chaque fenêtre portant le message global du commit.
- **Commit-level** : une entrée contenant toutes les sections de fichiers du commit, uniquement si l'entrée complète tient dans 512 tokens.

Cette étape prépare et vérifie les exemples appariés. Elle ne lance aucun entraînement.

## Reconstruction sans données brutes supplémentaires

Les diffs originaux ne sont pas nécessaires pour ce pilote : les entrées tokenisées existantes contiennent les fenêtres avec leurs métadonnées (commit_id, file_section_index, chunk_index, chunk_count). Le script scripts/prepare_supervision_comparison.py :

1. sélectionne 6 shards espacés régulièrement dans chacun des splits train et validation ;
2. tire 50 identifiants de commit par shard avec une graine fixe ;
3. vérifie que tous les chunks attendus du commit sont présents et ordonnés ;
4. vérifie l'aller-retour tokenizer de chaque fenêtre ;
5. reconstitue chaque section en exigeant exactement le chevauchement de 32 tokens ;
6. vérifie l'aller-retour tokenizer du diff reconstitué ;
7. sérialise toutes les sections du commit et vérifie la limite de 512 tokens.

Aucun fichier du dataset source n'est modifié. Le split test n'est jamais lu.

## Résultats de l'échantillon

| Mesure | Train | Validation |
|---|---:|---:|
| Shards inspectés | 6 / 291 | 6 / 58 |
| Commits sélectionnés | 300 | 300 |
| Commits reconstruits sans erreur | 300 | 300 |
| Échecs de reconstruction | 0 | 0 |
| Commits complets tenant dans 512 tokens | 141 | 146 |
| Taux de couverture commit-level | 47,00 % | 48,67 % |
| IC 95 % de Wilson | [41,43 % ; 52,65 %] | [43,06 % ; 54,30 %] |
| Paires comparables préparées | 141 | 146 |

Les 287 commits admissibles disposent chacun de :
- leur message cible et ses IDs ;
- toutes les entrées historiques par fenêtres ;
- une entrée reconstruite au niveau commit ;
- les métadonnées de dépôt, hash, licence et nombre de fichiers.

Aucun identifiant de commit n'est commun entre les échantillons train et validation.

### Structure des commits admissibles

- Train : 105 commits à 1 chunk, 28 à 2, 7 à 3 et 1 à 4.
- Validation : 110 commits à 1 chunk, 30 à 2, 5 à 3 et 1 à 4.
- Le nombre maximal de fichiers/chunks observé dans ces paires est 4.
- Les trois licences présentes dans cet échantillon sont MIT, Apache 2.0 et BSD 3-Clause ; elles figurent dans la liste d'acceptation du rapport d'audit du dataset.

## Interprétation et limites

1. Les taux observés (47,0 % et 48,7 %) sont cohérents avec les bornes précédentes de l'audit metadata-only : 38,30–62,25 % sur train et 40,07–63,74 % sur validation.
2. Ces taux ne sont pas une mesure exhaustive du corpus : seuls 6 shards espacés ont été inspectés par split. Ils servent à calibrer le pilote, pas à remplacer l'audit complet.
3. La reconstruction est validée au niveau des IDs de tokens et des chevauchements. Elle restitue le texte décodé par le tokenizer, pas les octets exacts des diffs sources d'origine.
4. Le corpus historique surreprésente les commits à plusieurs fenêtres. Pour isoler l'effet de la représentation dans un futur essai à budget d'updates égal, il faudra tirer une fenêtre historique par commit et par epoch avec une graine documentée, contre l'entrée commit-level unique. La validation doit également comparer une entrée par commit, avec le même échantillon de commits.
5. L'échantillon ne permet pas de conclure que le commit-level est supérieur : aucun nouveau modèle n'a été entraîné ni évalué avec ces nouvelles entrées.

## Verrou de gouvernance

**Entraînement non autorisé à ce stade.** Le rapport de l'audit du dataset indique toujours training_authorized: false et license_review_status: pending. Le fait que les licences observées dans ce sous-échantillon figurent dans la liste d'acceptation ne lève pas le verrou global ni les revues restantes. L'audit F4 de chevauchement train/validation/test rapporte zéro recouvrement exact d'entrées, de paires entrée-cible, de hashes de commits et de dépôts ; cela ne remplace pas les contrôles de provenance, de quasi-doublons et de licence.

## Artefacts

- Script : scripts/prepare_supervision_comparison.py
- Manifeste apparié : artifacts/evaluation/supervision_comparison_sample.json
- Tests : tests/test_supervision_comparison.py

## Prochaine étape autorisée

Terminer les contrôles de provenance/licence et la revue des quasi-doublons. Après autorisation explicite, lancer un pilote contrôlé sur les 141 commits train admissibles et l'évaluer sur les 146 commits validation, à budget d'updates égal et avec un choix de chunk historique reproductible. Ne pas utiliser le split test pour choisir la stratégie.
