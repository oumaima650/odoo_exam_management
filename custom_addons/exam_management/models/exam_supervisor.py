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
    max_per_period = fields.Integer(string="Max surveillances / session", default=0)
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

    @api.model_create_multi
    def create(self, vals_list):
        supervisors = super().create(vals_list)
        supervisors._ensure_supervisor_group()
        return supervisors

    def write(self, vals):
        result = super().write(vals)
        if "user_id" in vals:
            self._ensure_supervisor_group()
        return result

    def _ensure_supervisor_group(self):
        """Garantit que l'utilisateur Odoo lié peut accéder à l'espace surveillant."""
        group = self.env.ref(
            "exam_management.group_exam_supervisor", raise_if_not_found=False
        )
        if not group:
            return
        for supervisor in self:
            user = supervisor.user_id
            if user and group not in user.all_group_ids:
                user.sudo().write({"group_ids": [(4, group.id)]})

    def _get_planning_lines(self):
        """7.2 : surveillances de l'intervenant triées par date puis heure."""
        self.ensure_one()
        return self.supervision_ids.sorted(
            key=lambda l: (l.exam_id.date or date.min, l.exam_id.hour_start or 0.0)
        )

    # --- 8.2 / 8.3 / 8.4 : information des intervenants -----------------

    _REASON_LABELS = {
        "published": "publié",
        "modified": "modifié",
    }
    _MAIL_STATE_MAP = {
        "sent": "sent",
        "outgoing": "queued",
        "exception": "failed",
        "cancel": "failed",
    }

    @api.model
    def _mail_log_status(self, mail):
        """8.4 : traduit l'état d'un mail.mail en statut de journal."""
        return self._MAIL_STATE_MAP.get(mail.state, "queued")

    def _send_planning_notification(self, template, reason, session=None, note=None):
        """8.2/8.3/8.4 : prévient l'intervenant (e-mail + notification interne)
        puis journalise chaque envoi avec son statut réel."""
        Log = self.env["exam.notification.log"].sudo()
        session = session[:1] if session else session
        label = self._REASON_LABELS.get(reason, reason)
        for supervisor in self:
            # --- Canal e-mail : envoi réel puis lecture du résultat ----------
            if template and supervisor.email:
                # force_send=True déclenche l'envoi immédiat ; auto_delete=False
                # conserve le mail.mail afin de pouvoir lire son état réel
                # (« sent »/« exception ») sans jamais renvoyer le message.
                mail_id = template.send_mail(
                    supervisor.id,
                    force_send=True,
                    email_values={"auto_delete": False},
                )
                mail = self.env["mail.mail"].browse(mail_id)
                Log.create({
                    "name": mail.subject or template.name,
                    "session_id": session.id if session else False,
                    "supervisor_id": supervisor.id,
                    "notification_type": "email",
                    "status": self._mail_log_status(mail),
                    "mail_mail_id": mail.id,
                    "reason": reason,
                    "note": note,
                })
            # --- Canal interne : vraie notification dans Odoo ---------------
            if supervisor.user_id:
                created = supervisor._notify_planning_inbox(label)
                Log.create({
                    "name": "Notification interne - planning %s" % label,
                    "session_id": session.id if session else False,
                    "supervisor_id": supervisor.id,
                    "notification_type": "internal",
                    "status": "sent" if created else "failed",
                    "reason": reason,
                    "note": note,
                })
        return True

    def _notify_planning_inbox(self, label):
        """Crée une vraie notification interne (boîte de réception Odoo) pour
        l'utilisateur lié au surveillant.

        Odoo route la notification selon la préférence ``notification_type`` de
        l'utilisateur : avec la valeur par défaut « par e-mail », aucune
        notification interne n'est créée et rien n'apparaît dans Discussion.
        On force donc temporairement la boîte de réception pour ce destinataire
        puis on rétablit sa préférence.

        :return: True uniquement si une notification interne a bien été créée
            pour ce destinataire.
        """
        self.ensure_one()
        user = self.user_id
        if not user or user.share:
            # Un utilisateur portail/partagé ne peut pas recevoir de notification
            # interne : on le signale honnêtement plutôt que de mentir.
            return False
        partner = user.partner_id
        Notification = self.env["mail.notification"].sudo()
        previous_type = user.notification_type
        if previous_type != "inbox":
            user.sudo().write({"notification_type": "inbox"})
        try:
            message = self.env["mail.thread"].sudo().message_notify(
                model="exam.supervisor",
                res_id=self.id,
                subject="Planning de surveillance %s" % label,
                body="Votre planning de surveillance a été %s. "
                     "Consultez la liste de vos examens." % label,
                partner_ids=partner.ids,
            )
        finally:
            if previous_type != "inbox":
                user.sudo().write({"notification_type": previous_type})
        return bool(Notification.search([
            ("mail_message_id", "=", message.id),
            ("res_partner_id", "=", partner.id),
            ("notification_type", "=", "inbox"),
        ], limit=1))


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

    @api.constrains("date_start", "date_end", "supervisor_id")
    def _check_overlap_with_supervision(self):
        """4.3 : refuser une indisponibilité qui chevauche un examen auquel
        l'intervenant est déjà affecté, en indiquant l'examen concerné."""
        for unavailability in self:
            if not (unavailability.date_start and unavailability.date_end):
                continue
            # Indisponibilité (UTC) ramenée en heure locale, comme
            # ExamExamRoom._get_local_unavailability_range / _check_within_slot.
            u_start = fields.Datetime.context_timestamp(
                unavailability, unavailability.date_start
            ).replace(tzinfo=None)
            u_end = fields.Datetime.context_timestamp(
                unavailability, unavailability.date_end
            ).replace(tzinfo=None)
            for line in unavailability.supervisor_id.supervision_ids:
                exam_start, exam_end = line.exam_id._get_time_range()
                if exam_start is None:
                    continue
                if u_start <= exam_end and u_end >= exam_start:
                    raise ValidationError(
                        "Impossible : %s est indisponible du %s au %s mais est "
                        "déjà affecté à l'examen « %s ». Choisissez une autre "
                        "période ou retirez-le de cet examen."
                        % (
                            unavailability.supervisor_id.name,
                            u_start.strftime("%d/%m/%Y %H:%M"),
                            u_end.strftime("%H:%M")
                            if u_start.date() == u_end.date()
                            else u_end.strftime("%d/%m/%Y %H:%M"),
                            line.exam_id.name,
                        )
                    )
