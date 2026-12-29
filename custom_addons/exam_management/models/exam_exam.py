# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ExamExam(models.Model):
    _name = "exam.exam"
    _description = "Examen (épreuve)"
    _order = "session_id, name"

    name = fields.Char(string="Intitulé", required=True)
    session_id = fields.Many2one(
        comodel_name="exam.session",
        string="Session",
        required=True,
        ondelete="restrict",
    )
    slot_id = fields.Many2one(
        comodel_name="exam.slot",
        string="Créneau",
        ondelete="set null",
    )
    subject_id = fields.Many2one(
        comodel_name="exam.subject",
        string="Matière",
        required=True,
        ondelete="restrict",
    )
    code = fields.Char(
        string="Code",
        related="subject_id.code",
        store=True,
    )
    group_ids = fields.Many2many(
        comodel_name="exam.group",
        string="Groupes",
    )
    room_line_ids = fields.One2many(
        comodel_name="exam.exam.room",
        inverse_name="exam_id",
        string="Salles affectées",
    )
    effectif = fields.Integer(
        string="Effectif",
        compute="_compute_effectif",
        store=True,
        readonly=True,
    )
    semester = fields.Selection(
        selection=[
            ("s1", "S1"),
            ("s2", "S2"),
            ("s3", "S3"),
            ("s4", "S4"),
            ("s5", "S5"),
            ("s6", "S6"),
            ("s7", "S7"),
            ("s8", "S8"),
            ("s9", "S9"),
            ("s10", "S10"),
        ],
        string="Semestre",
    )
    filiere = fields.Char(string="Filière")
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
    )
    required_room_type = fields.Selection(
        selection=[
            ("classroom", "Salle classique"),
            ("amphitheater", "Amphithéâtre"),
            ("computer_lab", "Laboratoire informatique"),
            ("other", "Autre"),
        ],
        string="Type de salle requis",
    )
    exam_type = fields.Selection(
        selection=[
            ("normal", "Examen normal"),
            ("rattrapage", "Rattrapage"),
            ("controle", "Contrôle"),
            ("other", "Autre"),
        ],
        string="Type",
        required=True,
        default="normal",
    )
    date = fields.Date(string="Date")
    hour_start = fields.Float(string="Heure de début")
    duration = fields.Float(string="Durée (heures)")
    hour_end = fields.Float(
        string="Heure de fin",
        compute="_compute_hour_end",
        store=True,
        readonly=True,
    )
    responsible_id = fields.Many2one(
        comodel_name="exam.supervisor",
        string="Responsable",
        ondelete="set null",
    )
    consignes = fields.Text(string="Consignes")

    @api.depends("hour_start", "duration")
    def _compute_hour_end(self):
        for record in self:
            record.hour_end = (record.hour_start or 0.0) + (record.duration or 0.0)

    @api.depends("group_ids.effectif")
    def _compute_effectif(self):
        for record in self:
            record.effectif = sum(record.group_ids.mapped("effectif"))


class ExamExamRoom(models.Model):
    _name = "exam.exam.room"
    _description = "Salle affectée à un examen"
    _order = "room_id"

    exam_id = fields.Many2one(
        comodel_name="exam.exam",
        string="Examen",
        required=True,
        ondelete="cascade",
    )
    room_id = fields.Many2one(
        comodel_name="exam.room",
        string="Salle",
        required=True,
        ondelete="restrict",
    )
    exam_date = fields.Date(
        string="Date",
        related="exam_id.date",
    )
    exam_session_id = fields.Many2one(
        comodel_name="exam.session",
        string="Session",
        related="exam_id.session_id",
    )
    exam_slot_id = fields.Many2one(
        comodel_name="exam.slot",
        string="Créneau",
        related="exam_id.slot_id",
    )
    student_count = fields.Integer(
        string="Étudiants placés",
        required=True,
        default=0,
    )
    supervisor_ids = fields.Many2many(
        comodel_name="exam.supervisor",
        string="Surveillants",
    )

    _exam_room_uniq = models.Constraint(
        "UNIQUE (exam_id, room_id)",
        "Une même salle ne peut être affectée deux fois au même examen.",
    )
