# -*- coding: utf-8 -*-
from odoo import fields, models


class ExamGroup(models.Model):
    _name = "exam.group"
    _description = "Groupe d'étudiants"
    _order = "filiere, niveau, name"

    name = fields.Char(string="Groupe", required=True)
    filiere = fields.Char(string="Filière", required=True)
    niveau = fields.Selection(
        selection=[
            ("gi1", "GI1"),
            ("gi2", "GI2"),
            ("gi3", "GI3"),
            ("gi4", "GI4"),
            ("gi5", "GI5"),
            ("other", "Autre"),
        ],
        string="Niveau",
        required=True,
    )
    effectif = fields.Integer(string="Effectif", required=True, default=0)
