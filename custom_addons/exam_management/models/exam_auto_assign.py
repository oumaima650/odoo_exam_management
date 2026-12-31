    # -*- coding: utf-8 -*-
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
    state = fields.Selection(
        selection=[("draft", "À générer"), ("proposed", "Proposition")],
        string="État",
        default="draft",
    )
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

    def _slot_range(self, slot):
        """Plage datetime (heure locale) d'un créneau."""
        start = fields.Datetime.context_timestamp(self, slot.date_start)
        end = fields.Datetime.context_timestamp(self, slot.date_end)
        return start.replace(tzinfo=None), end.replace(tzinfo=None)

    def _overlapping_lines(self, start, end):
        """Lignes d'affectation dont l'examen chevauche la plage [start, end]."""
        lines = self.env["exam.exam.room"].search([
            ("exam_id.date", ">=", start.date()),
            ("exam_id.date", "<=", end.date()),
        ])
        result = self.env["exam.exam.room"]
        for line in lines:
            o_start, o_end = line.exam_id._get_time_range()
            if o_start is not None and o_start < end and o_end > start:
                result |= line
        return result

    def _get_free_rooms(self, exam, slot):
        """6.1 : salles libres, de type et de capacité adaptés au créneau."""
        Room = self.env["exam.room"]
        domain = [("state", "=", "available")]
        if exam.required_room_type:
            domain.append(("room_type", "=", exam.required_room_type))
        rooms = Room.search(domain)
        # salles déjà occupées par un examen qui chevauche le créneau
        start, end = self._slot_range(slot)
        occupied = set(self._overlapping_lines(start, end).mapped("room_id").ids)
        # salles indisponibles sur la période du créneau
        unavailable = set(self.env["exam.room.unavailability"].search([
            ("date_start", "<", end),
            ("date_end", ">", start),
        ]).mapped("room_id").ids)
        excluded = occupied | unavailable
        return rooms.filtered(lambda r: r.id not in excluded)

    def _get_available_supervisors(self, slot):
        """6.2 : surveillants actifs, disponibles et non déjà occupés."""
        Sup = self.env["exam.supervisor"]
        start, end = self._slot_range(slot)
        sups = Sup.search([("status", "=", "active")])
        sups = sups.filtered(lambda s: not any(
            u.date_start < end and u.date_end > start
            for u in s.unavailability_ids
        ))
        busy = set(self._overlapping_lines(start, end).mapped("supervisor_ids").ids)
        return sups.filtered(lambda s: s.id not in busy)

    def _supervisor_load(self, supervisor):
        """Charge de surveillances de l'intervenant sur la session."""
        return self.env["exam.exam.room"].search_count([
            ("supervisor_ids", "in", [supervisor.id]),
            ("exam_id.session_id", "=", self.session_id.id),
        ])

    def _passes_quota_rest(self, supervisor, exam, slot, rules):
        """Applique les règles 4.4 (quotas et temps de repos) pour le choix."""
        Line = self.env["exam.exam.room"]
        start, end = self._slot_range(slot)
        day = start.date()
        max_day = supervisor.max_per_day or rules["max_day"]
        if max_day:
            count = Line.search_count([
                ("supervisor_ids", "in", [supervisor.id]),
                ("exam_id.date", "=", day),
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

    def _pick_supervisors(self, exam, slot, rooms, per_room, rules):
        """6.2 : retient les surveillants disponibles les moins chargés."""
        needed = len(rooms) * per_room
        candidates = self._get_available_supervisors(slot)
        candidates = candidates.filtered(
            lambda s: self._passes_quota_rest(s, exam, slot, rules)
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

    def _find_group_clash(self, exam, start, end):
        """Examen qui empêche de placer ``exam`` sur la plage [start, end].

        Un groupe ne peut pas avoir deux examens sur le même créneau. On tient
        compte des examens déjà affectés (toutes sessions confondues) et des
        propositions créées lors de cette même exécution de l'assistant, afin
        de ne jamais proposer deux examens d'un même groupe en parallèle.
        Renvoie l'examen fautif, ou un enregistrement vide si le créneau est
        compatible avec les groupes de l'examen.
        """
        groups = exam.group_ids
        empty = self.env["exam.exam"]
        if not groups:
            return empty
        candidates = self.env["exam.exam"].search([
            ("id", "!=", exam.id),
            ("group_ids", "in", groups.ids),
            ("date", ">=", start.date()),
            ("date", "<=", end.date()),
        ])
        for other in candidates:
            o_start, o_end = other._get_time_range()
            if o_start is not None and o_start < end and o_end > start:
                return other
        for line in self.line_ids.filtered(
            lambda l: l.status == "planned" and l.slot_id
        ):
            if line.exam_id.id == exam.id:
                continue
            if not (line.exam_id.group_ids & groups):
                continue
            l_start, l_end = self._slot_range(line.slot_id)
            if l_start < end and l_end > start:
                return line.exam_id
        return empty

    def _find_placement(self, exam):
        """Cherche un créneau, des salles et des surveillants."""
        session = self.session_id
        rules = session._get_rules()
        if exam.effectif <= 0:
            return None, "Effectif nul : aucun groupe concerné par l'examen."
        if not session.slot_ids:
            return None, "Aucun créneau horaire n'est défini pour la session."
        per_room = max(1, rules["min"])
        if rules["max"]:
            per_room = min(per_room, rules["max"])
        last_reason = (
            "Aucune salle libre de type et de capacité adaptés sur les créneaux "
            "de la session."
        )
        for slot in session.slot_ids.sorted("date_start"):
            start, _end = self._slot_range(slot)
            clash = self._find_group_clash(exam, start, _end)
            if clash:
                last_reason = (
                    "Les groupes %s de l'examen ont déjà un examen « %s » sur le "
                    "créneau %s : placez cet examen sur un autre créneau."
                    % (exam._get_groups_label(), clash.name, slot._get_slot_label())
                )
                continue
            free_rooms = self._get_free_rooms(exam, slot)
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
                exam, slot, chosen, per_room, rules
            )
            if supervisors is None:
                last_reason = (
                    "Surveillants disponibles en nombre insuffisant sur "
                    "les créneaux libres."
                )
                continue
            return {
                "date": start.date(),
                "start": start,
                "slot": slot,
                "rooms": chosen,
                "supervisors": supervisors,
            }, None
        return None, last_reason

    def _apply_line(self, line):
        """6.3 : écrit l'affectation validée ; les contrôles de la phase 4 s'appliquent."""
        exam = line.exam_id
        slot = line.slot_id
        try:
            with self.env.cr.savepoint():
                start = fields.Datetime.context_timestamp(
                    self, slot.date_start
                ).replace(tzinfo=None)
                end = fields.Datetime.context_timestamp(
                    self, slot.date_end
                ).replace(tzinfo=None)
                exam.write({
                    "date": start.date(),
                    "slot_id": slot.id,
                    "hour_start": start.hour + start.minute / 60.0,
                    "duration": (end - start).total_seconds() / 3600.0,
                })
                rooms = line.room_ids
                supervisors = line.supervisor_ids
                room_count = len(rooms) or 1
                remaining = exam.effectif
                for index, room in enumerate(rooms):
                    count = min(remaining, room.capacity)
                    remaining -= count
                    # Répartition équilibrée des surveillants sur les salles.
                    room_supervisors = self.env["exam.supervisor"].browse([
                        sup.id
                        for i, sup in enumerate(supervisors)
                        if i % room_count == index
                    ])
                    self.env["exam.exam.room"].create({
                        "exam_id": exam.id,
                        "room_id": room.id,
                        "student_count": count,
                        "supervisor_ids": [(6, 0, room_supervisors.ids)],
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
            supervisors = self.env["exam.supervisor"]
            for group in placement["supervisors"].values():
                supervisors |= group
            vals.update({
                "date": placement["date"],
                "slot_id": placement["slot"].id,
                "room_ids": [(6, 0, [r.id for r in placement["rooms"]])],
                "supervisor_ids": [(6, 0, supervisors.ids)],
            })
        if reason:
            vals["reason"] = reason
        return vals

    def _reopen(self):
        """Rouvre l'assistant (remplace le dialogue courant)."""
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
        }

    def action_generate(self):
        """6.1-6.2 : construit une proposition sans rien appliquer."""
        self.ensure_one()
        if not self.session_id:
            raise UserError("Veuillez sélectionner une session.")
        self.line_ids.unlink()
        Line = self.env["exam.auto.assignment.line"]
        exams = self.session_id.exam_ids.filtered(lambda e: not e.room_line_ids)
        # 6.1 : traiter d'abord les examens au plus grand effectif
        exams = exams.sorted(key=lambda e: e.effectif, reverse=True)
        planned = 0
        for exam in exams:
            placement, reason = self._find_placement(exam)
            if placement:
                planned += 1
                Line.create(self._line_vals(exam, "planned", placement=placement))
            else:
                Line.create(self._line_vals(exam, "unplanned", reason=reason))
        total = len(exams)
        self.summary = (
            "%s examen(s) à planifier : %s proposition(s), %s non planifié(s). "
            "Corrigez la proposition si besoin, puis validez-la."
            % (total, planned, total - planned)
        )
        self.state = "proposed"
        return self._reopen()

    def action_validate(self):
        """6.3 : applique la proposition (corrigée ou non)."""
        self.ensure_one()
        errors = []
        applied = 0
        for line in self.line_ids:
            if line.status != "planned":
                continue
            if not line.slot_id:
                errors.append("%s : aucun créneau sélectionné." % line.exam_id.name)
                continue
            ok, error = self._apply_line(line)
            if ok:
                applied += 1
            else:
                errors.append("%s : %s" % (line.exam_id.name, error))
        if errors:
            self.summary = (
                "%s affectation(s) appliquée(s), %s en échec :\n- %s"
                % (applied, len(errors), "\n- ".join(errors))
            )
            return self._reopen()
        return {"type": "ir.actions.act_window_close"}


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
    room_ids = fields.Many2many(comodel_name="exam.room", string="Salles")
    supervisor_ids = fields.Many2many(
        comodel_name="exam.supervisor", string="Surveillants"
    )
    reason = fields.Text(string="Motif")

    @api.onchange("slot_id")
    def _onchange_slot_id(self):
        # La date proposée suit le créneau choisi.
        if self.slot_id and self.slot_id.date_start:
            self.date = fields.Datetime.context_timestamp(
                self, self.slot_id.date_start
            ).date()
