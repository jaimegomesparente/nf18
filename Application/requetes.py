from base_donnees import lister

def demander(libelle, defaut):
    return input(f"{libelle} [{defaut}] : ").strip() or defaut

def afficher(cur):
    lignes = cur.fetchall()
    print()
    print(*(colonne.name for colonne in cur.description), sep=" | ")
    for ligne in lignes:
        print(*ligne, sep=" | ")
    if not lignes:
        print("Aucun résultat.")

def projets_avec_membres(conn):
    cur = conn.cursor()
    lister(cur, "MEMBRE_EQUIPE", "id_membre")
    type_projet = demander("Type de projet (technologique / artistique / social / tous)", "artistique")
    if type_projet not in ("technologique", "artistique", "social", "tous"):
        print("Type invalide.")
        return
    prenom1 = demander("Prénom du membre 1", "Hideo")
    nom1 = demander("Nom du membre 1", "Kojima")
    prenom2 = demander("Prénom du membre 2", "Yoji")
    nom2 = demander("Nom du membre 2", "Shinkawa")
    table = "PROJET" if type_projet == "tous" else f"PROJET_{type_projet.upper()}"
    cur.execute(f"""SELECT p.id_projet, p.titre, p.objectif_financier, v.montant_collecte
        FROM PROJET p
        JOIN V_MONTANT_COLLECTE v ON v.id_projet = p.id_projet
        WHERE v.montant_collecte > p.objectif_financier
        AND p.id_projet IN (SELECT id_projet FROM {table})
        AND p.id_projet IN (SELECT pa.id_projet FROM PARTICIPATION pa JOIN MEMBRE_EQUIPE m ON m.id_membre = pa.id_membre WHERE m.prenom = %s AND m.nom = %s)
        AND p.id_projet IN (SELECT pa.id_projet FROM PARTICIPATION pa JOIN MEMBRE_EQUIPE m ON m.id_membre = pa.id_membre WHERE m.prenom = %s AND m.nom = %s)
        ORDER BY p.id_projet""", (prenom1, nom1, prenom2, nom2))
    afficher(cur)
    cur.close()

def moyenne_notes_ong(conn):
    cur = conn.cursor()
    lister(cur, "ONG", "nom")
    ong = demander("Nom de l'ONG", "Amnesty International")
    montant = float(demander("Contribution supérieure à (€)", "50").replace(",", "."))
    cur.execute("""SELECT ROUND(AVG(a.note), 2) AS moyenne_notes, COUNT(*) AS nb_avis
        FROM AVIS a
        WHERE a.id_projet IN (SELECT s.id_projet FROM SOUTIEN s JOIN ONG o ON o.numero_enregistrement = s.numero_enregistrement WHERE o.nom = %s)
        AND EXISTS (SELECT 1 FROM CONTRIBUTION c WHERE c.pseudo = a.pseudo AND c.id_projet = a.id_projet AND c.montant > %s)
        HAVING COUNT(*) > 0""", (ong, montant))
    afficher(cur)
    cur.close()

def utilisateurs_par_transporteur(conn):
    cur = conn.cursor()
    lister(cur, "TRANSPORTEUR", "nom")
    transporteur = demander("Nom du transporteur", "Chronopost")
    cur.execute("""SELECT p.id_projet, p.titre, COUNT(DISTINCT c.pseudo) AS nb_utilisateurs
        FROM PROJET p
        LEFT JOIN (CONTRIBUTION c JOIN CONTREPARTIE_PHYSIQUE cp ON cp.id_contrepartie = c.id_contrepartie AND cp.nom_transporteur = %s) ON c.id_projet = p.id_projet
        WHERE p.id_incubateur IS NOT NULL
        GROUP BY p.id_projet, p.titre
        ORDER BY p.id_projet""", (transporteur,))
    afficher(cur)
    cur.close()

def menu_requetes(conn):
    print("\n1. Projets réunissant deux membres et ayant dépassé leur objectif")
    print("2. Moyenne des notes des projets soutenus par une ONG")
    print("3. Utilisateurs ayant choisi une contrepartie d'un transporteur, par projet incubé")
    choix = input("Requête : ").strip()
    print("Entrée pour garder la valeur entre crochets.")
    if choix == "1":
        projets_avec_membres(conn)
    elif choix == "2":
        moyenne_notes_ong(conn)
    elif choix == "3":
        utilisateurs_par_transporteur(conn)
    else:
        print("Invalide")
