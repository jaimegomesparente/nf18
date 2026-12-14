from getpass import getpass
import psycopg2
from base_donnees import connecter, charger_comptes

ROLES = ("admin", "utilisateur")

ROLES_EQUIPE = {"1": "chefDeProjet", "2": "developpeur", "3": "designer", "4": "communityManager"}

# type de projet -> (table fille, attribut spécifique)
TYPES_PROJET = {
    "technologique": ("PROJET_TECHNOLOGIQUE", "type_innovation"),
    "artistique": ("PROJET_ARTISTIQUE", "medium_principal"),
    "social": ("PROJET_SOCIAL", "region_cible"),
}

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
    objectif = float(input("Objectif financier (€) : "))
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

        if choix == "0":
            return
        elif choix == "1":
            sous_choix = input("1. Ajouter un projet / 2. Supprimer un projet : ").strip()
            if sous_choix == "1":
                ajouter_projet(conn)
            elif sous_choix == "2":
                supprimer_projet(conn)
            else:
                print("Invalide")
        elif choix == "2":
            ajouter_membre(conn)
        elif choix in ("3", "4", "5"):
            print("A RAJOUTER")
        else:
            print("Invalide")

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
