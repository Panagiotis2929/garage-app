"""
Θέση στο σχέδιο: Υποσύστημα Πολυκριτηριακής Αναζήτησης
Σκοπός: Αναζήτηση καρτελών και επισκέψεων με ένα ή περισσότερα κριτήρια
        (πινακίδα, VIN, πελάτης/ΑΦΜ, μάρκα/μοντέλο, εργασία, ανταλλακτικό,
        μηχανικός, διάστημα ημερομηνιών).
Δομές δεδομένων: Πίνακες vehicles, customers, orders, orderparts, parts, users.
Αλγόριθμος: Δυναμική κατασκευή παραμετροποιημένου SQL WHERE query (αποφυγή SQL injection).
"""

from db import get_db


def search_records(filters):
    """Search vehicles and work orders using one or more criteria."""
    sql = """
        SELECT DISTINCT
            v.id AS vehicle_id, v.plate, v.vin, v.brand, v.model,
            c.id AS customer_id, c.name AS customer_name, c.afm,
            o.id AS order_id, o.entry_date, o.exit_date, o.status,
            o.tasks_done, o.total_cost,
            u.full_name AS mechanic_name
        FROM vehicles v
        JOIN customers c ON c.id = v.customer_id
        LEFT JOIN orders o ON o.vehicle_id = v.id
        LEFT JOIN users u ON u.id = o.mechanic_id
        LEFT JOIN orderparts op ON op.order_id = o.id
        LEFT JOIN parts p ON p.id = op.part_id
        WHERE 1=1
    """
    params = []

    if filters.get("plate"):
        sql += " AND v.plate LIKE ?"
        params.append(f"%{filters['plate'].strip().upper()}%")
    if filters.get("vin"):
        sql += " AND v.vin LIKE ?"
        params.append(f"%{filters['vin'].strip().upper()}%")
    if filters.get("customer"):
        sql += " AND (c.name LIKE ? OR c.afm LIKE ?)"
        q = f"%{filters['customer'].strip()}%"
        params.extend([q, q])
    if filters.get("brand_model"):
        sql += " AND (v.brand LIKE ? OR v.model LIKE ?)"
        q = f"%{filters['brand_model'].strip()}%"
        params.extend([q, q])
    if filters.get("task"):
        sql += " AND (o.tasks_done LIKE ? OR o.diagnosis LIKE ? OR o.customer_issue LIKE ?)"
        q = f"%{filters['task'].strip()}%"
        params.extend([q, q, q])
    if filters.get("part"):
        sql += " AND (p.code LIKE ? OR p.description LIKE ?)"
        q = f"%{filters['part'].strip()}%"
        params.extend([q, q])
    if filters.get("mechanic_id"):
        sql += " AND o.mechanic_id = ?"
        params.append(int(filters["mechanic_id"]))
    if filters.get("date_from"):
        sql += " AND o.entry_date >= ?"
        params.append(filters["date_from"].strip())
    if filters.get("date_to"):
        sql += " AND o.entry_date <= ?"
        params.append(filters["date_to"].strip())

    sql += " ORDER BY o.entry_date DESC, v.plate ASC"

    conn = get_db()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]
