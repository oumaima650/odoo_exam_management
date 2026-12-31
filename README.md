# Gestion des examens — Module Odoo 20 Community

Module personnalisé `exam_management` destiné à la gestion et à la planification
des examens d'un établissement universitaire ou d'une école d'ingénieurs.

Ce dépôt correspond au développement du projet sous **Odoo 20 Community**
(développé en Python et XML, selon l'architecture standard Odoo).

## Contexte

Projet universitaire — Université Abdelmalek Essaâdi, École Nationale des
Sciences Appliquées (Génie Informatique).

Le module centralise les salles, les intervenants, les épreuves et les sessions
d'examens, planifie les épreuves, affecte les salles et les surveillants, détecte
les conflits, puis diffuse les emplois du temps et notifie les intervenants.

## Prérequis

- Odoo 20.0 Community
- PostgreSQL 16
- Python 3.12 (fourni avec l'installation Windows d'Odoo)
- [wkhtmltopdf](https://wkhtmltopdf.org/downloads.html) — version « patched Qt »,
  requis pour l'impression PDF

## Structure du projet

```
odoo_exam_management/
├── .gitignore
├── README.md
├── logo_module.png                # Logo source de l'icône du module
├── odoo-dev.conf.example          # Modèle de configuration de développement
└── custom_addons/
    └── exam_management/           # Le module Odoo
        ├── __init__.py
        ├── __manifest__.py
        ├── data/
        │   ├── exam_mail_templates.xml    # Modèles d'e-mail (publication, modification)
        │   └── exam_notification_cron.xml # Tâche planifiée des notifications
        ├── migrations/            # Scripts de mise à niveau (exécutés au -u)
        │   ├── 1.0.1/pre-migration.py
        │   ├── 1.0.3/post-migration.py
        │   ├── 1.0.5/post-migration.py
        │   └── 1.2.0/post-migration.py    # Semestre : sélection fixe -> Many2one
        ├── models/
        │   ├── __init__.py
        │   ├── exam_room.py           # Salles, indisponibilités, dispo par créneau
        │   ├── exam_supervisor.py     # Intervenants, indisponibilités, notifications
        │   ├── exam_subject.py        # Matières
        │   ├── exam_filiere.py        # Niveaux, semestres autorisés, filières et matières
        │   ├── exam_group.py          # Groupes d'étudiants
        │   ├── exam_session.py        # Sessions, créneaux, workflow, historique
        │   ├── exam_exam.py           # Examens, affectations salles/surveillants, conflits
        │   ├── exam_auto_assign.py    # Assistant d'affectation automatique
        │   └── exam_notification_log.py # Journal des notifications envoyées
        ├── report/
        │   └── exam_planning_reports.xml # Rapports QWeb (planning général / individuel)
        ├── security/
        │   ├── exam_security.xml      # Catégorie, portée et rôles
        │   └── ir.access.csv          # Règles d'accès (avec domaines)
        ├── static/
        │   └── description/
        │       └── icon.png           # Icône du module (128x128)
        ├── tests/
        │   ├── __init__.py
        │   ├── test_exam_filiere.py
        │   ├── test_exam_slot.py
        │   └── test_exam_supervisor_access.py
        └── views/
            ├── exam_room_views.xml
            ├── exam_supervisor_views.xml
            ├── exam_subject_views.xml
            ├── exam_group_views.xml
            ├── exam_filiere_views.xml
            ├── exam_level_views.xml
            ├── exam_session_views.xml
            ├── exam_exam_views.xml
            ├── exam_auto_assign_views.xml
            ├── exam_notification_log_views.xml
            ├── exam_my_planning_views.xml
            └── res_config_settings_views.xml # Menu « Configuration »
```

> Les fichiers `odoo-dev.conf`, `odoo-dev.cmd` et `odoo-data/` sont propres à la
> machine et ne sont pas versionnés (voir `.gitignore`) : ils n'apparaissent donc
> pas dans l'arborescence ci-dessus.

> **Note Odoo 20** : le fichier de droits s'appelle `ir.access.csv`
> (`ir.model.access` a été remplacé par `ir.access` dans Odoo 20).

## Installation (environnement de développement)

1. Copier le modèle de configuration et y renseigner le mot de passe PostgreSQL :

   ```
   copy odoo-dev.conf.example odoo-dev.conf
   ```

2. Lancer l'instance de développement (base dédiée `exam_management`) :

   ```
   odoo-dev.cmd
   ```

3. Ouvrir l'interface : http://localhost:8070

> L'impression PDF nécessite **wkhtmltopdf** installé, avec le dossier `bin`
> renseigné dans `bin_path` (déjà présent dans `odoo-dev.conf.example`).

## Installation du module dans Odoo

1. Ouvrir `Applications` puis `Mettre à jour la liste des applications`.
2. Rechercher `Gestion des examens`.
3. Cliquer sur `Installer`.

En ligne de commande :

```
odoo-dev.cmd -i exam_management --stop-after-init
```

Mise à jour du module après une modification :

```
odoo-dev.cmd -u exam_management --stop-after-init
```

## Dépendances du module

Le module dépend de `base`, `mail` (notifications et modèles d'e-mail) et `web`
(rapports QWeb / impression).

## Fonctionnalités implémentées

| Objet | Modèle | Contenu |
|---|---|---|
| Salles | `exam.room` | nom, code unique, capacité, type, état, périodes d'indisponibilité |
| Intervenants | `exam.supervisor` | nom, matricule unique, e-mail, département, type, statut, utilisateur Odoo, limites de surveillance (par jour / par session), indisponibilités |
| Matières | `exam.subject` | intitulé, code unique |
| Groupes | `exam.group` | groupe, filière, niveau, effectif |
| Sessions | `exam.session` | intitulé, dates de début et de fin, règles d'affectation (min/max surveillants par salle, quotas par jour / session, temps de repos), état du planning (Brouillon / Validé / Publié), historique des changements d'état, notifications envoyées |
| Créneaux horaires | `exam.slot` | date et heure de début/fin (datetimes), rattaché à une session |
| Examens | `exam.exam` | intitulé, session, matière, groupes, semestre, type, durée, responsable, consignes |
| Affectations | `exam.exam.room` | salle, effectif placé et surveillants par examen |
| Historique d'état | `exam.planning.history` | trace des passages Brouillon / Validé / Publié (utilisateur, date) |
| Affectation automatique | `exam.auto.assignment` | assistant de proposition (salles + surveillants) et compte rendu |
| Notifications | `exam.notification.log` | journal des envois (canal, statut, motif, message lié) |
| Règles | `exam.session` | règles d'affectation définies par session : min/max surveillants par salle, quotas par jour / session, temps de repos |

**Calculs automatiques sur les examens** (`exam.exam`) :

- **Effectif** = somme des effectifs des groupes sélectionnés.
- **Heure de fin** = heure de début + durée.

**Contrôles et planification** :

- Détection des conflits de salle, de surveillant et de groupe (chevauchement de
  dates/heures).
- Vérification de la capacité des salles et respect des indisponibilités (salles
  et intervenants).
- Règles d'affectation définies **par session** (onglet « Règles d'affectation ») :
  nombre min/max de surveillants par salle, quota par jour / par session, temps
  de repos entre deux surveillances.
- Affectation **manuelle** (contrôles en temps réel) et **automatique**
  (examens traités par effectif décroissant, salles adaptées, surveillants les
  moins chargés, compte rendu des examens non planifiés).
- Workflow du planning : **Brouillon → Validé → Publié**, avec refus de valider
  un planning incomplet et actions réservées au `Responsable`.

**Rapports et diffusion** :

- **Planning général** (par session) : dates, horaires, examens, groupes, salles
  et surveillants — imprimable après validation.
- **Planning individuel** (par intervenant) : liste de ses surveillances —
  téléchargeable par le surveillant (examens publiés uniquement).
- Notifications à la publication (e-mail + notification interne Odoo) et en cas
  de modification d'un planning validé/publié, avec journal des envois.

**Rôles et droits** :

- `Surveillant` — consultation (lecture seule) limitée à ses propres examens
  publiés.
- `Responsable` — gestion complète (création, modification, suppression,
  validation et publication).

## Impression PDF et envoi des e-mails

**Impression PDF** — après avoir installé `wkhtmltopdf` (build « patched Qt »),
vérifier que `bin_path` pointe vers son dossier `bin` dans `odoo-dev.conf`, puis
redémarrer Odoo. L'état du moteur se contrôle avec
`env['ir.actions.report'].get_pdf_engine_state('wkhtmltopdf')` (`ok` = prêt).

**Envoi des e-mails** — configurer un serveur sortant dans
*Paramètres → Technique → Serveurs de messagerie sortants*. En développement, un
serveur SMTP de test local (par ex. [Mailpit](https://github.com/axllent/mailpit),
`localhost:1025`) suffit. Les messages en file sont expédiés par le cron
« Gestionnaire de la file d'attente e-mail » : l'instance doit donc tourner sans
`--stop-after-init`.

## Licence

LGPL-3
