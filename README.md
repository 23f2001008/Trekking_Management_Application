# Trekking Management Application

A Flask + Jinja2 + Bootstrap + SQLite web app for managing treks, trek staff,
and trekkers, built for the App Dev I / MAD I project (May 2026).

## Tech stack
- **Backend:** Flask (plain routes, no ORM/extensions — raw `sqlite3`)
- **Frontend:** Jinja2 templates, Bootstrap 5 (via CDN), no custom JS required
- **Database:** SQLite, created programmatically on first run (`init_db()` in `app.py`)
- **Auth:** Flask `session` cookie + `werkzeug.security` password hashing (no Flask-Login)

## How to run locally

1. (Recommended) create a virtual environment:
   ```
   python3 -m venv venv
   source venv/bin/activate      # on Windows: venv\Scripts\activate
   ```
2. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
3. Run the app:
   ```
   python app.py
   ```
4. Open your browser at **http://127.0.0.1:5000**

The `trekking.db` SQLite file and the default admin account are created
automatically the first time you run `app.py`. Delete `trekking.db` any time
to reset the database.


## Default admin login
```
email: admin@trekking.com
password: admin123
```
Admin cannot self-register — this account is seeded automatically by `init_db()`.

## Roles
- **Admin** (pre-seeded): create/edit/delete treks, approve treks, approve/blacklist
  staff, blacklist users, assign staff to treks, view all bookings, search across
  treks/staff/users.
- **Trek Staff** (self-register, needs admin approval before login access):
  view assigned treks, update available slots and trek status
  (Approved → Open → Closed → Completed), view registered trekkers per trek.
- **User / Trekker** (self-register): browse and filter open treks by
  difficulty/location, book treks (overbooking is prevented at the database
  level), cancel bookings, view booking history, edit profile.

## Key design notes 
- A single `user` table stores Admin/Staff/User rows, distinguished by a `role`
  column — this keeps auth logic in one place instead of three parallel tables.
- Overbooking is prevented in `user_book_trek()`: the `UPDATE trek SET
  available_slots = available_slots - 1 ... AND available_slots > 0` clause
  ensures a slot is only decremented if one is actually free.
- Staff can only manage a trek if `trek.assigned_staff_id == current_user.id`
  (enforced server-side in `staff_trek_detail`), so no staff member can edit
  another staff member's trek by guessing a URL.
- `/api/treks` is a small bonus JSON endpoint returning all currently open treks.

## Folder structure
```
app.py                  - all routes, DB helpers, and init_db()
requirements.txt
templates/
    base.html            - shared navbar/layout
    login.html, register.html, error.html
    admin/               - dashboard, treks, staff, users, search, bookings
    staff/               - dashboard, trek_detail
    user/                - dashboard, treks, profile
static/                  - (reserved for any custom CSS/images you add)

![alt text](image-1.png)