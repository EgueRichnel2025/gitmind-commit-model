# Évaluation appariée des stratégies de supervision

## Question

Avec le même checkpoint CodeT5-small pilote (500 étapes), le contexte complet d'un commit améliore-t-il la génération par rapport à une seule fenêtre historique de fichier ?

## Protocole

- Split : validation uniquement.
- Échantillon : 146 commits admissibles du manifeste apparié, mêmes identifiants et même référence dans les deux conditions.
- Modèle : checkpoint existant pilot-500-steps, résolu automatiquement dans son dossier Drive ; aucun nouvel entraînement.
- Condition historique : une fenêtre choisie par SHA-256 de (graine, commit_id), stable et reproductible.
- Condition commit-level : toutes les sections du commit, reconstruites et vérifiées, ≤512 tokens.
- Génération identique : batch 1, 5 beams, 128 nouveaux tokens, déterministe.
- Métriques : token F1 micro/macro, ROUGE-L macro, exact match, SacreBLEU et loss ; bootstrap apparié à 10 000 réplications sur les deltas commit-level moins historique.
- Le split test n'est pas lu.

## Exécution

Dans le notebook Colab notebooks/03_gitmind_codet5_colab.ipynb, exécuter la cellule « Évaluation appariée — fenêtre historique vs commit complet » après la cellule de préparation. Elle réutilise le checkpoint et le cache déjà présents sur Drive/Colab.

Résultat attendu sur Drive :
GitMind/evaluation/supervision_strategies_pilot500_146.json

## Interprétation

Cette expérience isole l'effet de la représentation d'entrée avec le checkpoint actuel ; elle ne compare pas deux entraînements. Elle mesure si le modèle pilote exploite mieux le contexte complet à poids fixes. Un résultat positif ne prouvera pas qu'un entraînement commit-level serait supérieur ; cela nécessiterait ensuite un pilote entraîné séparément, après levée des contrôles de gouvernance du dataset.
