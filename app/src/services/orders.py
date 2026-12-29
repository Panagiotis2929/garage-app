"""
Θέση στο σχέδιο: Υποσύστημα Δελτίων Εργασίας (Work Orders)
Σκοπός: Άνοιγμα, ενημέρωση, εφαρμογή προτύπων, προσθήκη ανταλλακτικών και φωτογραφιών,
        υπολογισμός κόστους (ώρες × ωριαία χρέωση + ανταλλακτικά + ΦΠΑ 24%),
        κλείσιμο δελτίου με παραστατικό και ηλεκτρονική αποστολή στον πελάτη.
Δομές δεδομένων: Πίνακες orders, orderparts, photos, presets, presetparts.
Αλγόριθμος: Επικύρωση χιλιομετρητή (απόρριψη μικρότερης ένδειξης χωρίς αιτιολόγηση),
            αυτόματος επανυπολογισμός κόστους σε κάθε αλλαγή ωρών ή ανταλλακτικών.
"""

import os
import uuid
from datetime import datetime
from werkzeug.utils import secure_filename
from db import get_db, get_hourly_rate, UPLOAD_DIR
from services.customers import get_last_odometer


VAT_RATE = 0.24
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


def recalculate_order(conn, order_id):
    """Recalculate and persist total_cost = (labor_hours * hourly_rate + parts) * 1.24."""
    order = conn.execute(
        "SELECT labor_hours, hourly_rate FROM orders WHERE id = ?", (order_id,)
    ).fetchone()
    if not order:
        return
    parts_sum = conn.execute(
        "SELECT COALESCE(SUM(quantity * unit_price), 0) AS s FROM orderparts WHERE order_id = ?",
        (order_id,),
    ).fetchone()["s"]
    subtotal = (order["labor_hours"] * order["hourly_rate"]) + parts_sum
    total = round(subtotal * (1 + VAT_RATE), 2)
    conn.execute("UPDATE orders SET total_cost = ? WHERE id = ?", (total, order_id))


def create_order(vehicle_id, mechanic_id, entry_date, odometer, justification, customer_issue):
    """Open a new pending work order with odometer validation."""
    odometer = int(odometer)
    last_km = get_last_odometer(vehicle_id)
    if last_km is not None and odometer < last_km and not justification.strip():
        return None, f"Η ένδειξη ({odometer} km) είναι μικρότερη από την προηγούμενη ({last_km} km). Απαιτείται αιτιολόγηση."

    rate = get_hourly_rate()
    conn = get_db()
    cur = conn.execute(
        """
        INSERT INTO orders
        (vehicle_id, mechanic_id, entry_date, odometer, odometer_justification,
         customer_issue, hourly_rate, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')
        """,
        (
            vehicle_id,
            int(mechanic_id) if mechanic_id else None,
            entry_date.strip() or datetime.now().strftime("%Y-%m-%d"),
            odometer,
            justification.strip(),
            customer_issue.strip(),
            rate,
        ),
    )
    order_id = cur.lastrowid
    recalculate_order(conn, order_id)
    conn.commit()
    conn.close()
    return order_id, None


def get_order_detail(order_id):
    """Return full work order with vehicle, customer, parts, photos, and cost breakdown."""
    conn = get_db()
    order = conn.execute(
        """
        SELECT o.*,
               v.plate, v.vin, v.brand, v.model, v.fuel_type, v.cc,
               c.id AS customer_id, c.name AS customer_name, c.afm AS customer_afm,
               c.phone AS customer_phone, c.email AS customer_email, c.address AS customer_address,
               u.full_name AS mechanic_name
        FROM orders o
        JOIN vehicles v ON v.id = o.vehicle_id
        JOIN customers c ON c.id = v.customer_id
        LEFT JOIN users u ON u.id = o.mechanic_id
        WHERE o.id = ?
        """,
        (order_id,),
    ).fetchone()
    if not order:
        conn.close()
        return None, [], [], {}

    parts = conn.execute(
        """
        SELECT op.id, op.part_id, op.quantity, op.unit_price,
               (op.quantity * op.unit_price) AS line_total,
               p.code, p.description, p.manufacturer
        FROM orderparts op
        JOIN parts p ON p.id = op.part_id
        WHERE op.order_id = ?
        ORDER BY op.id
        """,
        (order_id,),
    ).fetchall()

    photos = conn.execute(
        "SELECT * FROM photos WHERE order_id = ? ORDER BY id DESC", (order_id,)
    ).fetchall()
    conn.close()

    order_dict = dict(order)
    parts_list = [dict(p) for p in parts]
    labor_cost = round(order_dict["labor_hours"] * order_dict["hourly_rate"], 2)
    parts_cost = round(sum(p["line_total"] for p in parts_list), 2)
    subtotal = round(labor_cost + parts_cost, 2)
    vat = round(subtotal * VAT_RATE, 2)
    total = round(subtotal + vat, 2)

    costs = {
        "labor_cost": labor_cost,
        "parts_cost": parts_cost,
        "subtotal": subtotal,
        "vat": vat,
        "total": total,
    }
    return order_dict, parts_list, [dict(ph) for ph in photos], costs


def list_recent_orders(limit=20):
    """Return most recent work orders for the dashboard."""
    conn = get_db()
    rows = conn.execute(
        """
        SELECT o.*, v.plate, v.brand, v.model, c.name AS customer_name, u.full_name AS mechanic_name
        FROM orders o
        JOIN vehicles v ON v.id = o.vehicle_id
        JOIN customers c ON c.id = v.customer_id
        LEFT JOIN users u ON u.id = o.mechanic_id
        ORDER BY CASE WHEN o.status = 'pending' THEN 0 ELSE 1 END, o.entry_date DESC, o.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_order_work(order_id, mechanic_id, diagnosis, tasks_done, labor_hours):
    """Update mechanic fields on a pending work order."""
    conn = get_db()
    order = conn.execute("SELECT status FROM orders WHERE id = ?", (order_id,)).fetchone()
    if not order or order["status"] != "pending":
        conn.close()
        return False
    conn.execute(
        """
        UPDATE orders
        SET mechanic_id = ?, diagnosis = ?, tasks_done = ?, labor_hours = ?
        WHERE id = ?
        """,
        (
            int(mechanic_id) if mechanic_id else None,
            diagnosis.strip(),
            tasks_done.strip(),
            max(0.0, float(labor_hours)),
            order_id,
        ),
    )
    recalculate_order(conn, order_id)
    conn.commit()
    conn.close()
    return True


def add_order_part(order_id, part_id, quantity):
    """Add a part to a pending work order."""
    conn = get_db()
    order = conn.execute("SELECT status FROM orders WHERE id = ?", (order_id,)).fetchone()
    part = conn.execute("SELECT price FROM parts WHERE id = ?", (part_id,)).fetchone()
    if not order or order["status"] != "pending" or not part:
        conn.close()
        return False
    conn.execute(
        "INSERT INTO orderparts (order_id, part_id, quantity, unit_price) VALUES (?, ?, ?, ?)",
        (order_id, int(part_id), max(1, int(quantity)), part["price"]),
    )
    recalculate_order(conn, order_id)
    conn.commit()
    conn.close()
    return True


def remove_order_part(order_id, order_part_id):
    """Remove a part line from a pending work order."""
    conn = get_db()
    order = conn.execute("SELECT status FROM orders WHERE id = ?", (order_id,)).fetchone()
    if not order or order["status"] != "pending":
        conn.close()
        return False
    conn.execute("DELETE FROM orderparts WHERE id = ? AND order_id = ?", (order_part_id, order_id))
    recalculate_order(conn, order_id)
    conn.commit()
    conn.close()
    return True


def apply_preset(order_id, preset_id):
    """Apply a service template's tasks, hours, and parts to a pending work order."""
    conn = get_db()
    order = conn.execute(
        "SELECT status, tasks_done, labor_hours FROM orders WHERE id = ?", (order_id,)
    ).fetchone()
    preset = conn.execute("SELECT * FROM presets WHERE id = ?", (preset_id,)).fetchone()
    if not order or order["status"] != "pending" or not preset:
        conn.close()
        return False

    existing_tasks = (order["tasks_done"] or "").strip()
    new_tasks = (existing_tasks + "\n" + preset["default_tasks"]).strip() if existing_tasks else preset["default_tasks"]
    new_hours = round(float(order["labor_hours"]) + float(preset["default_hours"]), 2)

    conn.execute(
        "UPDATE orders SET tasks_done = ?, labor_hours = ? WHERE id = ?",
        (new_tasks, new_hours, order_id),
    )

    preset_parts = conn.execute(
        """
        SELECT pp.part_id, pp.quantity, p.price
        FROM presetparts pp
        JOIN parts p ON p.id = pp.part_id
        WHERE pp.preset_id = ?
        """,
        (preset_id,),
    ).fetchall()
    for pp in preset_parts:
        conn.execute(
            "INSERT INTO orderparts (order_id, part_id, quantity, unit_price) VALUES (?, ?, ?, ?)",
            (order_id, pp["part_id"], pp["quantity"], pp["price"]),
        )

    recalculate_order(conn, order_id)
    conn.commit()
    conn.close()
    return True


def add_photo(order_id, file_storage, photo_type, caption):
    """Save an uploaded intake or fault photo for a work order."""
    if not file_storage or not file_storage.filename:
        return False
    ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        return False

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    safe = secure_filename(f"order{order_id}_{uuid.uuid4().hex[:8]}.{ext}")
    file_storage.save(os.path.join(UPLOAD_DIR, safe))

    conn = get_db()
    conn.execute(
        "INSERT INTO photos (order_id, photo_type, filename, caption, uploaded_at) VALUES (?, ?, ?, ?, ?)",
        (
            order_id,
            photo_type if photo_type in ("intake", "fault") else "intake",
            safe,
            caption.strip(),
            datetime.now().strftime("%Y-%m-%d %H:%M"),
        ),
    )
    conn.commit()
    conn.close()
    return True


def close_order(order_id, exit_date, receipt_number):
    """Close a pending work order once exit date and receipt/invoice are entered."""
    if not exit_date.strip() or not receipt_number.strip():
        return False
    conn = get_db()
    recalculate_order(conn, order_id)
    conn.execute(
        """
        UPDATE orders
        SET exit_date = ?, receipt_number = ?, status = 'closed'
        WHERE id = ? AND status = 'pending'
        """,
        (exit_date.strip(), receipt_number.strip(), order_id),
    )
    conn.commit()
    conn.close()
    return True


def mark_email_sent(order_id):
    """Mark a work order as sent electronically to the customer."""
    conn = get_db()
    conn.execute("UPDATE orders SET email_sent = 1 WHERE id = ?", (order_id,))
    conn.commit()
    conn.close()
