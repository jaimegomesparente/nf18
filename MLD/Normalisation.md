# Normalisation

**Auteurs :** Alexandre JEFFERY, Hugo GOSSE, Rafael REIS, Jaime GOMES-PARENTE

On part des relations du [MLD v2](MLDv2.md). CM est la couverture minimale et F+ la fermeture transitive. F+ n'est écrite que pour UTILISATEUR, car pour les autres relations F+ = CM.

### 1. Dépendances fonctionnelles et clés

#### 1.1. Relations à clé simple

```text
INCUBATEUR
CM = { id_incubateur → nom, id_incubateur → annee_creation, id_incubateur → budget_accompagnement }
Clé candidate : id_incubateur

PROJET
CM = { id_projet → titre, id_projet → description, id_projet → objectif_financier, id_projet → date_lancement, id_projet → id_incubateur }
Clé candidate : id_projet

PROJET_TECHNOLOGIQUE
CM = { id_projet → type_innovation }
Clé candidate : id_projet

PROJET_ARTISTIQUE
CM = { id_projet → medium_principal }
Clé candidate : id_projet

PROJET_SOCIAL
CM = { id_projet → region_cible }
Clé candidate : id_projet

ONG
CM = { numero_enregistrement → nom, numero_enregistrement → pays_origine }
Clé candidate : numero_enregistrement

MEMBRE_EQUIPE
CM = { id_membre → nom, id_membre → prenom, id_membre → pays_residence, id_membre → date_naissance }
Clé candidate : id_membre

UTILISATEUR
CM = { pseudo → email, pseudo → nom, pseudo → date_naissance, email → pseudo }
F+ = CM ∪ { email → nom, email → date_naissance }
Clés candidates : pseudo ; email

TRANSPORTEUR
CM = { nom → delai_livraison_moyen }
Clé candidate : nom

CONTREPARTIE
CM = { id_contrepartie → libelle }
Clé candidate : id_contrepartie

CONTREPARTIE_NUMERIQUE
CM = { id_contrepartie → format_fichier, id_contrepartie → taille_mo }
Clé candidate : id_contrepartie

CONTREPARTIE_PHYSIQUE
CM = { id_contrepartie → poids_estime, id_contrepartie → frais_livraison, id_contrepartie → nom_transporteur }
Clé candidate : id_contrepartie
```

Hypothèses prises pour ces DF :

- Deux incubateurs ou deux ONG peuvent avoir le même nom, donc `nom` n'est pas une clé. Seul le nom du transporteur est unique (voir NDC).
- Deux membres d'équipe peuvent avoir le même nom, le même prénom et la même date de naissance.
- Deux projets peuvent avoir le même titre.
- Les frais de livraison sont propres à chaque contrepartie, on ne peut pas les déduire du poids et du transporteur.

#### 1.2. Relations à clé composée

```text
SOUTIEN
CM = ∅
Clé candidate : id_projet, numero_enregistrement

PARTICIPATION
CM = { id_projet, id_membre → role }
Clé candidate : id_projet, id_membre

CONTRIBUTION
CM = { pseudo, id_projet, date_heure → montant ; pseudo, id_projet, date_heure → id_contrepartie }
Clé candidate : pseudo, id_projet, date_heure

AVIS
CM = { pseudo, id_projet → note ; pseudo, id_projet → avis_textuel ; pseudo, id_projet → date_avis }
Clé candidate : pseudo, id_projet
```

Ces clés sont minimales car une partie de la clé ne suffit jamais :

- SOUTIEN : une ONG peut soutenir plusieurs projets et un projet social peut avoir plusieurs ONG.
- PARTICIPATION : un membre peut être sur plusieurs projets avec un rôle différent, et un projet a plusieurs membres.
- CONTRIBUTION : un utilisateur peut contribuer plusieurs fois au même projet, il faut donc `date_heure`. Deux utilisateurs peuvent aussi contribuer au même projet en même temps, et un utilisateur peut avoir deux contributions à la même heure sur deux projets.
- AVIS : un utilisateur peut noter plusieurs projets et un projet peut être noté par plusieurs utilisateurs.

### 2. Formes normales

#### 2.1. 1NF

Les relations sont 1NF car elles ont toutes une clé et des attributs atomiques. Les membres, les ONG et les contributions d'un projet ne sont pas stockés dans PROJET mais dans PARTICIPATION, SOUTIEN et CONTRIBUTION.

#### 2.2. 2NF

Les relations de la partie 1.1 sont 2NF car leurs clés n'ont qu'un seul attribut. Pour les clés composées :

- SOUTIEN n'a pas d'attribut non clé.
- Dans PARTICIPATION, `role` dépend du membre et du projet.
- Dans CONTRIBUTION, `montant` et `id_contrepartie` dépendent de toute la clé car ils changent à chaque contribution.
- Dans AVIS, `note`, `avis_textuel` et `date_avis` dépendent de l'utilisateur et du projet.

#### 2.3. 3NF

Les relations sont 3NF car aucun attribut non clé ne dépend d'un autre attribut non clé. Dans UTILISATEUR on a bien `email → nom`, mais `email` est une clé candidate.

C'est pour éviter des transitivités que certaines informations sont dans des relations à part :

- INCUBATEUR, sinon on aurait `id_projet → id_incubateur → nom, annee_creation, budget_accompagnement` dans PROJET.
- TRANSPORTEUR, sinon on aurait `id_contrepartie → nom_transporteur → delai_livraison_moyen` dans CONTREPARTIE_PHYSIQUE.
- CONTREPARTIE, sinon on aurait `pseudo, id_projet, date_heure → id_contrepartie → libelle` dans CONTRIBUTION.

#### 2.4. BCNF

Les relations sont aussi BCNF car la partie gauche de chaque DF est une clé candidate. SOUTIEN n'a aucune DF non triviale, donc elle est BCNF.

### 3. Conclusion

Les 16 relations sont en BCNF, il n'y a rien à décomposer et le MLD et `CREATE.sql` restent les mêmes. Dans la base, les clés sont garanties par `PRIMARY KEY`, et par `UNIQUE` pour `email`.

Le montant collecté n'est pas stocké car il se calcule avec les contributions, c'est la vue `V_MONTANT_COLLECTE` qui le donne.
