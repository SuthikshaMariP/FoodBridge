from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)

app.secret_key = "change_this_to_a_private_random_secret"

DATABASE = "database.db"


# ==========================================
# DATABASE CONNECTION
# ==========================================

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


# ==========================================
# CREATE DATABASE
# ==========================================

def create_database():

    conn = get_db_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS food (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            donor_id INTEGER NOT NULL,
            donor_name TEXT NOT NULL,
            food_name TEXT NOT NULL,
            quantity TEXT NOT NULL,
            category TEXT NOT NULL,
            prepared_at TEXT NOT NULL,
            pickup_deadline TEXT NOT NULL,
            location TEXT NOT NULL,
            notes TEXT,
            status TEXT DEFAULT 'Available',
            claimed_by INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (donor_id) REFERENCES users(id),
            FOREIGN KEY (claimed_by) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()


# ==========================================
# LOGIN REQUIRED DECORATOR
# ==========================================

def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if 'user_id' not in session:
            flash("Please login first.")
            return redirect(url_for('login'))

        return function(*args, **kwargs)

    return wrapper


# ==========================================
# HOME PAGE
# ==========================================

@app.route('/')
def home():

    return render_template('index.html')


# ==========================================
# REGISTER
# ==========================================

@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':

        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        role = request.form.get('role', '')

        if not name or not email or not password or not role:

            flash("Please fill all fields.")
            return redirect(url_for('register'))

        if role not in ['donor', 'ngo']:

            flash("Invalid account type.")
            return redirect(url_for('register'))

        if len(password) < 8:

            flash("Password must contain at least 8 characters.")
            return redirect(url_for('register'))

        hashed_password = generate_password_hash(password)

        conn = get_db_connection()

        try:

            conn.execute("""
                INSERT INTO users (name, email, password, role)
                VALUES (?, ?, ?, ?)
            """, (name, email, hashed_password, role))

            conn.commit()

            flash("Registration successful! Please login.")
            return redirect(url_for('login'))

        except sqlite3.IntegrityError:

            flash("Email already registered.")

        finally:

            conn.close()

    return render_template('register.html')


# ==========================================
# LOGIN
# ==========================================

@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        conn = get_db_connection()

        user = conn.execute("""
            SELECT * FROM users WHERE email = ?
        """, (email,)).fetchone()

        conn.close()

        if user and check_password_hash(user['password'], password):

            session.clear()

            session['user_id'] = user['id']
            session['name'] = user['name']
            session['role'] = user['role']

            return redirect(url_for('dashboard'))

        flash("Invalid email or password.")

    return render_template('login.html')


# ==========================================
# DASHBOARD
# ==========================================

@app.route('/dashboard')
@login_required
def dashboard():

    conn = get_db_connection()

    if session['role'] == 'donor':

        donations = conn.execute("""
            SELECT * FROM food
            WHERE donor_id = ?
            ORDER BY id DESC
        """, (session['user_id'],)).fetchall()

        total = len(donations)

        available = sum(1 for f in donations if f['status'] == 'Available')

        claimed = sum(1 for f in donations if f['status'] == 'Claimed')

    else:

        donations = conn.execute("""
            SELECT food.*, users.name AS donor_name
            FROM food
            JOIN users ON food.donor_id = users.id
            WHERE food.claimed_by = ?
            ORDER BY food.id DESC
        """, (session['user_id'],)).fetchall()

        total = len(donations)
        available = 0
        claimed = total

    conn.close()

    return render_template(
        'dashboard.html',
        donations=donations,
        total=total,
        available=available,
        claimed=claimed
    )


# ==========================================
# DONATE FOOD
# ==========================================

@app.route('/donate', methods=['GET', 'POST'])
@login_required
def donate():

    if session['role'] != 'donor':

        flash("Only food donors can donate food.")
        return redirect(url_for('dashboard'))

    if request.method == 'POST':

        food_name = request.form.get('food_name', '').strip()
        quantity = request.form.get('quantity', '').strip()
        category = request.form.get('category', '')
        prepared_at = request.form.get('prepared_at', '')
        pickup_deadline = request.form.get('pickup_deadline', '')
        location = request.form.get('location', '').strip()
        notes = request.form.get('notes', '').strip()

        if not all([
            food_name,
            quantity,
            category,
            prepared_at,
            pickup_deadline,
            location
        ]):

            flash("Please complete all required fields.")
            return redirect(url_for('donate'))

        conn = get_db_connection()

        conn.execute("""
            INSERT INTO food (
                donor_id,
                donor_name,
                food_name,
                quantity,
                category,
                prepared_at,
                pickup_deadline,
                location,
                notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            session['user_id'],
            session['name'],
            food_name,
            quantity,
            category,
            prepared_at,
            pickup_deadline,
            location,
            notes
        ))

        conn.commit()
        conn.close()

        flash("Your food donation has been published successfully!")

        return redirect(url_for('dashboard'))

    return render_template('donate.html')


# ==========================================
# AVAILABLE FOOD
# ==========================================

@app.route('/available-food')
@login_required
def available_food():

    conn = get_db_connection()

    foods = conn.execute("""
        SELECT * FROM food
        WHERE status = 'Available'
        ORDER BY id DESC
    """).fetchall()

    conn.close()

    return render_template(
        'available_food.html',
        foods=foods
    )


# ==========================================
# CLAIM FOOD
# ==========================================

@app.route('/claim/<int:food_id>', methods=['POST'])
@login_required
def claim_food(food_id):

    if session['role'] != 'ngo':

        flash("Only NGOs can claim food.")
        return redirect(url_for('dashboard'))

    conn = get_db_connection()

    result = conn.execute("""
        UPDATE food
        SET status = 'Claimed',
            claimed_by = ?
        WHERE id = ?
        AND status = 'Available'
    """, (session['user_id'], food_id))

    conn.commit()

    if result.rowcount == 1:

        flash("Food successfully claimed!")

    else:

        flash("This food is no longer available.")

    conn.close()

    return redirect(url_for('available_food'))


# ==========================================
# LOGOUT
# ==========================================

@app.route('/logout')
def logout():

    session.clear()

    flash("You have logged out successfully.")

    return redirect(url_for('home'))


# ==========================================
# RUN APPLICATION
# ==========================================

if __name__ == '__main__':

    create_database()

    app.run(debug=True)