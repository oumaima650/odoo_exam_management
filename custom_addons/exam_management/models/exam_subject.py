# -*- coding: utf-8 -*-
from odoo import fields, models


class ExamSubject(models.Model):
    _name = "exam.subject"
    _description = "Matière"
    _order = "name"

    name = fields.Char(string="Intitulé", required=True)
    code = fields.Char(string="Code", required=True)

    _code_uniq = models.Constraint(
        "UNIQUE (code)",
        "Le code de la matière doit être unique.",
    )
