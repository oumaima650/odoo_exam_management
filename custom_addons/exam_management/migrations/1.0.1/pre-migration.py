# -*- coding: utf-8 -*-
"""Migration 1.0.1 : le modèle des créneaux horaires (`exam.slot`) passe de
(libellé + heures de début/fin décimales) à deux datetimes obligatoires
« Date début » / « Date fin ».

Conformément à la décision retenue, les créneaux existants sont datés à partir
de l'examen qui les utilise (aucune date n'est inventée). Si un créneau n'est
rattaché à aucun examen, la migration s'interrompt et le signale afin qu'une
décision soit prise manuellement.
"""
import logging

_logger = logging.getLogger(__name__)


def _get_timezone(cr):
    """Fuseau de référence pour interpréter les heures des examens existants.

    Les heures des examens sont saisies en heure locale ; elles doivent être
    converties en UTC pour être stockées dans un champ Datetime. On retient le
    fuseau du premier partenaire qui en déclare un (par défaut l'administrateur),
    à défaut UTC.
    """
    cr.execute("""
        SELECT tz FROM res_partner
        WHERE tz IS NOT NULL AND tz <> ''
        ORDER BY id LIMIT 1
    """)
    row = cr.fetchone()
    return row[0] if row else "UTC"


def migrate(cr, version):
    cr.execute("""
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'exam_slot'
    """)
    if not cr.fetchall():
        # Table absente : installation neuve, rien à migrer.
        return

    cr.execute(
        "ALTER TABLE exam_slot "
        "ADD COLUMN IF NOT EXISTS date_start timestamp without time zone"
    )
    cr.execute(
        "ALTER TABLE exam_slot "
        "ADD COLUMN IF NOT EXISTS date_end timestamp without time zone"
    )

    tz = _get_timezone(cr)
    _logger.info(
        "exam_management 1.0.1 : datation des créneaux existants "
        "(fuseau de référence %s)", tz,
    )
    cr.execute("""
        UPDATE exam_slot AS s
        SET date_start = x.date_start,
            date_end = x.date_end
        FROM (
            SELECT DISTINCT ON (e.slot_id)
                e.slot_id,
                ((e.date + (e.hour_start * interval '1 hour'))
                    AT TIME ZONE %(tz)s) AT TIME ZONE 'UTC' AS date_start,
                ((e.date + (e.hour_end * interval '1 hour'))
                    AT TIME ZONE %(tz)s) AT TIME ZONE 'UTC' AS date_end
            FROM exam_exam AS e
            WHERE e.slot_id IS NOT NULL AND e.date IS NOT NULL
            ORDER BY e.slot_id, e.id
        ) AS x
        WHERE s.id = x.slot_id
          AND (s.date_start IS NULL OR s.date_end IS NULL)
    """, {"tz": tz})

    cr.execute("""
        SELECT id FROM exam_slot
        WHERE date_start IS NULL OR date_end IS NULL
        ORDER BY id
    """)
    orphans = [row[0] for row in cr.fetchall()]
    if orphans:
        raise Exception(
            "exam_management 1.0.1 : impossible de déduire la date des créneaux "
            "%s car aucun examen ne leur est rattaché. Renseignez leurs dates "
            "ou supprimez-les avant de relancer la mise à jour." % orphans
        )
