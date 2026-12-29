"""
Θέση στο σχέδιο: Υποσύστημα Προτύπων Εργασιών (Service Presets)
Σκοπός: Διαχείριση προκαθορισμένων προτύπων εργασιών (π.χ. μικρό/μεγάλο service,
        αλλαγή λαδιών) με προκαθορισμένες εργασίες, ώρες και ανταλλακτικά.
Δομές δεδομένων: Πίνακες presets, presetparts, parts.
Αλγόριθμος: Ανάκτηση προτύπων με JOIN στα ανταλλακτικά τους και δημιουργία/διαγραφή προτύπου.
"""

from db import get_db


def list_presets():
    """Return all service templates with their associated parts."""
    conn = get_db()
    presets = [dict(r) for r in conn.execute("SELECT * FROM presets ORDER BY name").fetchall()]
    for preset in presets:
        parts = conn.execute(
            """
            SELECT p.id, p.code, p.description, p.price, pp.quantity
            FROM presetparts pp
            JOIN parts p ON p.id = pp.part_id
            WHERE pp.preset_id = ?
            ORDER BY p.code
            """,
            (preset["id"],),
        ).fetchall()
        preset["parts"] = [dict(p) for p in parts]
    conn.close()
    return presets


def create_preset(name, description, default_tasks, default_hours, part_ids):
    """Create a new service template with selected parts."""
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO presets (name, description, default_tasks, default_hours) VALUES (?, ?, ?, ?)",
        (name.strip(), description.strip(), default_tasks.strip(), float(default_hours)),
    )
    preset_id = cur.lastrowid
    for pid in part_ids:
        conn.execute(
            "INSERT OR IGNORE INTO presetparts (preset_id, part_id, quantity) VALUES (?, ?, 1)",
            (preset_id, int(pid)),
        )
    conn.commit()
    conn.close()
    return preset_id


def delete_preset(preset_id):
    """Delete a service template."""
    conn = get_db()
    conn.execute("DELETE FROM presets WHERE id = ?", (preset_id,))
    conn.commit()
    conn.close()
