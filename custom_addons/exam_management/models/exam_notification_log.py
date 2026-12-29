# -*- coding: utf-8 -*-
from odoo import fields, models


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
