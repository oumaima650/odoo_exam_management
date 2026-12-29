# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    exam_min_supervisors_per_room = fields.Integer(
        string="Surveillants minimum par salle",
        config_parameter="exam_management.min_supervisors_per_room",
        default=0,
        help="0 = pas de minimum. Nombre minimal de surveillants exigé par salle.",
    )
    exam_max_supervisors_per_room = fields.Integer(
        string="Surveillants maximum par salle",
        config_parameter="exam_management.max_supervisors_per_room",
        default=2,
        help="0 = pas de maximum.",
    )
    exam_default_max_per_day = fields.Integer(
        string="Surveillances maximum par jour",
        config_parameter="exam_management.default_max_per_day",
        default=0,
        help="0 = illimité. Valeur par défaut pour les intervenants sans limite propre.",
    )
    exam_default_max_per_period = fields.Integer(
        string="Surveillances maximum par période",
        config_parameter="exam_management.default_max_per_period",
        default=0,
        help="0 = illimité. Valeur par défaut pour les intervenants sans limite propre.",
    )
    exam_rest_time_hours = fields.Float(
        string="Repos minimum entre deux surveillances (heures)",
        config_parameter="exam_management.rest_time_hours",
        default=0.0,
        help="0 = pas de contrainte de repos.",
    )
