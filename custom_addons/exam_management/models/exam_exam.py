# -*- coding: utf-8 -*-
from datetime import datetime, time, timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError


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

    def _get_overlapping_exams(self):
        """Examens (hors celui-ci) dont la plage horaire chevauche la sienne."""
        self.ensure_one()
        if not self.date:
            return self.browse()
        start = self.hour_start or 0.0
        end = self.hour_end or start
        return self.search([
            ("id", "!=", self.id),
            ("date", "=", self.date),
            ("hour_start", "<", end),
            ("hour_end", ">", start),
        ])

    def _get_time_range(self):
        """Plage horaire (datetime) de l'examen à partir de sa date et de ses heures."""
        self.ensure_one()
        if not self.date:
            return None, None
        base = datetime.combine(self.date, time.min)
        start = base + timedelta(hours=self.hour_start or 0.0)
        end = base + timedelta(hours=self.hour_end or 0.0)
        return start, end

    @api.constrains("date", "hour_start", "hour_end", "slot_id", "group_ids")
    def _check_scheduling_conflicts(self):
        for exam in self:
            if not exam.date:
                continue
            # 4.2 : un groupe ne peut pas avoir deux examens en même temps
            for other in exam._get_overlapping_exams():
                common = exam.group_ids & other.group_ids
                if common:
                    raise ValidationError(
                        "Le(s) groupe(s) %s ont déjà un examen « %s » sur le même "
                        "créneau horaire." % (
                            ", ".join(common.mapped("name")),
                            other.name,
                        )
                    )
            # 4.1 / 4.2 : conflits de salles et de surveillants
            exam.room_line_ids._check_room_double_booking()
            exam.room_line_ids._check_supervisor_conflict()
            # 4.3 : indisponibilités des salles et des intervenants
            exam.room_line_ids._check_room_availability()
            exam.room_line_ids._check_supervisor_availability()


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

    def _get_conflicting_room_lines(self):
        """Autres lignes utilisant la même salle sur un créneau qui chevauche."""
        self.ensure_one()
        other_lines = self.exam_id._get_overlapping_exams().mapped("room_line_ids")
        return other_lines.filtered(lambda line: line.room_id == self.room_id)

    @api.constrains("room_id", "exam_id")
    def _check_room_double_booking(self):
        # 4.1 : deux examens qui se chevauchent ne peuvent pas partager une salle
        for line in self:
            if not line.exam_id.date:
                continue
            conflict = line._get_conflicting_room_lines()
            if conflict:
                raise ValidationError(
                    "La salle %s est déjà occupée par l'examen « %s » sur le même "
                    "créneau horaire." % (
                        line.room_id.code,
                        conflict[0].exam_id.name,
                    )
                )

    @api.constrains("student_count", "room_id")
    def _check_room_capacity(self):
        # 4.1 : le nombre d'étudiants placés ne peut pas dépasser la capacité
        for line in self:
            if line.room_id and line.student_count > line.room_id.capacity:
                raise ValidationError(
                    "La salle %s (capacité %s) ne peut pas accueillir %s étudiants."
                    % (line.room_id.code, line.room_id.capacity, line.student_count)
                )

    @api.constrains("supervisor_ids", "exam_id")
    def _check_supervisor_conflict(self):
        # 4.2 : un surveillant ne peut pas être sur deux examens en même temps
        for line in self:
            exam = line.exam_id
            if not exam.date or not line.supervisor_ids:
                continue
            other_lines = exam._get_overlapping_exams().mapped("room_line_ids")
            for supervisor in line.supervisor_ids:
                conflict = other_lines.filtered(
                    lambda l, s=supervisor: s in l.supervisor_ids
                )
                if conflict:
                    raise ValidationError(
                        "Le surveillant %s est déjà affecté à l'examen « %s » sur "
                        "le même créneau horaire." % (
                            supervisor.name,
                            conflict[0].exam_id.name,
                        )
                    )

    @api.constrains("room_id", "exam_id")
    def _check_room_availability(self):
        # 4.3 : refuser une salle indisponible (état ou période d'indisponibilité)
        for line in self:
            room = line.room_id
            if not room:
                continue
            if room.state == "unavailable":
                raise ValidationError(
                    "La salle %s est marquée indisponible." % room.code
                )
            start, end = line.exam_id._get_time_range()
            if start is None:
                continue
            conflict = room.unavailability_ids.filtered(
                lambda u: u.date_start <= end and u.date_end >= start
            )
            if conflict:
                raise ValidationError(
                    "La salle %s est indisponible sur le créneau de l'examen." % room.code
                )

    @api.constrains("supervisor_ids", "exam_id")
    def _check_supervisor_availability(self):
        # 4.3 : refuser un intervenant inactif ou indisponible
        for line in self:
            start, end = line.exam_id._get_time_range()
            for supervisor in line.supervisor_ids:
                if supervisor.status == "inactive":
                    raise ValidationError(
                        "Le surveillant %s est inactif." % supervisor.name
                    )
                if start is None:
                    continue
                conflict = supervisor.unavailability_ids.filtered(
                    lambda u: u.date_start <= end and u.date_end >= start
                )
                if conflict:
                    raise ValidationError(
                        "Le surveillant %s est indisponible sur le créneau de "
                        "l'examen." % supervisor.name
                    )
