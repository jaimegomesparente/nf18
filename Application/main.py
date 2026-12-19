from datetime import date
from getpass import getpass
from math import isfinite
import psycopg2
from base_donnees import connecter, charger_comptes
from requetes import menu_requetes

ROLES = ("admin", "utilisateur")

ROLES_EQUIPE = {"1": "chefDeProjet", "2": "developpeur", "3": "designer", "4": "communityManager"}

# type de projet -> (table fille, attribut spécifique)
TYPES_PROJET = {
    "technologique": ("PROJET_TECHNOLOGIQUE", "type_innovation"),
    "artistique": ("PROJET_ARTISTIQUE", "medium_principal"),
    "social": ("PROJET_SOCIAL", "region_cible"),
}

def texte(saisie):
    if not saisie:
        raise ValueError("champ vide")
    return saisie

def nombre(saisie):
    valeur = float(saisie.replace(",", "."))
    if not isfinite(valeur):
        raise ValueError("nombre invalide")
    return valeur

def pseudo_existe(conn, pseudo):
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM UTILISATEUR WHERE pseudo = %s", (pseudo,))
    existe = cur.fetchone() is not None
    cur.close()
    return existe

def se_connecter(conn, comptes):
    while True:
        identifiant = input("Identifiant (Entrée pour quitter) : ").strip()
        if not identifiant:
            return None
        mot_de_passe = getpass("Mot de passe : ")
        compte = comptes.get(identifiant)

        if not compte or compte["mot_de_passe"] != mot_de_passe:
            print("Identifiant ou mot de passe incorrect.")
            continue
        if compte["role"] not in ROLES:
            print("Rôle du compte invalide dans config.ini.")
            continue
        if compte["role"] == "utilisateur" and not pseudo_existe(conn, compte["pseudo"]):
            print("Le pseudo associé à ce compte n'existe pas dans la base.")
            continue

        print(f"Connexion en tant que : {identifiant} ({compte['role']}) !")
        return {"identifiant": identifiant, **compte}

def voir_projets(conn):
    cur = conn.cursor()
    cur.execute("""SELECT p.id_projet, p.titre, p.objectif_financier, v.montant_collecte FROM PROJET p JOIN V_MONTANT_COLLECTE v ON v.id_projet = p.id_projet ORDER BY p.id_projet""")
    lignes = cur.fetchall()
    cur.close()
    print("\nId | Titre | Objectif | Collecté")
    for id_projet, titre, objectif, collecte in lignes:
        print(f"{id_projet} | {titre} | {objectif} € | {collecte} €")

def voir_detail_projet(conn):
    voir_projets(conn)
    id_projet = int(input("Id du projet : "))
    cur = conn.cursor()
    cur.execute("""SELECT p.titre, p.description, p.objectif_financier, v.montant_collecte, p.date_lancement, i.nom,
        pt.type_innovation, pa.medium_principal, ps.region_cible
        FROM PROJET p
        JOIN V_MONTANT_COLLECTE v ON v.id_projet = p.id_projet
        LEFT JOIN INCUBATEUR i ON i.id_incubateur = p.id_incubateur
        LEFT JOIN PROJET_TECHNOLOGIQUE pt ON pt.id_projet = p.id_projet
        LEFT JOIN PROJET_ARTISTIQUE pa ON pa.id_projet = p.id_projet
        LEFT JOIN PROJET_SOCIAL ps ON ps.id_projet = p.id_projet
        WHERE p.id_projet = %s""", (id_projet,))
    projet = cur.fetchone()
    if projet is None:
        cur.close()
        print("Projet introuvable.")
        return
    titre, description, objectif, collecte, date_lancement, incubateur, type_innovation, medium, region = projet

    print(f"\n===== {titre} =====")
    print(description)
    if type_innovation is not None:
        print(f"Type : technologique (innovation : {type_innovation})")
    elif medium is not None:
        print(f"Type : artistique (médium principal : {medium})")
    elif region is not None:
        print(f"Type : social (région cible : {region})")
    print(f"Lancé le : {date_lancement}")
    print(f"Collecté : {collecte} € sur {objectif} € ({collecte / objectif * 100:.0f} %)")
    print(f"Incubateur : {incubateur or 'aucun'}")

    if region is not None:
        cur.execute("""SELECT o.nom, o.pays_origine FROM SOUTIEN s
            JOIN ONG o ON o.numero_enregistrement = s.numero_enregistrement
            WHERE s.id_projet = %s ORDER BY o.nom""", (id_projet,))
        ong = cur.fetchall()
        print("ONG partenaires : " + (", ".join(f"{nom} ({pays})" for nom, pays in ong) if ong else "aucune"))

    cur.execute("""SELECT COUNT(DISTINCT c.pseudo), (SELECT COUNT(*) FROM AVIS a WHERE a.id_projet = %s),
        (SELECT ROUND(AVG(a.note), 1) FROM AVIS a WHERE a.id_projet = %s)
        FROM CONTRIBUTION c WHERE c.id_projet = %s""", (id_projet, id_projet, id_projet))
    nb_contributeurs, nb_avis, moyenne = cur.fetchone()
    cur.close()
    print(f"Contributeurs : {nb_contributeurs}")
    print(f"Avis : {nb_avis}" + (f" (note moyenne {moyenne} / 5)" if nb_avis else ""))

    print("\nÉquipe :", end="")
    voir_equipe(conn, id_projet)

def voir_contreparties(conn):
    cur = conn.cursor()
    cur.execute("""SELECT ct.id_contrepartie, ct.libelle, cn.format_fichier, cn.taille_mo, cp.poids_estime, cp.frais_livraison, t.nom, t.delai_livraison_moyen
        FROM CONTREPARTIE ct
        LEFT JOIN CONTREPARTIE_NUMERIQUE cn ON cn.id_contrepartie = ct.id_contrepartie
        LEFT JOIN CONTREPARTIE_PHYSIQUE cp ON cp.id_contrepartie = ct.id_contrepartie
        LEFT JOIN TRANSPORTEUR t ON t.nom = cp.nom_transporteur
        ORDER BY ct.id_contrepartie""")
    lignes = cur.fetchall()
    cur.close()
    print("\nId | Libellé | Type | Détails")
    for id_contrepartie, libelle, format_fichier, taille, poids, frais, transporteur, delai in lignes:
        if format_fichier is not None:
            print(f"{id_contrepartie} | {libelle} | Numérique | {format_fichier}, {taille} Mo")
        else:
            print(f"{id_contrepartie} | {libelle} | Physique | {poids} kg, livraison {frais} € par {transporteur} ({delai} jours)")

def contribuer(conn, pseudo):
    voir_projets(conn)
    id_projet = int(input("Id du projet : "))
    montant = nombre(input("Montant (€) : "))
    if not montant > 0:
        print("Le montant doit être supérieur à 0.")
        return
    voir_contreparties(conn)
    contrepartie = input("Id de la contrepartie (Entrée pour aucune) : ").strip()
    id_contrepartie = int(contrepartie) if contrepartie else None
    cur = conn.cursor()
    cur.execute("""INSERT INTO CONTRIBUTION (pseudo, id_projet, date_heure, montant, id_contrepartie) VALUES (%s, %s, clock_timestamp(), %s, %s)""", (pseudo, id_projet, montant, id_contrepartie))
    conn.commit()
    cur.close()
    print("Contribution enregistrée.")

def deposer_avis(conn, pseudo):
    cur = conn.cursor()
    # projets auxquels l'utilisateur a contribué et qu'il n'a pas encore notés
    cur.execute("""SELECT p.id_projet, p.titre FROM PROJET p
        WHERE EXISTS (SELECT 1 FROM CONTRIBUTION c WHERE c.id_projet = p.id_projet AND c.pseudo = %s)
        AND NOT EXISTS (SELECT 1 FROM AVIS a WHERE a.id_projet = p.id_projet AND a.pseudo = %s)
        ORDER BY p.id_projet""", (pseudo, pseudo))
    projets = dict(cur.fetchall())
    cur.close()
    if not projets:
        print("Aucun projet à noter : il faut avoir contribué au projet et ne pas l'avoir déjà noté.")
        return
    print("\nId | Titre")
    for id_projet, titre in projets.items():
        print(f"{id_projet} | {titre}")
    id_projet = int(input("Id du projet : "))
    if id_projet not in projets:
        print("Vous ne pouvez pas noter ce projet.")
        return
    note = int(input("Note (1 à 5) : "))
    if note < 1 or note > 5:
        print("La note doit être comprise entre 1 et 5.")
        return
    avis = input("Avis : ").strip()
    if not avis:
        print("L'avis ne peut pas être vide.")
        return
    cur = conn.cursor()
    cur.execute("INSERT INTO AVIS (pseudo, id_projet, note, avis_textuel, date_avis) VALUES (%s, %s, %s, %s, clock_timestamp()::date)", (pseudo, id_projet, note, avis))
    conn.commit()
    cur.close()
    print("Avis enregistré.")

def menu_utilisateur(conn, compte):
    while True:
        print(f"\n===== CrowdFundr - {compte['pseudo']} =====")
        print("1. Voir les projets")
        print("2. Voir le détail d'un projet")
        print("3. Voir les contreparties")
        print("4. Contribuer à un projet")
        print("5. Déposer un avis")
        print("0. Quitter")
        choix = input("Choix : ").strip()

        try:
            if choix == "0":
                return
            elif choix == "1":
                voir_projets(conn)
            elif choix == "2":
                voir_detail_projet(conn)
            elif choix == "3":
                voir_contreparties(conn)
            elif choix == "4":
                contribuer(conn, compte["pseudo"])
            elif choix == "5":
                deposer_avis(conn, compte["pseudo"])
            else:
                print("Invalide")
        except ValueError:
            print("Saisie invalide : un nombre est attendu.")
        except (psycopg2.IntegrityError, psycopg2.DataError):
            conn.rollback()
            print("Enregistrement refusé : vérifiez les identifiants et les valeurs saisis.")

def ajouter_projet(conn):
    type_projet = input("Type (technologique / artistique / social) : ").strip()
    if type_projet not in TYPES_PROJET:
        print("Type invalide.")
        return
    table, colonne = TYPES_PROJET[type_projet]
    titre = texte(input("Titre : ").strip())
    description = texte(input("Description : ").strip())
    objectif = nombre(input("Objectif financier (€) : "))
    if not objectif > 0:
        print("L'objectif doit être supérieur à 0.")
        return
    date_lancement = input("Date de lancement (AAAA-MM-JJ) : ").strip()
    valeur = texte(input(f"{colonne} : ").strip())

    cur = conn.cursor()
    cur.execute("SELECT id_incubateur, nom FROM INCUBATEUR ORDER BY id_incubateur")
    for ligne in cur.fetchall():
        print(*ligne, sep=" | ")
    incubateur = input("Id de l'incubateur (Entrée pour aucun) : ").strip()
    id_incubateur = int(incubateur) if incubateur else None

    cur.execute("SELECT id_membre, prenom, nom FROM MEMBRE_EQUIPE ORDER BY id_membre")
    for ligne in cur.fetchall():
        print(*ligne, sep=" | ")
    id_membre = int(input("Id du membre qui porte le projet : "))
    role = ROLES_EQUIPE.get(input("Rôle (1. chefDeProjet / 2. developpeur / 3. designer / 4. communityManager) : ").strip())
    if role is None:
        print("Rôle invalide.")
        return

    cur.execute("""INSERT INTO PROJET (titre, description, objectif_financier, date_lancement, id_incubateur) VALUES (%s, %s, %s, %s, %s) RETURNING id_projet""", (titre, description, objectif, date_lancement, id_incubateur))
    id_projet = cur.fetchone()[0]
    cur.execute(f"INSERT INTO {table} (id_projet, {colonne}) VALUES (%s, %s)", (id_projet, valeur))
    cur.execute("INSERT INTO PARTICIPATION (id_projet, id_membre, role) VALUES (%s, %s, %s)", (id_projet, id_membre, role))
    conn.commit()
    cur.close()
    print(f"Projet {id_projet} ajouté.")

def modifier_projet(conn):
    voir_projets(conn)
    id_projet = int(input("Id du projet à modifier : "))
    cur = conn.cursor()
    # les jointures sont dans le même ordre que TYPES_PROJET (technologique, artistique, social)
    cur.execute("""SELECT p.titre, p.description, p.objectif_financier, p.date_lancement, p.id_incubateur,
        pt.type_innovation, pa.medium_principal, ps.region_cible
        FROM PROJET p
        LEFT JOIN PROJET_TECHNOLOGIQUE pt ON pt.id_projet = p.id_projet
        LEFT JOIN PROJET_ARTISTIQUE pa ON pa.id_projet = p.id_projet
        LEFT JOIN PROJET_SOCIAL ps ON ps.id_projet = p.id_projet
        WHERE p.id_projet = %s""", (id_projet,))
    projet = cur.fetchone()
    if projet is None:
        cur.close()
        print("Projet introuvable.")
        return
    titre, description, objectif, date_lancement, id_incubateur, *specifiques = projet
    type_projet, valeur = next(((t, v) for t, v in zip(TYPES_PROJET, specifiques) if v is not None), (None, None))
    if type_projet is None:
        cur.close()
        print("Ce projet n'a pas de type (technologique, artistique ou social).")
        return
    table, colonne = TYPES_PROJET[type_projet]

    print(f"Projet {type_projet}. Entrée pour garder la valeur actuelle.")
    titre = input(f"Titre [{titre}] : ").strip() or titre
    description = input(f"Description [{description}] : ").strip() or description
    saisie = input(f"Objectif financier (€) [{objectif}] : ").strip()
    if saisie:
        objectif = nombre(saisie)
        if not objectif > 0:
            cur.close()
            print("L'objectif doit être supérieur à 0.")
            return
    date_lancement = input(f"Date de lancement (AAAA-MM-JJ) [{date_lancement}] : ").strip() or date_lancement
    valeur = input(f"{colonne} [{valeur}] : ").strip() or valeur

    cur.execute("SELECT id_incubateur, nom FROM INCUBATEUR ORDER BY id_incubateur")
    for ligne in cur.fetchall():
        print(*ligne, sep=" | ")
    saisie = input(f"Id de l'incubateur [{id_incubateur or 'aucun'}] (0 pour aucun) : ").strip()
    if saisie:
        id_incubateur = int(saisie) or None

    try:
        cur.execute("""UPDATE PROJET SET titre = %s, description = %s, objectif_financier = %s, date_lancement = %s, id_incubateur = %s
            WHERE id_projet = %s""", (titre, description, objectif, date_lancement, id_incubateur, id_projet))
        cur.execute(f"UPDATE {table} SET {colonne} = %s WHERE id_projet = %s", (valeur, id_projet))
        conn.commit()
        print(f"Projet {id_projet} modifié.")
    except (psycopg2.IntegrityError, psycopg2.DataError):
        conn.rollback()
        print("Modification refusée : vérifiez la date et l'id de l'incubateur.")
    finally:
        cur.close()

def supprimer_projet(conn):
    voir_projets(conn)
    id_projet = int(input("Id du projet à supprimer : "))
    # ses contributions, avis, participations et soutiens sont supprimés avec lui (ON DELETE CASCADE)
    if input("Le projet sera supprimé avec ses contributions et ses avis. Confirmer (o/n) : ").strip().lower() != "o":
        print("Suppression annulée.")
        return
    cur = conn.cursor()
    cur.execute("DELETE FROM PROJET WHERE id_projet = %s", (id_projet,))
    supprime = cur.rowcount > 0
    conn.commit()
    cur.close()
    print("Projet supprimé." if supprime else "Projet introuvable.")

def ajouter_membre(conn):
    nom = texte(input("Nom : ").strip())
    prenom = texte(input("Prénom : ").strip())
    pays = texte(input("Pays de résidence : ").strip())
    date_naissance = input("Date de naissance (AAAA-MM-JJ) : ").strip()
    cur = conn.cursor()
    cur.execute("INSERT INTO MEMBRE_EQUIPE (nom, prenom, pays_residence, date_naissance) VALUES (%s, %s, %s, %s)", (nom, prenom, pays, date_naissance))
    conn.commit()
    cur.close()
    print("Membre ajouté.")

def voir_membres(conn):
    cur = conn.cursor()
    cur.execute("SELECT id_membre, prenom, nom, pays_residence, date_naissance FROM MEMBRE_EQUIPE ORDER BY id_membre")
    lignes = cur.fetchall()
    cur.close()
    print("\nId | Prénom | Nom | Pays | Date de naissance")
    for ligne in lignes:
        print(*ligne, sep=" | ")

def voir_equipe(conn, id_projet):
    cur = conn.cursor()
    cur.execute("""SELECT me.id_membre, me.prenom, me.nom, part.role FROM PARTICIPATION part
        JOIN MEMBRE_EQUIPE me ON me.id_membre = part.id_membre
        WHERE part.id_projet = %s ORDER BY me.id_membre""", (id_projet,))
    equipe = {id_membre: (prenom, nom, role) for id_membre, prenom, nom, role in cur.fetchall()}
    cur.close()
    print("\nId | Prénom | Nom | Rôle")
    for id_membre, (prenom, nom, role) in equipe.items():
        print(f"{id_membre} | {prenom} | {nom} | {role}")
    return equipe

def choisir_role():
    return ROLES_EQUIPE.get(input("Rôle (1. chefDeProjet / 2. developpeur / 3. designer / 4. communityManager) : ").strip())

def modifier_membre(conn):
    voir_membres(conn)
    id_membre = int(input("Id du membre à modifier : "))
    cur = conn.cursor()
    cur.execute("SELECT nom, prenom, pays_residence, date_naissance FROM MEMBRE_EQUIPE WHERE id_membre = %s", (id_membre,))
    membre = cur.fetchone()
    if membre is None:
        cur.close()
        print("Membre introuvable.")
        return
    nom, prenom, pays, date_naissance = membre

    print("Entrée pour garder la valeur actuelle.")
    nom = input(f"Nom [{nom}] : ").strip() or nom
    prenom = input(f"Prénom [{prenom}] : ").strip() or prenom
    pays = input(f"Pays de résidence [{pays}] : ").strip() or pays
    date_naissance = input(f"Date de naissance (AAAA-MM-JJ) [{date_naissance}] : ").strip() or date_naissance

    try:
        cur.execute("""UPDATE MEMBRE_EQUIPE SET nom = %s, prenom = %s, pays_residence = %s, date_naissance = %s
            WHERE id_membre = %s""", (nom, prenom, pays, date_naissance, id_membre))
        conn.commit()
        print(f"Membre {id_membre} modifié.")
    except (psycopg2.IntegrityError, psycopg2.DataError):
        conn.rollback()
        print("Modification refusée : vérifiez la date de naissance.")
    finally:
        cur.close()

def supprimer_membre(conn):
    voir_membres(conn)
    id_membre = int(input("Id du membre à supprimer : "))
    cur = conn.cursor()
    # un projet doit garder au moins un membre : on refuse si le membre est seul sur un projet
    cur.execute("""SELECT p.id_projet, p.titre FROM PARTICIPATION part
        JOIN PROJET p ON p.id_projet = part.id_projet
        WHERE part.id_membre = %s
        AND NOT EXISTS (SELECT 1 FROM PARTICIPATION autre WHERE autre.id_projet = part.id_projet AND autre.id_membre <> %s)""", (id_membre, id_membre))
    projets_seul = cur.fetchall()
    if projets_seul:
        cur.close()
        print("Suppression refusée : ce membre est le seul membre des projets suivants :")
        for id_projet, titre in projets_seul:
            print(f"{id_projet} | {titre}")
        return
    if input("Confirmer la suppression (o/n) : ").strip().lower() != "o":
        cur.close()
        print("Suppression annulée.")
        return
    cur.execute("DELETE FROM MEMBRE_EQUIPE WHERE id_membre = %s", (id_membre,))
    supprime = cur.rowcount > 0
    conn.commit()
    cur.close()
    print("Membre supprimé." if supprime else "Membre introuvable.")

def affecter_membre(conn):
    voir_projets(conn)
    id_projet = int(input("Id du projet : "))
    equipe = voir_equipe(conn, id_projet)
    voir_membres(conn)
    id_membre = int(input("Id du membre à affecter : "))
    role = choisir_role()
    if role is None:
        print("Rôle invalide.")
        return
    cur = conn.cursor()
    try:
        # un membre a un seul rôle par projet : s'il est déjà dans l'équipe, on change son rôle
        if id_membre in equipe:
            cur.execute("UPDATE PARTICIPATION SET role = %s WHERE id_projet = %s AND id_membre = %s", (role, id_projet, id_membre))
            message = "Rôle du membre mis à jour."
        else:
            cur.execute("INSERT INTO PARTICIPATION (id_projet, id_membre, role) VALUES (%s, %s, %s)", (id_projet, id_membre, role))
            message = "Membre affecté au projet."
        conn.commit()
        print(message)
    except psycopg2.IntegrityError:
        conn.rollback()
        print("Affectation refusée : vérifiez l'id du projet et l'id du membre.")
    finally:
        cur.close()

def retirer_membre(conn):
    voir_projets(conn)
    id_projet = int(input("Id du projet : "))
    equipe = voir_equipe(conn, id_projet)
    if not equipe:
        print("Ce projet n'a aucun membre.")
        return
    id_membre = int(input("Id du membre à retirer : "))
    if id_membre not in equipe:
        print("Ce membre ne fait pas partie de l'équipe du projet.")
        return
    if len(equipe) == 1:
        print("Retrait refusé : un projet doit garder au moins un membre.")
        return
    cur = conn.cursor()
    cur.execute("DELETE FROM PARTICIPATION WHERE id_projet = %s AND id_membre = %s", (id_projet, id_membre))
    conn.commit()
    cur.close()
    print("Membre retiré du projet.")

def voir_incubateurs(conn):
    cur = conn.cursor()
    cur.execute("SELECT id_incubateur, nom, annee_creation, budget_accompagnement FROM INCUBATEUR ORDER BY id_incubateur")
    lignes = cur.fetchall()
    cur.close()
    print("\nId | Nom | Année de création | Budget d'accompagnement")
    for id_incubateur, nom, annee, budget in lignes:
        print(f"{id_incubateur} | {nom} | {annee} | {budget} €")

def verifier_incubateur(nom, annee, budget):
    if not nom:
        print("Le nom ne peut pas être vide.")
        return False
    if not 1800 <= annee <= date.today().year:
        print(f"L'année de création doit être comprise entre 1800 et {date.today().year}.")
        return False
    if budget < 0:
        print("Le budget ne peut pas être négatif.")
        return False
    return True

def ajouter_incubateur(conn):
    nom = input("Nom : ").strip()
    annee = int(input("Année de création : "))
    budget = nombre(input("Budget d'accompagnement (€) : "))
    if not verifier_incubateur(nom, annee, budget):
        return
    cur = conn.cursor()
    cur.execute("INSERT INTO INCUBATEUR (nom, annee_creation, budget_accompagnement) VALUES (%s, %s, %s) RETURNING id_incubateur", (nom, annee, budget))
    id_incubateur = cur.fetchone()[0]
    conn.commit()
    cur.close()
    print(f"Incubateur {id_incubateur} ajouté.")

def modifier_incubateur(conn):
    voir_incubateurs(conn)
    id_incubateur = int(input("Id de l'incubateur à modifier : "))
    cur = conn.cursor()
    cur.execute("SELECT nom, annee_creation, budget_accompagnement FROM INCUBATEUR WHERE id_incubateur = %s", (id_incubateur,))
    incubateur = cur.fetchone()
    if incubateur is None:
        cur.close()
        print("Incubateur introuvable.")
        return
    nom, annee, budget = incubateur

    print("Entrée pour garder la valeur actuelle.")
    nom = input(f"Nom [{nom}] : ").strip() or nom
    saisie = input(f"Année de création [{annee}] : ").strip()
    if saisie:
        annee = int(saisie)
    saisie = input(f"Budget d'accompagnement (€) [{budget}] : ").strip()
    if saisie:
        budget = nombre(saisie)
    if not verifier_incubateur(nom, annee, budget):
        cur.close()
        return

    cur.execute("UPDATE INCUBATEUR SET nom = %s, annee_creation = %s, budget_accompagnement = %s WHERE id_incubateur = %s", (nom, annee, budget, id_incubateur))
    conn.commit()
    cur.close()
    print(f"Incubateur {id_incubateur} modifié.")

def supprimer_incubateur(conn):
    voir_incubateurs(conn)
    id_incubateur = int(input("Id de l'incubateur à supprimer : "))
    cur = conn.cursor()
    # les projets accompagnés ne sont pas supprimés : leur incubateur passe à NULL (ON DELETE SET NULL)
    cur.execute("SELECT id_projet, titre FROM PROJET WHERE id_incubateur = %s ORDER BY id_projet", (id_incubateur,))
    projets = cur.fetchall()
    if projets:
        print("Ces projets n'auront plus d'incubateur :")
        for id_projet, titre in projets:
            print(f"{id_projet} | {titre}")
    if input("Confirmer la suppression (o/n) : ").strip().lower() != "o":
        cur.close()
        print("Suppression annulée.")
        return
    cur.execute("DELETE FROM INCUBATEUR WHERE id_incubateur = %s", (id_incubateur,))
    supprime = cur.rowcount > 0
    conn.commit()
    cur.close()
    print("Incubateur supprimé." if supprime else "Incubateur introuvable.")

def voir_ong(conn):
    cur = conn.cursor()
    cur.execute("SELECT numero_enregistrement, nom, pays_origine FROM ONG ORDER BY nom")
    lignes = cur.fetchall()
    cur.close()
    print("\nNuméro d'enregistrement | Nom | Pays d'origine")
    for ligne in lignes:
        print(*ligne, sep=" | ")

def voir_projets_sociaux(conn):
    cur = conn.cursor()
    cur.execute("""SELECT p.id_projet, p.titre, ps.region_cible FROM PROJET p
        JOIN PROJET_SOCIAL ps ON ps.id_projet = p.id_projet ORDER BY p.id_projet""")
    lignes = cur.fetchall()
    cur.close()
    print("\nId | Titre | Région cible")
    for ligne in lignes:
        print(*ligne, sep=" | ")

def voir_soutiens(conn):
    cur = conn.cursor()
    cur.execute("""SELECT p.id_projet, p.titre, o.numero_enregistrement, o.nom FROM SOUTIEN s
        JOIN PROJET p ON p.id_projet = s.id_projet
        JOIN ONG o ON o.numero_enregistrement = s.numero_enregistrement
        ORDER BY p.id_projet, o.nom""")
    lignes = cur.fetchall()
    cur.close()
    print("\nId projet | Titre | Numéro ONG | Nom ONG")
    for ligne in lignes:
        print(*ligne, sep=" | ")
    return lignes

def ajouter_ong(conn):
    numero = input("Numéro d'enregistrement : ").strip()
    nom = input("Nom : ").strip()
    pays = input("Pays d'origine : ").strip()
    if not (numero and nom and pays):
        print("Tous les champs doivent être remplis.")
        return
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO ONG (numero_enregistrement, nom, pays_origine) VALUES (%s, %s, %s)", (numero, nom, pays))
        conn.commit()
        print("ONG ajoutée.")
    except psycopg2.IntegrityError:
        conn.rollback()
        print("Ajout refusé : une ONG a déjà ce numéro d'enregistrement.")
    except psycopg2.DataError:
        conn.rollback()
        print("Ajout refusé : un des champs est trop long.")
    finally:
        cur.close()

def modifier_ong(conn):
    voir_ong(conn)
    numero_actuel = input("Numéro d'enregistrement de l'ONG à modifier : ").strip()
    cur = conn.cursor()
    cur.execute("SELECT nom, pays_origine FROM ONG WHERE numero_enregistrement = %s", (numero_actuel,))
    ong = cur.fetchone()
    if ong is None:
        cur.close()
        print("ONG introuvable.")
        return
    nom, pays = ong

    print("Entrée pour garder la valeur actuelle.")
    # le changement de numéro est répercuté sur SOUTIEN (ON UPDATE CASCADE)
    numero = input(f"Numéro d'enregistrement [{numero_actuel}] : ").strip() or numero_actuel
    nom = input(f"Nom [{nom}] : ").strip() or nom
    pays = input(f"Pays d'origine [{pays}] : ").strip() or pays

    try:
        cur.execute("UPDATE ONG SET numero_enregistrement = %s, nom = %s, pays_origine = %s WHERE numero_enregistrement = %s", (numero, nom, pays, numero_actuel))
        conn.commit()
        print("ONG modifiée.")
    except psycopg2.IntegrityError:
        conn.rollback()
        print("Modification refusée : une ONG a déjà ce numéro d'enregistrement.")
    except psycopg2.DataError:
        conn.rollback()
        print("Modification refusée : un des champs est trop long.")
    finally:
        cur.close()

def supprimer_ong(conn):
    voir_ong(conn)
    numero = input("Numéro d'enregistrement de l'ONG à supprimer : ").strip()
    cur = conn.cursor()
    # les soutiens de l'ONG sont supprimés avec elle (ON DELETE CASCADE), pas les projets
    cur.execute("""SELECT p.id_projet, p.titre FROM SOUTIEN s JOIN PROJET p ON p.id_projet = s.id_projet
        WHERE s.numero_enregistrement = %s ORDER BY p.id_projet""", (numero,))
    projets = cur.fetchall()
    if projets:
        print("Ces projets ne seront plus soutenus par cette ONG :")
        for id_projet, titre in projets:
            print(f"{id_projet} | {titre}")
    if input("Confirmer la suppression (o/n) : ").strip().lower() != "o":
        cur.close()
        print("Suppression annulée.")
        return
    cur.execute("DELETE FROM ONG WHERE numero_enregistrement = %s", (numero,))
    supprime = cur.rowcount > 0
    conn.commit()
    cur.close()
    print("ONG supprimée." if supprime else "ONG introuvable.")

def lier_ong_projet(conn):
    voir_projets_sociaux(conn)
    id_projet = int(input("Id du projet social : "))
    voir_ong(conn)
    numero = input("Numéro d'enregistrement de l'ONG : ").strip()
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO SOUTIEN (id_projet, numero_enregistrement) VALUES (%s, %s)", (id_projet, numero))
        conn.commit()
        print("Soutien enregistré.")
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        print("Cette ONG soutient déjà ce projet.")
    except psycopg2.errors.ForeignKeyViolation:
        conn.rollback()
        print("Refusé : le projet doit être un projet social existant et l'ONG doit exister.")
    finally:
        cur.close()

def delier_ong_projet(conn):
    if not voir_soutiens(conn):
        print("Aucun soutien enregistré.")
        return
    id_projet = int(input("Id du projet : "))
    numero = input("Numéro d'enregistrement de l'ONG : ").strip()
    cur = conn.cursor()
    cur.execute("DELETE FROM SOUTIEN WHERE id_projet = %s AND numero_enregistrement = %s", (id_projet, numero))
    supprime = cur.rowcount > 0
    conn.commit()
    cur.close()
    print("Soutien retiré." if supprime else "Cette ONG ne soutient pas ce projet.")

def voir_transporteurs(conn):
    cur = conn.cursor()
    cur.execute("SELECT nom, delai_livraison_moyen FROM TRANSPORTEUR ORDER BY nom")
    lignes = cur.fetchall()
    cur.close()
    print("\nNom | Délai de livraison moyen")
    for nom, delai in lignes:
        print(f"{nom} | {delai} jours")

def ajouter_transporteur(conn):
    nom = input("Nom : ").strip()
    delai = int(input("Délai de livraison moyen (jours) : "))
    if not nom:
        print("Le nom ne peut pas être vide.")
        return
    if delai <= 0:
        print("Le délai doit être supérieur à 0.")
        return
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO TRANSPORTEUR (nom, delai_livraison_moyen) VALUES (%s, %s)", (nom, delai))
        conn.commit()
        print("Transporteur ajouté.")
    except psycopg2.IntegrityError:
        conn.rollback()
        print("Ajout refusé : un transporteur porte déjà ce nom.")
    except psycopg2.DataError:
        conn.rollback()
        print("Ajout refusé : le nom est trop long.")
    finally:
        cur.close()

def modifier_transporteur(conn):
    voir_transporteurs(conn)
    nom_actuel = input("Nom du transporteur à modifier : ").strip()
    cur = conn.cursor()
    cur.execute("SELECT delai_livraison_moyen FROM TRANSPORTEUR WHERE nom = %s", (nom_actuel,))
    transporteur = cur.fetchone()
    if transporteur is None:
        cur.close()
        print("Transporteur introuvable.")
        return
    delai = transporteur[0]

    print("Entrée pour garder la valeur actuelle.")
    # le changement de nom est répercuté sur CONTREPARTIE_PHYSIQUE (ON UPDATE CASCADE)
    nom = input(f"Nom [{nom_actuel}] : ").strip() or nom_actuel
    saisie = input(f"Délai de livraison moyen (jours) [{delai}] : ").strip()
    if saisie:
        delai = int(saisie)
        if delai <= 0:
            cur.close()
            print("Le délai doit être supérieur à 0.")
            return

    try:
        cur.execute("UPDATE TRANSPORTEUR SET nom = %s, delai_livraison_moyen = %s WHERE nom = %s", (nom, delai, nom_actuel))
        conn.commit()
        print("Transporteur modifié.")
    except psycopg2.IntegrityError:
        conn.rollback()
        print("Modification refusée : un transporteur porte déjà ce nom.")
    except psycopg2.DataError:
        conn.rollback()
        print("Modification refusée : le nom est trop long.")
    finally:
        cur.close()

def supprimer_transporteur(conn):
    voir_transporteurs(conn)
    nom = input("Nom du transporteur à supprimer : ").strip()
    cur = conn.cursor()
    # ON DELETE RESTRICT : un transporteur qui expédie encore des contreparties ne peut pas être supprimé
    cur.execute("""SELECT ct.id_contrepartie, ct.libelle FROM CONTREPARTIE_PHYSIQUE cp
        JOIN CONTREPARTIE ct ON ct.id_contrepartie = cp.id_contrepartie
        WHERE cp.nom_transporteur = %s ORDER BY ct.id_contrepartie""", (nom,))
    contreparties = cur.fetchall()
    if contreparties:
        cur.close()
        print("Suppression refusée : ce transporteur expédie encore ces contreparties (changez-leur de transporteur d'abord) :")
        for id_contrepartie, libelle in contreparties:
            print(f"{id_contrepartie} | {libelle}")
        return
    if input("Confirmer la suppression (o/n) : ").strip().lower() != "o":
        cur.close()
        print("Suppression annulée.")
        return
    cur.execute("DELETE FROM TRANSPORTEUR WHERE nom = %s", (nom,))
    supprime = cur.rowcount > 0
    conn.commit()
    cur.close()
    print("Transporteur supprimé." if supprime else "Transporteur introuvable.")

def ajouter_contrepartie(conn):
    type_contrepartie = input("Type (numerique / physique) : ").strip().lower().replace("é", "e")
    if type_contrepartie not in ("numerique", "physique"):
        print("Type invalide.")
        return
    libelle = input("Libellé : ").strip()
    if not libelle:
        print("Le libellé ne peut pas être vide.")
        return
    if type_contrepartie == "numerique":
        format_fichier = input("Format du fichier (ex. PDF, MP3) : ").strip()
        taille = nombre(input("Taille (Mo) : "))
        if not format_fichier:
            print("Le format ne peut pas être vide.")
            return
        if not taille > 0:
            print("La taille doit être supérieure à 0.")
            return
    else:
        poids = nombre(input("Poids estimé (kg) : "))
        frais = nombre(input("Frais de livraison (€) : "))
        if not poids > 0:
            print("Le poids doit être supérieur à 0.")
            return
        if frais < 0:
            print("Les frais de livraison ne peuvent pas être négatifs.")
            return
        voir_transporteurs(conn)
        transporteur = input("Nom du transporteur : ").strip()

    cur = conn.cursor()
    try:
        # la contrepartie et sa table fille sont enregistrées dans la même transaction
        cur.execute("INSERT INTO CONTREPARTIE (libelle) VALUES (%s) RETURNING id_contrepartie", (libelle,))
        id_contrepartie = cur.fetchone()[0]
        if type_contrepartie == "numerique":
            cur.execute("INSERT INTO CONTREPARTIE_NUMERIQUE (id_contrepartie, format_fichier, taille_mo) VALUES (%s, %s, %s)", (id_contrepartie, format_fichier, taille))
        else:
            cur.execute("INSERT INTO CONTREPARTIE_PHYSIQUE (id_contrepartie, poids_estime, frais_livraison, nom_transporteur) VALUES (%s, %s, %s, %s)", (id_contrepartie, poids, frais, transporteur))
        conn.commit()
        print(f"Contrepartie {id_contrepartie} ajoutée.")
    except psycopg2.IntegrityError:
        conn.rollback()
        print("Ajout refusé : ce transporteur n'existe pas.")
    except psycopg2.DataError:
        conn.rollback()
        print("Ajout refusé : un des champs est trop long ou une valeur est trop grande.")
    finally:
        cur.close()

def modifier_contrepartie(conn):
    voir_contreparties(conn)
    id_contrepartie = int(input("Id de la contrepartie à modifier : "))
    cur = conn.cursor()
    cur.execute("""SELECT ct.libelle, cn.format_fichier, cn.taille_mo, cp.poids_estime, cp.frais_livraison, cp.nom_transporteur
        FROM CONTREPARTIE ct
        LEFT JOIN CONTREPARTIE_NUMERIQUE cn ON cn.id_contrepartie = ct.id_contrepartie
        LEFT JOIN CONTREPARTIE_PHYSIQUE cp ON cp.id_contrepartie = ct.id_contrepartie
        WHERE ct.id_contrepartie = %s""", (id_contrepartie,))
    contrepartie = cur.fetchone()
    if contrepartie is None:
        cur.close()
        print("Contrepartie introuvable.")
        return
    libelle, format_fichier, taille, poids, frais, transporteur = contrepartie
    numerique = format_fichier is not None

    print(f"Contrepartie {'numérique' if numerique else 'physique'}. Entrée pour garder la valeur actuelle.")
    libelle = input(f"Libellé [{libelle}] : ").strip() or libelle
    if numerique:
        format_fichier = input(f"Format du fichier [{format_fichier}] : ").strip() or format_fichier
        saisie = input(f"Taille (Mo) [{taille}] : ").strip()
        if saisie:
            taille = nombre(saisie)
            if not taille > 0:
                cur.close()
                print("La taille doit être supérieure à 0.")
                return
    else:
        saisie = input(f"Poids estimé (kg) [{poids}] : ").strip()
        if saisie:
            poids = nombre(saisie)
            if not poids > 0:
                cur.close()
                print("Le poids doit être supérieur à 0.")
                return
        saisie = input(f"Frais de livraison (€) [{frais}] : ").strip()
        if saisie:
            frais = nombre(saisie)
            if frais < 0:
                cur.close()
                print("Les frais de livraison ne peuvent pas être négatifs.")
                return
        voir_transporteurs(conn)
        transporteur = input(f"Nom du transporteur [{transporteur}] : ").strip() or transporteur

    try:
        cur.execute("UPDATE CONTREPARTIE SET libelle = %s WHERE id_contrepartie = %s", (libelle, id_contrepartie))
        if numerique:
            cur.execute("UPDATE CONTREPARTIE_NUMERIQUE SET format_fichier = %s, taille_mo = %s WHERE id_contrepartie = %s", (format_fichier, taille, id_contrepartie))
        else:
            cur.execute("UPDATE CONTREPARTIE_PHYSIQUE SET poids_estime = %s, frais_livraison = %s, nom_transporteur = %s WHERE id_contrepartie = %s", (poids, frais, transporteur, id_contrepartie))
        conn.commit()
        print(f"Contrepartie {id_contrepartie} modifiée.")
    except psycopg2.IntegrityError:
        conn.rollback()
        print("Modification refusée : ce transporteur n'existe pas.")
    except psycopg2.DataError:
        conn.rollback()
        print("Modification refusée : un des champs est trop long ou une valeur est trop grande.")
    finally:
        cur.close()

def supprimer_contrepartie(conn):
    voir_contreparties(conn)
    id_contrepartie = int(input("Id de la contrepartie à supprimer : "))
    cur = conn.cursor()
    # les contributions sont gardées : leur contrepartie passe à NULL (ON DELETE SET NULL)
    cur.execute("SELECT COUNT(*) FROM CONTRIBUTION WHERE id_contrepartie = %s", (id_contrepartie,))
    nb_contributions = cur.fetchone()[0]
    if nb_contributions:
        print(f"{nb_contributions} contribution(s) ont choisi cette contrepartie : elles seront gardées, mais sans contrepartie.")
    if input("Confirmer la suppression (o/n) : ").strip().lower() != "o":
        cur.close()
        print("Suppression annulée.")
        return
    cur.execute("DELETE FROM CONTREPARTIE WHERE id_contrepartie = %s", (id_contrepartie,))
    supprime = cur.rowcount > 0
    conn.commit()
    cur.close()
    print("Contrepartie supprimée." if supprime else "Contrepartie introuvable.")

def menu_admin(conn):
    while True:
        print("\n===== CrowdFundr - Administration =====")
        print("1. Gérer les projets")
        print("2. Gérer les membres d'équipe")
        print("3. Gérer les partenaires")
        print("4. Gérer les contreparties")
        print("5. Exécuter les requêtes voulues")
        print("0. Quitter")
        choix = input("Choix : ").strip()

        try:
            if choix == "0":
                return
            elif choix == "1":
                sous_choix = input("1. Ajouter un projet / 2. Modifier un projet / 3. Supprimer un projet : ").strip()
                if sous_choix == "1":
                    ajouter_projet(conn)
                elif sous_choix == "2":
                    modifier_projet(conn)
                elif sous_choix == "3":
                    supprimer_projet(conn)
                else:
                    print("Invalide")
            elif choix == "2":
                print("1. Ajouter un membre / 2. Modifier un membre / 3. Supprimer un membre")
                sous_choix = input("4. Affecter un membre à un projet / 5. Retirer un membre d'un projet : ").strip()
                if sous_choix == "1":
                    ajouter_membre(conn)
                elif sous_choix == "2":
                    modifier_membre(conn)
                elif sous_choix == "3":
                    supprimer_membre(conn)
                elif sous_choix == "4":
                    affecter_membre(conn)
                elif sous_choix == "5":
                    retirer_membre(conn)
                else:
                    print("Invalide")
            elif choix == "3":
                partenaire = input("1. Incubateurs / 2. ONG / 3. Transporteurs : ").strip()
                if partenaire == "1":
                    sous_choix = input("1. Ajouter un incubateur / 2. Modifier un incubateur / 3. Supprimer un incubateur : ").strip()
                    if sous_choix == "1":
                        ajouter_incubateur(conn)
                    elif sous_choix == "2":
                        modifier_incubateur(conn)
                    elif sous_choix == "3":
                        supprimer_incubateur(conn)
                    else:
                        print("Invalide")
                elif partenaire == "2":
                    print("1. Ajouter une ONG / 2. Modifier une ONG / 3. Supprimer une ONG")
                    sous_choix = input("4. Lier une ONG à un projet social / 5. Retirer le soutien d'une ONG : ").strip()
                    if sous_choix == "1":
                        ajouter_ong(conn)
                    elif sous_choix == "2":
                        modifier_ong(conn)
                    elif sous_choix == "3":
                        supprimer_ong(conn)
                    elif sous_choix == "4":
                        lier_ong_projet(conn)
                    elif sous_choix == "5":
                        delier_ong_projet(conn)
                    else:
                        print("Invalide")
                elif partenaire == "3":
                    sous_choix = input("1. Ajouter un transporteur / 2. Modifier un transporteur / 3. Supprimer un transporteur : ").strip()
                    if sous_choix == "1":
                        ajouter_transporteur(conn)
                    elif sous_choix == "2":
                        modifier_transporteur(conn)
                    elif sous_choix == "3":
                        supprimer_transporteur(conn)
                    else:
                        print("Invalide")
                else:
                    print("Invalide")
            elif choix == "4":
                sous_choix = input("1. Ajouter une contrepartie / 2. Modifier une contrepartie / 3. Supprimer une contrepartie : ").strip()
                if sous_choix == "1":
                    ajouter_contrepartie(conn)
                elif sous_choix == "2":
                    modifier_contrepartie(conn)
                elif sous_choix == "3":
                    supprimer_contrepartie(conn)
                else:
                    print("Invalide")
            elif choix == "5":
                menu_requetes(conn)
            else:
                print("Invalide")
        except ValueError:
            conn.rollback()
            print("Saisie invalide : champ vide ou nombre incorrect.")
        except (psycopg2.IntegrityError, psycopg2.DataError):
            conn.rollback()
            print("Opération refusée : valeur incorrecte, déjà existante ou encore utilisée.")

def main():
    print("===== CrowdFundr =====")
    comptes = charger_comptes()
    conn = connecter()
    try:
        compte = se_connecter(conn, comptes)
        if compte:
            if compte["role"] == "admin":
                menu_admin(conn)
            else:
                menu_utilisateur(conn, compte)
            print("Deconnexion")
    finally:
        conn.close()

if __name__ == "__main__":
    main()
