# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ExamNotificationLog(models.Model):
    _name = "exam.notification.log"
    _description = "Journal des notifications envoyées"
    _order = "send_date desc, id desc"

    name = fields.Char(string="Objet", required=True)
    session_id = fields.Many2one(
        comodel_name="exam.session",
        string="Session",
        ondelete="set null",
    )
    supervisor_id = fields.Many2one(
        comodel_name="exam.supervisor",
        string="Intervenant",
        ondelete="set null",
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Émis par",
        default=lambda self: self.env.user,
    )
    send_date = fields.Datetime(
        string="Date d'envoi",
        required=True,
        default=fields.Datetime.now,
    )
    notification_type = fields.Selection(
        selection=[
            ("email", "E-mail"),
            ("internal", "Notification interne"),
        ],
        string="Canal",
        required=True,
    )
    status = fields.Selection(
        selection=[
            ("queued", "En attente"),
            ("sent", "Envoyé"),
            ("failed", "Échec"),
        ],
        string="Statut",
        required=True,
        default="queued",
    )
    reason = fields.Selection(
        selection=[
            ("published", "Publication"),
            ("modified", "Modification"),
        ],
        string="Motif",
    )
    mail_mail_id = fields.Many2one(
        comodel_name="mail.mail",
        string="Message",
        ondelete="set null",
    )
    note = fields.Text(string="Détail")

    # --- 8.4 : synchronisation du statut avec le résultat réel -----------
    _MAIL_STATE_MAP = {
        "sent": "sent",
        "outgoing": "queued",
        "exception": "failed",
        "cancel": "failed",
    }

    @api.model
    def _sync_mail_status(self):
        """Aligne le statut des journaux e-mail sur l'état réel du mail.mail.

        Aucun e-mail n'est renvoyé : on se contente de relire l'état du mail
        déjà généré. Les mails absents (supprimés automatiquement par Odoo
        après traitement) sont considérés comme remis, car Odoo ne supprime un
        mail qu'en cas de succès (ou d'adresse invalide).
        """
        logs = self.sudo().search([
            ("notification_type", "=", "email"),
            ("status", "=", "queued"),
        ])
        for log in logs:
            mail = log.mail_mail_id
            if mail:
                new_status = self._MAIL_STATE_MAP.get(mail.state)
                if new_status:
                    log.status = new_status
            else:
                log.status = "sent"
        return True


class IrUiMenu(models.Model):
    """Point 1 : le menu « Mes notifications » est réservé au Surveillant.

    Le rôle Responsable hérite du rôle Surveillant (``implied_ids``) : il voit
    donc le menu malgré son groupe. On retire explicitement ce menu pour les
    membres du groupe Responsable (et donc l'administrateur, qui en fait partie).
    """

    _inherit = "ir.ui.menu"

    @api.model
    def _visible_menu_ids(self, debug=False):
        visible = set(super()._visible_menu_ids(debug))
        menu = self.env.ref(
            "exam_management.menu_exam_notification_log_mine",
            raise_if_not_found=False,
        )
        if menu and menu.id in visible:
            manager_group = self.env.ref(
                "exam_management.group_exam_manager",
                raise_if_not_found=False,
            )
            if manager_group and manager_group.id in self.env.user._get_group_ids():
                visible.discard(menu.id)
        return frozenset(visible)
