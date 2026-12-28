# -*- coding: utf-8 -*-
from odoo import fields, models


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
    subject_id = fields.Many2one(
        comodel_name="exam.subject",
        string="Matière",
        required=True,
        ondelete="restrict",
    )
    group_ids = fields.Many2many(
        comodel_name="exam.group",
        string="Groupes",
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
    duration = fields.Float(string="Durée (heures)")
    responsible_id = fields.Many2one(
        comodel_name="exam.supervisor",
        string="Responsable",
        ondelete="set null",
    )
    consignes = fields.Text(string="Consignes")
