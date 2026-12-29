# -*- coding: utf-8 -*-
from datetime import datetime, time, timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class ExamAutoAssignment(models.TransientModel):
    _name = "exam.auto.assignment"
    _description = "Affectation automatique des salles et des surveillants"

    session_id = fields.Many2one(
        comodel_name="exam.session",
        string="Session",
        required=True,
        domain="[('state', '=', 'draft')]",
    )
    line_ids = fields.One2many(
        comodel_name="exam.auto.assignment.line",
        inverse_name="wizard_id",
        string="Compte rendu",
    )
    summary = fields.Text(string="Synthèse", readonly=True)
    planned_count = fields.Integer(
        string="Planifiés", compute="_compute_counts"
    )
    unplanned_count = fields.Integer(
        string="Non planifiés", compute="_compute_counts"
    )

    @api.depends("line_ids.status")
    def _compute_counts(self):
        for wizard in self:
            wizard.planned_count = len(
                wizard.line_ids.filtered(lambda l: l.status == "planned")
            )
            wizard.unplanned_count = len(
                wizard.line_ids.filtered(lambda l: l.status == "unplanned")
            )

    # --- outils ---------------------------------------------------------

    def _slot_range(self, date, slot):
        """Plage datetime d'un créneau pour une date donnée."""
        base = datetime.combine(date, time.min)
        return (
            base + timedelta(hours=slot.hour_start),
            base + timedelta(hours=slot.hour_end),
        )

    def _get_session_dates(self):
        session = self.session_id
        if not (session.date_start and session.date_end):
            return []
        dates = []
        day = session.date_start
        while day <= session.date_end:
            dates.append(day)
            day += timedelta(days=1)
        return dates

    def _get_free_rooms(self, exam, date, slot):
        """6.1 : salles libres, de type et de capacité adaptés au créneau."""
        Room = self.env["exam.room"]
        domain = [("state", "=", "available")]
        if exam.required_room_type:
            domain.append(("room_type", "=", exam.required_room_type))
        rooms = Room.search(domain)
        # salles déjà occupées par un examen qui chevauche le créneau
        occupied = set(self.env["exam.exam.room"].search([
            ("exam_id.date", "=", date),
            ("exam_id.hour_start", "<", slot.hour_end),
            ("exam_id.hour_end", ">", slot.hour_start),
        ]).mapped("room_id").ids)
        # salles indisponibles sur la période du créneau
        start, end = self._slot_range(date, slot)
        unavailable = set(self.env["exam.room.unavailability"].search([
            ("date_start", "<", end),
            ("date_end", ">", start),
        ]).mapped("room_id").ids)
        excluded = occupied | unavailable
        return rooms.filtered(lambda r: r.id not in excluded)

    def _get_available_supervisors(self, date, slot):
        """6.2 : surveillants actifs, disponibles et non déjà occupés."""
        Sup = self.env["exam.supervisor"]
        start, end = self._slot_range(date, slot)
        sups = Sup.search([("status", "=", "active")])
        sups = sups.filtered(lambda s: not any(
            u.date_start < end and u.date_end > start
            for u in s.unavailability_ids
        ))
        busy = set(self.env["exam.exam.room"].search([
            ("exam_id.date", "=", date),
            ("exam_id.hour_start", "<", slot.hour_end),
            ("exam_id.hour_end", ">", slot.hour_start),
        ]).mapped("supervisor_ids").ids)
        return sups.filtered(lambda s: s.id not in busy)

    def _supervisor_load(self, supervisor):
        """Charge de surveillances de l'intervenant sur la session (période)."""
        return self.env["exam.exam.room"].search_count([
            ("supervisor_ids", "in", [supervisor.id]),
            ("exam_id.session_id", "=", self.session_id.id),
        ])

    def _passes_quota_rest(self, supervisor, exam, date, slot, rules):
        """Applique les règles 4.4 (quotas et temps de repos) pour le choix."""
        Line = self.env["exam.exam.room"]
        max_day = supervisor.max_per_day or rules["max_day"]
        if max_day:
            count = Line.search_count([
                ("supervisor_ids", "in", [supervisor.id]),
                ("exam_id.date", "=", date),
            ])
            if count + 1 > max_day:
                return False
        max_period = supervisor.max_per_period or rules["max_period"]
        if max_period:
            count = Line.search_count([
                ("supervisor_ids", "in", [supervisor.id]),
                ("exam_id.session_id", "=", exam.session_id.id),
            ])
            if count + 1 > max_period:
                return False
        rest = rules["rest"]
        if rest:
            start, end = self._slot_range(date, slot)
            for other in Line.search([("supervisor_ids", "in", [supervisor.id])]):
                o_start, o_end = other.exam_id._get_time_range()
                if o_start is None:
                    continue
                if o_end <= start:
                    gap = (start - o_end).total_seconds() / 3600.0
                elif o_start >= end:
                    gap = (o_start - end).total_seconds() / 3600.0
                else:
                    continue
                if gap < rest:
                    return False
        return True

    def _pick_supervisors(self, exam, date, slot, rooms, per_room, rules):
        """6.2 : retient les surveillants disponibles les moins chargés."""
        needed = len(rooms) * per_room
        candidates = self._get_available_supervisors(date, slot)
        candidates = candidates.filtered(
            lambda s: self._passes_quota_rest(s, exam, date, slot, rules)
        )
        candidates = candidates.sorted(key=self._supervisor_load)
        if len(candidates) < needed:
            return None
        pool = candidates[:needed]
        result = {}
        index = 0
        for room in rooms:
            result[room.id] = pool[index:index + per_room]
            index += per_room
        return result

    def _find_placement(self, exam):
        """Cherche une date, un créneau, des salles et des surveillants."""
        session = self.session_id
        rules = self.env["exam.exam.room"]._get_rules()
        if exam.effectif <= 0:
            return None, "Effectif nul : aucun groupe concerné par l'examen."
        if not session.slot_ids:
            return None, "Aucun créneau horaire n'est défini pour la session."
        dates = self._get_session_dates()
        if not dates:
            return None, "Aucune date dans la période de la session."
        per_room = max(1, rules["min"])
        if rules["max"]:
            per_room = min(per_room, rules["max"])
        last_reason = (
            "Aucune salle libre de type et de capacité adaptés sur les créneaux "
            "de la session."
        )
        for date in dates:
            for slot in session.slot_ids.sorted("hour_start"):
                free_rooms = self._get_free_rooms(exam, date, slot)
                if sum(r.capacity for r in free_rooms) < exam.effectif:
                    continue
                chosen = []
                remaining = exam.effectif
                for room in free_rooms.sorted(lambda r: r.capacity, reverse=True):
                    chosen.append(room)
                    remaining -= room.capacity
                    if remaining <= 0:
                        break
                supervisors = self._pick_supervisors(
                    exam, date, slot, chosen, per_room, rules
                )
                if supervisors is None:
                    last_reason = (
                        "Surveillants disponibles en nombre insuffisant sur "
                        "les créneaux libres."
                    )
                    continue
                return {
                    "date": date,
                    "slot": slot,
                    "rooms": chosen,
                    "supervisors": supervisors,
                }, None
        return None, last_reason

    def _apply_placement(self, exam, placement):
        """Écrit l'affectation ; les contrôles de la phase 4 s'appliquent (6.3)."""
        try:
            with self.env.cr.savepoint():
                exam.write({
                    "date": placement["date"],
                    "slot_id": placement["slot"].id,
                    "hour_start": placement["slot"].hour_start,
                    "duration": placement["slot"].hour_end - placement["slot"].hour_start,
                })
                remaining = exam.effectif
                for room in placement["rooms"]:
                    count = min(remaining, room.capacity)
                    remaining -= count
                    supervisors = placement["supervisors"].get(room.id, [])
                    self.env["exam.exam.room"].create({
                        "exam_id": exam.id,
                        "room_id": room.id,
                        "student_count": count,
                        "supervisor_ids": [(6, 0, [s.id for s in supervisors])],
                    })
            return True, None
        except (ValidationError, UserError, AccessError) as error:
            return False, error.args[0] if error.args else str(error)

    def _line_vals(self, exam, status, placement=None, reason=None):
        vals = {
            "wizard_id": self.id,
            "exam_id": exam.id,
            "effectif": exam.effectif,
            "status": status,
        }
        if placement:
            names = sorted({s.name for group in placement["supervisors"].values() for s in group})
            vals.update({
                "date": placement["date"],
                "slot_id": placement["slot"].id,
                "room_names": ", ".join(r.code for r in placement["rooms"]),
                "supervisor_names": ", ".join(names),
            })
        if reason:
            vals["reason"] = reason
        return vals

    def action_assign(self):
        # 6.4 : la session reste en brouillon, le Responsable corrige ensuite
        self.ensure_one()
        self.line_ids.unlink()
        Line = self.env["exam.auto.assignment.line"]
        exams = self.session_id.exam_ids.filtered(lambda e: not e.room_line_ids)
        # 6.1 : traiter d'abord les examens au plus grand effectif
        exams = exams.sorted(key=lambda e: e.effectif, reverse=True)
        planned = 0
        for exam in exams:
            placement, reason = self._find_placement(exam)
            if placement:
                ok, error = self._apply_placement(exam, placement)
                if ok:
                    planned += 1
                    Line.create(self._line_vals(exam, "planned", placement=placement))
                else:
                    Line.create(self._line_vals(exam, "unplanned", reason=error))
            else:
                Line.create(self._line_vals(exam, "unplanned", reason=reason))
        total = len(exams)
        self.summary = (
            "%s examen(s) à planifier : %s planifié(s), %s non planifié(s). "
            "La proposition reste en brouillon."
            % (total, planned, total - planned)
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
            "context": self.env.context,
        }


class ExamAutoAssignmentLine(models.TransientModel):
    _name = "exam.auto.assignment.line"
    _description = "Résultat d'affectation automatique"
    _order = "status, exam_id"

    wizard_id = fields.Many2one(
        comodel_name="exam.auto.assignment",
        string="Assistant",
        required=True,
        ondelete="cascade",
    )
    exam_id = fields.Many2one(
        comodel_name="exam.exam",
        string="Examen",
        required=True,
    )
    effectif = fields.Integer(string="Effectif")
    status = fields.Selection(
        selection=[
            ("planned", "Planifié"),
            ("unplanned", "Non planifié"),
        ],
        string="Statut",
    )
    date = fields.Date(string="Date")
    slot_id = fields.Many2one(comodel_name="exam.slot", string="Créneau")
    room_names = fields.Char(string="Salles")
    supervisor_names = fields.Char(string="Surveillants")
    reason = fields.Text(string="Motif")
