# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ExamGroup(models.Model):
    _name = "exam.group"
    _description = "Groupe d'étudiants"
    _order = "filiere_id, level_id, name"

    name = fields.Char(string="Groupe", required=True)
    filiere_id = fields.Many2one(
        comodel_name="exam.filiere",
        string="Filière",
        required=True,
        ondelete="restrict",
    )
    level_id = fields.Many2one(
        comodel_name="exam.level",
        string="Niveau",
        required=True,
        ondelete="restrict",
    )
    level_ids = fields.Many2many(
        comodel_name="exam.level",
        string="Niveaux de la filière",
        compute="_compute_level_ids",
    )
    effectif = fields.Integer(string="Effectif", required=True, default=0)

    @api.depends("filiere_id")
    def _compute_level_ids(self):
        # Niveaux proposés : ceux définis sur la filière choisie.
        for group in self:
            group.level_ids = group.filiere_id.level_ids

    @api.onchange("filiere_id")
    def _onchange_filiere_id(self):
        # La filière change : un niveau devenu incompatible est effacé.
        if self.level_id and self.level_id not in self.filiere_id.level_ids:
            self.level_id = False

    @api.constrains("level_id", "filiere_id")
    def _check_level_belongs_to_filiere(self):
        for group in self:
            if (
                group.filiere_id
                and group.level_id
                and group.level_id not in group.filiere_id.level_ids
            ):
                raise ValidationError(
                    "Le niveau « %s » n'appartient pas à la filière « %s ». "
                    "Choisissez un niveau défini pour cette filière."
                    % (group.level_id.name, group.filiere_id.name)
                )
