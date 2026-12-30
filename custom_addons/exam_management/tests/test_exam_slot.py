# -*- coding: utf-8 -*-
from datetime import date

from psycopg2 import IntegrityError

from odoo.exceptions import ValidationError
from odoo.tests import Form, TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestExamSlot(TransactionCase):
    """Contrôles du passage des créneaux aux deux datetimes et de leur
    articulation avec la fiche examen."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Fuseau fixe (UTC) pour des libellés et conversions déterministes.
        cls.env = cls.env(context=dict(cls.env.context, tz="UTC"))
        cls.session = cls.env["exam.session"].create({
            "name": "Session normale",
            "date_start": "2027-02-15",
            "date_end": "2027-02-17",
        })
        cls.subject = cls.env["exam.subject"].create({
            "name": "Algorithmique",
            "code": "ALG",
        })

    def _slot_vals(self, start, end, session=None):
        return {
            "session_id": (session or self.session).id,
            "date_start": start,
            "date_end": end,
        }

    def _create_exam(self, session, slot=None, duration=2.0, **kwargs):
        vals = {
            "name": "Examen",
            "session_id": session.id,
            "subject_id": self.subject.id,
            "duration": duration,
        }
        if slot:
            vals.update({
                "slot_id": slot.id,
                "date": slot.date_start.date(),
                "hour_start": 9.0,
            })
        vals.update(kwargs)
        return self.env["exam.exam"].create(vals)

    # --- Contrôles du créneau -------------------------------------------

    def test_slot_label(self):
        slot = self.env["exam.slot"].create(
            self._slot_vals("2027-02-15 09:00:00", "2027-02-15 11:00:00")
        )
        self.assertEqual(slot.display_name, "15/02/2027 09:00 - 11:00")

    def test_slot_end_after_start(self):
        with self.assertRaises(ValidationError):
            self.env["exam.slot"].create(
                self._slot_vals("2027-02-15 11:00:00", "2027-02-15 09:00:00")
            )

    def test_slot_within_session_last_day_included(self):
        # Le dernier jour de la session est autorisé.
        self.env["exam.slot"].create(
            self._slot_vals("2027-02-17 09:00:00", "2027-02-17 11:00:00")
        )
        # En dehors de la période, le créneau est refusé.
        with self.assertRaises(ValidationError):
            self.env["exam.slot"].create(
                self._slot_vals("2027-02-14 09:00:00", "2027-02-14 11:00:00")
            )

    def test_slot_duplicate_refused(self):
        self.env["exam.slot"].create(
            self._slot_vals("2027-02-15 09:00:00", "2027-02-15 11:00:00")
        )
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"):
            self.env["exam.slot"].create(
                self._slot_vals("2027-02-15 09:00:00", "2027-02-15 11:00:00")
            )

    # --- Fiche examen ----------------------------------------------------

    def test_exam_slot_fills_date_and_hour(self):
        slot = self.env["exam.slot"].create(
            self._slot_vals("2027-02-15 09:00:00", "2027-02-15 11:00:00")
        )
        form = Form(self.env["exam.exam"])
        form.name = "Examen Java"
        form.session_id = self.session
        form.subject_id = self.subject
        form.slot_id = slot
        form.duration = 2.0
        exam = form.save()
        self.assertEqual(exam.date, date(2027, 2, 15))
        self.assertAlmostEqual(exam.hour_start, 9.0)
        self.assertAlmostEqual(exam.hour_end, 11.0)

    def test_exam_cannot_exceed_slot(self):
        slot = self.env["exam.slot"].create(
            self._slot_vals("2027-02-15 09:00:00", "2027-02-15 11:00:00")
        )
        exam = self._create_exam(self.session, slot=slot, duration=2.0)
        with self.assertRaises(ValidationError):
            exam.write({"duration": 5.0})

    def test_exam_slot_must_belong_to_session(self):
        other = self.env["exam.session"].create({
            "name": "Autre session",
            "date_start": "2027-03-01",
            "date_end": "2027-03-05",
        })
        other_slot = self.env["exam.slot"].create(
            self._slot_vals("2027-03-01 09:00:00", "2027-03-01 11:00:00", session=other)
        )
        with self.assertRaises(ValidationError):
            self._create_exam(self.session, slot=other_slot, duration=2.0)

    def test_validate_requires_slot(self):
        session = self.env["exam.session"].create({
            "name": "Session incomplète",
            "date_start": "2027-04-01",
            "date_end": "2027-04-02",
        })
        self._create_exam(
            session, duration=2.0, date="2027-04-01", hour_start=9.0,
        )
        with self.assertRaises(ValidationError):
            session.action_validate()

    def test_publish_requires_slot(self):
        session = self.env["exam.session"].create({
            "name": "Session à publier",
            "date_start": "2027-05-01",
            "date_end": "2027-05-02",
        })
        self._create_exam(
            session, duration=2.0, date="2027-05-01", hour_start=9.0,
        )
        # La validation est refusée : impossible d'atteindre l'état validé,
        # donc la publication l'est aussi.
        with self.assertRaises(ValidationError):
            session.action_validate()
        with self.assertRaises(Exception):
            session.action_publish()
