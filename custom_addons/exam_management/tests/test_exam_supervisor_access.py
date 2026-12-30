# -*- coding: utf-8 -*-
"""Interface surveillant : chacun ne voit que ses propres examens publiés et
ses notifications, sans pouvoir créer, modifier, valider ou publier."""
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestExamSupervisorAccess(TransactionCase):
    """Restrictions d'accès de l'interface surveillant."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tz="UTC"))
        base_user = cls.env.ref("base.group_user")
        supervisor_group = cls.env.ref("exam_management.group_exam_supervisor")

        cls.user1 = cls.env["res.users"].create({
            "name": "Surveillant Un",
            "login": "sup_access_1",
            "group_ids": [(6, 0, [base_user.id, supervisor_group.id])],
        })
        cls.user2 = cls.env["res.users"].create({
            "name": "Surveillant Deux",
            "login": "sup_access_2",
            "group_ids": [(6, 0, [base_user.id, supervisor_group.id])],
        })

        cls.supervisor1 = cls.env["exam.supervisor"].create({
            "name": "Surveillant Un",
            "matricule": "SUP-A1",
            "email": "sup.a1@example.com",
            "user_id": cls.user1.id,
        })
        cls.supervisor2 = cls.env["exam.supervisor"].create({
            "name": "Surveillant Deux",
            "matricule": "SUP-A2",
            "email": "sup.a2@example.com",
            "user_id": cls.user2.id,
        })

        cls.level = cls.env["exam.level"].create({"name": "L1"})
        cls.filiere = cls.env["exam.filiere"].create({"name": "Filière Test"})
        cls.module = cls.env["exam.subject"].create(
            {"name": "Module Test", "code": "MT"}
        )
        cls.env["exam.filiere.level"].create({
            "filiere_id": cls.filiere.id,
            "level_id": cls.level.id,
            "module_ids": [(6, 0, [cls.module.id])],
        })
        cls.group = cls.env["exam.group"].create({
            "name": "G-L1",
            "filiere_id": cls.filiere.id,
            "level_id": cls.level.id,
            "effectif": 30,
        })
        cls.room = cls.env["exam.room"].create({
            "name": "Salle T", "code": "RT", "capacity": 40,
        })

        # Session publiée : un examen pour chaque surveillant.
        cls.session = cls.env["exam.session"].create({
            "name": "Session publiée",
            "date_start": "2027-03-01",
            "date_end": "2027-03-03",
        })
        slot1 = cls.env["exam.slot"].create({
            "session_id": cls.session.id,
            "date_start": "2027-03-01 09:00:00",
            "date_end": "2027-03-01 11:00:00",
        })
        slot2 = cls.env["exam.slot"].create({
            "session_id": cls.session.id,
            "date_start": "2027-03-02 09:00:00",
            "date_end": "2027-03-02 11:00:00",
        })
        cls.exam1 = cls._make_exam(
            cls.session, "Examen Sup1", cls.supervisor1, "2027-03-01", slot1
        )
        cls.exam2 = cls._make_exam(
            cls.session, "Examen Sup2", cls.supervisor2, "2027-03-02", slot2
        )
        cls.session.action_validate()
        cls.session.action_publish()

        # Session en brouillon : jamais visible par les surveillants.
        cls.draft_session = cls.env["exam.session"].create({
            "name": "Session brouillon",
            "date_start": "2027-04-01",
            "date_end": "2027-04-03",
        })
        cls.draft_exam = cls._make_exam(
            cls.draft_session, "Examen brouillon", cls.supervisor1, "2027-04-01"
        )

    @classmethod
    def _make_exam(cls, session, name, supervisor, exam_date, slot=None):
        exam = cls.env["exam.exam"].create({
            "name": name,
            "session_id": session.id,
            "filiere_id": cls.filiere.id,
            "level_id": cls.level.id,
            "subject_id": cls.module.id,
            "group_ids": [(6, 0, [cls.group.id])],
            "slot_id": slot.id if slot else False,
            "date": exam_date,
            "hour_start": 9.0,
            "duration": 2.0,
        })
        cls.env["exam.exam.room"].create({
            "exam_id": exam.id,
            "room_id": cls.room.id,
            "student_count": 30,
            "supervisor_ids": [(6, 0, [supervisor.id])],
        })
        return exam

    # --- Visibilité ------------------------------------------------------

    def test_sees_only_own_published_exams(self):
        exams = self.env["exam.exam"].with_user(self.user1).search([])
        self.assertEqual(exams.ids, [self.exam1.id])

    def test_draft_exam_not_visible(self):
        exams = self.env["exam.exam"].with_user(self.user1).search([])
        self.assertNotIn(self.draft_exam.id, exams.ids)

    def test_sees_only_own_notifications(self):
        logs = self.env["exam.notification.log"].with_user(self.user1).search([])
        self.assertTrue(logs)
        self.assertTrue(
            all(log.supervisor_id == self.supervisor1 for log in logs)
        )

    def test_own_supervisor_record_only(self):
        supervisors = self.env["exam.supervisor"].with_user(self.user1).search([])
        self.assertEqual(supervisors.ids, [self.supervisor1.id])

    # --- Lecture seule ---------------------------------------------------

    def test_cannot_write_exam(self):
        exam = self.env["exam.exam"].with_user(self.user1).browse(self.exam1.id)
        with self.assertRaises(AccessError):
            exam.write({"consignes": "modifié"})

    def test_cannot_create_exam(self):
        with self.assertRaises(AccessError):
            self.env["exam.exam"].with_user(self.user1).create({
                "name": "Tentative",
                "session_id": self.session.id,
                "subject_id": self.module.id,
            })

    def test_cannot_delete_exam(self):
        exam = self.env["exam.exam"].with_user(self.user1).browse(self.exam1.id)
        with self.assertRaises(AccessError):
            exam.unlink()

    def test_cannot_validate_or_publish(self):
        session = self.env["exam.session"].with_user(self.user1).browse(
            self.draft_session.id
        )
        with self.assertRaises(AccessError):
            session.action_validate()
        with self.assertRaises(AccessError):
            session.action_publish()

    # --- Planning PDF ----------------------------------------------------

    def test_print_my_planning(self):
        exam = self.env["exam.exam"].with_user(self.user1).browse(self.exam1.id)
        action = exam.action_print_my_planning()
        self.assertEqual(action["type"], "ir.actions.report")
        self.assertEqual(
            action["report_name"],
            "exam_management.report_exam_planning_supervisor",
        )
