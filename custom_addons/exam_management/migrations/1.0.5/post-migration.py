# -*- coding: utf-8 -*-
"""Migration 1.0.5 : les niveaux et les filières, jusque-là codés en dur
(selection `niveau` + champ `filiere` de type texte), deviennent des données
configurables (`exam.level` / `exam.filiere`) rattachées aux groupes et aux
examens par des Many2one.

Principe : aucune donnée n'est inventée. Les niveaux et les filières sont créés
à partir des valeurs réellement présentes dans `exam_group` et `exam_exam` ; les
modules (matières) sont repris des examens existants. Les variantes
d'orthographe d'une même filière (accents, casse) sont fusionnées en une seule.

Les examens validés ou publiés ne sont pas modifiés : seuls les rattachements
`filiere_id` / `level_id` sont renseignés, ce qui est une conversion de schéma et
non une modification de leur contenu.
"""
import logging
import unicodedata

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

# Libellés des anciens niveaux codés en dur.
LEVEL_LABELS = {
    "2ap1": "2AP1",
    "2ap2": "2AP2",
    "ci1": "CI1",
    "ci2": "CI2",
    "ci3": "CI3",
}


def _has_column(cr, table, column):
    cr.execute(
        """
        SELECT 1 FROM information_schema.columns
        WHERE table_name = %s AND column_name = %s
        """,
        (table, column),
    )
    return cr.fetchone() is not None


def _normalize(value):
    """Clé de regroupement insensible à la casse et aux accents."""
    if not value:
        return ""
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_value = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )
    return " ".join(ascii_value.split()).lower()


def migrate(cr, version):
    if not version:
        return
    # Colonne héritée absente : schéma déjà migré, rien à faire.
    if not _has_column(cr, "exam_group", "filiere"):
        return

    env = api.Environment(cr, SUPERUSER_ID, {})
    Level = env["exam.level"]
    Filiere = env["exam.filiere"]
    FiliereLevel = env["exam.filiere.level"]

    # --- 1. Lecture des anciennes valeurs ------------------------------
    cr.execute("SELECT DISTINCT niveau FROM exam_group WHERE niveau IS NOT NULL")
    niveau_codes = {row[0] for row in cr.fetchall()}
    cr.execute("SELECT DISTINCT niveau FROM exam_exam WHERE niveau IS NOT NULL")
    niveau_codes |= {row[0] for row in cr.fetchall()}

    cr.execute(
        "SELECT id, filiere FROM exam_group "
        "WHERE filiere IS NOT NULL AND filiere <> '' ORDER BY id"
    )
    filiere_rows = cr.fetchall()
    cr.execute(
        "SELECT id, filiere FROM exam_exam "
        "WHERE filiere IS NOT NULL AND filiere <> '' ORDER BY id"
    )
    filiere_rows += cr.fetchall()

    # --- 2. Niveaux ------------------------------------------------------
    level_by_code = {}
    for code in sorted(niveau_codes):
        label = LEVEL_LABELS.get(code, code.upper())
        level = Level.search([("name", "=", label)], limit=1)
        if not level:
            level = Level.create({"name": label})
        level_by_code[code] = level

    # --- 3. Filières (fusion des variantes accentuées) -------------------
    filiere_by_key = {}
    for _record_id, name in filiere_rows:
        name = name.strip()
        if not name:
            continue
        key = _normalize(name)
        if key in filiere_by_key:
            continue
        filiere = Filiere.search([("name", "=", name)], limit=1)
        if not filiere:
            filiere = Filiere.create({"name": name})
        filiere_by_key[key] = filiere

    def _get_level_line(filiere, level):
        line = FiliereLevel.search([
            ("filiere_id", "=", filiere.id),
            ("level_id", "=", level.id),
        ], limit=1)
        if not line:
            line = FiliereLevel.create({
                "filiere_id": filiere.id,
                "level_id": level.id,
            })
        return line

    def _resolve(filiere_name, niveau_code):
        filiere = None
        if filiere_name:
            filiere = filiere_by_key.get(_normalize(filiere_name))
        level = level_by_code.get(niveau_code) if niveau_code else None
        return filiere, level

    # --- 4. Groupes ------------------------------------------------------
    cr.execute("SELECT id, name, filiere, niveau FROM exam_group")
    group_rows = cr.fetchall()
    unresolved = [
        row for row in group_rows if not row[2] or not row[3]
    ]
    if unresolved:
        raise Exception(
            "exam_management 1.0.5 : les groupes suivants n'ont pas de filière "
            "ou de niveau renseigné et ne peuvent pas être migrés sans "
            "interprétation : %s. Complétez-les avant de relancer la mise à jour."
            % ", ".join("%s (id %s)" % (row[1], row[0]) for row in unresolved)
        )
    group_obj = env["exam.group"]
    for gid, _name, filiere_name, niveau_code in group_rows:
        filiere, level = _resolve(filiere_name, niveau_code)
        _get_level_line(filiere, level)
        group_obj.browse(gid).write({
            "filiere_id": filiere.id,
            "level_id": level.id,
        })

    # --- 5. Examens ------------------------------------------------------
    cr.execute("SELECT id, filiere, niveau, subject_id FROM exam_exam")
    exam_rows = cr.fetchall()
    exam_obj = env["exam.exam"]
    for eid, filiere_name, niveau_code, subject_id in exam_rows:
        filiere, level = _resolve(filiere_name, niveau_code)
        if filiere and level:
            line = _get_level_line(filiere, level)
            if subject_id and subject_id not in line.module_ids.ids:
                line.write({"module_ids": [(4, subject_id)]})
        exam_obj.browse(eid).write({
            "filiere_id": filiere.id if filiere else False,
            "level_id": level.id if level else False,
        })

    # --- 6. Suppression des colonnes héritées ----------------------------
    for table in ("exam_group", "exam_exam"):
        cr.execute("ALTER TABLE %s DROP COLUMN IF EXISTS filiere" % table)
        cr.execute("ALTER TABLE %s DROP COLUMN IF EXISTS niveau" % table)

    _logger.info(
        "exam_management 1.0.5 : %s niveau(x), %s filière(s), %s groupe(s) et "
        "%s examen(s) migrés.",
        len(level_by_code),
        len(filiere_by_key),
        len(group_rows),
        len(exam_rows),
    )
