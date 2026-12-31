# -*- coding: utf-8 -*-
import json
from datetime import date

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

# 5.1 : états du planning
PLANNING_STATES = [
    ("draft", "Brouillon"),
    ("validated", "Validé"),
    ("published", "Publié"),
]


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
    exam_ids = fields.One2many(
        comodel_name="exam.exam",
        inverse_name="session_id",
        string="Examens",
    )
    state = fields.Selection(
        selection=PLANNING_STATES,
        string="État",
        default="draft",
        required=True,
    )
    history_ids = fields.One2many(
        comodel_name="exam.planning.history",
        inverse_name="session_id",
        string="Historique des états",
    )
    note = fields.Text(string="Notes")
    notification_ids = fields.One2many(
        comodel_name="exam.notification.log",
        inverse_name="session_id",
        string="Notifications envoyées",
    )
    published_snapshot = fields.Text(
        string="Instantané des surveillances (dernière publication)",
        readonly=True,
        copy=False,
        help="Affectations des intervenants au moment de la dernière "
             "publication. Sert à ne notifier que les intervenants dont "
             "l'affectation a changé lors d'une republication.",
    )

    # --- 4.4 : règles d'affectation propres à la session ----------------
    min_supervisors_per_room = fields.Integer(
        string="Surveillants minimum par salle",
        default=0,
        help="0 = pas de minimum. Nombre minimal de surveillants exigé par salle.",
    )
    max_supervisors_per_room = fields.Integer(
        string="Surveillants maximum par salle",
        default=2,
        help="0 = pas de maximum.",
    )
    max_per_day = fields.Integer(
        string="Surveillances maximum par jour",
        default=0,
        help="0 = illimité. Valeur par défaut pour les intervenants sans limite propre.",
    )
    max_per_period = fields.Integer(
        string="Surveillances maximum par session",
        default=0,
        help="0 = illimité. Valeur par défaut pour les intervenants sans limite propre.",
    )
    rest_time_hours = fields.Float(
        string="Repos minimum entre deux surveillances (heures)",
        default=0.0,
        help="0 = pas de contrainte de repos.",
    )

    def _get_rules(self):
        """4.4 : règles d'affectation définies sur la session."""
        self.ensure_one()
        return {
            "min": self.min_supervisors_per_room,
            "max": self.max_supervisors_per_room,
            "max_day": self.max_per_day,
            "max_period": self.max_per_period,
            "rest": self.rest_time_hours,
        }

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for record in self:
            if record.date_start and record.date_end and record.date_end < record.date_start:
                raise ValidationError(
                    "La date de fin de la session doit être postérieure ou égale "
                    "à la date de début."
                )
            # Revalider les créneaux si la période de la session est modifiée.
            record.slot_ids._check_within_session()

    # --- 5.1 : workflow du planning -------------------------------------

    def _check_manager_rights(self):
        # 5.2 : seule la personne Responsable peut valider ou publier
        if not self.env.user.has_group("exam_management.group_exam_manager"):
            raise AccessError(
                "Seul un Responsable est habilité à valider ou publier un planning."
            )

    def _log_state_change(self, state_from, state_to):
        # 5.1 : tracer les changements d'état
        self.ensure_one()
        self.env["exam.planning.history"].create({
            "session_id": self.id,
            "state_from": state_from,
            "state_to": state_to,
        })

    def _get_incomplete_reasons(self):
        """5.2 : raisons pour lesquelles le planning n'est pas complet."""
        self.ensure_one()
        reasons = []
        if not self.exam_ids:
            reasons.append("la session ne contient aucun examen")
        for exam in self.exam_ids:
            problems = []
            if not exam.date:
                problems.append("date")
            if not exam.slot_id:
                problems.append("créneau")
            if not exam.room_line_ids:
                problems.append("salle")
            for line in exam.room_line_ids:
                if not line.supervisor_ids:
                    problems.append("surveillant (salle %s)" % line.room_id.code)
            if problems:
                reasons.append(
                    "examen « %s » : %s manquant(s)" % (exam.name, ", ".join(problems))
                )
        return reasons

    def action_validate(self):
        # 5.2 : refuser de valider un planning incomplet
        self.ensure_one()
        self._check_manager_rights()
        if self.state != "draft":
            raise UserError("Seul un planning en brouillon peut être validé.")
        reasons = self._get_incomplete_reasons()
        if reasons:
            raise ValidationError(
                "Le planning est incomplet et ne peut pas être validé :\n- %s"
                % "\n- ".join(reasons)
            )
        self._log_state_change(self.state, "validated")
        self.state = "validated"

    def action_publish(self):
        # 5.2 : publication réservée au Responsable
        self.ensure_one()
        self._check_manager_rights()
        if self.state != "validated":
            raise UserError("Seul un planning validé peut être publié.")
        self._log_state_change(self.state, "published")
        self.state = "published"
        changed_ids = self._get_changed_supervisor_ids()
        if changed_ids is None:
            # Première publication : tous les intervenants sont informés.
            supervisors = None
        else:
            # Republication : seuls les intervenants dont l'affectation a
            # changé depuis la dernière publication, y compris ceux retirés.
            supervisors = self.env["exam.supervisor"].browse(sorted(changed_ids))
        self._notify_supervisors(supervisors)
        self.published_snapshot = json.dumps(self._get_supervisor_assignments())

    # --- 8.2 : information des intervenants à la publication ------------

    def _get_session_supervisors(self):
        """Tous les intervenants affectés à un examen de la session."""
        self.ensure_one()
        return self.exam_ids.mapped("room_line_ids.supervisor_ids")

    def _get_supervisor_assignments(self):
        """Instantané des affectations pour la comparaison entre publications.

        Renvoie ``{id intervenant: [(id examen, id salle, date, heure début,
        durée), ...]}``, la date et les heures décrivant la surveillance.
        """
        self.ensure_one()
        assignments = {}
        for line in self.exam_ids.room_line_ids:
            exam = line.exam_id
            entry = [
                exam.id,
                line.room_id.id,
                str(exam.date or ""),
                round(exam.hour_start or 0.0, 4),
                round(exam.duration or 0.0, 4),
            ]
            for supervisor in line.supervisor_ids:
                assignments.setdefault(supervisor.id, []).append(entry)
        for supervisor_id, entries in assignments.items():
            assignments[supervisor_id] = sorted(entries)
        return assignments

    def _get_changed_supervisor_ids(self):
        """Identifiants des intervenants dont l'affectation a changé depuis la
        dernière publication (ajout, retrait, salle, date ou heure).

        Renvoie ``None`` s'il n'y a jamais eu de publication, ce qui signifie
        que tous les intervenants doivent être informés.
        """
        self.ensure_one()
        if not self.published_snapshot:
            return None
        previous = {
            int(supervisor_id): entries
            for supervisor_id, entries
            in json.loads(self.published_snapshot).items()
        }
        current = self._get_supervisor_assignments()
        changed = set()
        for supervisor_id in set(previous) | set(current):
            if previous.get(supervisor_id) != current.get(supervisor_id):
                changed.add(supervisor_id)
        return changed

    def _notify_supervisors(self, supervisors=None):
        """8.2 : envoie à chaque intervenant concerné son planning (e-mail +
        notification interne).

        ``supervisors`` vaut ``None`` pour informer tous les intervenants de la
        session (cas de la première publication).
        """
        self.ensure_one()
        if supervisors is None:
            supervisors = self._get_session_supervisors()
        template = self.env.ref(
            "exam_management.mail_template_supervisor_planning",
            raise_if_not_found=False,
        )
        supervisors._send_planning_notification(
            template, "published", session=self,
        )

    def action_reset_draft(self):
        self.ensure_one()
        self._check_manager_rights()
        if self.state == "draft":
            raise UserError("Le planning est déjà en brouillon.")
        self._log_state_change(self.state, "draft")
        self.state = "draft"

    def action_open_auto_assign(self):
        """Ouvre l'assistant d'affectation automatique pour cette session."""
        self.ensure_one()
        return {
            "name": "Affectation automatique",
            "type": "ir.actions.act_window",
            "res_model": "exam.auto.assignment",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_session_id": self.id},
        }

    def _get_planning_exams(self):
        """7.1 : examens de la session triés par date puis heure."""
        return self.exam_ids.sorted(
            key=lambda e: (e.date or date.min, e.hour_start or 0.0)
        )

    def action_create_exam(self):
        """Ouvre le modal de création d'examen depuis la fiche session.

        La session est enregistrée automatiquement (comportement standard d'un
        bouton d'objet), ce qui persiste ses créneaux horaires : ils sont alors
        proposés dans le champ « Créneau » du formulaire, sans devoir enregistrer
        la session au préalable. La session reste implicite (champ masqué).
        """
        self.ensure_one()
        view = self.env.ref("exam_management.view_exam_exam_form_session")
        return {
            "name": "Créer un examen",
            "type": "ir.actions.act_window",
            "res_model": "exam.exam",
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
            "context": {"default_session_id": self.id},
        }


class ExamPlanningHistory(models.Model):
    _name = "exam.planning.history"
    _description = "Historique des changements d'état du planning"
    _order = "change_date desc, id desc"

    session_id = fields.Many2one(
        comodel_name="exam.session",
        string="Session",
        required=True,
        ondelete="cascade",
    )
    state_from = fields.Selection(selection=PLANNING_STATES, string="État précédent")
    state_to = fields.Selection(
        selection=PLANNING_STATES,
        string="Nouvel état",
        required=True,
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Utilisateur",
        required=True,
        default=lambda self: self.env.user,
    )
    change_date = fields.Datetime(
        string="Date du changement",
        required=True,
        default=fields.Datetime.now,
    )


class ExamSlot(models.Model):
    _name = "exam.slot"
    _description = "Créneau horaire"
    _order = "session_id, date_start"

    session_id = fields.Many2one(
        comodel_name="exam.session",
        string="Session",
        required=True,
        ondelete="cascade",
    )
    date_start = fields.Datetime(string="Date début", required=True)
    date_end = fields.Datetime(string="Date fin", required=True)
    display_name = fields.Char(
        string="Créneau",
        compute="_compute_display_name",
    )

    _slot_uniq = models.Constraint(
        "UNIQUE (session_id, date_start, date_end)",
        "Ce créneau existe déjà pour cette session.",
    )

    def _get_slot_label(self):
        """Libellé « 15/02/2027 09:00 - 11:00 » (fuseau de l'utilisateur)."""
        self.ensure_one()
        if not self.date_start or not self.date_end:
            return ""
        start = fields.Datetime.context_timestamp(self, self.date_start)
        end = fields.Datetime.context_timestamp(self, self.date_end)
        if start.date() == end.date():
            return "%s %s - %s" % (
                start.strftime("%d/%m/%Y"),
                start.strftime("%H:%M"),
                end.strftime("%H:%M"),
            )
        return "%s %s - %s %s" % (
            start.strftime("%d/%m/%Y"),
            start.strftime("%H:%M"),
            end.strftime("%d/%m/%Y"),
            end.strftime("%H:%M"),
        )

    @api.depends("date_start", "date_end")
    def _compute_display_name(self):
        for record in self:
            record.display_name = record._get_slot_label()

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for record in self:
            if (
                record.date_start
                and record.date_end
                and record.date_end <= record.date_start
            ):
                raise ValidationError(
                    "La date de fin du créneau doit être postérieure à sa date de "
                    "début."
                )

    @api.constrains("date_start", "date_end", "session_id")
    def _check_within_session(self):
        # La période de la session est interprétée dans le fuseau de l'utilisateur,
        # dernier jour inclus.
        for record in self:
            session = record.session_id
            if not session or not record.date_start or not record.date_end:
                continue
            start = fields.Datetime.context_timestamp(record, record.date_start).date()
            end = fields.Datetime.context_timestamp(record, record.date_end).date()
            if session.date_start and start < session.date_start:
                raise ValidationError(
                    "Le créneau doit rester dans la période de la session "
                    "(début au plus tôt le %s)." % session.date_start
                )
            if session.date_end and end > session.date_end:
                raise ValidationError(
                    "Le créneau doit rester dans la période de la session "
                    "(fin au plus tard le %s)." % session.date_end
                )
