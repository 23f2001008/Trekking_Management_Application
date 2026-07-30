import sqlite3
from functools import wraps
from datetime import datetime

from flask import (
    Flask, render_template, redirect, url_for, request,
    flash, session, g, abort
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = 'trekking-secret-key-change-in-prod'
DATABASE = 'trekking.db'


# ---------------------------------------------------------------------------
# DATABASE HELPERS
# ---------------------------------------------------------------------------

def get_db():
    """Open a new database connection if one doesn't already exist for the
    current request context, and reuse it otherwise."""
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys = ON')
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    """Create all tables programmatically (no manual DB creation allowed)
    and seed the pre-existing admin superuser."""
    conn = sqlite3.connect(DATABASE)
    cur = conn.cursor()

    cur.execute('''
        CREATE TABLE IF NOT EXISTS user (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'staff', 'user')),
            contact TEXT,
            is_approved INTEGER NOT NULL DEFAULT 0,
            is_blacklisted INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    ''')

    cur.execute('''
        CREATE TABLE IF NOT EXISTS trek (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            location TEXT NOT NULL,
            difficulty TEXT NOT NULL CHECK(difficulty IN ('Easy', 'Moderate', 'Hard')),
            duration INTEGER NOT NULL,
            total_slots INTEGER NOT NULL,
            available_slots INTEGER NOT NULL,
            assigned_staff_id INTEGER,
            status TEXT NOT NULL DEFAULT 'Pending'
                CHECK(status IN ('Pending','Approved','Open','Closed','Completed')),
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            description TEXT DEFAULT '',
            FOREIGN KEY (assigned_staff_id) REFERENCES user(id)
        )
    ''')

    cur.execute('''
        CREATE TABLE IF NOT EXISTS booking (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            trek_id INTEGER NOT NULL,
            booking_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Booked'
                CHECK(status IN ('Booked','Cancelled','Completed')),
            FOREIGN KEY (user_id) REFERENCES user(id),
            FOREIGN KEY (trek_id) REFERENCES trek(id)
        )
    ''')

    # Seed the pre-existing admin superuser (no admin self-registration allowed)
    cur.execute("SELECT id FROM user WHERE role = 'admin' LIMIT 1")
    if cur.fetchone() is None:
        cur.execute('''
            INSERT INTO user (name, email, password_hash, role, contact, is_approved, is_blacklisted, created_at)
            VALUES (?, ?, ?, 'admin', '', 1, 0, ?)
        ''', ('Administrator', 'admin@trekking.com',
              generate_password_hash('admin123'), datetime.utcnow().isoformat()))
        print('Default admin created -> email: admin@trekking.com | password: admin123')

    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# AUTH HELPERS
# ---------------------------------------------------------------------------

def current_user():
    """Fetch the logged-in user's row from the DB, or None."""
    user_id = session.get('user_id')
    if not user_id:
        return None
    db = get_db()
    return db.execute('SELECT * FROM user WHERE id = ?', (user_id,)).fetchone()


@app.context_processor
def inject_user():
    # Makes `current_user` available inside every Jinja2 template automatically
    return {'current_user': current_user()}


def login_required(fn):
    @wraps(fn)
    def decorated(*args, **kwargs):
        if not current_user():
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return decorated


def role_required(*roles):
    def wrapper(fn):
        @wraps(fn)
        def decorated(*args, **kwargs):
            user = current_user()
            if not user:
                return redirect(url_for('login'))
            if user['role'] not in roles:
                abort(403)
            return fn(*args, **kwargs)
        return decorated
    return wrapper


# ---------------------------------------------------------------------------
# AUTH ROUTES
# ---------------------------------------------------------------------------

@app.route('/')
def index():
    if current_user():
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    """Registration is only for staff and users. Admin cannot self-register."""
    if request.method == 'POST':
        name = request.form['name'].strip()
        email = request.form['email'].strip().lower()
        password = request.form['password']
        role = request.form['role']
        contact = request.form.get('contact', '')

        if role not in ('staff', 'user'):
            flash('Invalid role selected.', 'danger')
            return redirect(url_for('register'))

        db = get_db()
        existing = db.execute('SELECT id FROM user WHERE email = ?', (email,)).fetchone()
        if existing:
            flash('An account with this email already exists.', 'danger')
            return redirect(url_for('register'))

        # Staff need admin approval; users can log in immediately
        is_approved = 1 if role == 'user' else 0

        db.execute('''
            INSERT INTO user (name, email, password_hash, role, contact, is_approved, is_blacklisted, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
        ''', (name, email, generate_password_hash(password), role, contact,
              is_approved, datetime.utcnow().isoformat()))
        db.commit()

        if role == 'staff':
            flash('Registration successful! Please wait for admin approval before logging in.', 'info')
        else:
            flash('Registration successful! You can now log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        password = request.form['password']
        db = get_db()
        user = db.execute('SELECT * FROM user WHERE email = ?', (email,)).fetchone()

        if not user or not check_password_hash(user['password_hash'], password):
            flash('Invalid email or password.', 'danger')
            return redirect(url_for('login'))

        if user['is_blacklisted']:
            flash('Your account has been blacklisted. Contact admin.', 'danger')
            return redirect(url_for('login'))

        if user['role'] == 'staff' and not user['is_approved']:
            flash('Your staff account is awaiting admin approval.', 'warning')
            return redirect(url_for('login'))

        session['user_id'] = user['id']
        return redirect(url_for('dashboard'))

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.pop('user_id', None)
    return redirect(url_for('login'))


@app.route('/dashboard')
@login_required
def dashboard():
    user = current_user()
    if user['role'] == 'admin':
        return redirect(url_for('admin_dashboard'))
    elif user['role'] == 'staff':
        return redirect(url_for('staff_dashboard'))
    else:
        return redirect(url_for('user_dashboard'))


# ---------------------------------------------------------------------------
# ADMIN ROUTES
# ---------------------------------------------------------------------------

@app.route('/admin/dashboard')
@role_required('admin')
def admin_dashboard():
    db = get_db()
    total_treks = db.execute('SELECT COUNT(*) c FROM trek').fetchone()['c']
    total_users = db.execute("SELECT COUNT(*) c FROM user WHERE role='user'").fetchone()['c']
    total_staff = db.execute("SELECT COUNT(*) c FROM user WHERE role='staff'").fetchone()['c']
    total_bookings = db.execute('SELECT COUNT(*) c FROM booking').fetchone()['c']
    pending_staff = db.execute(
        "SELECT COUNT(*) c FROM user WHERE role='staff' AND is_approved=0"
    ).fetchone()['c']
    return render_template(
        'admin/dashboard.html',
        total_treks=total_treks, total_users=total_users,
        total_staff=total_staff, total_bookings=total_bookings,
        pending_staff=pending_staff
    )


@app.route('/admin/treks')
@role_required('admin')
def admin_treks():
    db = get_db()
    treks = db.execute('''
        SELECT trek.*, user.name AS staff_name
        FROM trek LEFT JOIN user ON trek.assigned_staff_id = user.id
        ORDER BY trek.id DESC
    ''').fetchall()
    return render_template('admin/treks.html', treks=treks)


@app.route('/admin/treks/add', methods=['GET', 'POST'])
@role_required('admin')
def admin_add_trek():
    if request.method == 'POST':
        db = get_db()
        total_slots = int(request.form['total_slots'])
        db.execute('''
            INSERT INTO trek (name, location, difficulty, duration, total_slots,
                               available_slots, status, start_date, end_date, description)
            VALUES (?, ?, ?, ?, ?, ?, 'Pending', ?, ?, ?)
        ''', (
            request.form['name'], request.form['location'], request.form['difficulty'],
            int(request.form['duration']), total_slots, total_slots,
            request.form['start_date'], request.form['end_date'],
            request.form.get('description', '')
        ))
        db.commit()
        flash('Trek created successfully.', 'success')
        return redirect(url_for('admin_treks'))

    return render_template('admin/trek_form.html', trek=None)


@app.route('/admin/treks/<int:trek_id>/edit', methods=['GET', 'POST'])
@role_required('admin')
def admin_edit_trek(trek_id):
    db = get_db()
    trek = db.execute('SELECT * FROM trek WHERE id = ?', (trek_id,)).fetchone()
    if trek is None:
        abort(404)

    if request.method == 'POST':
        new_total = int(request.form['total_slots'])
        booked = trek['total_slots'] - trek['available_slots']
        new_available = max(new_total - booked, 0)

        db.execute('''
            UPDATE trek SET name=?, location=?, difficulty=?, duration=?,
                            total_slots=?, available_slots=?, start_date=?, end_date=?, description=?
            WHERE id=?
        ''', (
            request.form['name'], request.form['location'], request.form['difficulty'],
            int(request.form['duration']), new_total, new_available,
            request.form['start_date'], request.form['end_date'],
            request.form.get('description', ''), trek_id
        ))
        db.commit()
        flash('Trek updated.', 'success')
        return redirect(url_for('admin_treks'))

    return render_template('admin/trek_form.html', trek=trek)


@app.route('/admin/treks/<int:trek_id>/delete', methods=['POST'])
@role_required('admin')
def admin_delete_trek(trek_id):
    db = get_db()
    db.execute('DELETE FROM booking WHERE trek_id = ?', (trek_id,))
    db.execute('DELETE FROM trek WHERE id = ?', (trek_id,))
    db.commit()
    flash('Trek removed.', 'info')
    return redirect(url_for('admin_treks'))


@app.route('/admin/treks/<int:trek_id>/approve', methods=['POST'])
@role_required('admin')
def admin_approve_trek(trek_id):
    db = get_db()
    db.execute("UPDATE trek SET status='Approved' WHERE id=?", (trek_id,))
    db.commit()
    flash('Trek approved.', 'success')
    return redirect(url_for('admin_treks'))


@app.route('/admin/treks/<int:trek_id>/assign', methods=['GET', 'POST'])
@role_required('admin')
def admin_assign_staff(trek_id):
    db = get_db()
    trek = db.execute('SELECT * FROM trek WHERE id = ?', (trek_id,)).fetchone()
    if trek is None:
        abort(404)
    approved_staff = db.execute(
        "SELECT * FROM user WHERE role='staff' AND is_approved=1 AND is_blacklisted=0"
    ).fetchall()

    if request.method == 'POST':
        staff_id = request.form['staff_id']
        db.execute('UPDATE trek SET assigned_staff_id=? WHERE id=?',
                   (int(staff_id) if staff_id else None, trek_id))
        db.commit()
        flash('Staff assignment updated.', 'success')
        return redirect(url_for('admin_treks'))

    return render_template('admin/assign_staff.html', trek=trek, staff_list=approved_staff)


@app.route('/admin/staff')
@role_required('admin')
def admin_staff():
    db = get_db()
    staff_list = db.execute("SELECT * FROM user WHERE role='staff' ORDER BY id DESC").fetchall()
    return render_template('admin/staff.html', staff_list=staff_list)


@app.route('/admin/staff/<int:staff_id>/approve', methods=['POST'])
@role_required('admin')
def admin_approve_staff(staff_id):
    db = get_db()
    db.execute('UPDATE user SET is_approved=1 WHERE id=?', (staff_id,))
    db.commit()
    flash('Staff approved.', 'success')
    return redirect(url_for('admin_staff'))


@app.route('/admin/users')
@role_required('admin')
def admin_users():
    q = request.args.get('q', '').strip()
    db = get_db()
    if q:
        like = f'%{q}%'
        users = db.execute(
            "SELECT * FROM user WHERE role='user' AND (name LIKE ? OR email LIKE ?)",
            (like, like)
        ).fetchall()
    else:
        users = db.execute("SELECT * FROM user WHERE role='user'").fetchall()
    return render_template('admin/users.html', users=users, q=q)


@app.route('/admin/blacklist/<int:user_id>', methods=['POST'])
@role_required('admin')
def admin_blacklist(user_id):
    db = get_db()
    target = db.execute('SELECT * FROM user WHERE id = ?', (user_id,)).fetchone()
    if target is None:
        abort(404)
    if target['role'] == 'admin':
        abort(403)
    new_state = 0 if target['is_blacklisted'] else 1
    db.execute('UPDATE user SET is_blacklisted=? WHERE id=?', (new_state, user_id))
    db.commit()
    flash('User status updated.', 'warning')
    return redirect(request.referrer or url_for('admin_dashboard'))


@app.route('/admin/search')
@role_required('admin')
def admin_search():
    q = request.args.get('q', '').strip()
    db = get_db()
    users, staff, treks = [], [], []
    if q:
        like = f'%{q}%'
        users = db.execute(
            "SELECT * FROM user WHERE role='user' AND (name LIKE ? OR email LIKE ?)", (like, like)
        ).fetchall()
        staff = db.execute(
            "SELECT * FROM user WHERE role='staff' AND (name LIKE ? OR email LIKE ?)", (like, like)
        ).fetchall()
        treks = db.execute(
            "SELECT * FROM trek WHERE name LIKE ? OR location LIKE ?", (like, like)
        ).fetchall()
    return render_template('admin/search.html', q=q, users=users, staff=staff, treks=treks)


@app.route('/admin/bookings')
@role_required('admin')
def admin_bookings():
    db = get_db()
    bookings = db.execute('''
        SELECT booking.*, user.name AS user_name, trek.name AS trek_name
        FROM booking
        JOIN user ON booking.user_id = user.id
        JOIN trek ON booking.trek_id = trek.id
        ORDER BY booking.booking_date DESC
    ''').fetchall()
    return render_template('admin/bookings.html', bookings=bookings)


# ---------------------------------------------------------------------------
# STAFF ROUTES
# ---------------------------------------------------------------------------

@app.route('/staff/dashboard')
@role_required('staff')
def staff_dashboard():
    user = current_user()
    db = get_db()
    treks = db.execute('SELECT * FROM trek WHERE assigned_staff_id = ?', (user['id'],)).fetchall()
    trek_data = []
    for t in treks:
        registered = db.execute(
            "SELECT COUNT(*) c FROM booking WHERE trek_id=? AND status='Booked'", (t['id'],)
        ).fetchone()['c']
        trek_data.append((t, registered))
    return render_template('staff/dashboard.html', trek_data=trek_data)


@app.route('/staff/trek/<int:trek_id>', methods=['GET', 'POST'])
@role_required('staff')
def staff_trek_detail(trek_id):
    user = current_user()
    db = get_db()
    trek = db.execute('SELECT * FROM trek WHERE id = ?', (trek_id,)).fetchone()
    if trek is None:
        abort(404)
    if trek['assigned_staff_id'] != user['id']:
        abort(403)

    if request.method == 'POST':
        new_available = int(request.form['available_slots'])
        new_status = request.form['status']
        new_available = max(0, min(new_available, trek['total_slots']))
        if new_status in ('Approved', 'Open', 'Closed', 'Completed'):
            db.execute('UPDATE trek SET available_slots=?, status=? WHERE id=?',
                       (new_available, new_status, trek_id))
            db.commit()
            flash('Trek details updated.', 'success')
        return redirect(url_for('staff_trek_detail', trek_id=trek_id))

    bookings = db.execute('''
        SELECT booking.*, user.name AS user_name, user.email AS user_email, user.contact AS user_contact
        FROM booking JOIN user ON booking.user_id = user.id
        WHERE booking.trek_id = ? AND booking.status = 'Booked'
    ''', (trek_id,)).fetchall()

    # re-fetch trek in case it was just updated
    trek = db.execute('SELECT * FROM trek WHERE id = ?', (trek_id,)).fetchone()
    return render_template('staff/trek_detail.html', trek=trek, bookings=bookings)


# ---------------------------------------------------------------------------
# USER (TREKKER) ROUTES
# ---------------------------------------------------------------------------

@app.route('/user/dashboard')
@role_required('user')
def user_dashboard():
    user = current_user()
    db = get_db()
    my_bookings = db.execute('''
        SELECT booking.*, trek.name AS trek_name, trek.location AS trek_location
        FROM booking JOIN trek ON booking.trek_id = trek.id
        WHERE booking.user_id = ?
        ORDER BY booking.booking_date DESC
    ''', (user['id'],)).fetchall()
    open_treks_count = db.execute("SELECT COUNT(*) c FROM trek WHERE status='Open'").fetchone()['c']
    active_count = sum(1 for b in my_bookings if b['status'] == 'Booked')
    return render_template(
        'user/dashboard.html', my_bookings=my_bookings,
        open_treks_count=open_treks_count, active_count=active_count
    )


@app.route('/user/treks')
@role_required('user')
def user_treks():
    difficulty = request.args.get('difficulty', '')
    location = request.args.get('location', '').strip()

    db = get_db()
    query = "SELECT * FROM trek WHERE status = 'Open'"
    params = []
    if difficulty:
        query += ' AND difficulty = ?'
        params.append(difficulty)
    if location:
        query += ' AND location LIKE ?'
        params.append(f'%{location}%')

    treks = db.execute(query, params).fetchall()
    return render_template('user/treks.html', treks=treks, difficulty=difficulty, location=location)


@app.route('/user/book/<int:trek_id>', methods=['POST'])
@role_required('user')
def user_book_trek(trek_id):
    user = current_user()
    db = get_db()
    trek = db.execute('SELECT * FROM trek WHERE id = ?', (trek_id,)).fetchone()

    if trek is None:
        abort(404)

    if trek['status'] != 'Open':
        flash('This trek is not open for booking.', 'danger')
        return redirect(url_for('user_treks'))

    if trek['available_slots'] <= 0:
        flash('Sorry, this trek is fully booked.', 'danger')
        return redirect(url_for('user_treks'))

    existing = db.execute(
        "SELECT id FROM booking WHERE user_id=? AND trek_id=? AND status='Booked'",
        (user['id'], trek_id)
    ).fetchone()
    if existing:
        flash('You have already booked this trek.', 'info')
        return redirect(url_for('user_treks'))

    # Prevent overbooking: only decrement if a slot is actually available
    db.execute(
        "INSERT INTO booking (user_id, trek_id, booking_date, status) VALUES (?, ?, ?, 'Booked')",
        (user['id'], trek_id, datetime.utcnow().isoformat())
    )
    db.execute('UPDATE trek SET available_slots = available_slots - 1 WHERE id = ? AND available_slots > 0', (trek_id,))
    db.commit()
    flash(f'Successfully booked "{trek["name"]}"!', 'success')
    return redirect(url_for('user_dashboard'))


@app.route('/user/bookings/<int:booking_id>/cancel', methods=['POST'])
@role_required('user')
def user_cancel_booking(booking_id):
    user = current_user()
    db = get_db()
    booking = db.execute('SELECT * FROM booking WHERE id = ?', (booking_id,)).fetchone()
    if booking is None:
        abort(404)
    if booking['user_id'] != user['id']:
        abort(403)

    if booking['status'] == 'Booked':
        db.execute("UPDATE booking SET status='Cancelled' WHERE id=?", (booking_id,))
        db.execute('UPDATE trek SET available_slots = available_slots + 1 WHERE id = ?', (booking['trek_id'],))
        db.commit()
        flash('Booking cancelled.', 'info')

    return redirect(url_for('user_dashboard'))


@app.route('/user/profile', methods=['GET', 'POST'])
@role_required('user')
def user_profile():
    user = current_user()
    db = get_db()
    if request.method == 'POST':
        db.execute('UPDATE user SET name=?, contact=? WHERE id=?',
                   (request.form['name'], request.form.get('contact', ''), user['id']))
        db.commit()
        flash('Profile updated.', 'success')
        return redirect(url_for('user_profile'))
    return render_template('user/profile.html')


# ---------------------------------------------------------------------------
# OPTIONAL JSON API (bonus feature)
# ---------------------------------------------------------------------------

@app.route('/api/treks')
def api_treks():
    db = get_db()
    treks = db.execute("SELECT * FROM trek WHERE status = 'Open'").fetchall()
    return {
        'treks': [
            {
                'id': t['id'], 'name': t['name'], 'location': t['location'],
                'difficulty': t['difficulty'], 'duration': t['duration'],
                'available_slots': t['available_slots'], 'status': t['status']
            } for t in treks
        ]
    }


# ---------------------------------------------------------------------------
# ERROR HANDLERS
# ---------------------------------------------------------------------------

@app.errorhandler(403)
def forbidden(e):
    return render_template('error.html', code=403, message="You don't have permission to access this page."), 403


@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', code=404, message='Page not found.'), 404


if __name__ == '__main__':
    import os
    import webbrowser
    from threading import Timer

    init_db()

    # Flask's debug reloader re-runs this file once as a watcher process
    # and once as the real server. WERKZEUG_RUN_MAIN is only set to 'true'
    # inside the real server process, so this guard stops the browser
    # from popping open twice.
    if os.environ.get('WERKZEUG_RUN_MAIN') == 'true' or not app.debug:
        Timer(1, lambda: webbrowser.open('http://127.0.0.1:5000')).start()

    app.run(debug=True)
