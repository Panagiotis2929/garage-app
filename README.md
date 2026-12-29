# AutoCare — Car Repair Shop Management System

**Course:** Τεχνολογία Λογισμικού Ι (2026–2027) — Δημοκρίτειο Πανεπιστήμιο Θράκης (Τμήμα Πληροφορικής)  
**Group #2:**
- Χρήστος Εβλίδης (`230044`)
- Χαλίλ Μπουμελίχ (`230040`)
- Παναγιώτης Κυράνας (`230020`)

---

## Overview
**AutoCare** is a web-based garage management application built with **Python (Flask REST API)**, **SQLite**, and **plain HTML5 / Bootstrap 5 / Vanilla JS**.

### Core Features
- **Role-Based Access Control (RBAC):** `Owner`, `Receptionist`, and `Mechanic` roles enforced at the backend API (`HTTP 401/403`).
- **Customers & Vehicles:** Full customer cards (unique ΑΦΜ) with multiple vehicles per customer (unique plate & VIN) and lockable vehicle notes (`is_finalized`).
- **Odometer Validation & Visit History:** Rejects lower odometer readings without justification and tracks mileage delta across visits.
- **Work Orders & Billing:** `pending` → `closed` lifecycle (requires exit date + receipt/invoice), automatic **24% VAT** calculation, historical price snapshots, print CSS, and electronic delivery to customers.
- **Parts Catalog & Presets:** Manual entry, bulk supplier **CSV import** (UPSERT by code), predefined service templates, and intake/fault photo uploads.
- **Multi-Criteria Search:** Filter across plates, VIN, customer/ΑΦΜ, brand/model, tasks, parts, mechanic, and date ranges.

---

## Repository Structure
```text
├── app/src/            # Flask REST API, SQLite DB, services, and plain HTML/JS UI
├── diagrams/           # UML diagrams (.drawio source files + .png renders)
├── presentation/       # 10-minute design-focused presentation (slides.pptx)
└── report/             # Complete project report (report.docx)
```

---

## Running Locally
```bash
cd app/src
pip install -r requirements.txt
python app.py
```
The app automatically opens at `http://127.0.0.1:5000`.

### Test Accounts
| Role | Username | Password |
| :--- | :--- | :--- |
| **Owner (Ιδιοκτήτης)** | `owner` | `owner123` |
| **Receptionist (Υποδοχή)** | `reception` | `rec123` |
| **Mechanic (Μηχανικός)** | `mechanic` | `mech123` |
