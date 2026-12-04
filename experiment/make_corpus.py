"""Build examples/nebula-xl: the 27 documents of examples/nebula, unchanged, plus 243 generated ones.

    python experiment/make_corpus.py

The 27 original documents carry every fact of the grading grid. The generated
documents describe other parts of the same fictional project and are checked
never to state, restate or contradict a graded fact, so the two tasks keep the
same ground truth at ten times the size. Generation is seeded: same output every run.
"""

from __future__ import annotations

import json
import random
import re
import shutil
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
SOURCE = PROJECT / "examples" / "nebula"
TARGET = PROJECT / "examples" / "nebula-xl"
RNG = random.Random(20261130)

# Keys of the graded facts (and of the deliberately missing one): none may appear in a generated document.
FORBIDDEN = re.compile(
    r"classement|\bsaison|leaderboard|trade|échange|idempot|outbox|economy_audit|locked|flagd|250 ms|"
    r"problem\+json|scopes\.yaml|match\.finished|match_id|testcontainers|\bpact\b|expand|400 jours|35 jours|"
    r"24 mois|72 h|profile\.deleted|curseur|zset|inventory:|test de charge|display_name|pseudonyme",
    re.IGNORECASE,
)

generated: list[tuple[str, str, str, str]] = []  # id, path, description, content


def fill(template: str, **context: str) -> str:
    """Resolve {n:lo-hi} (random integer) and {pick:a|b|c} (random choice), then named fields."""
    template = re.sub(r"\{n:(\d+)-(\d+)\}", lambda m: str(RNG.randint(int(m[1]), int(m[2]))), template)
    template = re.sub(r"\{pick:([^}]+)\}", lambda m: RNG.choice(m[1].split("|")), template)
    for key, value in context.items():
        template = template.replace("{" + key + "}", value)
    return template


def add(doc_id: str, path: str, description: str, lines: list[str]) -> None:
    # The usual housekeeping footer of a maintained document; it also brings the
    # generated documents to about the same length as the original ones.
    footer = [
        "", "## Suivi du document", "",
        fill("- Responsable : équipe {pick:plateforme|social|économie|client|moteur|données|outillage}."),
        fill("- Dernière relecture : {pick:janvier|avril|juillet|octobre} 2026 ; prochaine relecture dans {pick:3|6|12} mois."),
        f"- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `{doc_id}`.",
        fill("- Historique : {n:2-14} révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt."),
    ]
    generated.append((doc_id, path, description, "\n".join(lines + footer).rstrip() + "\n"))


def generic(folder: str, prefix: str, label: str, items: list[tuple[str, str]], pool: list[str], count: int = 6) -> None:
    for slug, title in items:
        lines = [f"# {title}", "", f"Ce document fixe les règles du projet Nébula Arena pour le sujet « {title[0].lower()}{title[1:]} ».", ""]
        lines += ["- " + fill(template, slug=slug, title=title) for template in RNG.sample(pool, min(count, len(pool)))]
        add(f"{prefix}-{slug}", f"docs/{folder}/{slug}.md", f"{label} : {title[0].lower()}{title[1:]}", lines)


# --- Services: one sheet, one runbook and one schema document each -------------------------------

SERVICES = [
    # folder slug, key, service, title, purpose, table 1, table 2, limit
    ("amis", "friends", "friend-svc", "amis", "Gère les listes d'amis et les demandes d'ami.", "friendships", "friend_requests", "Un joueur a au plus 200 amis."),
    ("guildes", "guilds", "guild-svc", "guildes", "Gère les guildes, leurs rôles et leurs invitations.", "guilds", "guild_members", "Une guilde compte au plus 50 membres."),
    ("chat", "chat", "chat-svc", "chat", "Achemine les messages des salons et les messages privés.", "channels", "messages", "Un message fait au plus 500 caractères."),
    ("presence", "presence", "presence-svc", "présence", "Indique quels joueurs sont en ligne et dans quelle activité.", "sessions", "heartbeats", "Un joueur muet depuis 90 secondes est considéré hors ligne."),
    ("groupes", "parties", "party-svc", "groupes", "Forme les groupes de joueurs avant l'entrée en file d'attente.", "parties", "party_members", "Un groupe compte au plus 4 joueurs."),
    ("voix", "voice", "voice-svc", "voix", "Ouvre et ferme les canaux vocaux des groupes.", "voice_rooms", "voice_tokens", "Un canal vocal est fermé après 10 minutes sans participant."),
    ("moderation", "moderation", "moderation-svc", "modération", "Reçoit les signalements et applique les sanctions.", "reports", "sanctions", "Un joueur peut envoyer 10 signalements par jour."),
    ("succes", "achievements", "achievement-svc", "succès", "Enregistre les succès débloqués par les joueurs.", "achievements", "player_achievements", "Le jeu compte 180 succès."),
    ("quetes", "quests", "quest-svc", "quêtes", "Distribue les quêtes quotidiennes et suit leur avancement.", "quests", "quest_progress", "Trois quêtes sont proposées par jour et par joueur."),
    ("courrier", "mail", "mail-svc", "courrier", "Délivre les annonces système dans la boîte de réception du joueur.", "mailboxes", "mail_items", "Une annonce non lue expire après 45 jours."),
    ("portefeuille", "wallet", "wallet-svc", "portefeuille", "Tient les soldes de monnaie virtuelle des joueurs. Il ne propose aucun transfert entre joueurs.", "wallets", "wallet_entries", "Un solde ne peut pas dépasser 9 999 999 éclats."),
    ("paiements", "payments", "payment-svc", "paiements", "Traite les achats en argent réel auprès du prestataire de paiement.", "orders", "refunds", "Une commande non confirmée est annulée après 30 minutes."),
    ("localisation", "l10n", "l10n-svc", "localisation", "Sert les textes traduits aux clients et aux autres services.", "bundles", "strings", "Un lot de textes pèse au plus 2 Mo."),
    ("configuration", "config", "config-svc", "configuration", "Distribue les paramètres distants aux clients et aux serveurs de jeu.", "settings", "setting_versions", "Un paramètre modifié est visible en moins de 60 secondes."),
    ("rediffusions", "replays", "replay-svc", "rediffusions", "Stocke les fichiers de rediffusion des parties.", "replay_files", "replay_shares", "Une rediffusion est supprimée après 21 jours."),
    ("spectateur", "spectator", "spectator-svc", "spectateur", "Fournit le flux différé destiné aux spectateurs.", "streams", "viewers", "Le flux spectateur est différé de 120 secondes."),
    ("regions", "regions", "region-svc", "régions", "Choisit la région d'accueil d'un joueur selon sa latence.", "regions", "latency_probes", "Une région est écartée au-delà de 140 ms de latence."),
    ("flotte", "fleet", "fleet-svc", "flotte", "Alloue les serveurs de jeu Unreal aux parties.", "hosts", "allocations", "Un serveur de jeu héberge une seule partie à la fois."),
    ("telemetrie", "telemetry", "telemetry-svc", "télémétrie", "Collecte les mesures techniques envoyées par les clients.", "batches", "sources", "Un client envoie au plus un lot toutes les 30 secondes."),
    ("plantages", "crashes", "crash-svc", "plantages", "Reçoit et regroupe les rapports de plantage du client.", "crash_reports", "crash_groups", "Un rapport de plantage pèse au plus 5 Mo."),
    ("mises-a-jour", "patcher", "patch-svc", "mises à jour", "Publie les manifestes de mise à jour du client.", "builds", "manifests", "Trois versions du client restent téléchargeables."),
    ("joueurs-artificiels", "bots", "bot-svc", "joueurs artificiels", "Fournit les joueurs artificiels des parties d'entraînement.", "bot_profiles", "bot_sessions", "Une partie d'entraînement accueille au plus 7 joueurs artificiels."),
    ("rotation-arenes", "maps", "map-svc", "rotation des arènes", "Décide de la rotation des arènes proposées.", "rotations", "map_votes", "La rotation change toutes les 6 heures."),
    ("tutoriel", "tutorial", "tutorial-svc", "tutoriel", "Suit la progression des nouveaux joueurs dans le tutoriel.", "tutorial_steps", "tutorial_progress", "Le tutoriel compte 9 étapes."),
    ("assistance", "support", "support-svc", "assistance", "Gère les demandes d'assistance des joueurs.", "tickets", "ticket_messages", "Une demande reçoit une première réponse sous 48 heures."),
    ("parrainage", "referrals", "referral-svc", "parrainage", "Suit les parrainages entre joueurs.", "referral_codes", "referrals", "Un joueur peut parrainer 10 personnes."),
    ("sondages", "surveys", "survey-svc", "sondages", "Propose de courts sondages en fin de partie.", "surveys", "survey_answers", "Un joueur voit au plus un sondage par semaine."),
]

for slug, key, service, title, purpose, table1, table2, limit in SERVICES:
    add(f"svc-{key}", f"docs/services/{slug}.md", f"Fiche {service} : {title}", [
        f"# Service {title} (`{service}`)", "", purpose, "",
        f"## Données (schéma `{key}`)", "",
        f"- `{table1}` : données principales.",
        f"- `{table2}` : données associées.", "",
        "## API", "",
        fill("- `GET /v2/{key}` : lecture, réponse mise en cache {n:15-240} secondes.", key=key),
        f"- `POST /v2/{key}` : création ou modification.", "",
        "## Événements publiés", "",
        f"`{key}.created`, `{key}.updated`.", "",
        "## Limite", "", limit,
    ])
    add(f"runbook-{key}", f"docs/ops/runbooks/{slug}.md", f"Runbook {service} : alertes, seuils, redémarrage", [
        f"# Runbook `{service}`", "",
        fill("- Alerte « taux d'erreurs » : seuil de {n:2-5} % sur {n:5-15} minutes ; vérifier d'abord le dernier déploiement."),
        fill("- Alerte « latence » : p95 supérieur à {n:4-9}00 ms pendant {n:5-20} minutes."),
        fill("- Redémarrage : `kubectl rollout restart deploy/{service}` ; compter environ {n:20-90} secondes.", service=service),
        fill("- Dépendances : MariaDB (schéma `{key}`), Redis, `gateway`.", key=key),
        f"- Tableau de bord : `grafana/d/{service}`.",
        fill("- Contact : équipe {pick:social|plateforme|économie|expérience joueur}, canal `#nebula-{key}`.", key=key),
    ])
    add(f"schema-{key}", f"docs/data/schemas/{slug}.md", f"Schéma {key} : tables, index, purge", [
        f"# Schéma `{key}` (MariaDB)", "",
        f"- Propriétaire : `{service}`.",
        fill("- Tables : `{t1}` (environ {n:1-90} millions de lignes), `{t2}` (environ {n:1-400} millions).", t1=table1, t2=table2),
        f"- Index principaux : `{table1}(id)`, `{table2}(created_at)`.",
        fill("- Croissance : environ {n:1-9} % par mois."),
        fill("- Purge : les lignes de `{t2}` de plus de {pick:30|60|90|120|180} jours sont supprimées chaque nuit.", t2=table2),
    ])

# --- Client screens ------------------------------------------------------------------------------

SCREENS = [
    ("hud", "Affichage tête haute", "montrer la santé, les munitions et la mini-carte pendant la partie"),
    ("menu-principal", "Menu principal", "donner accès aux modes de jeu, à la boutique et au profil"),
    ("ecran-chargement", "Écran de chargement", "faire patienter pendant le chargement d'une arène"),
    ("parametres", "Paramètres", "régler l'image, le son et les commandes"),
    ("selection-personnage", "Sélection du personnage", "choisir son personnage avant la partie"),
    ("vote-arene", "Vote d'arène", "voter pour la prochaine arène"),
    ("boutique-ui", "Écran boutique", "présenter les offres et confirmer un achat"),
    ("inventaire-ui", "Écran inventaire", "parcourir et équiper les objets possédés"),
    ("profil-ui", "Écran profil", "afficher le nom du joueur, sa région et ses succès"),
    ("amis-ui", "Liste d'amis", "inviter, accepter et retirer des amis"),
    ("chat-ui", "Fenêtre de discussion", "lire et écrire dans les salons"),
    ("notifications-ui", "Centre de notifications", "regrouper les annonces et les invitations"),
    ("tutoriel-ui", "Bulles du tutoriel", "guider le nouveau joueur pas à pas"),
    ("rediffusions-ui", "Lecteur de rediffusions", "revoir une partie avec une caméra libre"),
    ("spectateur-ui", "Mode spectateur", "suivre une partie sans y participer"),
    ("accessibilite", "Accessibilité", "adapter l'interface aux besoins visuels, auditifs et moteurs"),
    ("manette", "Commandes à la manette", "définir l'action de chaque bouton"),
    ("clavier-souris", "Commandes au clavier et à la souris", "définir les raccourcis par défaut"),
    ("file-attente-ui", "Écran de file d'attente", "indiquer le temps d'attente estimé"),
    ("reconnexion", "Reconnexion", "ramener le joueur dans sa partie après une coupure"),
    ("fin-de-partie", "Écran de fin de partie", "résumer la partie qui vient de se terminer"),
    ("polices", "Typographie", "fixer les polices et les tailles de texte"),
    ("icones", "Iconographie", "fixer le style et les tailles des icônes"),
    ("couleurs", "Couleurs d'interface", "fixer la palette de l'interface"),
]
for slug, title, role in SCREENS:
    add(f"ui-{slug}", f"docs/client/{slug}.md", f"Interface client : {title[0].lower()}{title[1:]}", [
        f"# {title} (interface client)", "",
        f"- Rôle : {role}.",
        fill("- Mise en page : {n:2-6} zones, marges de {pick:16|24|32} px."),
        fill("- Navigation : accessible en {n:1-3} actions depuis le menu principal."),
        f"- États prévus : chargement, vide, erreur ; maquettes dans `figma/{slug}`.",
        fill("- Affichage en moins de {n:2-9}00 ms sur la configuration minimale."),
    ])

# --- Gameplay ------------------------------------------------------------------------------------

ARENAS = [("forge", "Forge d'Halcyon"), ("jardins", "Jardins suspendus"), ("quai-7", "Quai 7"), ("observatoire", "Observatoire"),
          ("citerne", "Citerne"), ("canopee", "Canopée"), ("reacteur", "Réacteur"), ("epave", "Épave du Meridian")]
for slug, title in ARENAS:
    add(f"arena-{slug}", f"docs/gameplay/arenes/{slug}.md", f"Arène {title} : dimensions, apparitions, éléments", [
        f"# Arène : {title}", "",
        fill("- Dimensions : {n:60-140} m sur {n:40-110} m, sur {n:1-3} niveaux."),
        fill("- Points d'apparition : {n:6-16}, répartis en deux camps."),
        fill("- Éléments interactifs : {n:2-8} ({pick:portes|ascenseurs|plateformes mobiles|ventilateurs})."),
        fill("- Manche type : {n:3-8} minutes."),
        fill("- Budget : {n:150-400} Mo de textures."),
    ])
MODES = [("duel", "Duel"), ("escouade", "Escouade"), ("capture", "Capture"), ("domination", "Domination"), ("survie", "Survie"), ("entrainement", "Entraînement")]
for slug, title in MODES:
    add(f"mode-{slug}", f"docs/gameplay/modes/{slug}.md", f"Mode {title} : règles, durée, effectifs", [
        f"# Mode de jeu : {title}", "",
        fill("- Effectif : {n:1-5} contre {n:1-5}."),
        fill("- Durée maximale : {n:5-20} minutes."),
        fill("- Condition de victoire : premier camp à {n:3-200} points."),
        fill("- Réapparition après {n:3-12} secondes."),
    ])
HEROES = ["Vesper", "Kael", "Onyx", "Lumen", "Brisa", "Thorne", "Ilya", "Marek", "Sable", "Nox"]
for name in HEROES:
    add(f"hero-{name.lower()}", f"docs/gameplay/personnages/{name.lower()}.md", f"Personnage {name} : rôle, statistiques, compétence", [
        f"# Personnage : {name}", "",
        fill("- Rôle : {pick:assaut|soutien|défense|éclaireur}."),
        fill("- Points de vie : {n:80-250}."),
        fill("- Vitesse de déplacement : {n:4-8},{n:0-9} m/s."),
        fill("- Compétence : {pick:bouclier|ruée|soin de zone|leurre|grappin}, temps de recharge de {n:6-30} secondes."),
    ])

# --- Generic areas -------------------------------------------------------------------------------

generic("art", "art", "Art", [
    ("modelisation-personnages", "Modélisation des personnages"), ("textures", "Textures"), ("eclairage", "Éclairage"),
    ("effets-visuels", "Effets visuels"), ("animations", "Animations"), ("squelettes", "Squelettes d'animation"),
    ("environnements", "Environnements"), ("niveaux-de-detail", "Niveaux de détail"), ("shaders", "Shaders"),
    ("concepts", "Concepts"), ("capture-mouvement", "Capture de mouvement"), ("export", "Export des ressources"),
], [
    "Fichiers sources dans `art/{slug}/`, exportés au format {pick:FBX|PNG 16 bits|EXR|glTF}.",
    "Budget : {n:6-40} Mo par élément livré.",
    "Chaque livraison est validée par la direction artistique sous {n:2-5} jours ouvrés.",
    "Nommage : `{pick:chr|env|fx|prop}_{slug}_<nom>_v<nn>`.",
    "Outil de référence : {pick:Blender 4|Substance Painter|Houdini|Maya}.",
    "Une revue d'équipe a lieu le {pick:lundi|mercredi|vendredi} à {n:9-16} h.",
    "Résolution de travail : {pick:2|4|8} K, réduite à l'export.",
])
generic("audio", "audio", "Audio", [
    ("musique", "Musique"), ("effets-sonores", "Effets sonores"), ("voix", "Voix"), ("mixage", "Mixage"),
    ("spatialisation", "Spatialisation"), ("ambiances", "Ambiances"), ("sons-interface", "Sons d'interface"),
    ("compression-audio", "Compression audio"),
], [
    "Fichiers sources en WAV 48 kHz, rangés dans `audio/{slug}/`.",
    "Niveau cible : -{n:12-20} LUFS.",
    "Budget mémoire : {n:10-60} Mo.",
    "Validation par le responsable audio avant intégration.",
    "Au plus {n:4-16} sons joués en même temps pour cette catégorie.",
    "Outil : {pick:Reaper|Wwise|`sndpack`}.",
])
generic("outils", "tool", "Outil", [
    ("build-client", "Construction du client"), ("build-serveur", "Construction des serveurs de jeu"),
    ("integration-continue", "Intégration continue"), ("plugins-editeur", "Extensions de l'éditeur"), ("linter", "Analyse statique"),
    ("generateur-code", "Générateur de code"), ("profilage", "Profilage"), ("debug-reseau", "Débogage réseau"),
    ("console-admin", "Console d'administration"), ("scripts-donnees", "Scripts de données"),
    ("images-docker", "Images Docker"), ("bac-a-sable", "Bac à sable local"),
], [
    "Commande : `make {slug}`.",
    "Durée habituelle : {n:2-25} minutes.",
    "Déclenché {pick:à chaque fusion sur `main`|chaque nuit à 01 h 00|à la demande}.",
    "Résultat écrit dans `build/{slug}/`.",
    "Responsable : équipe {pick:outillage|plateforme|moteur}.",
    "En cas d'échec, relancer une fois avant d'ouvrir un ticket.",
    "Version minimale requise : {n:2-9}.{n:0-9}.",
])
generic("ops", "ops", "Exploitation", [
    ("certificats", "Certificats TLS"), ("dns", "DNS"), ("cdn", "Réseau de diffusion de contenu"),
    ("capacite", "Planification de capacité"), ("couts", "Suivi des coûts"), ("secrets", "Rotation des secrets"),
    ("pare-feu", "Pare-feu"), ("journaux", "Collecte des journaux"), ("supervision", "Supervision"),
    ("kubernetes", "Grappes Kubernetes"), ("reseau", "Réseau"), ("stockage-objets", "Stockage objet"),
    ("environnements", "Environnements"), ("acces-production", "Accès à la production"),
], [
    "Responsable : équipe plateforme, canal `#nebula-ops`.",
    "Vérification automatique toutes les {n:5-60} minutes.",
    "Alerte envoyée {n:7-30} jours avant l'échéance.",
    "Procédure détaillée dans le wiki d'exploitation, page « {title} ».",
    "Revue {pick:mensuelle|trimestrielle|semestrielle} avec l'équipe sécurité.",
    "Budget alloué : {n:2-40} k€ par mois.",
    "Tout changement passe par une demande validée par deux personnes.",
])
generic("equipe", "team", "Équipe", [
    ("rituels", "Rituels d'équipe"), ("revue-de-code", "Revue de code"), ("conventions-commits", "Conventions de commit"),
    ("definition-de-fini", "Définition de « fini »"), ("estimation", "Estimation"), ("retrospectives", "Rétrospectives"),
    ("teletravail", "Télétravail"), ("materiel", "Matériel"), ("glossaire", "Glossaire"), ("formation", "Formation"),
], [
    "S'applique à toute l'équipe, backend comme client.",
    "Durée : {n:15-90} minutes.",
    "Fréquence : {pick:chaque semaine|toutes les deux semaines|chaque mois}.",
    "Animation à tour de rôle.",
    "Le compte rendu est publié dans `#nebula-equipe` sous {n:1-3} jours.",
    "Révisé chaque {pick:trimestre|semestre}.",
])
generic("juridique", "legal", "Juridique", [
    ("conditions-utilisation", "Conditions d'utilisation"), ("licences-tierces", "Licences tierces"), ("age-minimum", "Âge minimum"),
    ("marques", "Marques"), ("contrats-partenaires", "Contrats partenaires"), ("propriete-intellectuelle", "Propriété intellectuelle"),
], [
    "Document tenu par le service juridique ; dernière révision en {pick:mars|juin|octobre} 2026.",
    "Toute modification est validée par un juriste avant publication.",
    "Délai de réponse du service juridique : {n:3-15} jours ouvrés.",
    "Version applicable : {n:2-9}.{n:0-9}.",
    "Contact : `juridique@nebula.example`.",
])
generic("qualite", "qa", "Qualité", [
    ("plan-test-client", "Plan de test du client"), ("compatibilite-materiel", "Compatibilité matérielle"),
    ("performance-client", "Performance du client"), ("tests-localisation", "Tests de localisation"),
    ("certification-consoles", "Certification consoles"), ("beta-fermee", "Bêta fermée"),
    ("regression-visuelle", "Régression visuelle"), ("reseau-degrade", "Tests en réseau dégradé"), ("triage-anomalies", "Triage des anomalies"),
], [
    "Campagne exécutée avant chaque version majeure du client.",
    "Durée : {n:2-10} jours pour {n:2-6} testeurs.",
    "Matrice de {n:6-40} configurations.",
    "Les anomalies sont saisies avec une gravité de S1 à S4.",
    "Critère de sortie : aucune anomalie S1 ouverte, au plus {n:2-9} anomalies S2.",
    "Résultats publiés dans `#nebula-qa`.",
])
generic("data", "data", "Données", [
    ("ab-testing", "Tests A/B"), ("tableaux-produit", "Tableaux de bord produit"), ("dictionnaire-evenements", "Dictionnaire des événements"),
    ("qualite-donnees", "Qualité des données"), ("segmentation", "Segmentation des joueurs"),
    ("retention-joueurs", "Rétention des joueurs (taux de retour)"), ("previsions-charge", "Prévisions de fréquentation"),
], [
    "Tenu par l'équipe données ; actualisé {pick:chaque jour|chaque semaine}.",
    "Source : l'entrepôt de données, jamais les bases de production.",
    "Seuil de confiance retenu : {n:90-99} %.",
    "Échantillon minimal : {n:2-50} 000 joueurs.",
    "Les résultats sont présentés en revue produit le {pick:mardi|jeudi}.",
    "Indicateurs suivis à 1, 7 et 30 jours après l'inscription.",
])
generic("securite", "sec", "Sécurité", [
    ("vulnerabilites", "Gestion des vulnérabilités"), ("tests-intrusion", "Tests d'intrusion"), ("durcissement", "Durcissement des serveurs"),
    ("chiffrement", "Chiffrement"), ("comptes-admin", "Comptes d'administration"), ("mots-de-passe", "Mots de passe"),
    ("incident-securite", "Réponse à un incident de sécurité"),
], [
    "Responsable : équipe sécurité, canal `#nebula-secu`.",
    "Revue {pick:trimestrielle|semestrielle|annuelle}.",
    "Délai de correction : {n:2-30} jours selon la gravité.",
    "Contrôle automatisé {pick:chaque nuit|chaque semaine}.",
    "Toute exception est consignée et validée par le responsable sécurité.",
    "Dernier audit externe : {pick:février|mai|septembre} 2026.",
])
generic("api", "api", "API", [
    ("sdk-unreal", "SDK Unreal"), ("changelog", "Journal des changements"), ("deprecation", "Politique de dépréciation"),
    ("openapi", "Contrats OpenAPI"), ("environnement-test", "Environnement de test"), ("exemples", "Exemples d'appels"),
], [
    "Tenu par l'équipe plateforme ; mis à jour à chaque livraison.",
    "Publié sur le portail développeur interne.",
    "S'adresse aux équipes qui développent les serveurs de jeu.",
    "Version courante : {n:2-6}.{n:0-9}.",
    "Les questions se posent dans `#nebula-api`.",
    "Révisé tous les {n:2-6} mois.",
])

for slug, title, year in [("matchmaking-2020", "Ancien matchmaking", 2022), ("chat-irc", "Ancien chat IRC", 2021), ("serveurs-physiques", "Serveurs physiques", 2023)]:
    add(f"legacy-{slug}", f"docs/legacy/{slug}.md", f"OBSOLÈTE : {title[0].lower()}{title[1:]}, pour l'historique", [
        f"# {title} (OBSOLÈTE)", "",
        "> Document conservé pour l'historique. Il ne décrit plus le système et ne doit pas servir de référence.", "",
        f"- Abandonné en {year}.",
        fill("- Resté en service {n:2-6} ans."),
        "- Aucun composant actuel n'en dépend.",
    ])

ADRS = [
    (1, "langage-serveur", "Go pour les services backend", "Les services backend sont écrits en Go 1.22."),
    (2, "depot-unique", "Un dépôt unique pour le backend", "Tous les services backend vivent dans un seul dépôt."),
    (4, "dates-utc", "Dates en UTC", "Toutes les dates sont stockées et transmises en UTC."),
    (5, "identifiants-ulid", "Identifiants ULID", "Les identifiants créés par les services sont des ULID."),
    (6, "kubernetes", "Kubernetes pour l'orchestration", "Tous les services sont déployés sur Kubernetes."),
    (8, "prometheus", "Prometheus pour les métriques", "Les métriques sont collectées par Prometheus."),
    (9, "opentelemetry", "OpenTelemetry pour les traces", "Les traces sont produites avec OpenTelemetry."),
    (10, "schema-evenements", "Événements JSON versionnés", "Chaque événement porte un champ `schema_version`."),
    (12, "websocket-chat", "WebSocket pour le chat", "Le chat utilise une connexion WebSocket par client."),
    (13, "stockage-rediffusions", "Stockage objet pour les rediffusions", "Les fichiers de rediffusion sont déposés dans le stockage objet."),
    (14, "flux-evenements", "NATS JetStream pour le flux d'événements", "Le flux `nebula.events` repose sur NATS JetStream."),
    (15, "textes-icu", "Format ICU pour les textes traduits", "Les textes traduits suivent le format de message ICU."),
    (16, "dependances", "Mise à jour des dépendances", "Les dépendances sont mises à jour chaque mois par lot."),
    (17, "documentation", "Documentation dans le dépôt", "La documentation vit dans le dépôt, à côté du code."),
    (18, "tronc-commun", "Développement sur tronc commun", "Les branches vivent au plus deux jours avant fusion."),
    (19, "coffre-secrets", "Coffre-fort pour les secrets", "Aucun secret n'est stocké hors du coffre-fort."),
    (20, "cdn-unique", "Un seul CDN pour le contenu du client", "Le contenu du client est servi par un seul fournisseur de CDN."),
    (21, "compression", "Compression Brotli", "Les réponses de plus de 1 Ko sont compressées en Brotli."),
    (22, "trois-regions", "Trois régions d'hébergement", "Le backend est hébergé dans trois régions."),
    (23, "images-minimales", "Images de conteneur minimales", "Les images de conteneur partent d'une base sans interpréteur de commandes."),
]
for number, slug, title, decision in ADRS:
    add(f"adr-{slug}", f"docs/adr/adr-{number:03d}-{slug}.md", f"ADR-{number:03d} : {title}", [
        f"# ADR-{number:03d} : {title}", "", "**Statut :** accepté.", "", "## Décision", "", decision, "", "## Conséquences", "",
        fill("- Décision réexaminée tous les {pick:12|18|30|36} mois."),
        fill("- {n:2-7} équipes concernées lors de l'adoption."),
        fill("- Coût de mise en place estimé à {n:3-40} jours-personne."),
    ])

# --- Redirects for the generated areas -----------------------------------------------------------

NEW_REDIRECTS = {
    key: {"sequence": f"svc-{key} runbook-{key} schema-{key}", "description": f"Tout sur {service} : fiche, runbook, schéma"}
    for _, key, service, *_ in SERVICES
    if key in ("guilds", "chat", "wallet", "payments", "fleet", "moderation", "telemetry", "replays")
}
NEW_REDIRECTS.update({
    "client-core": {"sequence": "client-ui ui-hud ui-menu-principal ui-parametres ui-accessibilite", "description": "Bases de l'interface du client"},
    "client-input": {"sequence": "ui-manette ui-clavier-souris ui-accessibilite", "description": "Commandes et accessibilité du client"},
    "art-pipeline": {"sequence": "art-modelisation-personnages art-textures art-niveaux-de-detail art-export", "description": "Chaîne de production graphique"},
    "audio-all": {"sequence": "audio-pipeline audio-musique audio-effets-sonores audio-mixage", "description": "Production et mixage audio"},
    "build": {"sequence": "tool-build-client tool-build-serveur tool-integration-continue tool-images-docker", "description": "Construire et livrer les binaires"},
    "infra": {"sequence": "ops-kubernetes ops-reseau ops-dns ops-certificats", "description": "Infrastructure d'hébergement"},
    "security-ops": {"sequence": "sec-vulnerabilites sec-durcissement sec-comptes-admin ops-secrets", "description": "Sécurité de l'exploitation"},
    "legal": {"sequence": "legal-conditions-utilisation legal-licences-tierces legal-age-minimum legal-marques legal-contrats-partenaires legal-propriete-intellectuelle", "description": "Documents juridiques"},
    "qa-client": {"sequence": "qa-plan-test-client qa-compatibilite-materiel qa-performance-client", "description": "Recette du client de jeu"},
    "gameplay-modes": {"sequence": " ".join(f"mode-{slug}" for slug, _ in MODES), "description": "Tous les modes de jeu"},
})


def main() -> None:
    for doc_id, _, _, content in generated:
        match = FORBIDDEN.search(content)
        if match:
            raise SystemExit(f"generated document {doc_id} contains a graded key: {match.group()!r}")

    if TARGET.exists():
        shutil.rmtree(TARGET)
    shutil.copytree(SOURCE / "docs", TARGET / "docs")
    manifest = json.loads((SOURCE / "dcr.json").read_text(encoding="utf-8"))
    # The corpus used in the experiments carries no group description: those of the
    # variant that needs them live in experiment/groups-xl.json and are added by the runner.
    manifest.pop("groups", None)
    original = len(manifest["files"])
    for doc_id, path, description, content in generated:
        if doc_id in manifest["files"] or (TARGET / path).exists():
            raise SystemExit(f"collision on {doc_id} / {path}")
        target = TARGET / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
        manifest["files"][doc_id] = {"path": path, "description": description}
    # Like a real base, documents are listed by location, not "relevant ones first".
    manifest["files"] = dict(sorted(manifest["files"].items(), key=lambda item: item[1]["path"]))
    manifest["redirects"] = dict(sorted({**manifest["redirects"], **NEW_REDIRECTS}.items()))
    (TARGET / "dcr.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"{TARGET.name}: {original} original + {len(generated)} generated = {len(manifest['files'])} files, {len(manifest['redirects'])} redirects")


if __name__ == "__main__":
    main()
