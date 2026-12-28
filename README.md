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
└── custom_addons/
    └── exam_management/           # Le module Odoo
        ├── __init__.py
        ├── __manifest__.py
        ├── models/
        │   └── __init__.py
        ├── views/
        ├── security/
        │   └── ir.model.access.csv
        ├── data/
        ├── report/
        ├── static/
        │   └── description/
        └── tests/
            └── __init__.py
```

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

## Dépendances du module

Le module ne dépend que de `base` (aucune dépendance inutile).

## Statut

- **Phase 0 — Préparation de l'environnement et initialisation du module** : terminée.

## Licence

LGPL-3
