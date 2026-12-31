# -*- coding: utf-8 -*-
"""Contrôles du module générique : niveaux, filières et modules configurables,
listes dépendantes, cohérence, puis les composants opérationnels (conflits,
affectation automatique, PDF, notifications) avec deux filières et deux
niveaux différents."""
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestExamConfig(TransactionCase):
    """Configuration : niveaux, filières, modules par niveau, listes
    dépendantes et contrôles de cohérence."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tz="UTC"))

        # Deux filières et deux niveaux.
        cls.level1 = cls.env["exam.level"].create({"name": "L1"})
        cls.level2 = cls.env["exam.level"].create({"name": "L2"})
        cls.filiere_a = cls.env["exam.filiere"].create({"name": "Filière A"})
        cls.filiere_b = cls.env["exam.filiere"].create({"name": "Filière B"})

        cls.mod_a1 = cls.env["exam.subject"].create(
            {"name": "Module A1", "code": "MA1"}
        )
        cls.mod_a2 = cls.env["exam.subject"].create(
            {"name": "Module A2", "code": "MA2"}
        )
        cls.mod_b1 = cls.env["exam.subject"].create(
            {"name": "Module B1", "code": "MB1"}
        )

        # Filière A : L1 -> A1, L2 -> A2. Filière B : L1 -> B1.
        cls.env["exam.filiere.level"].create({
            "filiere_id": cls.filiere_a.id,
            "level_id": cls.level1.id,
            "module_ids": [(6, 0, [cls.mod_a1.id])],
        })
        cls.env["exam.filiere.level"].create({
            "filiere_id": cls.filiere_a.id,
            "level_id": cls.level2.id,
            "module_ids": [(6, 0, [cls.mod_a2.id])],
        })
        cls.env["exam.filiere.level"].create({
            "filiere_id": cls.filiere_b.id,
            "level_id": cls.level1.id,
            "module_ids": [(6, 0, [cls.mod_b1.id])],
        })

        cls.group_a1 = cls.env["exam.group"].create({
            "name": "A-L1",
            "filiere_id": cls.filiere_a.id,
            "level_id": cls.level1.id,
            "effectif": 30,
        })
        cls.group_b1 = cls.env["exam.group"].create({
            "name": "B-L1",
            "filiere_id": cls.filiere_b.id,
            "level_id": cls.level1.id,
            "effectif": 20,
        })

    def _new_session(self):
        return self.env["exam.session"].create({
            "name": "Session test",
            "date_start": "2027-02-15",
            "date_end": "2027-02-17",
        })

    # --- Configuration --------------------------------------------------

    def test_filiere_levels_dependent(self):
        # Les niveaux d'une filière sont ceux définis sur ses lignes.
        self.assertEqual(
            set(self.filiere_a.level_ids.ids), {self.level1.id, self.level2.id}
        )
        self.assertEqual(self.filiere_b.level_ids.ids, [self.level1.id])

    def test_module_shared_across_filieres(self):
        # Un même module peut servir à plusieurs filières ou niveaux.
        self.env["exam.filiere.level"].create({
            "filiere_id": self.filiere_b.id,
            "level_id": self.level2.id,
            "module_ids": [(6, 0, [self.mod_a1.id])],
        })
        lines = self.env["exam.filiere.level"].search(
            [("module_ids", "in", [self.mod_a1.id])]
        )
        self.assertEqual(len(lines), 2)

    # --- Groupe : niveau dépendant de la filière ------------------------

    def test_group_level_must_belong_to_filiere(self):
        with self.assertRaises(ValidationError):
            self.env["exam.group"].create({
                "name": "A-L2-invalid",
                "filiere_id": self.filiere_b.id,
                "level_id": self.level2.id,  # L2 n'existe pas pour la filière B
                "effectif": 10,
            })

    # --- Examen : module et groupes filtrés -----------------------------

    def test_exam_module_must_belong_to_pair(self):
        session = self._new_session()
        with self.assertRaises(ValidationError):
            self.env["exam.exam"].create({
                "name": "E",
                "session_id": session.id,
                "filiere_id": self.filiere_a.id,
                "level_id": self.level1.id,
                "subject_id": self.mod_b1.id,  # module de la filière B
            })

    def test_exam_allowed_modules(self):
        exam = self.env["exam.exam"].create({
            "name": "E",
            "session_id": self._new_session().id,
            "filiere_id": self.filiere_a.id,
            "level_id": self.level1.id,
            "subject_id": self.mod_a1.id,
        })
        self.assertEqual(exam.allowed_module_ids, self.mod_a1)

    def test_exam_groups_must_match(self):
        session = self._new_session()
        with self.assertRaises(ValidationError):
            self.env["exam.exam"].create({
                "name": "E",
                "session_id": session.id,
                "filiere_id": self.filiere_a.id,
                "level_id": self.level1.id,
                "subject_id": self.mod_a1.id,
                "group_ids": [(6, 0, [self.group_b1.id])],
            })
        exam = self.env["exam.exam"].create({
            "name": "E2",
            "session_id": session.id,
            "filiere_id": self.filiere_a.id,
            "level_id": self.level1.id,
            "subject_id": self.mod_a1.id,
            "group_ids": [(6, 0, [self.group_a1.id])],
        })
        self.assertEqual(exam.group_ids, self.group_a1)

    def test_change_filiere_clears_level(self):
        exam = self.env["exam.exam"].new({
            "filiere_id": self.filiere_a.id,
            "level_id": self.level1.id,
            "subject_id": self.mod_a1.id,
        })
        exam._onchange_filiere_id()  # no-op, la filière est conservée
        self.assertEqual(exam.level_id, self.level1)
        # Changement vers une filière où L1 existe aussi mais avec un autre
        # module : la matière incompatible est effacée.
        exam.filiere_id = self.filiere_b
        exam._onchange_filiere_id()
        self.assertFalse(exam.subject_id)


@tagged("post_install", "-at_install")
class TestExamLevelSemesters(TransactionCase):
    """Semestres autorisés d'un niveau et choix du semestre de l'examen
    (Many2one filtré sur les semestres autorisés du niveau)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tz="UTC"))

        cls.filiere = cls.env["exam.filiere"].create({"name": "Filière S"})
        cls.level = cls.env["exam.level"].create({
            "name": "Niveau S",
            "allowed_semester_ids": [
                (0, 0, {"semester": "s1"}),
                (0, 0, {"semester": "s2"}),
            ],
        })
        cls.other_level = cls.env["exam.level"].create({
            "name": "Niveau T",
            "allowed_semester_ids": [(0, 0, {"semester": "s7"})],
        })
        cls.free_level = cls.env["exam.level"].create({"name": "Niveau libre"})
        cls.subject = cls.env["exam.subject"].create(
            {"name": "Module S", "code": "MS"}
        )
        for level in (cls.level, cls.other_level, cls.free_level):
            cls.env["exam.filiere.level"].create({
                "filiere_id": cls.filiere.id,
                "level_id": level.id,
                "module_ids": [(6, 0, [cls.subject.id])],
            })
        cls.session = cls.env["exam.session"].create({
            "name": "Session S",
            "date_start": "2027-02-15",
            "date_end": "2027-02-17",
        })
        cls.semester_s1 = cls.level.allowed_semester_ids.filtered(
            lambda s: s.semester == "s1"
        )
        cls.semester_s2 = cls.level.allowed_semester_ids.filtered(
            lambda s: s.semester == "s2"
        )
        cls.semester_s7 = cls.other_level.allowed_semester_ids

    def _base_vals(self, **extra):
        vals = {
            "name": "Examen S",
            "session_id": self.session.id,
            "filiere_id": self.filiere.id,
            "level_id": self.level.id,
            "subject_id": self.subject.id,
        }
        vals.update(extra)
        return vals

    def test_level_allowed_semester_codes(self):
        self.assertEqual(self.level._get_allowed_semester_codes(), {"s1", "s2"})
        self.assertEqual(self.free_level._get_allowed_semester_codes(), set())

    def test_semester_display_name(self):
        # Le Many2one de l'examen affiche « S1 » (champ de référence du modèle).
        self.assertEqual(self.semester_s1.name, "S1")
        self.assertEqual(self.semester_s1.display_name, "S1")

    def test_exam_allowed_semester_is_accepted(self):
        exam = self.env["exam.exam"].create(
            self._base_vals(semester_id=self.semester_s2.id)
        )
        self.assertEqual(exam.semester_id, self.semester_s2)

    def test_exam_semester_of_other_level_is_refused(self):
        # Le semestre S7 appartient au niveau T, pas au niveau S.
        with self.assertRaises(ValidationError):
            self.env["exam.exam"].create(
                self._base_vals(semester_id=self.semester_s7.id)
            )

    def test_exam_semester_refused_on_write(self):
        exam = self.env["exam.exam"].create(
            self._base_vals(semester_id=self.semester_s1.id)
        )
        with self.assertRaises(ValidationError):
            exam.write({"semester_id": self.semester_s7.id})

    def test_level_without_semester_refuses_any_semester(self):
        # Liste vide stricte : un niveau sans semestre autorisé n'en accepte aucun.
        with self.assertRaises(ValidationError):
            self.env["exam.exam"].create(self._base_vals(
                level_id=self.free_level.id,
                semester_id=self.semester_s7.id,
            ))

    def test_onchange_level_clears_incompatible_semester(self):
        exam = self.env["exam.exam"].new(
            self._base_vals(semester_id=self.semester_s1.id)
        )
        # Changement de niveau : S1 n'est plus autorisé (niveau T = S7).
        exam.level_id = self.other_level
        exam._onchange_level_id()
        self.assertFalse(exam.semester_id)


@tagged("post_install", "-at_install")
class TestExamOperations(TransactionCase):
    """Conflits, affectation automatique, PDF et notifications avec deux
    filières et deux niveaux."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tz="UTC"))

        cls.level1 = cls.env["exam.level"].create({"name": "L1"})
        cls.level2 = cls.env["exam.level"].create({"name": "L2"})
        cls.filiere_a = cls.env["exam.filiere"].create({"name": "Filière A"})
        cls.filiere_b = cls.env["exam.filiere"].create({"name": "Filière B"})
        cls.mod_a1 = cls.env["exam.subject"].create(
            {"name": "Module A1", "code": "MA1"}
        )
        cls.mod_b1 = cls.env["exam.subject"].create(
            {"name": "Module B1", "code": "MB1"}
        )
        for filiere, level, module in (
            (cls.filiere_a, cls.level1, cls.mod_a1),
            (cls.filiere_b, cls.level1, cls.mod_b1),
        ):
            cls.env["exam.filiere.level"].create({
                "filiere_id": filiere.id,
                "level_id": level.id,
                "module_ids": [(6, 0, [module.id])],
            })

        cls.group_a = cls.env["exam.group"].create({
            "name": "A-L1",
            "filiere_id": cls.filiere_a.id,
            "level_id": cls.level1.id,
            "effectif": 30,
        })
        cls.group_b = cls.env["exam.group"].create({
            "name": "B-L1",
            "filiere_id": cls.filiere_b.id,
            "level_id": cls.level1.id,
            "effectif": 20,
        })

        cls.room = cls.env["exam.room"].create({
            "name": "Salle 1", "code": "R1", "capacity": 40,
        })
        cls.supervisor = cls.env["exam.supervisor"].create({
            "name": "Surveillant 1",
            "matricule": "SUP1",
            "email": "sup1@example.com",
        })

    def _new_session(self):
        return self.env["exam.session"].create({
            "name": "Session opérationnelle",
            "date_start": "2027-02-15",
            "date_end": "2027-02-17",
        })

    def _new_slot(self, session):
        return self.env["exam.slot"].create({
            "session_id": session.id,
            "date_start": "2027-02-15 09:00:00",
            "date_end": "2027-02-15 11:00:00",
        })

    # --- Conflits -------------------------------------------------------

    def test_conflict_same_group_same_slot(self):
        session = self._new_session()
        self.env["exam.exam"].create({
            "name": "Examen 1",
            "session_id": session.id,
            "filiere_id": self.filiere_a.id,
            "level_id": self.level1.id,
            "subject_id": self.mod_a1.id,
            "group_ids": [(6, 0, [self.group_a.id])],
            "date": "2027-02-15",
            "hour_start": 9.0,
            "duration": 2.0,
        })
        with self.assertRaises(ValidationError):
            self.env["exam.exam"].create({
                "name": "Examen 2",
                "session_id": session.id,
                "filiere_id": self.filiere_a.id,
                "level_id": self.level1.id,
                "subject_id": self.mod_a1.id,
                "group_ids": [(6, 0, [self.group_a.id])],
                "date": "2027-02-15",
                "hour_start": 9.0,
                "duration": 2.0,
            })

    # --- Affectation automatique ----------------------------------------

    def test_auto_assignment(self):
        session = self._new_session()
        self._new_slot(session)
        exam = self.env["exam.exam"].create({
            "name": "Examen auto",
            "session_id": session.id,
            "filiere_id": self.filiere_a.id,
            "level_id": self.level1.id,
            "subject_id": self.mod_a1.id,
            "group_ids": [(6, 0, [self.group_a.id])],
        })
        wizard = self.env["exam.auto.assignment"].create(
            {"session_id": session.id}
        )
        wizard.action_generate()
        self.assertEqual(wizard.unplanned_count, 0)
        self.assertEqual(wizard.planned_count, 1)
        wizard.action_validate()
        self.assertTrue(exam.room_line_ids)
        self.assertTrue(exam.room_line_ids.supervisor_ids)
        self.assertTrue(exam.slot_id)

    # --- PDF -------------------------------------------------------------

    def test_pdf_report(self):
        session = self._new_session()
        slot = self._new_slot(session)
        exam = self.env["exam.exam"].create({
            "name": "Examen PDF",
            "session_id": session.id,
            "filiere_id": self.filiere_a.id,
            "level_id": self.level1.id,
            "subject_id": self.mod_a1.id,
            "group_ids": [(6, 0, [self.group_a.id])],
            "slot_id": slot.id,
            "date": "2027-02-15",
            "hour_start": 9.0,
            "duration": 2.0,
        })
        self.env["exam.exam.room"].create({
            "exam_id": exam.id,
            "room_id": self.room.id,
            "student_count": 30,
            "supervisor_ids": [(6, 0, [self.supervisor.id])],
        })
        content, _ext = self.env["ir.actions.report"].with_context(
            force_report_rendering=True,
        )._render_qweb_pdf(
            "exam_management.report_exam_planning_general", session.ids,
        )
        self.assertTrue(
            content.startswith(b"%PDF"),
            "Contenu inattendu : %r" % content[:200],
        )

    # --- Notifications ---------------------------------------------------

    def test_notification_on_publish(self):
        session = self._new_session()
        slot = self._new_slot(session)
        exam = self.env["exam.exam"].create({
            "name": "Examen notifié",
            "session_id": session.id,
            "filiere_id": self.filiere_a.id,
            "level_id": self.level1.id,
            "subject_id": self.mod_a1.id,
            "group_ids": [(6, 0, [self.group_a.id])],
            "slot_id": slot.id,
            "date": "2027-02-15",
            "hour_start": 9.0,
            "duration": 2.0,
        })
        self.env["exam.exam.room"].create({
            "exam_id": exam.id,
            "room_id": self.room.id,
            "student_count": 30,
            "supervisor_ids": [(6, 0, [self.supervisor.id])],
        })
        session.action_validate()
        session.action_publish()
        logs = self.env["exam.notification.log"].search([
            ("session_id", "=", session.id),
            ("supervisor_id", "=", self.supervisor.id),
            ("reason", "=", "published"),
        ])
        self.assertTrue(logs)
