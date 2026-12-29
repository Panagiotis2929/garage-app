"""
Θέση στο σχέδιο: Υποσύστημα Καταλόγου Ανταλλακτικών
Σκοπός: Διαχείριση καταλόγου ανταλλακτικών (χειροκίνητη εισαγωγή/ενημέρωση)
        και μαζική εισαγωγή από τιμοκαταλόγους προμηθευτών σε μορφή CSV.
Δομές δεδομένων: Πίνακας parts.
Αλγόριθμος: Ανάγνωση CSV (με υποστήριξη UTF-8/BOM και ελληνικών ή αγγλικών επικεφαλίδων)
            και εκτέλεση UPSERT βάσει κωδικού ανταλλακτικού.
"""

import csv
import io
from db import get_db


def list_parts(query=""):
    """Return all parts, optionally filtered by keyword."""
    conn = get_db()
    if query.strip():
        like = f"%{query.strip()}%"
        rows = conn.execute(
            """
            SELECT * FROM parts
            WHERE code LIKE ? OR description LIKE ? OR manufacturer LIKE ? OR compatible_models LIKE ?
            ORDER BY code
            """,
            (like, like, like, like),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM parts ORDER BY code").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def save_part(code, description, manufacturer, compatible_models, price):
    """Insert or update a part by its unique code."""
    conn = get_db()
    conn.execute(
        """
        INSERT INTO parts (code, description, manufacturer, compatible_models, price)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(code) DO UPDATE SET
            description = excluded.description,
            manufacturer = excluded.manufacturer,
            compatible_models = excluded.compatible_models,
            price = excluded.price
        """,
        (
            code.strip().upper(),
            description.strip(),
            manufacturer.strip(),
            compatible_models.strip(),
            float(price),
        ),
    )
    conn.commit()
    conn.close()


def delete_part(part_id):
    """Delete a part if not referenced by existing work orders."""
    conn = get_db()
    try:
        conn.execute("DELETE FROM parts WHERE id = ?", (part_id,))
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        conn.close()


def import_parts_csv(file_stream):
    """Import parts from a CSV file stream. Returns (imported_count, skipped_count)."""
    raw = file_stream.read().decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(raw))

    imported = 0
    skipped = 0

    for row in reader:
        # Support both English and Greek column headers
        norm = {k.strip().lower(): (v.strip() if v else "") for k, v in row.items() if k}
        code = norm.get("code") or norm.get("κωδικός") or norm.get("κωδικος") or ""
        desc = norm.get("description") or norm.get("περιγραφή") or norm.get("περιγραφη") or ""
        manuf = norm.get("manufacturer") or norm.get("κατασκευαστής") or norm.get("κατασκευαστης") or ""
        compat = norm.get("compatible_models") or norm.get("συμβατά μοντέλα") or norm.get("συμβατα μοντελα") or ""
        price_str = norm.get("price") or norm.get("τιμή") or norm.get("τιμη") or ""

        if not code or not desc or not price_str:
            skipped += 1
            continue

        try:
            price = float(price_str.replace(",", "."))
            if price < 0:
                skipped += 1
                continue
            save_part(code, desc, manuf or "-", compat or "-", price)
            imported += 1
        except ValueError:
            skipped += 1

    return imported, skipped
