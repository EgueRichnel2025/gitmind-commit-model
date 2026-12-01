# Pourquoi GitMind passe d'une supervision par chunk à une supervision par commit

> Note de conception — 1er décembre 2026  
> Objectif : expliquer l'évolution de la préparation des données et de l'architecture de GitMind. Ce document sert aussi de base à un futur article ou post de présentation du projet.

## En bref

GitMind doit produire **un message qui résume l'ensemble des changements d'un commit**. Pourtant, notre première préparation des données découpait les changements en petits morceaux (*chunks*) et associait le message global du commit à chacun de ces morceaux.

Ce choix avait une raison technique : le modèle de départ, CodeT5-small, travaille avec une longueur de contexte configurée à 512 tokens. Un commit peut dépasser cette limite.

Le découpage était donc nécessaire, mais la manière de superviser les morceaux posait une question : **un morceau isolé contient-il assez d'informations pour apprendre à décrire tout le commit ?**

Les audits ont fait apparaître un signal de faiblesse, particulièrement pour les commits répartis sur plusieurs chunks. Nous faisons donc évoluer la représentation des données : conserver les chunks, mais les regrouper par commit pour que le modèle reçoive les différentes parties d'un même changement et produise une seule cible globale.

Il ne s'agit pas d'abandonner CodeT5 ni de jeter l'ancien dataset. Il s'agit de changer le niveau auquel le modèle reçoit la supervision.

---

## 1. Le problème que GitMind cherche à résoudre

Lorsqu'un développeur réalise un commit, il peut modifier plusieurs fichiers et effectuer plusieurs changements liés entre eux.

Par exemple, un même commit peut :
- ajouter une fonction d'authentification ;
- gérer les erreurs de connexion ;
- mettre à jour la configuration des sessions ;
- ajouter des tests.

Le message de commit doit résumer l'intention de l'ensemble :

```text
feat(auth): add user authentication and tests
```

L'entrée du modèle doit donc lui permettre de comprendre les modifications pertinentes dans leur ensemble, et pas seulement une ligne ou un fichier isolé.

## 2. Pourquoi avons-nous commencé par découper les commits ?

Notre premier modèle de référence est CodeT5-small. Dans la configuration utilisée pour la préparation du corpus, le budget de contexte est de **512 tokens**.

Un token n'est pas nécessairement un mot : le tokenizer découpe le code et le texte en unités qui peuvent être plus petites ou plus grandes qu'un mot.

Imaginons un commit composé de trois fichiers :

```text
Commit A
├── fichier.py       : 900 tokens
├── database.py      : 700 tokens
└── tests.py         : 600 tokens
                         ─────────
                   Total : 2 200 tokens
```

Présenter ces 2 200 tokens d'un seul coup dépasse le budget de 512 tokens. Nous avons donc découpé les modifications en fenêtres plus petites :

```text
Commit A
├── Chunk 0 : au plus 512 tokens
├── Chunk 1 : au plus 512 tokens
├── Chunk 2 : au plus 512 tokens
├── Chunk 3 : ...
└── Chunk N : ...
```

La préparation historique utilise des fenêtres de tokens avec un chevauchement de 32 tokens entre fenêtres successives d'une même section, afin de limiter la perte de contexte à la frontière des morceaux.

Cette première méthode avait plusieurs avantages :
- elle respectait le budget de contexte de CodeT5-small ;
- elle permettait de traiter des commits trop longs pour une entrée unique ;
- elle réutilisait le pipeline et les exemples tokenisés déjà disponibles ;
- elle permettait d'entraîner un modèle T5 classique sur des fenêtres individuelles.

**Le découpage n'était donc pas une erreur en soi.** C'était une réponse raisonnable à une contrainte de longueur.

## 3. Où se trouvait la faiblesse de la première méthode ?

La difficulté venait de l'association entre chaque chunk et sa cible.

Dans notre préparation historique, le message global du commit était répété sur les différentes fenêtres de ce commit.

Exemple :

```text
Commit A
├── Chunk 0 : ajout de authenticate()
├── Chunk 1 : gestion des erreurs d'authentification
├── Chunk 2 : configuration des sessions
└── Chunk 3 : tests d'authentification
```

La représentation d'entraînement devenait :

```text
Chunk 0 → "feat(auth): add user authentication and tests"
Chunk 1 → "feat(auth): add user authentication and tests"
Chunk 2 → "feat(auth): add user authentication and tests"
Chunk 3 → "feat(auth): add user authentication and tests"
```

Or, le chunk 1 peut ne contenir que la gestion des erreurs. Le chunk 3 peut ne contenir que des tests. Aucun de ces morceaux ne montre nécessairement, à lui seul, toutes les modifications décrites par le message.

Le modèle est donc entraîné à associer **une partie des changements à une description qui porte sur leur totalité**.

C'est une forme de supervision faible : la cible peut être correcte pour le commit, mais l'information disponible dans une fenêtre individuelle peut être insuffisante pour justifier toute cette cible.

À force de voir plusieurs morceaux associés au même message global, le modèle peut apprendre des associations incomplètes ou ambiguës.

Cela ne signifie pas que chaque exemple historique est mauvais. Un chunk peut être suffisamment informatif à lui seul, et certains commits ne comportent qu'un seul chunk. Le problème est surtout marqué lorsque le commit est réparti en plusieurs morceaux.

## 4. Comment avons-nous identifié ce problème ?

Nous avons réalisé des audits sur le dataset tokenisé réparé, sans lancer de nouvel entraînement.

### 4.1. Les commits multi-chunks sont très fréquents

Dans l'échantillonnage de l'audit du dataset tokenisé :

| Indicateur | Train | Validation |
|---|---:|---:|
| Lignes échantillonnées | 27 936 | 5 568 |
| Lignes appartenant à des commits multi-chunks | 90,81 % | 90,10 % |

Attention : ces pourcentages portent sur les **lignes échantillonnées**, pas sur les commits distincts. Un commit long peut produire plusieurs lignes et être davantage représenté dans cet indicateur.

### 4.2. Le lien lexical entre un chunk et le message global est plus faible

Nous avons ensuite mesuré la couverture lexicale approximative des termes informatifs du message cible dans le contenu de chaque chunk.

| Type de ligne | Train | Validation |
|---|---:|---:|
| Commit à un seul chunk | 33,53 % | 40,39 % |
| Commit multi-chunks | 22,85 % | 24,38 % |

Pour les lignes issues de commits multi-chunks, plus de 80 % des exemples échantillonnés avaient une couverture lexicale inférieure à 50 % :
- train : 82,9 % ;
- validation : 80,2 %.

Ces résultats renforcent l'hypothèse selon laquelle une fenêtre isolée ne contient souvent pas tous les indices nécessaires pour prédire le message global.

**Limite importante :** cette mesure est un proxy lexical, pas un jugement sémantique. Un message peut décrire le code avec des synonymes, une reformulation ou une intention qui n'apparaît pas littéralement dans le diff. Une faible couverture ne prouve donc pas qu'une étiquette est fausse.

### 4.3. Nous n'avons pas encore prouvé que la nouvelle méthode est meilleure

Un pilote comparatif apparié a également été réalisé sur un petit échantillon. Il n'a pas permis d'établir une supériorité statistiquement significative d'une stratégie sur l'autre.

C'est essentiel : les audits justifient de tester une autre représentation, mais **ils ne prouvent pas encore que le modèle hiérarchique produira de meilleurs messages**. Cette conclusion devra venir d'une expérience contrôlée.

---

## 5. Est-ce que CodeT5 est responsable ?

Pas directement.

Il faut séparer deux décisions :

| Question | Réponse |
|---|---|
| Pourquoi avons-nous découpé les changements ? | Pour respecter le budget de contexte de CodeT5-small, configuré à 512 tokens. |
| Pourquoi la supervision historique peut-elle être faible ? | Parce que chaque morceau reçoit une cible qui décrit parfois plus de changements que ce morceau ne permet d'en observer. |
| Pourquoi changeons-nous la représentation ? | Pour fournir ensemble les chunks d'un commit et conserver une seule cible globale. |

La limite de contexte a rendu le découpage nécessaire. **Ce qui nous pousse à changer aujourd'hui, ce n'est pas le découpage lui-même : c'est le fait de traiter chaque morceau comme un exemple indépendant alors que la tâche porte sur le commit entier.**

Augmenter simplement la longueur de contexte n'est pas une solution immédiate. Le tokenizer CodeT5-small indique un maximum de 512 tokens et sa configuration indique également 512 positions. Une architecture qui accepte techniquement une séquence plus longue ne prouve pas que le checkpoint pré-entraîné a appris à exploiter cette longueur, ni que la qualité s'améliorera.

## 6. La nouvelle approche : un commit, plusieurs chunks, une seule cible

Nous voulons conserver le découpage, mais changer la façon dont les morceaux sont présentés au modèle.

Au lieu de créer plusieurs exemples indépendants, nous regroupons les chunks qui appartiennent au même commit :

```text
AVANT

Chunk 0 → Message global du commit A
Chunk 1 → Message global du commit A
Chunk 2 → Message global du commit A
Chunk 3 → Message global du commit A


APRÈS

[Chunk 0, Chunk 1, Chunk 2, Chunk 3]
                  │
                  ▼
       Modèle hiérarchique T5
                  │
                  ▼
        Un seul message global
```

L'hypothèse d'entraînement devient :

**Un commit = un exemple = une cible de génération**, avec une entrée qui peut contenir plusieurs chunks.

### Comment fonctionne le prototype hiérarchique ?

Le prototype actuel suit ce principe :

1. Chaque chunk est encodé séparément par le même encodeur T5, en respectant sa limite de longueur.
2. Les représentations produites par l'encodeur sont rassemblées dans une représentation commune.
3. Le décodeur T5 peut effectuer son attention croisée sur les représentations de tous les chunks.
4. Le décodeur génère une seule séquence : le message du commit.

Schéma simplifié :

```text
               COMMIT A
                   │
       ┌───────────┼───────────┐
       │           │           │
    Chunk 0     Chunk 1     Chunk 2
       │           │           │
       ▼           ▼           ▼
   Encodeur     Encodeur     Encodeur
    T5           T5           T5
       │           │           │
       └───────────┼───────────┘
                   │
         Représentations réunies
                   │
                   ▼
              Décodeur T5
                   │
                   ▼
        Un seul message de commit
```

Il ne s'agit pas d'un encodeur qui effectue directement de l'auto-attention entre tous les chunks : chaque morceau est encodé séparément, puis le décodeur peut consulter l'ensemble des représentations via l'attention croisée. C'est un premier choix architectural qui réutilise les poids de CodeT5.

Le prototype prend en charge des nombres variables de chunks dans un lot, avec des masques pour les éléments de remplissage. Il calcule une seule loss par commit et permet de générer une seule séquence par commit.

Cela donne au décodeur accès à davantage d'éléments pour produire le message global. Cela ne garantit pas à lui seul une compréhension parfaite : c'est précisément ce que l'expérience devra mesurer.

## 7. Pourquoi faut-il réorganiser les fichiers de données ?

Le dataset tokenisé actuel est organisé comme une table où chaque ligne correspond à un chunk. Les morceaux d'un même commit ne sont pas nécessairement voisins dans les fichiers Parquet.

Exemple simplifié :

| Ligne | commit_id | chunk_index | cible |
|---:|---|---:|---|
| 1 | A | 0 | Message A |
| 2 | B | 0 | Message B |
| 3 | A | 1 | Message A |
| 4 | C | 0 | Message C |
| 5 | A | 2 | Message A |
| 6 | B | 1 | Message B |

Le modèle hiérarchique attend plutôt une ligne par commit :

| commit_id | chunks ordonnés | cible |
|---|---|---|
| A | [Chunk 0, Chunk 1, Chunk 2] | Message A |
| B | [Chunk 0, Chunk 1] | Message B |
| C | [Chunk 0] | Message C |

Il faut donc :
- regrouper les lignes qui ont le même `commit_id` ;
- remettre les chunks dans l'ordre de `chunk_index` ;
- vérifier le nombre de chunks attendu, les indices manquants ou dupliqués ;
- vérifier que les chunks partagent le même message cible et des métadonnées cohérentes ;
- conserver les informations nécessaires à l'audit ;
- écrire une nouvelle représentation, sans modifier les données sources.

### Pourquoi DuckDB ?

Le train contient environ 29 millions de lignes. Charger tout le dataset dans la mémoire vive pour regrouper les commits serait trop coûteux sur notre machine.

DuckDB permet d'effectuer le regroupement avec des opérations intermédiaires sur disque et une limite mémoire configurée à 2 Go.

Le traitement est séparé entre train et validation. Le split test n'est pas utilisé par ce constructeur.

Le but n'est pas de transférer les données vers un autre endroit ni de supprimer l'ancien dataset : nous produisons une **seconde représentation**, adaptée à la nouvelle architecture.

## 8. Ce que nous conservons et ce que nous voulons comparer

Nous ne supprimons pas la première méthode. Elle reste notre baseline expérimentale.

Nous voulons comparer trois stratégies sur des commits comparables :

| Stratégie | Entrée du modèle | Cible |
|---|---|---|
| A — Baseline historique | Un chunk à la fois | Message global du commit |
| B — Commit-level classique | Diff complet, uniquement s'il tient dans le budget | Message global |
| C — Hiérarchique T5 | Ensemble des chunks du commit | Un seul message global |

Pour que la comparaison soit crédible, il faudra :
- comparer les mêmes identifiants de commits lorsque les stratégies le permettent ;
- préserver strictement la séparation train/validation/test ;
- contrôler les doublons et l'intégrité des groupes ;
- rendre les budgets d'entraînement comparables et documenter le nombre de commits, chunks et tokens vus ;
- évaluer au niveau du commit, et pas uniquement au niveau du chunk ;
- analyser les résultats selon le nombre de fichiers, de chunks et la longueur totale des modifications ;
- compléter les métriques automatiques par une revue qualitative des messages générés.

La stratégie commit-level classique est utile comme contrôle, mais elle ne peut pas couvrir tous les commits avec une limite de 512 tokens : les commits trop longs dépassent le budget.

## 9. Où en est le projet ?

Le prototype du modèle hiérarchique a été implémenté dans :

```text
src/gitmind_commit_model/training/hierarchical_t5.py
tests/test_hierarchical_t5.py
```

Les tests du prototype ont été validés. Ils vérifient notamment le regroupement des chunks dans les lots, le calcul de la loss, la rétropropagation, la génération et la compatibilité avec les entrées T5 classiques.

Ces tests vérifient le fonctionnement technique du prototype ; ils ne constituent pas une preuve de qualité des messages générés.

Il reste à :
1. terminer la nouvelle représentation Parquet au niveau commit ;
2. auditer son intégrité et ses statistiques ;
3. intégrer proprement le dataset au runner d'entraînement ;
4. préparer une expérience comparative contrôlée ;
5. évaluer les générations avant toute décision sur la stratégie à conserver.

**Aucun nouvel entraînement ne doit être lancé tant que la revue globale des licences et de la provenance n'est pas résolue.** Le manifeste F4 indique encore `training_authorized: false`. Le fait que certaines licences observées dans un échantillon soient acceptables ne lève pas ce verrou pour l'ensemble du corpus.

---

## Conclusion

L'évolution de GitMind ne consiste pas simplement à remplacer un modèle par un modèle plus complexe.

Nous avons commencé par découper les modifications parce que CodeT5-small dispose d'un budget de contexte limité. Puis nous avons constaté que répéter le message global sur chaque chunk pouvait fournir au modèle une supervision incomplète : il devait apprendre à décrire le commit entier à partir d'une partie seulement de ses changements.

Nous voulons maintenant conserver le découpage technique, mais réunir les morceaux au niveau du commit pour que le modèle puisse exploiter l'ensemble des modifications avant de produire un message unique.

**Nous passons ainsi d'une logique « un morceau de code → un message » à une logique « un commit composé de plusieurs morceaux → un message global ».**

C'est une hypothèse de conception mieux alignée sur la tâche de GitMind. La prochaine étape n'est pas de la considérer comme gagnante, mais de la tester rigoureusement face à notre baseline.

## Documents et artefacts de référence

- `docs/AUDIT_QUALITE_SUPERVISION_20261201.md` — audits du corpus tokenisé et de l'alignement lexical.
- `docs/COMPARAISON_STRATEGIES_SUPERVISION.md` — préparation du pilote comparatif et limites de couverture à 512 tokens.
- `docs/STRATEGIE_SUPERVISION_HIERARCHIQUE_GITHUB.md` — architecture du prototype et protocole expérimental.
- `src/gitmind_commit_model/training/hierarchical_t5.py` — prototype hiérarchique.
- `tests/test_hierarchical_t5.py` — tests du prototype.
