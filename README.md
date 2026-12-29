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

## Structure du projet

```
odoo_exam_management/
├── odoo-dev.conf.example          # Modèle de configuration de développement
├── odoo-dev.cmd                   # Lanceur de l'instance de développement
├── README.md
└── custom_addons/
    └── exam_management/           # Le module Odoo
        ├── __init__.py
        ├── __manifest__.py
        ├── models/
        │   ├── __init__.py
        │   ├── exam_room.py           # Salles, indisponibilités, dispo par créneau
        │   ├── exam_supervisor.py     # Intervenants, indisponibilités, notifications
        │   ├── exam_subject.py        # Matières
        │   ├── exam_group.py          # Groupes d'étudiants
        │   ├── exam_session.py        # Sessions, créneaux, workflow, historique
        │   ├── exam_exam.py           # Examens, affectations salles/surveillants, conflits
        │   ├── exam_auto_assign.py    # Assistant d'affectation automatique
        │   ├── exam_notification_log.py # Journal des notifications envoyées
        │   └── res_config_settings.py # Règles paramétrables
        ├── data/
        │   └── exam_mail_templates.xml # Modèles d'e-mail (publication, modification)
        ├── report/
        │   └── exam_planning_reports.xml # Rapports QWeb (planning général / individuel)
        ├── views/
        │   ├── exam_room_views.xml
        │   ├── exam_supervisor_views.xml
        │   ├── exam_subject_views.xml
        │   ├── exam_group_views.xml
        │   ├── exam_session_views.xml
        │   ├── exam_exam_views.xml
        │   ├── exam_auto_assign_views.xml
        │   ├── exam_notification_log_views.xml
        │   └── res_config_settings_views.xml
        ├── security/
        │   ├── exam_security.xml      # Catégorie, portée et rôles
        │   └── ir.access.csv          # Règles d'accès (avec domaines)
        └── tests/
            └── __init__.py
```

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
| Intervenants | `exam.supervisor` | nom, matricule unique, e-mail, département, type, statut, utilisateur Odoo, limites de surveillance (par jour / par période), indisponibilités |
| Matières | `exam.subject` | intitulé, code unique |
| Groupes | `exam.group` | groupe, filière, niveau, effectif |
| Sessions | `exam.session` | intitulé, dates de début et de fin, état du planning (Brouillon / Validé / Publié), historique des changements d'état, notifications envoyées |
| Créneaux horaires | `exam.slot` | libellé, heures de début/fin, rattaché à une session |
| Examens | `exam.exam` | intitulé, session, matière, groupes, semestre, type, durée, responsable, consignes |
| Affectations | `exam.exam.room` | salle, effectif placé et surveillants par examen |
| Historique d'état | `exam.planning.history` | trace des passages Brouillon / Validé / Publié (utilisateur, date) |
| Affectation automatique | `exam.auto.assignment` | assistant de proposition (salles + surveillants) et compte rendu |
| Notifications | `exam.notification.log` | journal des envois (canal, statut, motif, message lié) |
| Règles | `res.config.settings` | quotas de surveillance, temps de repos, min/max surveillants par salle |

**Calculs automatiques sur les examens** (`exam.exam`) :

- **Effectif** = somme des effectifs des groupes sélectionnés.
- **Heure de fin** = heure de début + durée.

**Contrôles et planification** :

- Détection des conflits de salle, de surveillant et de groupe (chevauchement de
  dates/heures).
- Vérification de la capacité des salles et respect des indisponibilités (salles
  et intervenants).
- Règles paramétrables : nombre min/max de surveillants par salle, quota par
  jour / par période, temps de repos entre deux surveillances.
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

## Statut

Toutes les étapes du cahier des charges sont implémentées :

- **Phase 0 — Préparation de l'environnement et initialisation du module** : terminée.
- **1.1 Gestion des salles** : terminée.
- **1.2 Gestion des intervenants** : terminée.
- **1.3 Rôles et droits** : terminée.
- **1.4 Interface (listes, formulaires, menus)** : terminée.
- **2.1 Matières et groupes** : terminée.
- **2.2 Sessions et créneaux** : terminée.
- **2.3 Fiche examen** : terminée.
- **2.4 Calculs automatiques** : terminée.
- **3.x Historique et disponibilités** : terminée.
- **4.1 Conflits de salles et capacité** : terminée.
- **4.2 Conflits de surveillants et de groupes** : terminée.
- **4.3 Indisponibilités** : terminée.
- **4.4 Règles paramétrables** : terminée.
- **5.1 États du planning** : terminée.
- **5.2 Contrôles avant validation** : terminée.
- **5.3 Accès des surveillants** : terminée.
- **6.1 à 6.4 Affectation automatique** : terminée.
- **7.1 à 7.3 Plannings et impression** : terminée.
- **8.1 à 8.4 Notifications et suivi** : terminée.

> **Note PDF** : l'impression PDF nécessite `wkhtmltopdf`. En son absence, le
> rendu QWeb/HTML reste disponible pour la consultation.

## Licence

LGPL-3
