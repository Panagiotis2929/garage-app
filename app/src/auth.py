"""
Θέση στο σχέδιο: Υποσύστημα Αυθεντικοποίησης & Δικαιωμάτων (Auth Module)
Σκοπός: Σύνδεση/αποσύνδεση χρηστών, έλεγχος ρόλων (owner, receptionist, mechanic)
        και διαχείριση λογαριασμών από τον ιδιοκτήτη.
Δομές δεδομένων: Flask session (user_id, username, full_name, role), πίνακας users.
Αλγόριθμος: Έλεγχος κωδικού με Werkzeug check_password_hash και decorators
            πρόσβασης (@login_required, @roles_required).
"""

from functools import wraps
from flask import session, redirect, url_for, flash
from werkzeug.security import check_password_hash, generate_password_hash
from db import get_db


ROLE_LABELS = {
    "owner": "Ιδιοκτήτης",
    "receptionist": "Υπάλληλος Υποδοχής",
    "mechanic": "Μηχανικός",
}


def authenticate(username, password):
    """Verify credentials and return user dict or None."""
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE username = ?", (username.strip(),)
    ).fetchone()
    conn.close()
    if user and check_password_hash(user["password_hash"], password):
        return dict(user)
    return None


def login_required(view):
    """Require authenticated user."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def roles_required(*allowed_roles):
    """Require user to have one of the allowed roles."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if session.get("role") not in allowed_roles:
                flash("Δεν έχετε δικαίωμα πρόσβασης σε αυτή τη λειτουργία.", "danger")
                return redirect(url_for("dashboard"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def list_users():
    """Return all users."""
    conn = get_db()
    rows = conn.execute(
        "SELECT id, username, full_name, role FROM users ORDER BY role, full_name"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def list_mechanics():
    """Return users who can act as mechanics (mechanic or owner)."""
    conn = get_db()
    rows = conn.execute(
        "SELECT id, full_name, role FROM users WHERE role IN ('mechanic', 'owner') ORDER BY full_name"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def create_user(username, password, full_name, role):
    """Create a new user account."""
    conn = get_db()
    conn.execute(
        "INSERT INTO users (username, password_hash, full_name, role) VALUES (?, ?, ?, ?)",
        (username.strip(), generate_password_hash(password), full_name.strip(), role),
    )
    conn.commit()
    conn.close()


def delete_user(user_id):
    """Delete a user account by ID."""
    conn = get_db()
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
