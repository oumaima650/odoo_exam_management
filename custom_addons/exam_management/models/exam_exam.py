# -*- coding: utf-8 -*-
from datetime import datetime, time, timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


def _semester_sort_key(code):
    """Clé de tri numérique d'un code semestre (« s10 » après « s9 »)."""
    digits = (code or "")[1:]
    return int(digits) if digits.isdigit() else 0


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
    code = fields.Char(string="Code")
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
    semester_id = fields.Many2one(
        comodel_name="exam.level.semester",
        string="Semestre",
        ondelete="restrict",
        help="Semestre choisi parmi les semestres autorisés du niveau de "
             "l'examen. La liste reste vide tant qu'aucun niveau n'est choisi.",
    )
    filiere_id = fields.Many2one(
        comodel_name="exam.filiere",
        string="Filière",
        ondelete="restrict",
    )
    level_id = fields.Many2one(
        comodel_name="exam.level",
        string="Niveau",
        ondelete="restrict",
    )
    level_ids = fields.Many2many(
        comodel_name="exam.level",
        string="Niveaux de la filière",
        compute="_compute_level_ids",
    )
    allowed_module_ids = fields.Many2many(
        comodel_name="exam.subject",
        string="Modules du niveau",
        compute="_compute_allowed_module_ids",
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
    date_start_dt = fields.Datetime(
        string="Début (date et heure)",
        compute="_compute_planning_datetimes",
        store=True,
        readonly=True,
        help="Champ technique utilisé par l'affichage calendrier.",
    )
    date_stop_dt = fields.Datetime(
        string="Fin (date et heure)",
        compute="_compute_planning_datetimes",
        store=True,
        readonly=True,
        help="Champ technique utilisé par l'affichage calendrier.",
    )
    hour_label = fields.Char(
        string="Horaire",
        compute="_compute_hour_label",
    )
    room_label = fields.Char(
        string="Salles",
        compute="_compute_room_label",
        help="Salles affectées à l'examen (lecture seule, utile aux intervenants).",
    )
    responsible_id = fields.Many2one(
        comodel_name="exam.supervisor",
        string="Responsable",
        ondelete="set null",
    )
    consignes = fields.Text(string="Consignes")

    # 8.3 : champs dont la modification, sur un planning validé ou publié,
    # doit déclencher une information des intervenants concernés
    PLANNING_TRACKED_FIELDS = (
        "date", "hour_start", "duration", "slot_id", "group_ids", "room_line_ids",
    )

    def write(self, vals):
        tracked = set(vals) & set(self.PLANNING_TRACKED_FIELDS)
        impacted_sessions = self.env["exam.session"]
        impacted_supervisors = self.env["exam.supervisor"]
        note = None
        if tracked:
            impacted_sessions = self.session_id.filtered(
                lambda s: s.state in ("validated", "published")
            )
            if impacted_sessions:
                impacted_supervisors = self.filtered(
                    lambda e: e.session_id in impacted_sessions
                ).room_line_ids.supervisor_ids
                labels = [
                    self._fields[f].string
                    for f in self.PLANNING_TRACKED_FIELDS if f in tracked
                ]
                note = "Champs modifiés : %s" % ", ".join(labels)
        res = super().write(vals)
        if impacted_supervisors:
            impacted_supervisors._send_planning_notification(
                self.env.ref(
                    "exam_management.mail_template_supervisor_change",
                    raise_if_not_found=False,
                ),
                "modified",
                session=impacted_sessions,
                note=note,
            )
        return res

    @api.depends("hour_start", "duration")
    def _compute_hour_end(self):
        for record in self:
            record.hour_end = (record.hour_start or 0.0) + (record.duration or 0.0)

    @api.depends("date", "hour_start", "hour_end")
    def _compute_planning_datetimes(self):
        # Positionne l'examen dans le temps pour les vues calendrier.
        for record in self:
            if not record.date:
                record.date_start_dt = False
                record.date_stop_dt = False
            else:
                base = datetime.combine(record.date, time.min)
                record.date_start_dt = base + timedelta(
                    hours=record.hour_start or 0.0
                )
                record.date_stop_dt = base + timedelta(
                    hours=record.hour_end or 0.0
                )

    def _float_to_time(self, value):
        """Convertit une heure décimale (ex. 8.5) en libellé HH:MM."""
        if value is None:
            return ""
        hours = int(value)
        minutes = int(round((value - hours) * 60))
        return "%02d:%02d" % (hours, minutes)

    @api.depends("hour_start", "hour_end")
    def _compute_hour_label(self):
        for record in self:
            if not record.hour_start and not record.hour_end:
                record.hour_label = ""
            else:
                record.hour_label = "%s - %s" % (
                    record._float_to_time(record.hour_start),
                    record._float_to_time(record.hour_end),
                )

    @api.depends("room_line_ids.room_id", "room_line_ids.student_count")
    def _compute_room_label(self):
        for record in self:
            record.room_label = record._get_rooms_label()

    @api.depends("group_ids.effectif")
    def _compute_effectif(self):
        for record in self:
            record.effectif = sum(record.group_ids.mapped("effectif"))

    # --- Filière / niveau : listes dépendantes ---------------------------

    @api.depends("filiere_id")
    def _compute_level_ids(self):
        # Niveaux proposés : ceux définis sur la filière choisie.
        for exam in self:
            exam.level_ids = exam.filiere_id.level_ids

    @api.depends("filiere_id", "level_id")
    def _compute_allowed_module_ids(self):
        # Modules (matières) enseignés au niveau choisi dans cette filière.
        Line = self.env["exam.filiere.level"]
        for exam in self:
            modules = self.env["exam.subject"]
            if exam.filiere_id and exam.level_id:
                line = Line.search([
                    ("filiere_id", "=", exam.filiere_id.id),
                    ("level_id", "=", exam.level_id.id),
                ], limit=1)
                modules = line.module_ids
            exam.allowed_module_ids = modules

    def _get_allowed_semester_ids(self):
        """Semestres autorisés du niveau choisi, triés par numéro. La liste
        reste vide tant qu'aucun niveau n'est choisi."""
        self.ensure_one()
        if not self.level_id:
            return self.env["exam.level.semester"]
        return self.level_id.allowed_semester_ids.sorted(
            key=lambda semester: _semester_sort_key(semester.semester)
        )

    def _is_semester_incompatible(self):
        # Le semestre doit appartenir au niveau choisi.
        return bool(self.semester_id) and self.semester_id.level_id != self.level_id

    def _get_allowed_semesters_label(self):
        """Libellés des semestres autorisés du niveau, ex. « S1, S2 »."""
        self.ensure_one()
        return ", ".join(
            semester.name for semester in self._get_allowed_semester_ids()
        )

    def _clear_incompatible_choices(self):
        """Efface la matière, les groupes et le semestre devenus incompatibles."""
        if self.semester_id and self.semester_id.level_id != self.level_id:
            self.semester_id = False
        if self.subject_id and self.subject_id not in self.allowed_module_ids:
            self.subject_id = False
        if self.group_ids:
            self.group_ids = self.group_ids.filtered(
                lambda g: g.filiere_id == self.filiere_id
                and g.level_id == self.level_id
            )

    @api.onchange("filiere_id")
    def _onchange_filiere_id(self):
        # La filière change : le niveau, la matière, les groupes et le semestre
        # qui ne correspondent plus sont effacés.
        if self.level_id and self.level_id not in self.filiere_id.level_ids:
            self.level_id = False
        self._clear_incompatible_choices()

    @api.onchange("level_id")
    def _onchange_level_id(self):
        self._clear_incompatible_choices()

    @api.constrains("filiere_id", "level_id", "subject_id", "group_ids", "semester_id")
    def _check_filiere_level_consistency(self):
        Line = self.env["exam.filiere.level"]
        for exam in self:
            if (
                exam.filiere_id
                and exam.level_id
                and exam.level_id not in exam.filiere_id.level_ids
            ):
                raise ValidationError(
                    "Le niveau « %s » n'appartient pas à la filière « %s »."
                    % (exam.level_id.name, exam.filiere_id.name)
                )
            if exam.semester_id and exam._is_semester_incompatible():
                raise ValidationError(
                    "Le semestre « %s » n'est pas autorisé pour le niveau « %s ». "
                    "Semestres autorisés : %s."
                    % (
                        exam.semester_id.name,
                        exam.level_id.name or "aucun",
                        exam._get_allowed_semesters_label() or "aucun",
                    )
                )
            if exam.filiere_id and exam.level_id and exam.subject_id:
                line = Line.search([
                    ("filiere_id", "=", exam.filiere_id.id),
                    ("level_id", "=", exam.level_id.id),
                ], limit=1)
                if exam.subject_id not in line.module_ids:
                    raise ValidationError(
                        "La matière « %s » n'est pas enseignée au niveau « %s » "
                        "de la filière « %s »."
                        % (
                            exam.subject_id.name,
                            exam.level_id.name,
                            exam.filiere_id.name,
                        )
                    )
            if exam.filiere_id and exam.level_id and exam.group_ids:
                wrong = exam.group_ids.filtered(
                    lambda g: g.filiere_id != exam.filiere_id
                    or g.level_id != exam.level_id
                )
                if wrong:
                    raise ValidationError(
                        "Les groupes %s ne correspondent pas à la filière et au "
                        "niveau de l'examen."
                        % ", ".join(wrong.mapped("name"))
                    )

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
        """Plage horaire (datetime) de l'examen à partir de sa date et de ses heures.

        La date et les heures de l'examen sont stockées sans fuseau : la plage
        renvoyée est donc exprimée en heure locale « murale ». Pour la comparer à
        une indisponibilité (stockée en UTC), il faut convertir cette dernière
        dans ce même référentiel (voir ``ExamExamRoom._get_local_unavailability_range``).
        """
        self.ensure_one()
        if not self.date:
            return None, None
        base = datetime.combine(self.date, time.min)
        start = base + timedelta(hours=self.hour_start or 0.0)
        end = base + timedelta(hours=self.hour_end or 0.0)
        return start, end

    def _get_groups_label(self):
        return ", ".join(self.group_ids.mapped("name"))

    def _get_rooms_label(self):
        return ", ".join(
            "%s (%s)" % (line.room_id.code, line.student_count)
            for line in self.room_line_ids
        )

    def _get_supervisors_label(self):
        names = self.room_line_ids.mapped("supervisor_ids").mapped("name")
        return ", ".join(sorted(set(names)))

    def action_print_my_planning(self):
        """7.2 : ouvre le planning individuel PDF de l'intervenant connecté."""
        supervisor = self.env["exam.supervisor"].search(
            [("user_id", "=", self.env.uid)], limit=1
        )
        if not supervisor:
            raise UserError(
                "Aucune fiche intervenant n'est rattachée à votre compte. "
                "Veuillez contacter un Responsable."
            )
        report = self.env.ref(
            "exam_management.action_report_exam_planning_supervisor"
        )
        return report.report_action(supervisor)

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
            # 4.4 : règles paramétrables (quotas, temps de repos)
            exam.room_line_ids._check_supervisor_quota()
            exam.room_line_ids._check_supervisor_rest()

    # --- Créneau de la session ------------------------------------------

    @api.onchange("session_id")
    def _onchange_session_id(self):
        # Le créneau choisi doit appartenir à la session de l'examen.
        if self.slot_id and self.slot_id.session_id != self.session_id:
            self.slot_id = False

    @api.onchange("slot_id")
    def _onchange_slot_id(self):
        # La date, l'heure de début et la durée proviennent du créneau choisi.
        if self.slot_id and self.slot_id.date_start:
            local = fields.Datetime.context_timestamp(self, self.slot_id.date_start)
            self.date = local.date()
            self.hour_start = local.hour + local.minute / 60.0
            if self.slot_id.date_end:
                end = fields.Datetime.context_timestamp(self, self.slot_id.date_end)
                duration = (end - local).total_seconds() / 3600.0
                if duration > 0:
                    self.duration = duration

    @api.constrains("slot_id", "session_id")
    def _check_slot_session(self):
        for exam in self:
            if exam.slot_id and exam.slot_id.session_id != exam.session_id:
                raise ValidationError(
                    "Le créneau « %s » n'appartient pas à la session de l'examen."
                    % exam.slot_id.display_name
                )

    @api.constrains("slot_id", "date", "hour_start", "duration")
    def _check_within_slot(self):
        # Un examen ne peut pas dépasser le créneau horaire sélectionné.
        for exam in self:
            if not exam.slot_id or not exam.date:
                continue
            slot_start = fields.Datetime.context_timestamp(
                exam, exam.slot_id.date_start
            ).replace(tzinfo=None)
            slot_end = fields.Datetime.context_timestamp(
                exam, exam.slot_id.date_end
            ).replace(tzinfo=None)
            start = datetime.combine(exam.date, time.min) + timedelta(
                hours=exam.hour_start or 0.0
            )
            end = start + timedelta(hours=exam.duration or 0.0)
            if start < slot_start or end > slot_end:
                raise ValidationError(
                    "L'examen « %s » dépasse le créneau horaire sélectionné (%s)."
                    % (exam.name, exam.slot_id.display_name)
                )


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

    # 8.3 : champs dont la modification, sur un planning validé ou publié,
    # doit déclencher une information des intervenants concernés
    CHANGE_TRACKED_FIELDS = ("supervisor_ids", "room_id", "student_count")

    def write(self, vals):
        tracked = set(vals) & set(self.CHANGE_TRACKED_FIELDS)
        active = self.env["exam.exam.room"]
        impacted_sessions = self.env["exam.session"]
        old_supervisors = self.env["exam.supervisor"]
        note = None
        if tracked:
            active = self.filtered(
                lambda l: l.exam_session_id.state in ("validated", "published")
            )
            if active:
                impacted_sessions = active.exam_session_id
                old_supervisors = active.supervisor_ids
                labels = [
                    self._fields[f].string
                    for f in self.CHANGE_TRACKED_FIELDS if f in tracked
                ]
                note = "Champs modifiés : %s" % ", ".join(labels)
        res = super().write(vals)
        if active:
            new_supervisors = self.filtered(
                lambda l: l.exam_session_id in impacted_sessions
            ).supervisor_ids
            (old_supervisors | new_supervisors)._send_planning_notification(
                self.env.ref(
                    "exam_management.mail_template_supervisor_change",
                    raise_if_not_found=False,
                ),
                "modified",
                session=impacted_sessions,
                note=note,
            )
        return res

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

    def _get_local_unavailability_range(self, unavailability):
        """Période d'indisponibilité ramenée dans le référentiel de l'examen.

        L'indisponibilité est stockée en UTC ; on la convertit en heure locale de
        l'utilisateur connecté (comme ``ExamExam._check_within_slot`` le fait pour
        les créneaux) afin de la comparer à ``ExamExam._get_time_range``.
        """
        start = fields.Datetime.context_timestamp(
            self, unavailability.date_start
        ).replace(tzinfo=None)
        end = fields.Datetime.context_timestamp(
            self, unavailability.date_end
        ).replace(tzinfo=None)
        return start, end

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
            conflict = None
            for unavailability in room.unavailability_ids:
                u_start, u_end = line._get_local_unavailability_range(unavailability)
                if u_start <= end and u_end >= start:
                    conflict = (u_start, u_end)
                    break
            if conflict:
                u_start, u_end = conflict
                raise ValidationError(
                    "Impossible : la salle %s est indisponible du %s au %s. "
                    "Choisissez un autre créneau ou une autre salle."
                    % (
                        room.code,
                        u_start.strftime("%d/%m/%Y %H:%M"),
                        u_end.strftime("%H:%M")
                        if u_start.date() == u_end.date()
                        else u_end.strftime("%d/%m/%Y %H:%M"),
                    )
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
                conflict = None
                for unavailability in supervisor.unavailability_ids:
                    u_start, u_end = line._get_local_unavailability_range(
                        unavailability
                    )
                    if u_start <= end and u_end >= start:
                        conflict = (u_start, u_end)
                        break
                if conflict:
                    u_start, u_end = conflict
                    raise ValidationError(
                        "Impossible : %s est indisponible du %s au %s. "
                        "Choisissez un autre créneau ou un autre surveillant."
                        % (
                            supervisor.name,
                            u_start.strftime("%d/%m/%Y %H:%M"),
                            u_end.strftime("%H:%M")
                            if u_start.date() == u_end.date()
                            else u_end.strftime("%d/%m/%Y %H:%M"),
                        )
                    )

    @api.constrains("supervisor_ids", "room_id", "exam_id")
    def _check_supervisors_per_room(self):
        # 4.4 : nombre minimal et maximal de surveillants par salle
        for line in self:
            rules = line.exam_id.session_id._get_rules()
            count = len(line.supervisor_ids)
            if rules["max"] and count > rules["max"]:
                raise ValidationError(
                    "La salle %s ne peut pas avoir plus de %s surveillant(s)."
                    % (line.room_id.code, rules["max"])
                )
            if rules["min"] and count < rules["min"]:
                raise ValidationError(
                    "La salle %s doit avoir au moins %s surveillant(s)."
                    % (line.room_id.code, rules["min"])
                )

    @api.constrains("supervisor_ids", "exam_id")
    def _check_supervisor_quota(self):
        # 4.4 : limite de surveillances par jour et par session
        Line = self.env["exam.exam.room"]
        for line in self:
            exam = line.exam_id
            rules = exam.session_id._get_rules()
            if not exam.date:
                continue
            for supervisor in line.supervisor_ids:
                max_day = supervisor.max_per_day or rules["max_day"]
                if max_day:
                    count = Line.search_count([
                        ("supervisor_ids", "in", [supervisor.id]),
                        ("exam_id.date", "=", exam.date),
                    ])
                    if count > max_day:
                        raise ValidationError(
                            "%s dépasse la limite de %s surveillance(s) par jour."
                            % (supervisor.name, max_day)
                        )
                max_period = supervisor.max_per_period or rules["max_period"]
                if max_period and exam.session_id:
                    count = Line.search_count([
                        ("supervisor_ids", "in", [supervisor.id]),
                        ("exam_id.session_id", "=", exam.session_id.id),
                    ])
                    if count > max_period:
                        raise ValidationError(
                            "%s dépasse la limite de %s surveillance(s) par session."
                            % (supervisor.name, max_period)
                        )

    @api.constrains("supervisor_ids", "exam_id")
    def _check_supervisor_rest(self):
        # 4.4 : temps de repos minimum entre deux surveillances
        Line = self.env["exam.exam.room"]
        for line in self:
            rules = line.exam_id.session_id._get_rules()
            if not rules["rest"]:
                continue
            start, end = line.exam_id._get_time_range()
            if start is None:
                continue
            for supervisor in line.supervisor_ids:
                others = Line.search([
                    ("id", "!=", line.id),
                    ("supervisor_ids", "in", [supervisor.id]),
                ])
                for other in others:
                    o_start, o_end = other.exam_id._get_time_range()
                    if o_start is None:
                        continue
                    if o_end <= start:
                        gap = (start - o_end).total_seconds() / 3600.0
                    elif o_start >= end:
                        gap = (o_start - end).total_seconds() / 3600.0
                    else:
                        continue  # chevauchement déjà contrôlé
                    if gap < rules["rest"]:
                        raise ValidationError(
                            "%s doit disposer d'au moins %s h de repos entre deux "
                            "surveillances (examen « %s » trop rapproché)."
                            % (supervisor.name, rules["rest"], other.exam_id.name)
                        )
