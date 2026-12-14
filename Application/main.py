from getpass import getpass
from math import isfinite
import psycopg2
from base_donnees import connecter, charger_comptes, lister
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

# choix du menu -> (table, clé, champs à saisir)
PARTENAIRES = {
    "1": ("INCUBATEUR", "id_incubateur", {"nom": texte, "annee_creation": int, "budget_accompagnement": nombre}),
    "2": ("ONG", "numero_enregistrement", {"numero_enregistrement": texte, "nom": texte, "pays_origine": texte}),
    "3": ("TRANSPORTEUR", "nom", {"nom": texte, "delai_livraison_moyen": int}),
}

# type de contrepartie -> (table fille, champs à saisir)
TYPES_CONTREPARTIE = {
    "numerique": ("CONTREPARTIE_NUMERIQUE", {"format_fichier": texte, "taille_mo": nombre}),
    "physique": ("CONTREPARTIE_PHYSIQUE", {"poids_estime": nombre, "frais_livraison": nombre, "nom_transporteur": texte}),
}

CHAMPS_MEMBRE = {"nom": texte, "prenom": texte, "pays_residence": texte, "date_naissance": texte}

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
    cur.execute("""SELECT p.titre, p.description, p.date_lancement, p.objectif_financier, v.montant_collecte, pt.type_innovation, pa.medium_principal, ps.region_cible, i.nom
        FROM PROJET p
        JOIN V_MONTANT_COLLECTE v ON v.id_projet = p.id_projet
        LEFT JOIN PROJET_TECHNOLOGIQUE pt ON pt.id_projet = p.id_projet
        LEFT JOIN PROJET_ARTISTIQUE pa ON pa.id_projet = p.id_projet
        LEFT JOIN PROJET_SOCIAL ps ON ps.id_projet = p.id_projet
        LEFT JOIN INCUBATEUR i ON i.id_incubateur = p.id_incubateur
        WHERE p.id_projet = %s""", (id_projet,))
    projet = cur.fetchone()
    if projet is None:
        cur.close()
        print("Ce projet n'existe pas.")
        return
    cur.execute("""SELECT m.prenom, m.nom, pa.role FROM PARTICIPATION pa JOIN MEMBRE_EQUIPE m ON m.id_membre = pa.id_membre WHERE pa.id_projet = %s ORDER BY m.nom, m.prenom""", (id_projet,))
    equipe = cur.fetchall()
    cur.execute("""SELECT o.nom, o.pays_origine FROM SOUTIEN s JOIN ONG o ON o.numero_enregistrement = s.numero_enregistrement WHERE s.id_projet = %s ORDER BY o.nom""", (id_projet,))
    ongs = cur.fetchall()
    cur.close()

    titre, description, date_lancement, objectif, collecte, innovation, medium, region, incubateur = projet
    print(f"\n{titre}")
    print(description)
    if innovation is not None:
        print(f"Type : technologique ({innovation})")
    elif medium is not None:
        print(f"Type : artistique ({medium})")
    elif region is not None:
        print(f"Type : social ({region})")
    print(f"Date de lancement : {date_lancement:%d/%m/%Y}")
    print(f"Collecté : {collecte} € sur {objectif} €")
    print(f"Incubateur : {incubateur or 'aucun'}")
    print("Équipe :")
    for prenom, nom, role in equipe:
        print(f"- {prenom} {nom} ({role})")
    if ongs:
        print("ONG partenaires :")
        for nom, pays in ongs:
            print(f"- {nom} ({pays})")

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
    montant = float(input("Montant (€) : ").replace(",", "."))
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
        print("2. Voir les contreparties")
        print("3. Contribuer à un projet")
        print("4. Déposer un avis")
        print("5. Voir le détail d'un projet")
        print("0. Quitter")
        choix = input("Choix : ").strip()

        try:
            if choix == "0":
                return
            elif choix == "1":
                voir_projets(conn)
            elif choix == "2":
                voir_contreparties(conn)
            elif choix == "3":
                contribuer(conn, compte["pseudo"])
            elif choix == "4":
                deposer_avis(conn, compte["pseudo"])
            elif choix == "5":
                voir_detail_projet(conn)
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
    titre = input("Titre : ")
    description = input("Description : ")
    objectif = nombre(input("Objectif financier (€) : "))
    date_lancement = input("Date de lancement (AAAA-MM-JJ) : ")
    valeur = input(f"{colonne} : ")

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

def supprimer_projet(conn):
    voir_projets(conn)
    id_projet = int(input("Id du projet à supprimer : "))
    cur = conn.cursor()
    cur.execute("DELETE FROM PROJET WHERE id_projet = %s", (id_projet,))
    conn.commit()
    cur.close()
    print("Projet supprimé.")

def ajouter_membre(conn):
    nom = input("Nom : ")
    prenom = input("Prénom : ")
    pays = input("Pays de résidence : ")
    date_naissance = input("Date de naissance (AAAA-MM-JJ) : ")
    cur = conn.cursor()
    cur.execute("INSERT INTO MEMBRE_EQUIPE (nom, prenom, pays_residence, date_naissance) VALUES (%s, %s, %s, %s)", (nom, prenom, pays, date_naissance))
    conn.commit()
    cur.close()
    print("Membre ajouté.")

def saisir(champs, modification=False):
    valeurs = {}
    for colonne, conversion in champs.items():
        saisie = input(f"{colonne} : ").strip()
        if saisie or not modification:
            valeurs[colonne] = conversion(saisie)
    return valeurs

def inserer(cur, table, valeurs):
    cur.execute(f"INSERT INTO {table} ({', '.join(valeurs)}) VALUES ({', '.join(['%s'] * len(valeurs))})", tuple(valeurs.values()))

def modifier(cur, table, cle, identifiant, valeurs):
    if valeurs:
        cur.execute(f"UPDATE {table} SET {', '.join(f'{colonne} = %s' for colonne in valeurs)} WHERE {cle} = %s", (*valeurs.values(), identifiant))

def existe(cur, table, cle, identifiant):
    cur.execute(f"SELECT 1 FROM {table} WHERE {cle} = %s", (identifiant,))
    return cur.fetchone() is not None

def supprimer(cur, table, cle, identifiant):
    if input("Confirmer la suppression (o/n) : ").strip().lower() != "o":
        return "Suppression annulée."
    cur.execute(f"DELETE FROM {table} WHERE {cle} = %s", (identifiant,))
    return "Suppression effectuée."

def modifier_projet(conn):
    voir_projets(conn)
    id_projet = int(input("Id du projet à modifier : "))
    cur = conn.cursor()
    if not existe(cur, "PROJET", "id_projet", id_projet):
        print("Ce projet n'existe pas.")
        return
    lister(cur, "INCUBATEUR", "id_incubateur")
    print("Entrée pour garder la valeur actuelle, 'aucun' pour retirer l'incubateur.")
    champs = {"titre": texte, "description": texte, "objectif_financier": nombre, "date_lancement": texte,
              "id_incubateur": lambda saisie: None if saisie == "aucun" else int(saisie)}
    modifier(cur, "PROJET", "id_projet", id_projet, saisir(champs, modification=True))
    for table, colonne in TYPES_PROJET.values():
        if existe(cur, table, "id_projet", id_projet):
            modifier(cur, table, "id_projet", id_projet, saisir({colonne: texte}, modification=True))
    conn.commit()
    cur.close()
    print("Projet modifié.")

def gerer_equipe(conn):
    voir_projets(conn)
    id_projet = int(input("Id du projet : "))
    cur = conn.cursor()
    if not existe(cur, "PROJET", "id_projet", id_projet):
        print("Ce projet n'existe pas.")
        return
    cur.execute("SELECT m.id_membre, m.prenom, m.nom, pa.role FROM PARTICIPATION pa JOIN MEMBRE_EQUIPE m ON m.id_membre = pa.id_membre WHERE pa.id_projet = %s ORDER BY m.id_membre", (id_projet,))
    equipe = cur.fetchall()
    print("\nÉquipe du projet :")
    for ligne in equipe:
        print(*ligne, sep=" | ")
    action = input("1. Ajouter un membre / 2. Changer un rôle / 3. Retirer un membre : ").strip()
    if action not in ("1", "2", "3"):
        print("Invalide")
        return
    if action == "1":
        lister(cur, "MEMBRE_EQUIPE", "id_membre")
    id_membre = int(input("Id du membre : "))
    if action != "1" and id_membre not in [ligne[0] for ligne in equipe]:
        print("Ce membre ne fait pas partie de l'équipe.")
        return
    if action == "3":
        if len(equipe) == 1:
            print("Impossible : un projet doit garder au moins un membre.")
            return
        cur.execute("DELETE FROM PARTICIPATION WHERE id_projet = %s AND id_membre = %s", (id_projet, id_membre))
    else:
        role = ROLES_EQUIPE.get(input("Rôle (1. chefDeProjet / 2. developpeur / 3. designer / 4. communityManager) : ").strip())
        if role is None:
            print("Rôle invalide.")
            return
        if action == "1":
            cur.execute("INSERT INTO PARTICIPATION (id_projet, id_membre, role) VALUES (%s, %s, %s)", (id_projet, id_membre, role))
        else:
            cur.execute("UPDATE PARTICIPATION SET role = %s WHERE id_projet = %s AND id_membre = %s", (role, id_projet, id_membre))
    conn.commit()
    cur.close()
    print("Équipe mise à jour.")

def gerer_membres(conn):
    cur = conn.cursor()
    lister(cur, "MEMBRE_EQUIPE", "id_membre")
    action = input("1. Ajouter / 2. Modifier / 3. Supprimer : ").strip()
    if action == "1":
        ajouter_membre(conn)
        return
    if action not in ("2", "3"):
        print("Invalide")
        return
    id_membre = int(input("Id du membre : "))
    if not existe(cur, "MEMBRE_EQUIPE", "id_membre", id_membre):
        print("Ce membre n'existe pas.")
        return
    if action == "2":
        print("Entrée pour garder la valeur actuelle.")
        modifier(cur, "MEMBRE_EQUIPE", "id_membre", id_membre, saisir(CHAMPS_MEMBRE, modification=True))
        message = "Membre modifié."
    else:
        # un projet doit garder au moins un membre
        cur.execute("""SELECT p.titre FROM PARTICIPATION pa JOIN PROJET p ON p.id_projet = pa.id_projet
            WHERE pa.id_membre = %s
            AND NOT EXISTS (SELECT 1 FROM PARTICIPATION autre WHERE autre.id_projet = pa.id_projet AND autre.id_membre <> pa.id_membre)
            ORDER BY p.titre""", (id_membre,))
        projets = [titre for (titre,) in cur.fetchall()]
        if projets:
            print("Impossible : ce membre est le seul de l'équipe de", ", ".join(projets))
            return
        message = supprimer(cur, "MEMBRE_EQUIPE", "id_membre", id_membre)
    conn.commit()
    cur.close()
    print(message)

def gerer_soutiens(conn):
    cur = conn.cursor()
    lister(cur, "ONG", "nom")
    cur.execute("SELECT p.id_projet, p.titre, s.numero_enregistrement FROM PROJET p JOIN PROJET_SOCIAL ps ON ps.id_projet = p.id_projet LEFT JOIN SOUTIEN s ON s.id_projet = p.id_projet ORDER BY p.id_projet")
    print("\nProjet social | Titre | ONG qui le soutient")
    for id_projet, titre, numero in cur.fetchall():
        print(f"{id_projet} | {titre} | {numero or 'aucune'}")
    action = input("1. Ajouter un soutien / 2. Retirer un soutien : ").strip()
    if action not in ("1", "2"):
        print("Invalide")
        return
    id_projet = int(input("Id du projet social : "))
    numero = input("Numéro d'enregistrement de l'ONG : ").strip()
    if action == "1":
        cur.execute("INSERT INTO SOUTIEN (id_projet, numero_enregistrement) VALUES (%s, %s)", (id_projet, numero))
    else:
        cur.execute("DELETE FROM SOUTIEN WHERE id_projet = %s AND numero_enregistrement = %s", (id_projet, numero))
    modifie = cur.rowcount == 1
    conn.commit()
    cur.close()
    print("Soutien mis à jour." if modifie else "Ce soutien n'existe pas.")

def gerer_partenaires(conn):
    choix = input("1. Incubateurs / 2. ONG / 3. Transporteurs / 4. Soutiens des ONG aux projets sociaux : ").strip()
    if choix == "4":
        gerer_soutiens(conn)
        return
    if choix not in PARTENAIRES:
        print("Invalide")
        return
    table, cle, champs = PARTENAIRES[choix]
    cur = conn.cursor()
    lister(cur, table, cle)
    action = input("1. Ajouter / 2. Modifier / 3. Supprimer : ").strip()
    if action == "1":
        inserer(cur, table, saisir(champs))
        message = "Partenaire ajouté."
    elif action in ("2", "3"):
        identifiant = input(f"{cle} du partenaire : ").strip()
        if not existe(cur, table, cle, identifiant):
            message = "Ce partenaire n'existe pas."
        elif action == "2":
            print("Entrée pour garder la valeur actuelle.")
            modifier(cur, table, cle, identifiant, saisir(champs, modification=True))
            message = "Partenaire modifié."
        else:
            message = supprimer(cur, table, cle, identifiant)
    else:
        message = "Invalide"
    conn.commit()
    cur.close()
    print(message)

def gerer_contreparties(conn):
    voir_contreparties(conn)
    action = input("1. Ajouter / 2. Modifier / 3. Supprimer : ").strip()
    cur = conn.cursor()
    if action == "1":
        type_contrepartie = input("Type (numerique / physique) : ").strip()
        if type_contrepartie not in TYPES_CONTREPARTIE:
            print("Type invalide.")
            return
        table, champs = TYPES_CONTREPARTIE[type_contrepartie]
        if type_contrepartie == "physique":
            lister(cur, "TRANSPORTEUR", "nom")
        libelle = texte(input("libelle : ").strip())
        valeurs = saisir(champs)
        cur.execute("INSERT INTO CONTREPARTIE (libelle) VALUES (%s) RETURNING id_contrepartie", (libelle,))
        inserer(cur, table, {"id_contrepartie": cur.fetchone()[0], **valeurs})
        message = "Contrepartie ajoutée."
    elif action in ("2", "3"):
        id_contrepartie = int(input("Id de la contrepartie : "))
        if not existe(cur, "CONTREPARTIE", "id_contrepartie", id_contrepartie):
            message = "Cette contrepartie n'existe pas."
        elif action == "2":
            print("Entrée pour garder la valeur actuelle.")
            modifier(cur, "CONTREPARTIE", "id_contrepartie", id_contrepartie, saisir({"libelle": texte}, modification=True))
            for table, champs in TYPES_CONTREPARTIE.values():
                if existe(cur, table, "id_contrepartie", id_contrepartie):
                    modifier(cur, table, "id_contrepartie", id_contrepartie, saisir(champs, modification=True))
            message = "Contrepartie modifiée."
        else:
            message = supprimer(cur, "CONTREPARTIE", "id_contrepartie", id_contrepartie)
    else:
        message = "Invalide"
    conn.commit()
    cur.close()
    print(message)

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
                sous_choix = input("1. Ajouter un projet / 2. Supprimer un projet / 3. Modifier un projet / 4. Gérer l'équipe d'un projet : ").strip()
                if sous_choix == "1":
                    ajouter_projet(conn)
                elif sous_choix == "2":
                    supprimer_projet(conn)
                elif sous_choix == "3":
                    modifier_projet(conn)
                elif sous_choix == "4":
                    gerer_equipe(conn)
                else:
                    print("Invalide")
            elif choix == "2":
                gerer_membres(conn)
            elif choix == "3":
                gerer_partenaires(conn)
            elif choix == "4":
                gerer_contreparties(conn)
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
