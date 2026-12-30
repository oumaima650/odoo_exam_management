# -*- coding: utf-8 -*-
from datetime import datetime, time

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ExamRoom(models.Model):
    _name = "exam.room"
    _description = "Salle d'examen"
    _order = "code"

    name = fields.Char(string="Nom de la salle", required=True)
    code = fields.Char(string="Code", required=True)
    capacity = fields.Integer(string="Capacité", required=True, default=0)
    room_type = fields.Selection(
        selection=[
            ("classroom", "Salle classique"),
            ("amphitheater", "Amphithéâtre"),
            ("computer_lab", "Laboratoire informatique"),
            ("other", "Autre"),
        ],
        string="Type",
        required=True,
        default="classroom",
    )
    state = fields.Selection(
        selection=[
            ("available", "Disponible"),
            ("unavailable", "Indisponible"),
        ],
        string="État",
        required=True,
        default="available",
    )
    unavailability_ids = fields.One2many(
        comodel_name="exam.room.unavailability",
        inverse_name="room_id",
        string="Périodes d'indisponibilité",
    )
    exam_line_ids = fields.One2many(
        comodel_name="exam.exam.room",
        inverse_name="room_id",
        string="Examens programmés",
    )
    note = fields.Text(string="Notes")

    _code_uniq = models.Constraint(
        "UNIQUE (code)",
        "Le code de la salle doit être unique.",
    )

    @api.constrains("capacity")
    def _check_capacity(self):
        for record in self:
            if record.capacity <= 0:
                raise ValidationError(
                    "La capacité de la salle doit être supérieure à 0."
                )


class ExamRoomUnavailability(models.Model):
    _name = "exam.room.unavailability"
    _description = "Période d'indisponibilité d'une salle"
    _order = "date_start"

    room_id = fields.Many2one(
        comodel_name="exam.room",
        string="Salle",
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


class ExamRoomAvailability(models.TransientModel):
    _name = "exam.room.availability"
    _description = "Recherche de salles disponibles"

    date = fields.Date(string="Date")
    slot_id = fields.Many2one(
        comodel_name="exam.slot",
        string="Créneau",
    )
    room_ids = fields.Many2many(
        comodel_name="exam.room",
        string="Salles disponibles",
        compute="_compute_room_ids",
        readonly=True,
    )

    @api.depends("date", "slot_id")
    def _compute_room_ids(self):
        Room = self.env["exam.room"]
        for wizard in self:
            domain = [("state", "=", "available")]
            if wizard.date and wizard.slot_id:
                occupied = self.env["exam.exam.room"].search([
                    ("exam_id.date", "=", wizard.date),
                    ("exam_id.slot_id", "=", wizard.slot_id.id),
                ])
                day_start = datetime.combine(wizard.date, time.min)
                day_end = datetime.combine(wizard.date, time.max)
                unavailable = self.env["exam.room.unavailability"].search([
                    ("date_start", "<=", day_end),
                    ("date_end", ">=", day_start),
                ])
                excluded = set(occupied.mapped("room_id").ids) | set(
                    unavailable.mapped("room_id").ids
                )
                if excluded:
                    domain.append(("id", "not in", list(excluded)))
            wizard.room_ids = Room.search(domain)
