# -*- coding: utf-8 -*-
"""Migration 1.2.0 : le « Semestre » de l'examen passe d'une sélection fixe
(s1→s10, colonne `semester`) à un Many2one vers les semestres autorisés du
niveau (`exam.level.semester`, colonne `semester_id`).

Principe : aucune donnée n'est perdue. Pour chaque examen qui portait un
semestre, la ligne `exam.level.semester` de son niveau est retrouvée ou créée
(un examen peut avoir un semestre non encore configuré sur son niveau), puis le
Many2one est renseigné. La colonne héritée est ensuite supprimée.

La conversion se fait en SQL direct : c'est une conversion de schéma, elle ne
doit pas rejouer les contraintes métier sur des examens déjà validés ou
publiés.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def _has_column(cr, table, column):
    cr.execute(
        """
        SELECT 1 FROM information_schema.columns
        WHERE table_name = %s AND column_name = %s
        """,
        (table, column),
    )
    return cr.fetchone() is not None


def migrate(cr, version):
    if not version:
        return
    # Colonne héritée absente : schéma déjà migré (ou installation neuve).
    if not _has_column(cr, "exam_exam", "semester"):
        return

    cr.execute(
        """
        SELECT id, level_id, semester FROM exam_exam
        WHERE semester IS NOT NULL AND semester <> ''
        ORDER BY id
        """
    )
    rows = cr.fetchall()

    without_level = [row[0] for row in rows if not row[1]]
    if without_level:
        raise Exception(
            "exam_management 1.2.0 : les examens %s portent un semestre mais "
            "aucun niveau ; impossible de rattacher le semestre sans perte. "
            "Renseignez leur niveau avant de relancer la mise à jour."
            % ", ".join(str(exam_id) for exam_id in without_level)
        )

    env = api.Environment(cr, SUPERUSER_ID, {})
    Semester = env["exam.level.semester"]

    converted = 0
    for exam_id, level_id, code in rows:
        semester = Semester.search([
            ("level_id", "=", level_id),
            ("semester", "=", code),
        ], limit=1)
        if not semester:
            # Semestre utilisé par un examen mais non autorisé sur son niveau :
            # on l'ajoute pour ne rien perdre.
            semester = Semester.create({
                "level_id": level_id,
                "semester": code,
            })
        cr.execute(
            "UPDATE exam_exam SET semester_id = %s WHERE id = %s",
            (semester.id, exam_id),
        )
        converted += 1

    cr.execute("ALTER TABLE exam_exam DROP COLUMN IF EXISTS semester")

    _logger.info(
        "exam_management 1.2.0 : %s semestre(s) d'examen migré(s) vers "
        "exam.level.semester.", converted,
    )
