"""
Θέση στο σχέδιο: Υποσύστημα Διαχείρισης Πελατών & Οχημάτων
Σκοπός: CRUD για καρτέλες πελατών, οχημάτων και σημειώσεων οχήματος
        (με δυνατότητα οριστικοποίησης), καθώς και υπολογισμός μεταβολής χιλιομέτρων.
Δομές δεδομένων: Πίνακες customers, vehicles, notes, orders.
Αλγόριθμος: Επικύρωση μοναδικότητας ΑΦΜ/πινακίδας/VIN, έλεγχος is_finalized
            πριν από τροποποίηση/διαγραφή σημείωσης, υπολογισμός διαφοράς χλμ ανά επίσκεψη.
"""

from datetime import datetime
from db import get_db


def list_customers():
    """Return all customers with their vehicle counts."""
    conn = get_db()
    rows = conn.execute(
        """
        SELECT c.*, COUNT(v.id) AS vehicle_count
        FROM customers c
        LEFT JOIN vehicles v ON v.customer_id = c.id
        GROUP BY c.id
        ORDER BY c.name
        """
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_customer(customer_id):
    """Return a single customer and their vehicles."""
    conn = get_db()
    customer = conn.execute(
        "SELECT * FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    if not customer:
        conn.close()
        return None, []
    vehicles = conn.execute(
        "SELECT * FROM vehicles WHERE customer_id = ? ORDER BY plate",
        (customer_id,),
    ).fetchall()
    conn.close()
    return dict(customer), [dict(v) for v in vehicles]


def create_customer(name, afm, phone, email, address):
    """Insert a new customer."""
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO customers (name, afm, phone, email, address) VALUES (?, ?, ?, ?, ?)",
        (name.strip(), afm.strip(), phone.strip(), email.strip(), address.strip()),
    )
    cid = cur.lastrowid
    conn.commit()
    conn.close()
    return cid


def update_customer(customer_id, name, afm, phone, email, address):
    """Update an existing customer."""
    conn = get_db()
    conn.execute(
        """
        UPDATE customers
        SET name = ?, afm = ?, phone = ?, email = ?, address = ?
        WHERE id = ?
        """,
        (name.strip(), afm.strip(), phone.strip(), email.strip(), address.strip(), customer_id),
    )
    conn.commit()
    conn.close()


def create_vehicle(customer_id, plate, vin, brand, model, first_reg_date, fuel_type, cc):
    """Insert a new vehicle for a customer."""
    conn = get_db()
    cur = conn.execute(
        """
        INSERT INTO vehicles
        (customer_id, plate, vin, brand, model, first_reg_date, fuel_type, cc)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            customer_id,
            plate.strip().upper(),
            vin.strip().upper(),
            brand.strip(),
            model.strip(),
            first_reg_date.strip(),
            fuel_type.strip(),
            int(cc),
        ),
    )
    vid = cur.lastrowid
    conn.commit()
    conn.close()
    return vid


def get_vehicle_detail(vehicle_id):
    """Return vehicle info, owner customer, notes, and visit history with km delta."""
    conn = get_db()
    vehicle = conn.execute(
        """
        SELECT v.*, c.name AS customer_name, c.afm AS customer_afm,
               c.phone AS customer_phone, c.email AS customer_email
        FROM vehicles v
        JOIN customers c ON c.id = v.customer_id
        WHERE v.id = ?
        """,
        (vehicle_id,),
    ).fetchone()
    if not vehicle:
        conn.close()
        return None, [], []

    notes = conn.execute(
        """
        SELECT n.*, u.full_name AS author_name
        FROM notes n
        LEFT JOIN users u ON u.id = n.author_id
        WHERE n.vehicle_id = ?
        ORDER BY n.id DESC
        """,
        (vehicle_id,),
    ).fetchall()

    visits = conn.execute(
        """
        SELECT o.*, u.full_name AS mechanic_name
        FROM orders o
        LEFT JOIN users u ON u.id = o.mechanic_id
        WHERE o.vehicle_id = ?
        ORDER BY o.entry_date ASC, o.id ASC
        """,
        (vehicle_id,),
    ).fetchall()
    conn.close()

    # Calculate odometer change over time (delta between consecutive visits)
    visit_list = []
    prev_km = None
    for row in visits:
        item = dict(row)
        if prev_km is None:
            item["km_delta"] = None
        else:
            item["km_delta"] = item["odometer"] - prev_km
        prev_km = item["odometer"]
        visit_list.append(item)

    visit_list.reverse()  # Most recent first for display
    return dict(vehicle), [dict(n) for n in notes], visit_list


def get_last_odometer(vehicle_id):
    """Return the most recent odometer reading for a vehicle, or None."""
    conn = get_db()
    row = conn.execute(
        "SELECT odometer FROM orders WHERE vehicle_id = ? ORDER BY entry_date DESC, id DESC LIMIT 1",
        (vehicle_id,),
    ).fetchone()
    conn.close()
    return row["odometer"] if row else None


def add_note(vehicle_id, author_id, content, finalize=False):
    """Add a note to a vehicle card."""
    conn = get_db()
    conn.execute(
        "INSERT INTO notes (vehicle_id, author_id, content, is_finalized, created_at) VALUES (?, ?, ?, ?, ?)",
        (
            vehicle_id,
            author_id,
            content.strip(),
            1 if finalize else 0,
            datetime.now().strftime("%Y-%m-%d %H:%M"),
        ),
    )
    conn.commit()
    conn.close()


def update_note(note_id, content, finalize=False):
    """Update a note only if it is not yet finalized."""
    conn = get_db()
    row = conn.execute("SELECT is_finalized FROM notes WHERE id = ?", (note_id,)).fetchone()
    if not row or row["is_finalized"]:
        conn.close()
        return False
    conn.execute(
        "UPDATE notes SET content = ?, is_finalized = ? WHERE id = ?",
        (content.strip(), 1 if finalize else 0, note_id),
    )
    conn.commit()
    conn.close()
    return True


def delete_note(note_id):
    """Delete a note only if it is not yet finalized."""
    conn = get_db()
    row = conn.execute("SELECT is_finalized FROM notes WHERE id = ?", (note_id,)).fetchone()
    if not row or row["is_finalized"]:
        conn.close()
        return False
    conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    conn.commit()
    conn.close()
    return True
