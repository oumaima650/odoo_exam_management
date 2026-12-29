# -*- coding: utf-8 -*-
from datetime import date

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ExamSupervisor(models.Model):
    _name = "exam.supervisor"
    _description = "Intervenant / Surveillant"
    _order = "name"

    name = fields.Char(string="Nom et prénom", required=True)
    matricule = fields.Char(string="Matricule", required=True)
    email = fields.Char(string="E-mail professionnel")
    department = fields.Char(string="Département / service")
    supervisor_type = fields.Selection(
        selection=[
            ("permanent", "Enseignant permanent"),
            ("vacataire", "Vacataire"),
            ("administrative", "Personnel administratif"),
            ("other", "Autre"),
        ],
        string="Type",
        required=True,
        default="permanent",
    )
    status = fields.Selection(
        selection=[
            ("active", "Actif"),
            ("inactive", "Inactif"),
        ],
        string="Statut",
        required=True,
        default="active",
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Utilisateur Odoo",
        ondelete="set null",
    )
    max_per_day = fields.Integer(string="Max surveillances / jour", default=0)
    max_per_period = fields.Integer(string="Max surveillances / période", default=0)
    unavailability_ids = fields.One2many(
        comodel_name="exam.supervisor.unavailability",
        inverse_name="supervisor_id",
        string="Indisponibilités",
    )
    supervision_ids = fields.Many2many(
        comodel_name="exam.exam.room",
        relation="exam_exam_room_exam_supervisor_rel",
        column1="exam_supervisor_id",
        column2="exam_exam_room_id",
        string="Surveillances",
    )
    note = fields.Text(string="Notes")

    _matricule_uniq = models.Constraint(
        "UNIQUE (matricule)",
        "Le matricule de l'intervenant doit être unique.",
    )

    def _get_planning_lines(self):
        """7.2 : surveillances de l'intervenant triées par date puis heure."""
        self.ensure_one()
        return self.supervision_ids.sorted(
            key=lambda l: (l.exam_id.date or date.min, l.exam_id.hour_start or 0.0)
        )


class ExamSupervisorUnavailability(models.Model):
    _name = "exam.supervisor.unavailability"
    _description = "Période d'indisponibilité d'un intervenant"
    _order = "date_start"

    supervisor_id = fields.Many2one(
        comodel_name="exam.supervisor",
        string="Intervenant",
        required=True,
        ondelete="cascade",
    )
    date_start = fields.Datetime(string="Début", required=True)
    date_end = fields.Datetime(string="Fin", required=True)
    reason = fields.Char(string="Motif")

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for record in self:
            if record.date_start and record.date_end and record.date_end < record.date_start:
                raise ValidationError(
                    "La date de fin doit être postérieure à la date de début."
                )
