# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ExamLevel(models.Model):
    """Niveau d'études configurable par l'établissement."""

    _name = "exam.level"
    _description = "Niveau d'études"
    _order = "sequence, name"

    name = fields.Char(string="Niveau", required=True)
    sequence = fields.Integer(string="Séquence", default=10)

    _name_uniq = models.Constraint(
        "UNIQUE (name)",
        "Le nom du niveau doit être unique.",
    )


class ExamFiliere(models.Model):
    """Filière configurable. Chaque filière définit les niveaux qu'elle
    comporte et, pour chacun, les modules (matières) enseignés."""

    _name = "exam.filiere"
    _description = "Filière"
    _order = "name"

    name = fields.Char(string="Filière", required=True)
    level_line_ids = fields.One2many(
        comodel_name="exam.filiere.level",
        inverse_name="filiere_id",
        string="Niveaux et modules",
    )
    level_ids = fields.Many2many(
        comodel_name="exam.level",
        string="Niveaux de la filière",
        compute="_compute_level_ids",
        store=True,
    )

    _name_uniq = models.Constraint(
        "UNIQUE (name)",
        "Le nom de la filière doit être unique.",
    )

    @api.depends("level_line_ids.level_id")
    def _compute_level_ids(self):
        for filiere in self:
            filiere.level_ids = filiere.level_line_ids.level_id


class ExamFiliereLevel(models.Model):
    """Niveau d'une filière et modules associés. Un même module (matière) peut
    être réutilisé par plusieurs filières ou niveaux."""

    _name = "exam.filiere.level"
    _description = "Niveau d'une filière et ses modules"
    _order = "filiere_id, level_id"

    filiere_id = fields.Many2one(
        comodel_name="exam.filiere",
        string="Filière",
        required=True,
        ondelete="cascade",
    )
    level_id = fields.Many2one(
        comodel_name="exam.level",
        string="Niveau",
        required=True,
        ondelete="restrict",
    )
    module_ids = fields.Many2many(
        comodel_name="exam.subject",
        string="Modules",
    )

    _filiere_level_uniq = models.Constraint(
        "UNIQUE (filiere_id, level_id)",
        "Ce niveau est déjà défini pour cette filière.",
    )
