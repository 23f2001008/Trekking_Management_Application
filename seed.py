import sqlite3
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash

DATABASE = 'trekking.db'

def seed_database():
    conn = sqlite3.connect(DATABASE)
    cur = conn.cursor()
    cur.execute('PRAGMA foreign_keys = ON')

    print("🌱 Starting database seeding...")

    # Step 1: Ensure database tables exist by reading schema from app.py init_db logic
    from app import init_db
    init_db()

    # Common password for all seeded accounts: "password123"
    hashed_password = generate_password_hash('password123')
    now = datetime.utcnow().isoformat()

    # ---------------------------------------------------------------------------
    # 1. SEED 10 STAFF MEMBERS
    # ---------------------------------------------------------------------------
    staff_ids = []
    print("Seeding 10 Staff members...")
    staff_data = [
        ("Aarav Sharma", "aarav.staff@trekking.com", "9841000001"),
        ("Siddharth Thapa", "siddharth.staff@trekking.com", "9841000002"),
        ("Pooja Gurung", "pooja.staff@trekking.com", "9841000003"),
        ("Rohan Rai", "rohan.staff@trekking.com", "9841000004"),
        ("Bikash Shrestha", "bikash.staff@trekking.com", "9841000005"),
        ("Maya Lama", "maya.staff@trekking.com", "9841000006"),
        ("Kiran Tamang", "kiran.staff@trekking.com", "9841000007"),
        ("Suman Magar", "suman.staff@trekking.com", "9841000008"),
        ("Anjali Karki", "anjali.staff@trekking.com", "9841000009"),
        ("Dipesh Bhandari", "dipesh.staff@trekking.com", "9841000010"),
    ]

    for name, email, contact in staff_data:
        # Check if staff already exists to avoid duplicates
        cur.execute("SELECT id FROM user WHERE email = ?", (email,))
        row = cur.fetchone()
        if not row:
            cur.execute('''
                INSERT INTO user (name, email, password_hash, role, contact, is_approved, is_blacklisted, created_at)
                VALUES (?, ?, ?, 'staff', ?, 1, 0, ?)
            ''', (name, email, hashed_password, contact, now))
            staff_ids.append(cur.lastrowid)
        else:
            staff_ids.append(row[0])

    # ---------------------------------------------------------------------------
    # 2. SEED 20 REGULAR USERS (TREKKERS)
    # ---------------------------------------------------------------------------
    user_ids = []
    print("Seeding 20 Users...")
    first_names = ["Amit", "Neha", "Priya", "Rahul", "Sneha", "Vikram", "Kavya", "Suresh", "Ritu", "Deepak",
                   "Ananya", "Manish", "Pooja", "Rajesh", "Sunita", "Gaurav", "Anita", "Alok", "Divya", "Sanjay"]
    last_names = ["Verma", "Patel", "Singh", "Kumar", "Jha", "Joshi", "Sharma", "Yadav", "Gupta", "Rao"]

    for i in range(1, 21):
        name = f"{first_names[i-1]} {last_names[i % len(last_names)]}"
        email = f"user{i}@example.com"
        contact = f"98000000{i:02d}"

        cur.execute("SELECT id FROM user WHERE email = ?", (email,))
        row = cur.fetchone()
        if not row:
            cur.execute('''
                INSERT INTO user (name, email, password_hash, role, contact, is_approved, is_blacklisted, created_at)
                VALUES (?, ?, ?, 'user', ?, 1, 0, ?)
            ''', (name, email, hashed_password, contact, now))
            user_ids.append(cur.lastrowid)
        else:
            user_ids.append(row[0])

    # ---------------------------------------------------------------------------
    # 3. SEED 8 TREKS
    # ---------------------------------------------------------------------------
    print("Seeding 8 Treks...")
    treks_data = [
        ("Everest Base Camp Trek", "Solukhumbu", "Hard", 14, 15, 12, staff_ids[0], "Open", 10, 24, "Classic trek to the foot of Mt. Everest."),
        ("Annapurna Circuit", "Mustang/Manang", "Moderate", 12, 20, 15, staff_ids[1], "Open", 15, 27, "Scenic trail around the Annapurna massif."),
        ("Langtang Valley Trek", "Langtang", "Easy", 7, 10, 8, staff_ids[2], "Open", 5, 12, "Beautiful valley trek close to Kathmandu."),
        ("Manaslu Circuit Trek", "Gorkha", "Hard", 13, 12, 10, staff_ids[3], "Open", 20, 33, "Remote and culturally rich trekking trail."),
        ("Ghorepani Poon Hill", "Kaski", "Easy", 5, 25, 20, staff_ids[4], "Open", 7, 12, "Popular short trek with sunrise over Dhaulagiri."),
        ("Mardi Himal Trek", "Kaski", "Moderate", 6, 15, 15, staff_ids[5], "Approved", 12, 18, "Hidden gem in the Annapurna region."),
        ("Gokyo Lakes Trek", "Solukhumbu", "Hard", 12, 10, 10, staff_ids[6], "Pending", 25, 37, "Trek to pristine turquoise high-altitude lakes."),
        ("Upper Mustang Trek", "Mustang", "Moderate", 10, 8, 8, staff_ids[7], "Open", 30, 40, "Journey into the ancient forbidden kingdom."),
    ]

    trek_ids = []
    for name, location, diff, duration, total_slots, avail_slots, staff_id, status, start_offset, end_offset, desc in treks_data:
        start_date = (datetime.now() + timedelta(days=start_offset)).strftime("%Y-%m-%d")
        end_date = (datetime.now() + timedelta(days=end_offset)).strftime("%Y-%m-%d")

        cur.execute("SELECT id FROM trek WHERE name = ?", (name,))
        row = cur.fetchone()
        if not row:
            cur.execute('''
                INSERT INTO trek (name, location, difficulty, duration, total_slots, available_slots, assigned_staff_id, status, start_date, end_date, description)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (name, location, diff, duration, total_slots, avail_slots, staff_id, status, start_date, end_date, desc))
            trek_ids.append(cur.lastrowid)
        else:
            trek_ids.append(row[0])

    # ---------------------------------------------------------------------------
    # 4. SEED SAMPLE BOOKINGS
    # ---------------------------------------------------------------------------
    print("Seeding sample bookings...")
    if user_ids and trek_ids:
        sample_bookings = [
            (user_ids[0], trek_ids[0]),
            (user_ids[1], trek_ids[0]),
            (user_ids[2], trek_ids[0]),
            (user_ids[3], trek_ids[1]),
            (user_ids[4], trek_ids[1]),
            (user_ids[5], trek_ids[2]),
        ]

        for u_id, t_id in sample_bookings:
            cur.execute("SELECT id FROM booking WHERE user_id = ? AND trek_id = ?", (u_id, t_id))
            if not cur.fetchone():
                cur.execute('''
                    INSERT INTO booking (user_id, trek_id, booking_date, status)
                    VALUES (?, ?, ?, 'Booked')
                ''', (u_id, t_id, now))

    conn.commit()
    conn.close()

    print("\n✅ SEEDING COMPLETE!")
    print("--------------------------------------------------")
    print("🔑 Default Admin: email: admin@trekking.com | password: admin123")
    print("👤 All Staff Accounts password: password123")
    print("   Example Staff: aarav.staff@trekking.com")
    print("👥 All User Accounts password: password123")
    print("   Example User: user1@example.com")
    print("--------------------------------------------------")

if __name__ == "__main__":
    seed_database()