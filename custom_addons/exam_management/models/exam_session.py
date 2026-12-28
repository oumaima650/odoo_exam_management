# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ExamSession(models.Model):
    _name = "exam.session"
    _description = "Session d'examens"
    _order = "date_start desc, name"

    name = fields.Char(string="Intitulé", required=True)
    date_start = fields.Date(string="Date de début", required=True)
    date_end = fields.Date(string="Date de fin", required=True)
    slot_ids = fields.One2many(
        comodel_name="exam.slot",
        inverse_name="session_id",
        string="Créneaux horaires",
    )
    note = fields.Text(string="Notes")

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for record in self:
            if record.date_start and record.date_end and record.date_end < record.date_start:
                raise ValidationError(
                    "La date de fin de la session doit être postérieure ou égale "
                    "à la date de début."
                )


class ExamSlot(models.Model):
    _name = "exam.slot"
    _description = "Créneau horaire"
    _order = "session_id, hour_start"

    name = fields.Char(string="Libellé", required=True)
    session_id = fields.Many2one(
        comodel_name="exam.session",
        string="Session",
        required=True,
        ondelete="cascade",
    )
    hour_start = fields.Float(string="Heure de début", required=True)
    hour_end = fields.Float(string="Heure de fin", required=True)

    @api.constrains("hour_start", "hour_end")
    def _check_hours(self):
        for record in self:
            if record.hour_end <= record.hour_start:
                raise ValidationError(
                    "L'heure de fin doit être postérieure à l'heure de début."
                )
