"""
Θέση στο σχέδιο: Κύριο Πρόγραμμα / REST API Controller (app.py)
Σκοπός: Εξυπηρέτηση απλών HTML σελίδων και JSON API endpoints για όλες τις
        λειτουργίες του συνεργείου, με έλεγχο ρόλων (owner, receptionist, mechanic).
Δομές δεδομένων: Flask app, session, JSON payloads, FormData (για αρχεία).
Αλγόριθμος: Αρχικοποίηση SQLite, δρομολόγηση σελίδων (/login, /, /customers, κλπ.)
            και JSON endpoints (/api/*).
"""

import os
import sqlite3
import threading
import webbrowser
from datetime import datetime
from flask import Flask, request, session, jsonify, send_from_directory, redirect

from db import init_db, get_hourly_rate, set_hourly_rate, get_base_dir
from auth import (
    ROLE_LABELS,
    authenticate,
    list_users,
    list_mechanics,
    create_user,
    delete_user,
)
from services.customers import (
    list_customers,
    get_customer,
    create_customer,
    update_customer,
    create_vehicle,
    get_vehicle_detail,
    add_note,
    update_note,
    delete_note,
)
from services.parts import list_parts, save_part, delete_part, import_parts_csv
from services.presets import list_presets, create_preset, delete_preset
from services.orders import (
    create_order,
    get_order_detail,
    list_recent_orders,
    update_order_work,
    add_order_part,
    remove_order_part,
    apply_preset,
    add_photo,
    close_order,
    mark_email_sent,
)
from services.search import search_records


PAGES_DIR = os.path.join(get_base_dir(), "templates")
STATIC_DIR = os.path.join(get_base_dir(), "static")

app = Flask(__name__, static_folder=STATIC_DIR)
app.secret_key = "synergeio-se1-secret-key"

init_db()


def require_role(*roles):
    """Return error response tuple if not logged in or unauthorized, else None."""
    if "user_id" not in session:
        return jsonify({"error": "Απαιτείται σύνδεση."}), 401
    if roles and session.get("role") not in roles:
        return jsonify({"error": "Δεν έχετε δικαίωμα πρόσβασης."}), 403
    return None


def serve_page(filename, require_auth=True):
    if require_auth and "user_id" not in session:
        return redirect("/login")
    return send_from_directory(PAGES_DIR, filename)


# ---------------- PLAIN HTML PAGES ----------------
@app.route("/login")
def page_login():
    return serve_page("login.html", require_auth=False)


@app.route("/")
def page_dashboard():
    return serve_page("dashboard.html")


@app.route("/customers")
def page_customers():
    return serve_page("customers.html")


@app.route("/vehicle")
def page_vehicle():
    return serve_page("vehicle.html")


@app.route("/order")
def page_order():
    return serve_page("order.html")


@app.route("/parts")
def page_parts():
    return serve_page("parts.html")


@app.route("/presets")
def page_presets():
    return serve_page("presets.html")


@app.route("/search")
def page_search():
    return serve_page("search.html")


@app.route("/admin")
def page_admin():
    if "user_id" not in session:
        return redirect("/login")
    if session.get("role") != "owner":
        return redirect("/")
    return serve_page("admin.html")


# ---------------- AUTH API ----------------
@app.route("/api/me")
def api_me():
    if "user_id" not in session:
        return jsonify({"authenticated": False}), 401
    return jsonify({
        "authenticated": True,
        "id": session["user_id"],
        "username": session["username"],
        "full_name": session["full_name"],
        "role": session["role"],
        "role_label": ROLE_LABELS.get(session["role"], ""),
        "today": datetime.now().strftime("%Y-%m-%d"),
    })


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    user = authenticate(data.get("username", ""), data.get("password", ""))
    if not user:
        return jsonify({"error": "Λάθος όνομα χρήστη ή κωδικός."}), 401
    session["user_id"] = user["id"]
    session["username"] = user["username"]
    session["full_name"] = user["full_name"]
    session["role"] = user["role"]
    return jsonify({"ok": True, "role": user["role"]})


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"ok": True})


# ---------------- DASHBOARD API ----------------
@app.route("/api/dashboard")
def api_dashboard():
    err = require_role()
    if err:
        return err
    orders = list_recent_orders(25)
    return jsonify({
        "orders": orders,
        "pending_count": sum(1 for o in orders if o["status"] == "pending"),
        "hourly_rate": get_hourly_rate(),
    })


# ---------------- CUSTOMERS & VEHICLES API ----------------
@app.route("/api/customers", methods=["GET", "POST"])
def api_customers():
    if request.method == "GET":
        err = require_role()
        if err:
            return err
        return jsonify({"customers": list_customers()})

    err = require_role("owner", "receptionist")
    if err:
        return err
    data = request.get_json(silent=True) or {}
    try:
        cid = create_customer(
            data["name"], data["afm"], data["phone"], data["email"], data["address"]
        )
        return jsonify({"ok": True, "id": cid})
    except sqlite3.IntegrityError:
        return jsonify({"error": "Υπάρχει ήδη πελάτης με αυτό το ΑΦΜ."}), 400


@app.route("/api/customers/<int:customer_id>", methods=["GET", "PUT"])
def api_customer_detail(customer_id):
    if request.method == "GET":
        err = require_role()
        if err:
            return err
        customer, vehicles = get_customer(customer_id)
        if not customer:
            return jsonify({"error": "Ο πελάτης δεν βρέθηκε."}), 404
        return jsonify({"customer": customer, "vehicles": vehicles})

    err = require_role("owner", "receptionist")
    if err:
        return err
    data = request.get_json(silent=True) or {}
    try:
        update_customer(
            customer_id, data["name"], data["afm"], data["phone"], data["email"], data["address"]
        )
        return jsonify({"ok": True})
    except sqlite3.IntegrityError:
        return jsonify({"error": "Το ΑΦΜ χρησιμοποιείται ήδη."}), 400


@app.route("/api/customers/<int:customer_id>/vehicles", methods=["POST"])
def api_add_vehicle(customer_id):
    err = require_role("owner", "receptionist")
    if err:
        return err
    data = request.get_json(silent=True) or {}
    try:
        vid = create_vehicle(
            customer_id,
            data["plate"],
            data["vin"],
            data["brand"],
            data["model"],
            data["first_reg_date"],
            data["fuel_type"],
            data["cc"],
        )
        return jsonify({"ok": True, "id": vid})
    except sqlite3.IntegrityError:
        return jsonify({"error": "Υπάρχει ήδη όχημα με αυτή την πινακίδα ή VIN."}), 400


@app.route("/api/vehicles/<int:vehicle_id>")
def api_vehicle_detail(vehicle_id):
    err = require_role()
    if err:
        return err
    veh, notes, visits = get_vehicle_detail(vehicle_id)
    if not veh:
        return jsonify({"error": "Το όχημα δεν βρέθηκε."}), 404
    return jsonify({
        "vehicle": veh,
        "notes": notes,
        "visits": visits,
        "mechanics": list_mechanics(),
    })


@app.route("/api/vehicles/<int:vehicle_id>/notes", methods=["POST"])
def api_note_add(vehicle_id):
    err = require_role()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    if not data.get("content", "").strip():
        return jsonify({"error": "Κενή σημείωση."}), 400
    add_note(vehicle_id, session["user_id"], data["content"], bool(data.get("finalize")))
    return jsonify({"ok": True})


@app.route("/api/notes/<int:note_id>", methods=["PUT", "DELETE"])
def api_note_modify(note_id):
    err = require_role()
    if err:
        return err
    if request.method == "PUT":
        data = request.get_json(silent=True) or {}
        ok = update_note(note_id, data.get("content", ""), bool(data.get("finalize")))
        if not ok:
            return jsonify({"error": "Η σημείωση είναι οριστικοποιημένη."}), 400
        return jsonify({"ok": True})

    ok = delete_note(note_id)
    if not ok:
        return jsonify({"error": "Η σημείωση είναι οριστικοποιημένη."}), 400
    return jsonify({"ok": True})


# ---------------- WORK ORDERS API ----------------
@app.route("/api/vehicles/<int:vehicle_id>/orders", methods=["POST"])
def api_open_order(vehicle_id):
    err = require_role("owner", "receptionist")
    if err:
        return err
    data = request.get_json(silent=True) or {}
    order_id, error = create_order(
        vehicle_id,
        data.get("mechanic_id"),
        data.get("entry_date", ""),
        data.get("odometer", 0),
        data.get("odometer_justification", ""),
        data.get("customer_issue", ""),
    )
    if error:
        return jsonify({"error": error}), 400
    return jsonify({"ok": True, "id": order_id})


@app.route("/api/orders/<int:order_id>")
def api_order_detail(order_id):
    err = require_role()
    if err:
        return err
    ord_data, ord_parts, photos, costs = get_order_detail(order_id)
    if not ord_data:
        return jsonify({"error": "Το δελτίο δεν βρέθηκε."}), 404
    return jsonify({
        "order": ord_data,
        "order_parts": ord_parts,
        "photos": photos,
        "costs": costs,
        "all_parts": list_parts(),
        "presets": list_presets(),
        "mechanics": list_mechanics(),
    })


@app.route("/api/orders/<int:order_id>/work", methods=["POST"])
def api_order_work(order_id):
    err = require_role("owner", "mechanic")
    if err:
        return err
    data = request.get_json(silent=True) or {}
    ok = update_order_work(
        order_id,
        data.get("mechanic_id"),
        data.get("diagnosis", ""),
        data.get("tasks_done", ""),
        data.get("labor_hours", 0),
    )
    if not ok:
        return jsonify({"error": "Το δελτίο είναι κλειστό."}), 400
    return jsonify({"ok": True})


@app.route("/api/orders/<int:order_id>/parts", methods=["POST"])
def api_order_part_add(order_id):
    err = require_role("owner", "mechanic")
    if err:
        return err
    data = request.get_json(silent=True) or {}
    ok = add_order_part(order_id, data["part_id"], data.get("quantity", 1))
    if not ok:
        return jsonify({"error": "Αδυναμία προσθήκης ανταλλακτικού."}), 400
    return jsonify({"ok": True})


@app.route("/api/orders/<int:order_id>/parts/<int:op_id>", methods=["DELETE"])
def api_order_part_delete(order_id, op_id):
    err = require_role("owner", "mechanic")
    if err:
        return err
    remove_order_part(order_id, op_id)
    return jsonify({"ok": True})


@app.route("/api/orders/<int:order_id>/preset", methods=["POST"])
def api_order_preset(order_id):
    err = require_role("owner", "mechanic")
    if err:
        return err
    data = request.get_json(silent=True) or {}
    ok = apply_preset(order_id, data["preset_id"])
    if not ok:
        return jsonify({"error": "Αδυναμία εφαρμογής προτύπου."}), 400
    return jsonify({"ok": True})


@app.route("/api/orders/<int:order_id>/photos", methods=["POST"])
def api_order_photo(order_id):
    err = require_role()
    if err:
        return err
    ok = add_photo(
        order_id,
        request.files.get("photo"),
        request.form.get("photo_type", "intake"),
        request.form.get("caption", ""),
    )
    if not ok:
        return jsonify({"error": "Επιλέξτε έγκυρη εικόνα (png, jpg, jpeg, webp)."}), 400
    return jsonify({"ok": True})


@app.route("/api/orders/<int:order_id>/close", methods=["POST"])
def api_order_close(order_id):
    err = require_role("owner", "receptionist")
    if err:
        return err
    data = request.get_json(silent=True) or {}
    ok = close_order(order_id, data.get("exit_date", ""), data.get("receipt_number", ""))
    if not ok:
        return jsonify({"error": "Συμπληρώστε ημερομηνία εξόδου και αριθμό παραστατικού."}), 400
    return jsonify({"ok": True})


@app.route("/api/orders/<int:order_id>/email", methods=["POST"])
def api_order_email(order_id):
    err = require_role("owner", "receptionist")
    if err:
        return err
    mark_email_sent(order_id)
    return jsonify({"ok": True})


# ---------------- PARTS API ----------------
@app.route("/api/parts", methods=["GET", "POST"])
def api_parts():
    if request.method == "GET":
        err = require_role()
        if err:
            return err
        return jsonify({"parts": list_parts(request.args.get("q", ""))})

    err = require_role("owner", "receptionist")
    if err:
        return err
    data = request.get_json(silent=True) or {}
    save_part(
        data["code"], data["description"], data["manufacturer"], data["compatible_models"], data["price"]
    )
    return jsonify({"ok": True})


@app.route("/api/parts/import", methods=["POST"])
def api_parts_import():
    err = require_role("owner", "receptionist")
    if err:
        return err
    f = request.files.get("csv_file")
    if not f or not f.filename.lower().endswith(".csv"):
        return jsonify({"error": "Επιλέξτε ένα έγκυρο αρχείο CSV."}), 400
    imported, skipped = import_parts_csv(f.stream)
    return jsonify({"ok": True, "imported": imported, "skipped": skipped})


@app.route("/api/parts/<int:part_id>", methods=["DELETE"])
def api_part_delete(part_id):
    err = require_role("owner")
    if err:
        return err
    ok = delete_part(part_id)
    if not ok:
        return jsonify({"error": "Το ανταλλακτικό χρησιμοποιείται σε δελτίο."}), 400
    return jsonify({"ok": True})


# ---------------- PRESETS API ----------------
@app.route("/api/presets", methods=["GET", "POST"])
def api_presets():
    if request.method == "GET":
        err = require_role()
        if err:
            return err
        return jsonify({"presets": list_presets(), "all_parts": list_parts()})

    err = require_role("owner")
    if err:
        return err
    data = request.get_json(silent=True) or {}
    try:
        create_preset(
            data["name"],
            data["description"],
            data["default_tasks"],
            data["default_hours"],
            data.get("part_ids", []),
        )
        return jsonify({"ok": True})
    except sqlite3.IntegrityError:
        return jsonify({"error": "Υπάρχει ήδη πρότυπο με αυτό το όνομα."}), 400


@app.route("/api/presets/<int:preset_id>", methods=["DELETE"])
def api_preset_delete(preset_id):
    err = require_role("owner")
    if err:
        return err
    delete_preset(preset_id)
    return jsonify({"ok": True})


# ---------------- SEARCH API ----------------
@app.route("/api/search")
def api_search():
    err = require_role()
    if err:
        return err
    filters = {
        "plate": request.args.get("plate", ""),
        "vin": request.args.get("vin", ""),
        "customer": request.args.get("customer", ""),
        "brand_model": request.args.get("brand_model", ""),
        "task": request.args.get("task", ""),
        "part": request.args.get("part", ""),
        "mechanic_id": request.args.get("mechanic_id", ""),
        "date_from": request.args.get("date_from", ""),
        "date_to": request.args.get("date_to", ""),
    }
    return jsonify({"results": search_records(filters), "mechanics": list_mechanics()})


# ---------------- ADMIN API ----------------
@app.route("/api/admin")
def api_admin():
    err = require_role("owner")
    if err:
        return err
    return jsonify({"users": list_users(), "hourly_rate": get_hourly_rate()})


@app.route("/api/admin/rate", methods=["POST"])
def api_admin_rate():
    err = require_role("owner")
    if err:
        return err
    data = request.get_json(silent=True) or {}
    set_hourly_rate(data["hourly_rate"])
    return jsonify({"ok": True})


@app.route("/api/admin/users", methods=["POST"])
def api_admin_add_user():
    err = require_role("owner")
    if err:
        return err
    data = request.get_json(silent=True) or {}
    try:
        create_user(data["username"], data["password"], data["full_name"], data["role"])
        return jsonify({"ok": True})
    except sqlite3.IntegrityError:
        return jsonify({"error": "Το username υπάρχει ήδη."}), 400


@app.route("/api/admin/users/<int:user_id>", methods=["DELETE"])
def api_admin_delete_user(user_id):
    err = require_role("owner")
    if err:
        return err
    if user_id == session["user_id"]:
        return jsonify({"error": "Δεν μπορείτε να διαγράψετε τον εαυτό σας."}), 400
    delete_user(user_id)
    return jsonify({"ok": True})


def open_browser():
    webbrowser.open("http://127.0.0.1:5000")


if __name__ == "__main__":
    threading.Timer(1.0, open_browser).start()
    app.run(host="127.0.0.1", port=5000, debug=False)
