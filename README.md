# Gestion des examens — Module Odoo 20 Community

Module personnalisé `exam_management` destiné à la gestion et à la planification
des examens d'un établissement universitaire ou d'une école d'ingénieurs.

Ce dépôt correspond au développement du projet sous **Odoo 20 Community**
(développé en Python et XML, selon l'architecture standard Odoo).

## Contexte

Projet universitaire — Université Abdelmalek Essaâdi, École Nationale des
Sciences Appliquées (Génie Informatique).

Le module doit à terme centraliser les salles, les intervenants, les épreuves et
les sessions d'examens, planifier les épreuves, affecter les salles et les
surveillants, détecter les conflits, puis diffuser les emplois du temps et
notifier les intervenants.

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
        │   ├── exam_room.py           # Salles et indisponibilités
        │   ├── exam_supervisor.py     # Intervenants et indisponibilités
        │   ├── exam_subject.py        # Matières
        │   ├── exam_group.py          # Groupes d'étudiants
        │   ├── exam_session.py        # Sessions et créneaux horaires
        │   └── exam_exam.py           # Examens (épreuves)
        ├── views/
        │   ├── exam_room_views.xml
        │   ├── exam_supervisor_views.xml
        │   ├── exam_subject_views.xml
        │   ├── exam_group_views.xml
        │   ├── exam_session_views.xml
        │   └── exam_exam_views.xml
        ├── security/
        │   ├── exam_security.xml      # Catégorie, portée et rôles
        │   └── ir.access.csv          # Règles d'accès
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

Le module ne dépend que de `base` (aucune dépendance inutile).

## Fonctionnalités implémentées

| Objet | Modèle | Contenu |
|---|---|---|
| Salles | `exam.room` | nom, code unique, capacité, type, état, périodes d'indisponibilité |
| Intervenants | `exam.supervisor` | nom, matricule unique, e-mail, département, type, statut, utilisateur Odoo, limites de surveillance (par jour / par période), indisponibilités |
| Matières | `exam.subject` | intitulé, code unique |
| Groupes | `exam.group` | groupe, filière, niveau, effectif |
| Sessions | `exam.session` | intitulé, dates de début et de fin |
| Créneaux horaires | `exam.slot` | libellé, heures de début/fin, rattaché à une session |
| Examens | `exam.exam` | intitulé, session, matière, groupes, semestre, type, durée, responsable, consignes |

**Calculs automatiques sur les examens** (`exam.exam`) :

- **Effectif** = somme des effectifs des groupes sélectionnés.
- **Heure de fin** = heure de début + durée.

**Rôles et droits** :

- `Surveillant` — consultation (lecture seule).
- `Responsable` — gestion complète (création, modification, suppression).

## Statut

- **Phase 0 — Préparation de l'environnement et initialisation du module** : terminée.
- **1.1 Gestion des salles** : terminée.
- **1.2 Gestion des intervenants** : terminée.
- **1.3 Rôles et droits** : terminée.
- **1.4 Interface (listes, formulaires, menus)** : terminée.
- **2.1 Matières et groupes** : terminée.
- **2.2 Sessions et créneaux** : terminée.
- **2.3 Fiche examen** : terminée.
- **2.4 Calculs automatiques** : terminée.

À venir : planification des examens et détection des conflits, affectation
manuelle/automatique des salles et surveillants, emplois du temps, notifications.

## Licence

LGPL-3
