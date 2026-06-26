"""
Initialize the SQLite database schema and seed sample data.
Run this once before starting the Flask app.
"""
import os
import sqlite3
from werkzeug.security import generate_password_hash

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database.db")


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Users table (customers & workers)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('customer', 'worker', 'admin')),
            avatar_initial TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Workers table (extended profile for worker-role users)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS workers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            experience_years INTEGER NOT NULL,
            rating REAL NOT NULL DEFAULT 4.5,
            total_reviews INTEGER NOT NULL DEFAULT 0,
            location TEXT NOT NULL,
            phone TEXT NOT NULL,
            available INTEGER DEFAULT 1,
            jobs_completed INTEGER DEFAULT 0,
            total_earnings REAL DEFAULT 0,
            bio TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # Bookings table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER,
            issue_description TEXT NOT NULL,
            predicted_category TEXT NOT NULL,
            severity TEXT NOT NULL,
            estimated_cost REAL NOT NULL,
            worker_id INTEGER NOT NULL,
            worker_name TEXT NOT NULL,
            status TEXT DEFAULT 'Requested',
            payment_status TEXT DEFAULT 'Pending',
            scheduled_date TEXT,
            scheduled_time TEXT,
            customer_address TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            completed_at TIMESTAMP,
            FOREIGN KEY (worker_id) REFERENCES workers(id),
            FOREIGN KEY (customer_id) REFERENCES users(id)
        )
    """)

    # Predictions table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            issue_text TEXT NOT NULL,
            category TEXT NOT NULL,
            severity TEXT NOT NULL,
            estimated_cost REAL NOT NULL,
            confidence REAL NOT NULL,
            image_path TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # Reviews table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id INTEGER NOT NULL,
            customer_id INTEGER NOT NULL,
            worker_id INTEGER NOT NULL,
            rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
            comment TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (booking_id) REFERENCES bookings(id),
            FOREIGN KEY (customer_id) REFERENCES users(id),
            FOREIGN KEY (worker_id) REFERENCES workers(id)
        )
    """)

    # Notifications table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            type TEXT DEFAULT 'info',
            is_read INTEGER DEFAULT 0,
            link TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # Favorites table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            worker_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES users(id),
            FOREIGN KEY (worker_id) REFERENCES workers(id),
            UNIQUE(customer_id, worker_id)
        )
    """)

    # ---------------------------------------------------------------
    # Seed admin user
    # ---------------------------------------------------------------
    cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
    if cursor.fetchone()[0] == 0:
        cursor.execute(
            "INSERT INTO users (name, email, phone, password_hash, role, avatar_initial) VALUES (?,?,?,?,?,?)",
            ("Admin", "admin@smarthomeai.com", "+91-00000-00000",
             generate_password_hash("admin123"), "admin", "A"),
        )

    # ---------------------------------------------------------------
    # Seed sample customers
    # ---------------------------------------------------------------
    cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'customer'")
    if cursor.fetchone()[0] == 0:
        customers = [
            ("Priya Sharma", "priya@example.com", "+91-99001-10001", "customer123", "P"),
            ("Ankit Verma", "ankit@example.com", "+91-99001-10002", "customer123", "A"),
            ("Neha Gupta", "neha@example.com", "+91-99001-10003", "customer123", "N"),
        ]
        for name, email, phone, pwd, initial in customers:
            cursor.execute(
                "INSERT INTO users (name, email, phone, password_hash, role, avatar_initial) VALUES (?,?,?,?,?,?)",
                (name, email, phone, generate_password_hash(pwd), "customer", initial),
            )

    # ---------------------------------------------------------------
    # Seed workers (linked to user accounts)
    # ---------------------------------------------------------------
    cursor.execute("SELECT COUNT(*) FROM workers")
    count = cursor.fetchone()[0]

    if count == 0:
        workers_data = [
            ("Rajesh Kumar", "Plumbing", 12, 4.8, "Sector 14, Noida", "+91-98001-11111",
             "rajesh@worker.com", "Expert plumber with 12 years of experience in residential and commercial plumbing."),
            ("Amit Singh", "Plumbing", 8, 4.5, "Lajpat Nagar, Delhi", "+91-98001-22222",
             "amit@worker.com", "Specializing in pipe repairs, drain cleaning, and water heater installation."),
            ("Suresh Patel", "Plumbing", 15, 4.9, "Andheri West, Mumbai", "+91-98001-33333",
             "suresh@worker.com", "Master plumber with expertise in complex plumbing systems and renovations."),
            ("Mohit Yadav", "Plumbing", 5, 4.2, "Kondapur, Hyderabad", "+91-98001-44444",
             "mohit@worker.com", "Quick and reliable plumbing services for all home needs."),
            ("Vikram Sharma", "Electrical", 10, 4.7, "Koramangala, Bangalore", "+91-98002-11111",
             "vikram@worker.com", "Licensed electrician specializing in wiring, panel upgrades, and smart home installations."),
            ("Deepak Mehta", "Electrical", 7, 4.4, "Salt Lake, Kolkata", "+91-98002-22222",
             "deepak@worker.com", "Electrical repair and maintenance specialist for homes and offices."),
            ("Arun Nair", "Electrical", 14, 4.9, "Powai, Mumbai", "+91-98002-33333",
             "arun@worker.com", "Senior electrician with expertise in industrial and residential electrical systems."),
            ("Kiran Reddy", "Electrical", 6, 4.3, "Banjara Hills, Hyderabad", "+91-98002-44444",
             "kiran@worker.com", "Reliable electrical services including safety inspections and repairs."),
            ("Ramesh Gupta", "Civil", 18, 4.8, "Dwarka, Delhi", "+91-98003-11111",
             "ramesh@worker.com", "Experienced civil contractor for structural repairs, waterproofing, and renovations."),
            ("Sunil Tiwari", "Civil", 11, 4.6, "Thane, Mumbai", "+91-98003-22222",
             "sunil@worker.com", "Specializing in wall repairs, painting, and damp-proofing solutions."),
            ("Pradeep Joshi", "Civil", 9, 4.3, "Whitefield, Bangalore", "+91-98003-33333",
             "pradeep@worker.com", "Civil works specialist for foundation, roofing, and tiling projects."),
            ("Manoj Verma", "Appliance", 8, 4.6, "Rohini, Delhi", "+91-98004-11111",
             "manoj@worker.com", "Expert in repairing refrigerators, ACs, washing machines, and other home appliances."),
            ("Santosh Mishra", "Appliance", 12, 4.8, "JP Nagar, Bangalore", "+91-98004-22222",
             "santosh@worker.com", "Certified appliance technician with brand-authorized service expertise."),
            ("Ravi Pillai", "Appliance", 6, 4.2, "Kochi, Kerala", "+91-98004-33333",
             "ravi@worker.com", "Fast and affordable appliance repair services with warranty."),
            ("Harish Karpe", "Carpentry", 13, 4.7, "Pune, Maharashtra", "+91-98005-11111",
             "harish@worker.com", "Master carpenter specializing in custom furniture, doors, and kitchen cabinets."),
            ("Dinesh Rawat", "Carpentry", 9, 4.5, "Greater Noida, UP", "+91-98005-22222",
             "dinesh@worker.com", "Skilled woodworker for furniture repair, shelving, and interior woodwork."),
            ("Naveen Kumar", "Carpentry", 16, 4.9, "OMR, Chennai", "+91-98005-33333",
             "naveen@worker.com", "Award-winning carpenter with 16 years of expertise in fine woodworking."),
        ]

        for name, category, exp, rating, location, phone, email, bio in workers_data:
            # Create user account for the worker
            cursor.execute(
                "INSERT INTO users (name, email, phone, password_hash, role, avatar_initial) VALUES (?,?,?,?,?,?)",
                (name, email, phone, generate_password_hash("worker123"), "worker", name[0]),
            )
            user_id = cursor.lastrowid

            cursor.execute(
                """INSERT INTO workers (user_id, name, category, experience_years, rating, location, phone, bio)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (user_id, name, category, exp, rating, location, phone, bio),
            )

    conn.commit()
    conn.close()
    print("[OK] Database initialized successfully.")


if __name__ == "__main__":
    init_db()