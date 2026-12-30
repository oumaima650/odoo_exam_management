# -*- coding: utf-8 -*-
"""Les niveaux GI1..GI5 sont remplacés par 2AP1 / 2AP2 / CI1 / CI2 / CI3.

Décision : toute ancienne valeur est basculée sur « CI1 » (aucun mapping
automatique possible vers les nouveaux niveaux).
"""

NEW_LEVELS = ("2ap1", "2ap2", "ci1", "ci2", "ci3")


def migrate(cr, version):
    if not version:
        return
    for table in ("exam_group", "exam_exam"):
        cr.execute(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = %s AND column_name = 'niveau'",
            (table,),
        )
        if not cr.fetchone():
            continue
        cr.execute(
            "UPDATE %s SET niveau = 'ci1' "
            "WHERE niveau IS NOT NULL AND niveau NOT IN %%s" % table,
            (NEW_LEVELS,),
        )
