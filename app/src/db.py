"""
Θέση στο σχέδιο: Επίπεδο Δεδομένων (Database Layer) - Μέρος Δ / Ε.2.2
Σκοπός: Διαχείριση σύνδεσης SQLite, δημιουργία πινάκων και αρχικοποίηση
        δεδομένων δοκιμής (χρήστες, ωριαία χρέωση, ανταλλακτικά, πρότυπα).
Δομές δεδομένων: Σχεσιακοί πίνακες SQLite (users, settings, customers,
                 vehicles, notes, parts, presets, presetparts, orders,
                 orderparts, photos).
Αλγόριθμος: Άνοιγμα σύνδεσης με foreign_keys=ON, εκτέλεση CREATE TABLE IF NOT EXISTS,
            και εισαγωγή αρχικών εγγραφών μόνο αν ο πίνακας users είναι κενός.
"""

import os
import sqlite3
import sys
from werkzeug.security import generate_password_hash


def get_base_dir():
    """Return base directory (supports both normal Python and PyInstaller exe)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


DATA_DIR = os.path.join(get_base_dir(), "data")
UPLOAD_DIR = os.path.join(get_base_dir(), "static", "uploads")
DB_PATH = os.path.join(DATA_DIR, "garage.db")


def get_db():
    """Open a SQLite connection with Row factory and foreign keys enabled."""
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables and seed initial data if empty."""
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    conn = get_db()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('owner', 'receptionist', 'mechanic'))
        );

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            afm TEXT UNIQUE NOT NULL,
            phone TEXT NOT NULL,
            email TEXT NOT NULL,
            address TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS vehicles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            plate TEXT UNIQUE NOT NULL,
            vin TEXT UNIQUE NOT NULL,
            brand TEXT NOT NULL,
            model TEXT NOT NULL,
            first_reg_date TEXT NOT NULL,
            fuel_type TEXT NOT NULL,
            cc INTEGER NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vehicle_id INTEGER NOT NULL,
            author_id INTEGER,
            content TEXT NOT NULL,
            is_finalized INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (vehicle_id) REFERENCES vehicles(id) ON DELETE CASCADE,
            FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS parts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            description TEXT NOT NULL,
            manufacturer TEXT NOT NULL,
            compatible_models TEXT NOT NULL,
            price REAL NOT NULL CHECK(price >= 0)
        );

        CREATE TABLE IF NOT EXISTS presets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            description TEXT NOT NULL,
            default_tasks TEXT NOT NULL,
            default_hours REAL NOT NULL DEFAULT 1.0
        );

        CREATE TABLE IF NOT EXISTS presetparts (
            preset_id INTEGER NOT NULL,
            part_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY (preset_id, part_id),
            FOREIGN KEY (preset_id) REFERENCES presets(id) ON DELETE CASCADE,
            FOREIGN KEY (part_id) REFERENCES parts(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vehicle_id INTEGER NOT NULL,
            mechanic_id INTEGER,
            entry_date TEXT NOT NULL,
            exit_date TEXT,
            odometer INTEGER NOT NULL,
            odometer_justification TEXT DEFAULT '',
            customer_issue TEXT NOT NULL,
            diagnosis TEXT DEFAULT '',
            tasks_done TEXT DEFAULT '',
            labor_hours REAL NOT NULL DEFAULT 0.0,
            hourly_rate REAL NOT NULL DEFAULT 40.0,
            total_cost REAL NOT NULL DEFAULT 0.0,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'closed')),
            receipt_number TEXT DEFAULT '',
            email_sent INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (vehicle_id) REFERENCES vehicles(id) ON DELETE CASCADE,
            FOREIGN KEY (mechanic_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS orderparts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            part_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 1,
            unit_price REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
            FOREIGN KEY (part_id) REFERENCES parts(id) ON DELETE RESTRICT
        );

        CREATE TABLE IF NOT EXISTS photos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            photo_type TEXT NOT NULL CHECK(photo_type IN ('intake', 'fault')),
            filename TEXT NOT NULL,
            caption TEXT DEFAULT '',
            uploaded_at TEXT NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE
        );
        """
    )

    # Seed default settings
    cur.execute(
        "INSERT OR IGNORE INTO settings (key, value) VALUES ('hourly_rate', '40.00')"
    )

    # Seed default users if table is empty
    user_count = cur.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if user_count == 0:
        seed_users = [
            ("owner", generate_password_hash("owner123"), "Γιώργος Παπαδόπουλος (Ιδιοκτήτης)", "owner"),
            ("reception", generate_password_hash("rec123"), "Μαρία Κωνσταντίνου (Υποδοχή)", "receptionist"),
            ("mechanic", generate_password_hash("mech123"), "Νίκος Αλεξίου (Μηχανικός)", "mechanic"),
        ]
        cur.executemany(
            "INSERT INTO users (username, password_hash, full_name, role) VALUES (?, ?, ?, ?)",
            seed_users,
        )

    # Seed sample parts if empty
    part_count = cur.execute("SELECT COUNT(*) FROM parts").fetchone()[0]
    if part_count == 0:
        seed_parts = [
            ("OIL-5W30", "Λάδι κινητήρα 5W-30 4L", "Castrol", "Toyota, VW, Opel, Hyundai", 42.00),
            ("FLT-OIL-01", "Φίλτρο λαδιού", "Bosch", "Toyota Corolla, Yaris, VW Golf", 12.50),
            ("FLT-AIR-01", "Φίλτρο αέρα", "Mann", "Toyota Corolla, VW Golf, Opel Corsa", 16.00),
            ("FLT-CAB-01", "Φίλτρο καμπίνας", "Mann", "Toyota, VW, Hyundai", 14.00),
            ("BRK-PAD-F", "Τακάκια φρένων εμπρός", "Brembo", "VW Golf, Toyota Corolla", 55.00),
            ("SPK-NGK-04", "Σετ μπουζί (4 τμχ)", "NGK", "Βενζινοκινητήρες 1200-1800cc", 32.00),
        ]
        cur.executemany(
            "INSERT INTO parts (code, description, manufacturer, compatible_models, price) VALUES (?, ?, ?, ?, ?)",
            seed_parts,
        )

    # Seed sample service presets if empty
    preset_count = cur.execute("SELECT COUNT(*) FROM presets").fetchone()[0]
    if preset_count == 0:
        cur.execute(
            "INSERT INTO presets (name, description, default_tasks, default_hours) VALUES (?, ?, ?, ?)",
            (
                "Αλλαγή Λαδιών",
                "Βασική αλλαγή λαδιών και φίλτρου λαδιού",
                "Αποστράγγιση παλαιού λαδιού, αντικατάσταση φίλτρου λαδιού, πλήρωση με νέο λάδι 5W-30, έλεγχος διαρροών.",
                0.5,
            ),
        )
        p1 = cur.lastrowid

        cur.execute(
            "INSERT INTO presets (name, description, default_tasks, default_hours) VALUES (?, ?, ?, ?)",
            (
                "Μικρό Service",
                "Τακτική συντήρηση (λάδια, φίλτρα, γενικός έλεγχος)",
                "Αλλαγή λαδιών και φίλτρου λαδιού, αλλαγή φίλτρου αέρα, έλεγχος υγρών, φρένων και ελαστικών.",
                1.5,
            ),
        )
        p2 = cur.lastrowid

        cur.execute(
            "INSERT INTO presets (name, description, default_tasks, default_hours) VALUES (?, ?, ?, ?)",
            (
                "Μεγάλο Service",
                "Πλήρης συντήρηση (λάδια, όλα τα φίλτρα, μπουζί, έλεγχος φρένων)",
                "Αλλαγή λαδιών, φίλτρου λαδιού, φίλτρου αέρα, φίλτρου καμπίνας, αντικατάσταση μπουζί, διαγνωστικός έλεγχος ECU.",
                3.0,
            ),
        )
        p3 = cur.lastrowid

        # Map preset parts by code
        code_to_id = {
            row["code"]: row["id"]
            for row in cur.execute("SELECT id, code FROM parts").fetchall()
        }
        preset_links = [
            (p1, code_to_id["OIL-5W30"], 1),
            (p1, code_to_id["FLT-OIL-01"], 1),
            (p2, code_to_id["OIL-5W30"], 1),
            (p2, code_to_id["FLT-OIL-01"], 1),
            (p2, code_to_id["FLT-AIR-01"], 1),
            (p3, code_to_id["OIL-5W30"], 1),
            (p3, code_to_id["FLT-OIL-01"], 1),
            (p3, code_to_id["FLT-AIR-01"], 1),
            (p3, code_to_id["FLT-CAB-01"], 1),
            (p3, code_to_id["SPK-NGK-04"], 1),
        ]
        cur.executemany(
            "INSERT OR IGNORE INTO presetparts (preset_id, part_id, quantity) VALUES (?, ?, ?)",
            preset_links,
        )

    conn.commit()
    conn.close()


def get_hourly_rate():
    """Return current hourly labor rate as float."""
    conn = get_db()
    row = conn.execute("SELECT value FROM settings WHERE key = 'hourly_rate'").fetchone()
    conn.close()
    return float(row["value"]) if row else 40.0


def set_hourly_rate(rate):
    """Update hourly labor rate (owner only)."""
    conn = get_db()
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES ('hourly_rate', ?)",
        (f"{float(rate):.2f}",),
    )
    conn.commit()
    conn.close()
