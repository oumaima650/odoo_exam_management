# -*- coding: utf-8 -*-
{
    "name": "Gestion des examens",
    "version": "1.0.9",
    "category": "Education",
    "author": "Universite Abdelmalek Essaadi - ENSA",
    "summary": "Gestion et planification des examens",
    "description": """
Gestion des examens
===================

Module de gestion et de planification des examens pour Odoo 20 Community.

Il permet de centraliser les salles, les intervenants, les epreuves et les
sessions d'examens, de planifier les epreuves, d'affecter les salles et les
surveillants, de detecter les conflits et de diffuser les emplois du temps.
""",
    "depends": ["base", "web", "mail"],
    "data": [
        "security/exam_security.xml",
        "security/ir.access.csv",
        "data/exam_mail_templates.xml",
        "data/exam_notification_cron.xml",
        "report/exam_planning_reports.xml",
        "views/exam_room_views.xml",
        "views/exam_supervisor_views.xml",
        "views/res_config_settings_views.xml",
        "views/exam_level_views.xml",
        "views/exam_filiere_views.xml",
        "views/exam_subject_views.xml",
        "views/exam_group_views.xml",
        "views/exam_session_views.xml",
        "views/exam_exam_views.xml",
        "views/exam_auto_assign_views.xml",
        "views/exam_my_planning_views.xml",
        "views/exam_notification_log_views.xml",
    ],
    "application": True,
    "installable": True,
    "license": "LGPL-3",
}
