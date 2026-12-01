# Journal de travail — GitMind Commit Model

Ce fichier consigne les opérations réalisées sur le dépôt local. Chaque entrée distingue les observations, les modifications effectives et les prochaines actions. Les commandes et résultats doivent être notés sans exposer de secrets.

## 2026-11-30 — Reprise du travail et traçabilité de l'entraînement

### Connexion et état initial
- Connexion Desktop Commander confirmée sur `richnel-HP-Laptop-15-dw4xxx`, compte `eguecephas@gmail.com`.
- Dépôt : `/home/richnel/Projet/gitmind-commit-model`.
- Branche : `phase/f4-data-preprocessing`.
- Dernier commit observé : `b4cc840 fix(colab): allow dataset preparation without GPU`.
- `git status --short` était vide avant les modifications documentaires.

### Inspection
- Consultés : `docs/TRAINING_READINESS.md`, `docs/experiment_log.md`, `docs/model_preparation.md`, `docs/f4_data_repair_results.md`, `docs/f4_f7_status.md`, `docs/license_review.md`.
- Inspectés : profil `configs/training.cloud.yaml`, runner `src/gitmind_commit_model/training/runner.py` et lecteur `src/gitmind_commit_model/training/parquet_data.py`.
- Constat : un pipeline Parquet borné en mémoire et reprenable existe déjà ; il faut le consolider plutôt que réécrire un deuxième runner.
- Constat de gouvernance : les gates de provenance/licences, near-duplicates et familles de dépôts restent ouvertes. Les documents du projet maintiennent `training authorized: false`.

### Résultats Colab rapportés dans cette conversation
- Tesla T4 détectée ; mémoire annoncée : 14,56 Gio.
- Inventaire : 291 shards train (29 068 229 lignes, 7,71 Gio), 58 validation (5 718 143 lignes, 1,54 Gio), 55 test (5 437 674 lignes selon le rapport d'intégrité), 404 shards au total.
- Lecture Parquet, schéma, séquences et décodage tokenizer CodeT5 réussis.
- Smoke test 10 étapes : eval_loss 7,9261 ; sauvegarde réussie.
- Pilote suivant 100 étapes : eval_loss 4,7555 ; sauvegarde réussie.
- Pilote suivant 500 étapes : eval_loss 4,4660 ; sauvegarde réussie.
- Sur 50 exemples identiques, Token F1 simplifié : base 0,0063 ; checkpoint 0,084 ; correspondances exactes : 0/50 dans les deux cas.
- Ces métriques restent diagnostiques : petit échantillon, metric Token F1 non standardisée et validation différente entre certains pilotes.
- Une tentative de lecture multi-shards pour poursuivre l'expérience s'est arrêtée avant le début de l'entraînement, après une erreur Google Drive FUSE `Errno 107: Transport endpoint is not connected`. Le pilote de 1 000 étapes n'a donc pas été exécuté.

### Modifications effectuées sur le PC
- Création de `docs/STRATEGIE_ENTRAINEMENT.md` : justification des pilotes, résultats, taille du corpus, calcul indicatif du nombre d'étapes, architecture cible et gates restantes.
- Création de `docs/JOURNAL_TRAVAIL.md` : présent journal.
- Aucune donnée, aucun checkpoint, aucun script d'entraînement et aucune configuration GPU n'ont été modifiés dans cette étape.
- Aucun entraînement n'a été lancé depuis le PC.
- Aucun commit Git n'a encore été créé pour ces documents.

### Prochaine étape
1. Relire les deux documents et vérifier le diff.
2. Ajouter un test de reprise/persistance réel au runner existant (sur données synthétiques ou échantillon autorisé).
3. Vérifier l'espace disque Colab et la stratégie de synchronisation checkpoint vers Drive.
4. Garder l'entraînement massif bloqué jusqu'à décision documentée sur les gates de licence/provenance et de qualité des données.


### Inspection complémentaire du notebook Colab
- Le notebook actuel `notebooks/03_gitmind_codet5_colab.ipynb` restaure rclone et copie le corpus complet vers `/content`; il déclare explicitement ne lancer aucun entraînement.
- Cette ancienne procédure ne doit pas être relancée telle quelle : le transfert rclone massif a déjà provoqué une déconnexion Colab dans le workflow récent.
- Décision : préparer un notebook adapté au montage natif Drive et au staging séquentiel vérifié des shards train/validation, avec checkpoints locaux et synchronisation persistante après sauvegarde complète. La partition test reste fermée.
- Cette inspection n'a modifié aucun code ni notebook.

## 2026-11-30 — Étape 1/5 : simplification de l'accès Colab à Google Drive

### Décision technique
- Remplacement de la configuration rclone (installation, secret `RCLONE_CONFIG`, import de fichier privé et copie de 10,7 Gio) par le montage natif `google.colab.drive.mount`.
- Le notebook utilise désormais le dataset directement sous `MyDrive/GitMind/data/commit_chronicle_f4_repaired`. Aucun transfert massif ni duplication locale du corpus n'est effectué.
- Le chemin persistant prévu pour les checkpoints est `MyDrive/GitMind/checkpoints/codet5-small-full-run`; le mécanisme de sauvegarde/reprise sera traité dans une étape séparée.
- Le notebook reste volontairement une étape de préparation : il ne lance pas l'entraînement.

### Modifications effectives
- Réécriture de `notebooks/03_gitmind_codet5_colab.ipynb` en deux cellules (documentation + préparation).
- Montage Drive, contrôle de la présence du corpus, détection PyTorch/CUDA, clonage/mise à jour du dépôt, installation des dépendances et contrôle des fichiers attendus selon `manifest.json`.
- Suppression de toute dépendance rclone et de toute référence au secret/fichier de configuration privé dans ce notebook.
- Aucun fichier du dataset ni aucun checkpoint n'a été modifié.

### Points de vigilance relevés pour les étapes suivantes
- Le lecteur `ParquetStream.__iter__()` appelle actuellement `_rows(0, ...)` à chaque époque : le mélange des shards se répète. Il faudra corriger et tester le changement d'époque.
- Le runner évalue actuellement l'intégralité du split validation si `--max-eval-samples` n'est pas fourni. Avec 5,7 millions d'exemples, les évaluations périodiques doivent utiliser un sous-échantillon déterministe, documenté et non confondu avec le test final.
- Les checkpoints ne doivent pas être considérés comme sûrs tant que le protocole d'écriture, de synchronisation et de reprise après interruption n'a pas été testé.
- Les documents de gouvernance indiquent toujours `training authorized: false` : aucun entraînement massif ne doit être lancé avant résolution/documentation des gates de provenance, licences et qualité des données.

### Validation effectuée
- Le JSON du notebook a été relu et réécrit avec `nbformat` 4.5.
- La cellule Python a passé `compile()` sans erreur.
- Diff limité au notebook à ce stade; les tests du dépôt et le contrôle Git final restent à effectuer.

### Suite
1. Valider le notebook et les tests existants.
2. Corriger/tester l'itération multi-époque du flux Parquet.
3. Concevoir puis tester la persistance des checkpoints et la reprise réelle.
4. Adapter l'évaluation à un sous-échantillon stable.
5. Réexaminer les gates de gouvernance avant toute décision d'entraînement.
- Validation statique complémentaire : structure JSON et syntaxe AST de la cellule valides ; montage Drive natif et chemins attendus présents ; aucune commande rclone, référence de secret rclone ni invocation `trainer.train()` dans la cellule.
- Tests : les tests `test_data_config.py` et `test_data_chunking.py` sont exécutés séparément. Les tests nécessitant Parquet/Transformers ne peuvent pas être collectés dans l'environnement local actuel, car `pyarrow` et `transformers` ne sont pas installés ; aucune installation lourde n'a été lancée sur le PC.
- Un premier contrôle statique trop large a signalé le mot « rclone » dans un commentaire descriptif, pas une commande ni une dépendance ; le contrôle a été resserré sur les commandes/configurations effectives et passe.


## 2026-11-30 — Étape 2/5 : mélange déterministe entre les époques

### Problème confirmé
- `ParquetStream._rows(epoch, ...)` savait déjà dériver les permutations depuis `seed + epoch`, mais `__iter__()` appelait toujours `_rows(0, ...)`.
- Par conséquent, chaque nouvelle époque relisait les shards dans le même ordre et réutilisait la même séquence de mélange. Le flux ne changeait donc pas d'ordre entre les époques.

### Correction appliquée
- Ajout d'un état d'époque initialisé à zéro et d'une méthode `set_epoch(epoch)` validant un entier positif ou nul.
- `__iter__()` transmet maintenant l'époque courante à `_rows`, ce qui conserve un ordre reproductible au sein d'une même époque et renouvelle le mélange à l'époque suivante.
- Le mécanisme reste à un seul worker DataLoader, conformément à la contrainte déjà imposée par le lecteur.

### Tests ajoutés
- Vérifier que deux époques contiennent chacune exactement toutes les lignes, sans doublon ni perte, et ont des ordres différents.
- Vérifier que relire la même époque reproduit exactement le même ordre.
- Vérifier le rejet d'une époque invalide.

### Validation exécutée
- Environnement dédié `.venv-training` utilisé (Python 3.13.18, PyTorch 2.15.0 CPU, PyArrow 26.0.1, Transformers 4.57.6, Accelerate 1.16.0).
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv-training/bin/pytest -q tests/test_training_parquet_data.py tests/test_training_config.py` : **14 tests réussis**.
- Inspection du code réel de Transformers 4.57.6 : `_inner_training_loop` appelle `epoch_dataloader.set_epoch(epoch)` à chaque époque.
- Inspection d'Accelerate 1.16.0 : `DataLoaderShard.set_epoch()` transmet l'époque à `self.dataset.set_epoch(epoch)`. Le mécanisme ajouté à `ParquetStream` est donc effectivement utilisé par le Trainer configuré dans le projet.
- Le premier lancement de pytest sans désactivation de l'auto-chargement des plugins a échoué sur un plugin ROS externe (`launch_testing` dépendant de `osrf_pycommon`), sans rapport avec GitMind. Le lancement isolé avec `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` passe.
- Vérification `git diff --check` effectuée avant commit. Aucun entraînement ni téléchargement de modèle n'a été lancé.


## 2026-11-30 — Étape 3/5 : checkpoints persistants vérifiés

### Constat
- Le Trainer sauvegarde un dossier `checkpoint-N` contenant le modèle, l'optimiseur, le scheduler, l'état Trainer et les états RNG lorsque `save_only_model=False` (valeur par défaut).
- Dans Transformers 4.57.6, le callback `on_save` est déclenché après l'écriture du checkpoint local. C'est le point sûr pour synchroniser la sauvegarde vers Drive.
- Le runner acceptait déjà `--resume-from-checkpoint`, mais ne validait pas l'intégrité d'un checkpoint distant et ne synchronisait rien vers un stockage persistant.

### Implémentation
- Nouveau module `training/checkpointing.py` : copie d'un checkpoint terminé vers un dossier temporaire `.checkpoint-N.uploading`, inventaire SHA-256 et tailles de tous les fichiers, vérification après copie, ajout d'un marqueur `_GITMIND_COMPLETE.json`, puis publication par renommage.
- Conservation des deux derniers checkpoints complets. Le précédent checkpoint valide n'est jamais supprimé avant la validation du nouveau.
- Nouveau callback `PersistentCheckpointCallback`, déclenché par le Trainer après chaque sauvegarde locale.
- Nouveau paramètre CLI `--persistent-checkpoint-dir`. Il est optionnel : sans lui, le comportement existant du runner reste inchangé.
- À la reprise depuis un checkpoint marqué persistant, le runner vérifie le manifeste SHA-256, copie le checkpoint vers le stockage local de travail, revérifie la copie et reprend depuis la copie locale. Un checkpoint persistant altéré est refusé.

### Tests ajoutés
- Publication et intégrité d'un checkpoint complet.
- Refus d'un checkpoint sans `trainer_state.json`.
- Détection d'une modification/troncature après publication.
- Rotation conservant les deux derniers checkpoints valides.
- Déclenchement du callback après sauvegarde Trainer simulée.

### Limites / prudence
- Validation finale avec `.venv-training` : **29 tests ciblés réussis** (checkpointing, flux Parquet, configuration et streaming) ; suite complète : **107 tests réussis**.
- Ruff : tous les fichiers Python modifiés passent les contrôles.
- Un test d'intégration construit un petit T5 réel, entraîne deux étapes, vérifie la sauvegarde complète (poids, optimiseur, scheduler, RNG, état Trainer), puis reprend depuis le checkpoint persistant à l'étape 2 et termine à l'étape 3.
- Tests supplémentaires : refus d'un checkpoint persistant sans marqueur de fin et refus d'un checkpoint dont les poids ont été altérés.
- Aucun checkpoint de modèle réel ni donnée du corpus n'a été copié ou modifié.
- Le test synthétique a ensuite été exécuté dans Colab avec le Google Drive de `habiregue@gmail.com` réellement monté. La cellule a retourné `CompletedProcess(..., returncode=0)` : le script s'est terminé sans exception.
- Le parcours validé dans Colab couvre la publication d'un checkpoint complet sur Drive, les contrôles SHA-256, la restauration vers le disque local, la reprise du Trainer synthétique de l'étape 2 à l'étape 3, puis la publication du checkpoint suivant. Le sous-dossier temporaire de test est nettoyé après réussite.
- La persistance et la reprise synthétique sur le vrai montage Google Drive sont donc validées. Cela ne mesure pas encore le débit sur des checkpoints CodeT5 volumineux ni la capacité disponible pour un run complet.
- Aucun entraînement GitMind réel ou massif n'a été lancé par cette étape. Les gates de gouvernance restent ouvertes.


## 2026-11-30 — Étape 4/5 : test synthétique Colab du cycle checkpoint

### Préparation
- Ajout de `scripts/colab_checkpoint_smoke.py`, un test autonome qui utilise un T5 minuscule initialisé aléatoirement, huit lignes synthétiques et trois étapes d'entraînement au total.
- Le script écrit `checkpoint-1` et `checkpoint-2` dans un sous-dossier de test isolé du Drive monté, contrôle les empreintes SHA-256 et les cinq fichiers nécessaires à la reprise, recopie `checkpoint-2` vers le disque local, vérifie la copie, puis reprend le Trainer à l'étape 2 pour atteindre l'étape 3.
- Le checkpoint final est resynchronisé et vérifié sur le stockage persistant. Les artefacts de test sont supprimés après réussite ; en cas d'échec, ils restent disponibles pour diagnostic.
- Ajout au notebook Colab d'une cellule séparée, manuelle, après la préparation. Elle ne se lance pas automatiquement.

### Validation locale du script de bout en bout
- Exécution réelle avec `.venv-training` et un dossier temporaire local simulant le stockage persistant.
- Résultat : `DRIVE CHECKPOINT ROUND-TRIP: SUCCESS`.
- Vérifications réussies : publication de checkpoint-2, vérification SHA-256, copie de restauration, reprise de l'étape 2 à l'étape 3, publication et vérification de checkpoint-3, nettoyage des artefacts.
- Ruff : contrôles réussis.

### Limite restante
- L'exécution locale a d'abord validé le script sur un dossier temporaire ; le test Colab effectué ensuite a validé le véritable aller-retour sur le Google Drive monté (voir résultat ci-dessous).
- Le notebook Colab a bien exécuté la version du dépôt contenant le script de test. Le commit de documentation qui consigne le résultat est créé localement ; sa publication GitHub est l'opération qui suit.
- Aucun entraînement GitMind ni accès au corpus réel n'ont été effectués par ce test synthétique.


### Résultat réel Colab — 2026-11-30
- Compte Google Drive utilisé : `habiregue@gmail.com`.
- La cellule du notebook a renvoyé `CompletedProcess(..., returncode=0)` pour `scripts/colab_checkpoint_smoke.py`.
- Le cycle synthétique complet sur le montage Drive est validé : publication et empreintes SHA-256, restauration locale, reprise Trainer de l'étape 2 à l'étape 3, publication et vérification du checkpoint final.
- Ce test n'utilise ni le corpus réel ni le checkpoint CodeT5 ; il ne valide pas encore le débit ou l'espace requis par des checkpoints volumineux.
- La gouvernance reste inchangée : aucun entraînement massif ni publication de poids sans clôture des contrôles de provenance/licences, near-duplicates et familles de dépôts.


## 2026-11-30 — Étape 5/5 : protocole d'évaluation défini

### Décisions
- Formalisation d'un jeu de validation déterministe de 1 000 indices, tiré une seule fois et réutilisé à l'identique pour la baseline et les checkpoints candidats.
- Comparaison CodeT5-small original / checkpoint GitMind sur les mêmes exemples et avec une génération déterministe commune (5 beams, top-1, 128 nouveaux tokens maximum).
- Métriques prévues : Exact Match normalisé, Token Precision/Recall/F1, ROUGE-L, SacreBLEU, validation loss et évaluation humaine aveugle.
- Intervalles de confiance prévus par bootstrap apparié ; partition test verrouillée jusqu'à la sélection finale.
- Restriction importante : le schéma Parquet contient actuellement uniquement `input_ids` et `labels` ; aucune analyse par langage ou famille n'est possible sans métadonnées fiables.

### Modifications effectives
- Création de `docs/PROTOCOLE_EVALUATION.md` avec règles de constitution des échantillons, paramètres de génération, définitions des métriques, revue humaine, analyse d'erreurs et conditions préalables.
- Mise à jour de `docs/TRAINING_READINESS.md` et `docs/STRATEGIE_ENTRAINEMENT.md`.
- Aucun script d'évaluation n'a été exécuté ; aucune donnée de validation/test, aucun checkpoint et aucun modèle n'ont été chargés ou modifiés.

### État et suite
- Étapes techniques préparatoires 1/5 à 5/5 documentées ; le protocole est défini mais son implémentation et sa validation synthétique restent à faire.
- Les gates near-duplicates, familles/forks et provenance/licences restent ouvertes. Entraînement massif, évaluation finale sur test et publication des poids toujours non autorisés.


## 2026-11-30 — Pipeline logiciel d'évaluation : première implémentation

### Modifications effectives
- Ajout de `evaluation_sample.py` : contrôle du seul split `validation`, vérification de la liste des shards et du nombre de lignes contre le manifeste, empreinte SHA-256 du manifeste, échantillonnage déterministe sans remise et vérification stricte de l'échantillon figé.
- Ajout de `evaluation/metrics.py` : Exact Match normalisé, Token Precision/Recall/F1 micro et macro, ROUGE-L F1, SacreBLEU avec signature, bootstrap apparié à 95 %.
- Ajout de `scripts/evaluate_model.py` : génération déterministe top-1, validation loss pondérée par le nombre de tokens, comparaison CodeT5 original/checkpoint et export JSON avec références/prédictions par exemple.
- Le script n'accepte pas de choix de split ; seul `validation/` est ouvert. Les références décodées sont comparées entre les deux modèles avant de calculer les deltas appariés.
- Ajout de tests unitaires synthétiques et des instructions d'exécution dans `docs/PROTOCOLE_EVALUATION.md`.

### Validation
- `tests/test_evaluation_metrics.py` et `tests/test_evaluation_sample.py` : 11 tests réussis.
- Ruff check/format et compilation Python en cours de validation finale.
- Aucun modèle réel, aucun checkpoint et aucune donnée du corpus réel n'ont été chargés ; aucun entraînement lancé ; le split test n'a pas été ouvert.

### Limites actuelles
- Le test de bout en bout sur le corpus Drive et les vrais poids n'est pas encore exécuté.
- Le flux de notation humaine aveugle reste à construire ; les prédictions exportées fournissent déjà les données nécessaires à ce travail.
- La génération de l'échantillon de référence doit être exécutée dans Colab sur le dataset Drive afin de produire son manifeste réel et ses empreintes de shards.


## 2026-11-30 — Pipeline logiciel d'évaluation : première implémentation

### Modifications effectives
- Ajout de `evaluation_sample.py` : contrôle du seul split `validation`, vérification de la liste des shards et du nombre de lignes contre le manifeste, empreinte SHA-256 du manifeste, échantillonnage déterministe sans remise et vérification stricte de l'échantillon figé.
- Ajout de `evaluation/metrics.py` : Exact Match normalisé, Token Precision/Recall/F1 micro et macro, ROUGE-L F1, SacreBLEU avec signature, bootstrap apparié à 95 %.
- Ajout de `scripts/evaluate_model.py` : génération déterministe top-1, validation loss pondérée par le nombre de tokens, comparaison CodeT5 original/checkpoint et export JSON avec références/prédictions par exemple.
- Le script n'accepte pas de choix de split ; seul `validation/` est ouvert. Les références décodées sont comparées entre les deux modèles avant de calculer les deltas appariés.
- Ajout de tests unitaires synthétiques et des instructions d'exécution dans `docs/PROTOCOLE_EVALUATION.md`.

### Validation
- `tests/test_evaluation_metrics.py` et `tests/test_evaluation_sample.py` : 11 tests réussis.
- Ruff check/format et compilation Python réussis.
- Aucun modèle réel, aucun checkpoint et aucune donnée du corpus réel n'ont été chargés ; aucun entraînement lancé ; le split test n'a pas été ouvert.

### Limites actuelles
- Le test de bout en bout sur le corpus Drive et les vrais poids n'est pas encore exécuté.
- Le flux de notation humaine aveugle reste à construire ; les prédictions exportées fournissent déjà les données nécessaires à ce travail.
- La génération de l'échantillon de référence doit être exécutée dans Colab sur le dataset Drive afin de produire son manifeste réel et ses empreintes de shards.
- Smoke test CLI supplémentaire : création d'un mini-dataset Parquet artificiel (25 lignes validation et dossier test leurre), génération de 10 indices avec le script réel, vérification tri/unicité et message explicite « no test split accessed » ; succès. Le mini-dataset et l'échantillon temporaire ont été supprimés.
- Le notebook Colab ajoute une cellule dédiée à la création du fichier d'indices directement dans `MyDrive/GitMind/evaluation/` ; la dépendance SacreBLEU est ajoutée à l'environnement Colab et à l'extra `experiment`.
- Le même tokenizer CodeT5 épinglé est désormais partagé entre baseline et checkpoint candidat pour garantir un décodage de référence strictement identique.


### Contrôle d'intégrité de l'échantillon figé
- Ajout de l'option CLI `--verify-sample`, sans chargement de modèle, qui revérifie le manifeste, les shards validation, le compte d'exemples, les indices triés/uniques/en bornes et affiche un résumé d'intégrité.
- Ajout d'une cellule de vérification après la cellule de création dans le notebook Colab.
- Cette vérification ne parcourt pas le contenu de `test` ; elle n'utilise que `validation/` et le hash du manifeste.


### Préparation de la comparaison des modèles
- Ajout au notebook d'une cellule de diagnostic en lecture seule des checkpoints pilotes sur Drive (`smoke-test`, `pilot-100-steps`, `pilot-500-steps`, répertoire full-run) et du cache CodeT5 local.
- La cellule détecte uniquement les dossiers Hugging Face avec configuration et poids, estime la taille et l'espace libre Colab ; elle ne charge rien et ne lance aucune génération.
- Décision opérationnelle : vérifier la disponibilité du checkpoint pilote et commencer par un smoke d'inférence restreint, car le runtime actuel est CPU-only ; ne pas lancer immédiatement 1 000 générations avec beam search.


### Comparaison rapide du pilote
- Remplacement de la cellule de diagnostic seule par une cellule actionnable qui détecte automatiquement le checkpoint Hugging Face chargeable dans `pilot-500-steps`, en privilégiant le `global_step` le plus élevé.
- Comparaison CodeT5 original / candidat sur trois indices fixes de validation, batch 1, 5 beams, rapport JSON sur Drive. Aucun entraînement, aucun accès à `test`.
- Résultat n=3 destiné au smoke test technique uniquement, pas à une conclusion sur la qualité du modèle.


### Correction de sélection pour les évaluations partielles
- Le premier smoke n=3 avait utilisé les trois premiers indices triés. Il valide uniquement la tuyauterie d'inférence ; il n'est pas représentatif et ne doit pas servir d'indicateur de performance.
- Correction de `--max-examples` : tirer désormais un sous-échantillon aléatoire reproductible dans les 1 000 indices figés, puis trier les indices retenus. Le rapport conserve les indices effectivement évalués et la graine.
- La cellule Colab est réglée sur 50 exemples et écrit `comparison_pilot500_50.json`.


### Résultat du smoke d'inférence n=3 — 2026-11-30
- Baseline CodeT5-small : validation loss 10,7526 ; Exact Match 0 ; Token F1 micro 0,0119 ; ROUGE-L 0 ; SacreBLEU 0.
- Pilote indiqué par le chemin `pilot-500-steps` : validation loss 5,5777 ; Exact Match 0 ; Token F1 micro 0,0816 ; ROUGE-L 0,0267 ; SacreBLEU 1,9613.
- Bootstrap apparié n=3 : delta Token F1 0,0385 avec IC95 % [-0,0274 ; 0,1429] ; delta ROUGE-L 0,0267 avec IC95 % [0 ; 0,08] ; Exact Match inchangé. Les intervalles sont très instables avec trois exemples.
- Les trois sorties candidates restent peu pertinentes (fichiers/termes isolés, messages génériques ou sans rapport apparent). Le résultat est un signal exploratoire, pas une validation de qualité.
- La cellule a affiché `global_step=-1` : le dossier pilote détecté ne fournit pas de métadonnée Trainer exploitable à l'endroit inspecté. Le chemin `pilot-500-steps` est connu, mais le numéro d'étape n'est pas confirmé par un état Trainer.
- Décision : ne pas lancer l'évaluation complète avant d'avoir amélioré la représentativité du smoke. La limite `--max-examples` sélectionne désormais un sous-échantillon aléatoire reproductible plutôt que le préfixe des indices triés. Prochain contrôle : n=50, toujours sur validation seulement.


## 2026-11-30 — Expérience de supervision au niveau commit

### Constat motivant
- La revue qualitative du pilote n=50 montrait fréquemment des entrées partielles (plusieurs chunks par commit) associées au message global du commit.
- Cette stratégie peut inciter le modèle à exploiter le chemin du fichier plutôt que le sens global des changements. C'est une hypothèse à mesurer, pas une cause démontrée.

### Modifications effectives
- Ajout de pack_commit_record : sérialise tous les fichiers conservés d'un commit dans une seule entrée, avec un budget strict de tokens.
- Ajout de la stratégie expérimentale commit_level_fit_only dans le constructeur de dataset : un commit tient dans le budget → un seul exemple avec son diff multi-fichier complet ; sinon → rejet explicite commit_exceeds_source_token_budget, sans troncature ni label attribué à un diff partiel.
- La stratégie historique per_file_token_windows reste la valeur par défaut. Le choix de stratégie est intégré à l'empreinte du dataset pour empêcher de mélanger des shards construits avec des politiques différentes.
- Ajout de tests pour la conservation de tous les fichiers, le respect du budget, le rejet des commits trop longs et l'intégration au constructeur.

### Validation locale
- Suite complète : 123 tests réussis.
- Ruff check et format vérifiés.
- Aucun entraînement lancé, aucun checkpoint modifié et aucune donnée du split test consultée.
- Le fichier local non suivi scripts/analyze_pilot_qualitative.py a été conservé sans modification.

### Limite et prochaine expérience
- Cette implémentation ne prouve pas encore que la stratégie améliore la génération : elle rend possible une comparaison propre.
- Il faut mesurer, sur un même échantillon source et avec le tokenizer CodeT5 épinglé, la proportion de commits qui tiennent entièrement dans 512 tokens, la couverture de commits et le nombre d'exemples conservés.
- Si la couverture est trop faible, ne pas remplacer le pipeline global : comparer les modèles sur le sous-ensemble commun et envisager ensuite une représentation hiérarchique pour les commits longs.


### Audit de couverture commit-level sur le corpus réparé — 2026-11-30
- Ajout de `scripts/audit_commit_level_fit.py`, un audit rapide en lecture seule qui agrège les chunks par commit et section de fichier sans charger les poids du modèle.
- Parcours complet des 291 shards train et 58 shards validation ; le split test n'a pas été ouvert. Les nombres de lignes lus correspondent aux manifestes : 29 068 229 train et 5 718 143 validation.
- Train : 7 334 986 commits ; 2 809 037 fits certains (38,30 %), 2 768 617 rejets certains car au moins un fichier nécessite plusieurs fenêtres (37,75 %), et 1 757 332 cas multi-fichiers ambigus (23,95 %). Borne de couverture : 38,30–62,25 %.
- Validation : 1 488 143 commits ; 596 269 fits certains (40,07 %), 539 563 rejets certains (36,26 %), et 352 311 cas ambigus (23,68 %). Borne : 40,07–63,74 %. 1 390 commits présentent une divergence entre chunks observés et `chunk_count` déclaré ; ils ne sont pas considérés comme des fits certains.
- Rapport JSON : `reports/commit_level_fit_audit_20261130.json`. Analyse et décision : `docs/COMMIT_LEVEL_FIT_AUDIT.md`.
- Décision : ne pas remplacer le pipeline historique. La stratégie commit-level peut former un sous-corpus propre, mais la couverture garantie est trop faible pour devenir le seul mode de préparation. La comparaison de qualité des modèles et la reconstruction échantillonnée des cas ambigus restent ouvertes.
- Validation de l'outil : test synthétique dédié réussi ; Ruff check/format réussis. Aucun entraînement, aucun checkpoint modifié, aucune donnée test consultée.

### Outil d'audit qualitatif du pilote n=50 — 2026-11-30
- Ajout de `scripts/analyze_pilot_qualitative.py` : sélection stratifiée des cas d'amélioration, de stabilité et de régression, puis décodage des `input_ids` exacts du Parquet validation pour afficher le contexte réellement donné au modèle.
- Le script vérifie l'identité du rapport et de l'échantillon figé, l'ordre des indices, le manifeste et l'inventaire des shards ; il refuse toute partition autre que validation et n'ouvre jamais `test`.
- Il écrit un rapport JSON et Markdown contenant l'entrée du modèle, la référence et les deux prédictions. Cela permet de distinguer l'effet du contexte partiel d'un simple problème de génération.
- Validation locale : Ruff et compilation Python réussis ; suite complète : 124 tests réussis (2 avertissements Transformers déjà connus). Le nouveau script a été contrôlé statiquement mais ne possède pas encore de test unitaire dédié.
- Aucun entraînement ni chargement de checkpoint effectué.


### Analyse qualitative effective du pilote 50 — 2026-11-30
- Exécution réussie de scripts/analyze_pilot_qualitative.py sur le rapport comparison_pilot500_50.json, l'échantillon figé et le corpus F4 local.
- 20 exemples relus, 5 par strate ; 20/20 références décodées identiques aux références du rapport. Validation uniquement ; aucun accès au split test.
- Métriques n=50 : Token F1 micro 0,0357 → 0,0921 ; macro 0,0379 → 0,1061 ; ROUGE-L macro 0,0306 → 0,0979 ; 25 améliorations, 16 égalités, 9 régressions ; Exact Match 0/50 pour les deux modèles.
- Constat qualitatif : plusieurs sorties restent centrées sur le nom du fichier, répétitives, trop vagues ou sémantiquement injustifiées, y compris parmi les meilleurs deltas automatiques.
- Vérification du code : chunk_commit_record applique le message global du commit à chaque fenêtre de fichier ; dataset_builder.py réutilise les mêmes target_ids pour chaque chunk. Cette supervision faible peut expliquer une partie des prédictions fondées sur le chemin du fichier.
- Décision : conserver les deux stratégies, ne pas entraîner maintenant. Préparer une comparaison appariée sur les commits complets tenant dans 512 tokens, après levée des contrôles de provenance/licence et de déduplication. Les commits longs nécessitent une stratégie d'agrégation distincte.
- Artefacts : artifacts/evaluation/pilot500_qualitative_20.json et docs/ANALYSE_QUALITATIVE_PILOT_500.md.

### Préparation appariée des stratégies de supervision — 2026-11-30
- Ajout de scripts/prepare_supervision_comparison.py : reconstruction des commits depuis les fenêtres tokenisées F4 existantes, vérification des chunks, de l'overlap 32 et des aller-retours tokenizer ; aucun accès au split test ni modification du corpus.
- Échantillonnage à graine fixe de 6 shards espacés × 50 commits par split : 300/300 commits train et 300/300 validation reconstruits sans erreur.
- Commit-level <=512 tokens : 141/300 train (47,00 %, IC Wilson 95 % [41,43 %, 52,65 %]) et 146/300 validation (48,67 %, IC [43,06 %, 54,30 %]). 287 paires prêtes, aucune collision d'identifiant commit entre les deux échantillons.
- Le manifeste conserve les IDs historiques par fenêtre et l'ID de l'entrée commit-level pour chaque commit admissible : artifacts/evaluation/supervision_comparison_sample.json.
- Tests ciblés : 2 passés ; Ruff check et format check passés.
- Limite : échantillon de 6 shards par split, non exhaustif ; les taux servent à calibrer un pilote.
- Gouvernance : aucun entraînement lancé. training_authorized reste false et license_review_status pending dans l'audit du corpus.
- Documentation : docs/COMPARAISON_STRATEGIES_SUPERVISION.md.

### Évaluateur apparié du checkpoint pilote — 2026-11-30
- Ajout de scripts/evaluate_supervision_strategies.py : inférence uniquement avec le même checkpoint pour les deux modes (une fenêtre historique choisie de façon déterministe par commit vs entrée complète).
- L'évaluateur vérifie les 146 commits validation, l'absence d'accès au split test, la correspondance tokenizer/cibles, et résout automatiquement le checkpoint Hugging Face complet dans le dossier Drive.
- Paramètres alignés : batch 1, beam search 5, max 128 nouveaux tokens, génération déterministe ; métriques lexicales et bootstrap apparié 10 000 répétitions.
- Ajout de deux tests de déterminisme/alignement et d'une cellule dédiée dans notebooks/03_gitmind_codet5_colab.ipynb. Le résultat sera conservé dans GitMind/evaluation/supervision_strategies_pilot500_146.json.
- Ruff check/format et tests ciblés : 4 réussis.
- L'inférence n'a pas été exécutée depuis le PC : le checkpoint reste sur Google Drive, non monté localement. Aucun checkpoint ni dataset n'a été copié ou modifié. La cellule Colab est prête ; aucun entraînement n'est lancé.


### Résultats Colab — évaluation appariée historique vs commit complet — 2026-11-30
- Résultat fourni depuis Colab : 146 commits de validation appariés, mêmes commit IDs, même checkpoint `pilot-500-steps`, tokenizer CodeT5-small épinglé ; génération batch 1, 5 beams, 128 tokens, déterministe.
- Runtime : Python 3.13.18, PyTorch 2.14.1+cpu, Transformers 4.57.6. Évaluation réalisée sur CPU faute de quota GPU ; les deux conditions ont néanmoins utilisé le même runtime et les mêmes paramètres.
- Historique : Token F1 micro 0,075716 ; macro 0,090470 ; ROUGE-L macro 0,077644 ; SacreBLEU 0,686288 ; loss 4,184775 ; exact match 0.
- Commit complet : Token F1 micro 0,074537 ; macro 0,090822 ; ROUGE-L macro 0,080576 ; SacreBLEU 0,723474 ; loss 4,095004 ; exact match 0.
- Bootstrap apparié (10 000, seed 20261130), delta commit-level moins historique : Token F1 macro +0,000352, IC 95 % [−0,009932 ; +0,011435] ; ROUGE-L macro +0,002932, IC [−0,008306 ; +0,015862]. Les deux IC incluent zéro. Le champ bootstrap `token_f1` est le F1 moyen par exemple, pas le F1 micro.
- Longueur moyenne d'entrée : 212,08 tokens historique vs 261,00 commit complet (+23,1 %). SacreBLEU et loss n'ont pas d'IC bootstrap dans ce rapport ; leurs différences sont descriptives.
- Garde-fous confirmés par le résultat : `test_split_read=false`, `training_performed=false`. Aucun entraînement ni modification de checkpoint.
- Décision : pas de preuve que le contexte complet soit supérieur à poids fixes ; conserver l'historique comme référence, garder commit-level comme candidate expérimentale. Les scores absolus restent faibles et exact match est nul dans les deux conditions.
- Rapport : `docs/RESULTATS_EVALUATION_APPARIEE.md`. JSON détaillé sur Drive : `GitMind/evaluation/supervision_strategies_pilot500_146.json` (SHA du manifeste utilisé : `ee5e419f001c724a827c5a5ccd5effa3238f2f6c15b06a5cca7f408b1e1ac219`).
- Suite : analyse qualitative appariée des 146 paires, stratifiée par nombre de fichiers et de fenêtres ; le résumé reçu ne contient pas les prédictions individuelles, donc aucune analyse qualitative par exemple n'est prétendue.
- Les gates de gouvernance restent ouvertes : aucun nouvel entraînement n'est autorisé à ce stade.


### Analyse des prédictions appariées depuis Téléchargements — 2026-11-30
- Fichier retrouvé sur le PC : ~/Téléchargements/supervision_strategies_pilot500_146.json (172 463 octets, 4 324 lignes). SHA-256 : 756683707989ee2d1f3c5bb3787920234ea2f066592bd8f7a05a06874b3b39e3.
- Contrôles : 146 enregistrements, 146 commit IDs uniques, split validation, test_split_read=false, training_performed=false.
- Répartition : 110 commits à 1 fichier, 30 à 2, 5 à 3, 1 à 4.
- Les 110 prédictions des commits à un fichier sont identiques entre les deux modes ; les longueurs de l'entrée historique et de l'entrée commit complète sont également égales dans les 110 cas. Le contraste effectif multi-fichiers concerne 36 exemples, dont 33 sorties différentes.
- Sur les 36 multi-fichiers : Token F1 gagne/égalité/perd sur 10/16/10 exemples, delta moyen +0,00143, IC bootstrap 95 % [−0,04001 ; +0,04613] ; ROUGE-L 9/19/8, delta moyen +0,01189, IC [−0,03330 ; +0,06501]. Les deux IC incluent zéro.
- Détail par nombre de fichiers : groupe 2 fichiers n=30, delta F1 −0,00634 et delta ROUGE-L +0,00919 ; 3 fichiers n=5, résultats instables ; 4 fichiers n=1, non généralisable.
- Cas favorable illustratif : référence "Creating new version 0.20.2", la sortie commit complet "Update version to 0.20.2" améliore fortement le recouvrement lexical. Cas défavorable : référence "chore(ses): v0.10.3", la sortie historique "Update version to 0.10.3" est plus fidèle que la sortie commit complet "Update latest version in SES.md".
- Le résultat confirme que le contexte complet n'améliore pas systématiquement les messages. Les sorties peuvent rester génériques, erronées ou répétitives ; une revue humaine reste nécessaire.
- Précaution de reproductibilité : le JSON indique que le manifeste utilisé avait le SHA-256 ee5e419f001c724a827c5a5ccd5effa3238f2f6c15b06a5cca7f408b1e1ac219. La copie locale de artifacts/evaluation/supervision_comparison_sample.json a le SHA-256 2e77c58620c1f54351f26b91cbb44202c3fe388ad90800f36b9a5b4ae0e0845a ; elle n'est donc pas la copie correspondante. Le rapport d'analyse s'appuie directement sur les prédictions du JSON téléchargé et signale ce point.
- Rapport : docs/ANALYSE_QUALITATIVE_APPARIEE_146.md. Le fichier original dans Téléchargements est préservé.
- Décision : conserver la fenêtre historique comme référence, ne pas entraîner, organiser une revue humaine des 36 cas multi-fichiers et récupérer le manifeste exact avant toute reproduction.


### Préparation revue humaine aveugle des 36 commits multi-fichiers — 2026-11-30
- Créé `artifacts/evaluation/paired_human_review_36_blind.csv` : 36 cas, prédictions A/B présentées dans un ordre pseudo-aléatoire reproductible (seed 20261130), colonnes de notation vides pour fidélité, pertinence, spécificité, factualité, répétition et préférence.
- Créé localement `artifacts/evaluation/paired_human_review_36_key.csv` pour associer A/B aux conditions ; la clé reste locale et n'est pas ajoutée au dépôt afin de préserver l'aveugle.
- Blocage méthodologique identifié : le JSON de prédictions ne contient pas les diffs texte. Les shards F4 validation sont présents (58 Parquet), et le manifeste local contient les 146 IDs et les mêmes longueurs d'entrées, mais son SHA diffère de celui annoncé par Colab. L'environnement local n'a pas PyArrow/Transformers ; tentative `uv` hors-ligne impossible faute de paquets en cache. Aucune dépendance système installée, aucun fichier source modifié.
- Décision : ne pas prétendre faire une évaluation de fidélité/factualité sans diff réel. Prochaine action : restaurer les dépendances d'expérimentation dans un environnement isolé avec accès au registre, reconstruire les 36 diffs depuis les shards validation seulement, vérifier les IDs/longueurs et joindre les diffs au formulaire avant notation.

### Reconstruction des diffs et pré-évaluation qualitative des 36 cas — 2026-11-30
- Dépendances installées dans un environnement temporaire `/tmp/gitmind-review-env` (PyArrow 26.0.1, Transformers 4.57.6, Tokenizers 0.22.2, SentencePiece 0.2.3). Aucune dépendance système ou projet modifiée.
- Tokenizer chargé à la révision exacte `b1ee9570c289f21b5922b9c768a1ce12957bf968`.
- Lecture limitée aux six shards validation échantillonnés : `part-00000`, `part-00011`, `part-00023`, `part-00034`, `part-00046`, `part-00057`.
- Reconstruction de 146/146 commits. Les commit-level input_ids reconstruits correspondent exactement au manifeste local ; les fenêtres historiques sélectionnées correspondent aussi au manifeste local. IDs, références, compteurs et longueurs concordent avec le JSON Colab. Le SHA-256 du manifeste local diffère toujours du SHA annoncé par Colab : identité binaire exacte non prouvée.
- Créé dans Téléchargements un pack local de 36 diffs complets (`REVUE_GITMIND_36_DIFFS_LOCAUX.md`) et un pack aveugle A/B (`REVUE_GITMIND_36_DIFFS_AVEUGLE.md`). Les diffs bruts ne sont pas publiés dans le dépôt.
- Pré-notation assistée (non indépendante) sur cinq critères 1–5 : moyenne historique 2,78/5 contre commit-level 2,59/5 ; préférence composite par cas : historique 14, égalité 10, commit-level 12. Les deux sorties restent souvent faibles et répétitives.
- Rapport : `docs/REVUE_ASSISTEE_36_DIFFS.md`; détail par cas : `artifacts/evaluation/paired_assistant_review_36.csv`.
- Décision provisoire : garder l'historique comme baseline ; ne pas entraîner ; faire remplir le pack aveugle par un évaluateur humain indépendant avant toute décision de supervision.


## 2026-12-01 — Audit qualité supervision et contexte

- Audit tokenisé déterministe sur les 291 shards train et 58 shards validation F4 réparés : 27 936 / 5 568 exemples échantillonnés. Environ 90 % des lignes échantillonnées appartiennent à un commit multi-chunk (proportion de lignes, non de commits).
- Audit des diffs bruts disponibles : 384 commits train (2/61 shards en cache) et 1 536 validation (8/12 shards). Environ 52–53 % des commits sont multi-fichiers ; 58,6 % / 57,6 % produisent plusieurs chunks avec la stratégie actuelle.
- Seulement 51,8 % des commits train échantillonnés et 47,2 % validation tiennent intégralement dans 512 tokens. À 2 048 tokens, la couverture observée passe à 86,7 % / 82,5 %, mais CodeT5-small ne prend pas directement ce contexte sans adaptation de son encodage positionnel.
- Les cibles vides sont absentes de l'échantillon ; les messages de moins de trois mots représentent 3,39 % / 2,60 %. Cela n'établit pas encore leur qualité sémantique.
- Conclusion : le problème prioritaire est la supervision globale répétée sur des chunks partiels, combinée à une limite de contexte de 512 tokens. Aucun entraînement ni modification du corpus n'a été effectué.
- Limites : cache de diffs bruts incomplet ; échantillonnage partiel. Le script générique d'audit tokenisé a aussi lu un petit échantillon structurel du test en lecture seule ; aucun score de modèle ni prédiction test n'a été calculé ou utilisé pour la sélection.
- Rapport : `docs/AUDIT_QUALITE_SUPERVISION_20261201.md`.


### 2026-12-01 — Mesure de l'ancrage lexical des messages sur les chunks

- Ajout de `scripts/audit_chunk_target_alignment.py`, audit reproductible en lecture seule des splits train et validation ; échantillonnage des premiers lots des row groups premier/milieu/dernier de chaque shard (32 lignes par row group).
- Résultat train : 27 936 lignes, dont 25 369 multi-chunks et 2 567 single-chunk. Couverture lexicale moyenne des termes cibles : 22,85 % pour les lignes multi-chunks contre 33,53 % pour single-chunk.
- Résultat validation : 5 568 lignes, dont 5 017 multi-chunks et 551 single-chunk. Couverture lexicale moyenne : 24,38 % contre 40,39 %.
- Plus de 80 % des lignes multi-chunks ont une couverture lexicale inférieure à 50 % (82,9 % train ; 80,2 % validation).
- Interprétation : signal supplémentaire compatible avec une supervision globale trop large pour un chunk isolé. Ce score lexical ne prouve pas une erreur sémantique ; il ne détecte pas synonymes ni intentions implicites et les observations sont des lignes, pas des commits uniques.
- Rapport agrégé : `reports/chunk_target_alignment_20261201.json`. Aucun code source de CommitChronicle ni message cible n'est écrit dans le rapport.
- Le split test n'a pas été lu ; aucun entraînement, téléchargement, changement de corpus ou chargement de checkpoint n'a été effectué.
- Suite : concevoir une comparaison au niveau commit entre supervision par chunk, commit-level pour les entrées qui tiennent dans 512 tokens et agrégation multi-chunks, avec budget d'entraînement comparable.


### 2026-12-01 — Prototype T5 multi-chunks au niveau commit et recherche GitHub

- Ajout du prototype `ChunkedT5ForConditionalGeneration` : encodage séparé de chaque chunk, concaténation des représentations cachées, masque global, une cible par commit ; ajout de `generate_from_chunks`.
- Ajout de `collate_commit_chunks` pour les lots de commits ayant un nombre variable de chunks.
- 4 tests ciblés réussis avec Transformers 4.57.6 / PyTorch 2.15 CPU : padding, loss commit-level, gradients encodeur/décodeur, génération et compatibilité 2D.
- Vérification exploratoire du modèle T5 de taille CodeT5-small initialisé aléatoirement : forward accepté à 512 et 1 024 tokens. Cela ne valide pas la qualité du checkpoint pré-entraîné à 1 024 tokens ; tokenizer/config restent annoncés à 512.
- Recherche GitHub effectuée et diffs récupérés pour Flask (IPv6 session), pytest (assertions dans les corps de classes), Django (cache de codes de langue / memory exhaustion) et Pydantic (complexité de to_snake). Voir `docs/STRATEGIE_SUPERVISION_HIERARCHIQUE_GITHUB.md`.
- Le classement GitHub « best match » n'est pas un score de qualité ; les licences, PR et statuts CI restent à vérifier avant ingestion.
- Le modèle n'est pas encore connecté au runner ; le dataset groupé n'est pas construit. Aucun entraînement, téléchargement de corpus ou modification des shards n'a été effectué.

### Correctif du regroupement commit-level et surveillance — 2026-12-01

- Diagnostic de la première exécution : le `GROUP BY` du train a accumulé environ 72 GiB de fichiers temporaires DuckDB après plus de 4 h 28, sans Parquet final écrit ; il ne restait qu'environ 1,2 GiB de mémoire disponible. Le processus a été arrêté avant saturation.
- Les fichiers temporaires DuckDB orphelins (72 GiB) et le Parquet de sortie vide (0 octet) ont été supprimés après vérification de l'arrêt du PID 785860. Les shards sources réparés n'ont pas été modifiés ; le split test n'a pas été consulté.
- Optimisation de `scripts/build_commit_level_dataset.py` : les champs de chaque chunk sont désormais regroupés dans une seule liste de STRUCT triée une seule fois par `chunk_index, source_row_index, example_id`, puis les colonnes parallèles sont reconstruites avec `list_transform`. Cela remplace les nombreux agrégats `list(... ORDER BY ...)` qui répétaient le même tri externe.
- Ajout du suivi natif `DuckDB query_progress()` : pourcentage échantillonné toutes les 5 secondes dans le terminal et état atomique dans `.progress.json`. Une requête synthétique de 30 millions de lignes a renvoyé des valeurs intermédiaires de 2,5 % à 96,2 %, puis 100 %.
- Ajout de `tests/test_build_commit_level_dataset.py` : ordre des chunks, cible commune, variantes de cible, chunks manquants et conservation des lignes contrôlés sur Parquet synthétique.
- Validation locale : 12 tests réussis en 25,07 s (`test_build_commit_level_dataset.py`, `test_hierarchical_t5.py`, `test_data_chunking.py`) ; compilation Python et `git diff --check` réussis.
- Test synthétique du constructeur : 7 lignes sources regroupées en 4 commits, conservation exacte 7/7 ; 3 commits complets, 1 incomplet, 2 trainables, 1 variante de cible signalée.
- Une surveillance en lecture seule a été créée dans `scripts/monitor_commit_level_build.sh` avec journal `monitor_train.log`. La première tentative complète n'a pas été conservée ; aucun entraînement n'a été lancé.
- Prochaine étape : exécuter un préflight sur un échantillon représentatif du split train uniquement, mesurer durée et pic temporaire, puis seulement décider du nouveau traitement complet train/validation. Les contrôles de licences restent un verrou avant entraînement.

### Préflight partitionné du constructeur commit-level — 2026-12-01

- Le premier correctif (une seule liste STRUCT ordonnée sans partitionnement) a encore échoué sur le préflight de 968 229 lignes à cause de la mémoire d'agrégation non spillable (limite de 2 GiB). Il n'a pas été lancé sur le corpus complet.
- Nouvelle conception validée : une première passe répartit chaque ligne dans 64 buckets déterministes via `hash(commit_id) % 64`, puis un `GROUP BY commit_id` est exécuté séparément pour chaque bucket. Chaque commit reste intégralement dans un seul bucket.
- Préflight train-only sur 10 shards espacés (968 229 lignes) : 64 fichiers de partition, 64 sorties Parquet, durée totale 192 s, pic temporaire échantillonné 312 291 041 octets (~298 MiB), RSS processus maximal échantillonné 2 193 412 096 octets (~2,04 GiB).
- Conservation vérifiée : 968 229 lignes sources = 968 229 lignes regroupées ; 231 217 commits, dont 231 204 complets/trainables et 13 incomplets ; aucune variante de cible ni incohérence de métadonnées sur cet échantillon.
- Bucket de stress vérifié indépendamment : 480 791 lignes regroupées en 115 082 commits en 66 s avec la limite de 2 GiB, sans OOM.
- Sortie corrigée pour exposer `input_ids` sous forme imbriquée `[chunks][tokens]`, avec une cible `labels` par commit. Le lecteur `ParquetMapDataset` peut lire cette forme ; le test synthétique vérifie désormais cette compatibilité. Tests ciblés finaux : 12 réussis ; compilation Python et `git diff --check` réussis.
- Rapport préflight : `reports/commit_level_partition_preflight_20261201.json`.
- Verrou restant avant entraînement : le lecteur hiérarchique doit exclure les lignes `is_trainable=false` (13/231 217 dans l'échantillon). Aucun build complet train/validation n'a été lancé ; aucune donnée test consultée et aucun entraînement effectué.

### Lecteur commit-level et branchement runner hiérarchique — 2026-12-01

- Ajout de `inspect_commit_level_shards` : compte les lignes `is_trainable=true` par row group sans charger tous les exemples en RAM.
- Ajout de `CommitLevelParquetMapDataset` pour la validation et de `CommitLevelParquetStream` pour le train ; les commits incomplets, cibles contradictoires ou métadonnées incohérentes sont exclus explicitement.
- Branchement du mode `model_mode=hierarchical` dans `training/runner.py` : modèle `ChunkedT5ForConditionalGeneration`, données commit-level et `collate_commit_chunks`. Le mode `standard` demeure le défaut et garde le chemin CodeT5 existant.
- Ajout du profil `configs/training.hierarchical.cloud.yaml` ; aucun entraînement n'est lancé par la présence de ce profil.
- Test synthétique du flux complet : filtre `is_trainable`, lit les chunks imbriqués, produit un batch 3D `[batch, chunks, tokens]` et conserve une cible par commit.
- Validation ciblée finale : 28 tests réussis (`test_build_commit_level_dataset`, `test_hierarchical_t5`, `test_data_chunking`, `test_training_parquet_data`, `test_training_config`) ; compilation Python et `git diff --check` réussis.
- Aucune reconstruction complète train/validation et aucun entraînement effectués. Le contrôle licences/provenance reste bloquant pour l'entraînement. Le budget mémoire par batch de commits longs reste à calibrer avant une exécution GPU réelle.

### Construction complète du dataset hiérarchique — 2026-12-01

- Build train terminé : 29 068 229 lignes sources conservées exactement, 7 334 986 commits regroupés ; les 7 334 986 sont complets et trainables, aucune variante de cible ni incohérence de métadonnées.
- Build validation terminé : 5 718 143 lignes sources conservées exactement, 1 488 143 commits regroupés ; 1 486 753 complets/trainables et 1 390 incomplets/non trainables, sans variante de cible ni incohérence de métadonnées.
- 64 fichiers Parquet finaux créés par split ; environ 9,7 GiB pour train et 1,9 GiB pour validation. Total : 128 fichiers, 12 396 825 267 octets.
- Conservation globale : 34 786 372 lignes sources = 34 786 372 lignes regroupées. Total 8 823 129 commits, dont 8 821 739 trainables et 1 390 exclus par le lecteur hiérarchique.
- Le premier passage validation s'est arrêté après train à cause d'une tentative de changer `temp_directory` sur une connexion DuckDB déjà utilisée. Correction : une connexion indépendante par split, reprise des 64 partitions validation existantes après un contrôle exact de leurs 5 718 143 lignes, puis regroupement final réussi sans relire/partitionner de nouveau le split.
- Lecteur réel vérifié : `CommitLevelParquetMapDataset` compte 7 334 986 lignes train et 1 486 753 validation. Échantillons réels : jusqu'à 20 chunks par commit train et 16 validation, chaque chunk observé à 512 tokens maximum dans ces échantillons. Le collateur hiérarchique a produit une forme `[2, 7, 512]` avec labels `[2, 14]` ; 8 exemples lus en streaming validation.
- Tests ciblés finaux : 30 réussis (`test_build_commit_level_dataset`, modèle hiérarchique, chunking, readers Parquet, config runner). Compilation Python, syntaxe shell du monitor et `git diff --check` réussis. Ruff n'a pas été exécuté car absent de l'environnement.
- Rapport détaillé : `reports/commit_level_full_build_20261201.json`. Manifeste final dans le dataset : `commit_chronicle_f4_commit_level/manifest.json`.
- Split test non lu ; aucun entraînement lancé. Le manifeste conserve `training_authorized=false` : revue licences/provenance toujours requise avant tout fine-tuning.
