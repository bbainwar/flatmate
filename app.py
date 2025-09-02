import sqlite3
import os
from datetime import datetime, date
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from itsdangerous import URLSafeSerializer
import secrets

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

# Initialize serializer for signed cookies
serializer = URLSafeSerializer(app.secret_key)

# Database setup
DATABASE = 'flatmate_app.db'

def init_db():
    """Initialize the database with required tables"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    # Users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Flat table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS flat (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            invite_token TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Memberships table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS memberships (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            flat_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(flat_id, user_id),
            FOREIGN KEY (flat_id) REFERENCES flat (id),
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    # Chores table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS chores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            flat_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            due_date DATE,
            assignee_user_id INTEGER,
            is_done BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (flat_id) REFERENCES flat (id),
            FOREIGN KEY (assignee_user_id) REFERENCES users (id)
        )
    ''')
    
    # Expenses table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            flat_id INTEGER NOT NULL,
            payer_user_id INTEGER NOT NULL,
            amount_minor INTEGER NOT NULL,
            note TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (flat_id) REFERENCES flat (id),
            FOREIGN KEY (payer_user_id) REFERENCES users (id)
        )
    ''')
    
    # Expense shares table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS expense_shares (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            expense_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            amount_minor INTEGER NOT NULL,
            FOREIGN KEY (expense_id) REFERENCES expenses (id),
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    # Settlements table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS settlements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            flat_id INTEGER NOT NULL,
            from_user_id INTEGER NOT NULL,
            to_user_id INTEGER NOT NULL,
            amount_minor INTEGER NOT NULL,
            note TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (flat_id) REFERENCES flat (id),
            FOREIGN KEY (from_user_id) REFERENCES users (id),
            FOREIGN KEY (to_user_id) REFERENCES users (id)
        )
    ''')
    
    conn.commit()
    conn.close()

def get_db_connection():
    """Get database connection"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def seed_data():
    """Seed initial data for testing"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Check if data already exists
    cursor.execute('SELECT COUNT(*) FROM flat')
    if cursor.fetchone()[0] > 0:
        conn.close()
        return
    
    # Create a test flat
    invite_token = secrets.token_urlsafe(8)
    cursor.execute('INSERT INTO flat (name, invite_token) VALUES (?, ?)', 
                   ('Test Flat', invite_token))
    flat_id = cursor.lastrowid
    
    # Create test users
    users = [
        ('Alice', flat_id),
        ('Bob', flat_id),
        ('Charlie', flat_id)
    ]
    
    for name, f_id in users:
        cursor.execute('INSERT INTO users (name) VALUES (?)', (name,))
        user_id = cursor.lastrowid
        cursor.execute('INSERT INTO memberships (flat_id, user_id) VALUES (?, ?)', 
                       (f_id, user_id))
    
    # Create some sample chores
    sample_chores = [
        ('Take out trash', '2024-01-15', 1),
        ('Clean kitchen', '2024-01-16', 2),
        ('Buy groceries', '2024-01-17', 3)
    ]
    
    for title, due_date, assignee_id in sample_chores:
        cursor.execute('''
            INSERT INTO chores (flat_id, title, due_date, assignee_user_id) 
            VALUES (?, ?, ?, ?)
        ''', (flat_id, title, due_date, assignee_id))
    
    conn.commit()
    conn.close()
    
    print(f"Test flat created with invite token: {invite_token}")

# Helper functions
def require_auth(f):
    """Decorator to require authentication"""
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please join a flat first', 'error')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    decorated_function.__name__ = f.__name__
    return decorated_function

def get_user_balance(user_id, flat_id):
    """Calculate user's balance (positive = owed money, negative = owes money)"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get total amount user has paid
    cursor.execute('''
        SELECT COALESCE(SUM(amount_minor), 0) FROM expenses 
        WHERE flat_id = ? AND payer_user_id = ?
    ''', (flat_id, user_id))
    paid = cursor.fetchone()[0]
    
    # Get total amount user owes (from expense shares)
    cursor.execute('''
        SELECT COALESCE(SUM(es.amount_minor), 0) 
        FROM expense_shares es
        JOIN expenses e ON es.expense_id = e.id
        WHERE e.flat_id = ? AND es.user_id = ?
    ''', (flat_id, user_id))
    owed = cursor.fetchone()[0]
    
    # Get settlements (positive = received, negative = paid)
    cursor.execute('''
        SELECT COALESCE(SUM(CASE WHEN to_user_id = ? THEN amount_minor ELSE -amount_minor END), 0)
        FROM settlements WHERE flat_id = ? AND (from_user_id = ? OR to_user_id = ?)
    ''', (user_id, flat_id, user_id, user_id))
    settlements = cursor.fetchone()[0]
    
    conn.close()
    return paid - owed + settlements

# Routes
@app.route('/')
def index():
    """Home page - redirect to join or dashboard"""
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return render_template('join.html', token='')

@app.route('/join/')
def join_empty():
    """Handle /join/ without token - redirect to home"""
    return redirect(url_for('index'))

@app.route('/join/<token>', methods=['GET', 'POST'])
def join_flat(token):
    """Join a flat with invite token"""
    if request.method == 'GET':
        return render_template('join.html', token=token)
    
    name = request.form.get('name', '').strip()
    if not name:
        flash('Name is required', 'error')
        return render_template('join.html', token=token)
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Find flat by invite token
    cursor.execute('SELECT id, name FROM flat WHERE invite_token = ?', (token,))
    flat = cursor.fetchone()
    
    if not flat:
        flash('Invalid invite token', 'error')
        conn.close()
        return render_template('join.html', token=token)
    
    flat_id, flat_name = flat
    
    # Create user
    cursor.execute('INSERT INTO users (name) VALUES (?)', (name,))
    user_id = cursor.lastrowid
    
    # Add user to flat
    try:
        cursor.execute('INSERT INTO memberships (flat_id, user_id) VALUES (?, ?)', 
                       (flat_id, user_id))
        conn.commit()
        
        # Set session
        session['user_id'] = user_id
        session['user_name'] = name
        session['flat_id'] = flat_id
        session['flat_name'] = flat_name
        
        flash(f'Welcome to {flat_name}!', 'success')
        conn.close()
        return redirect(url_for('dashboard'))
        
    except sqlite3.IntegrityError:
        flash('You are already a member of this flat', 'error')
        conn.close()
        return render_template('join.html', token=token)

@app.route('/logout')
def logout():
    """Logout user"""
    session.clear()
    flash('Logged out successfully', 'success')
    return redirect(url_for('index'))

@app.route('/dashboard')
@require_auth
def dashboard():
    """Dashboard with overview"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get flat members
    cursor.execute('''
        SELECT u.id, u.name FROM users u
        JOIN memberships m ON u.id = m.user_id
        WHERE m.flat_id = ?
        ORDER BY u.name
    ''', (session['flat_id'],))
    members = cursor.fetchall()
    
    # Get recent chores (next 5)
    cursor.execute('''
        SELECT c.id, c.title, c.due_date, c.is_done, c.assignee_user_id, u.name as assignee_name
        FROM chores c
        LEFT JOIN users u ON c.assignee_user_id = u.id
        WHERE c.flat_id = ?
        ORDER BY c.due_date ASC, c.created_at DESC
        LIMIT 5
    ''', (session['flat_id'],))
    recent_chores = cursor.fetchall()
    
    # Get user balance
    balance = get_user_balance(session['user_id'], session['flat_id'])
    
    # Get recent expenses (last 5)
    cursor.execute('''
        SELECT e.id, e.amount_minor, e.note, e.created_at, u.name as payer_name
        FROM expenses e
        JOIN users u ON e.payer_user_id = u.id
        WHERE e.flat_id = ?
        ORDER BY e.created_at DESC
        LIMIT 5
    ''', (session['flat_id'],))
    recent_expenses = cursor.fetchall()
    
    conn.close()
    
    return render_template('dashboard.html', 
                         members=members, 
                         recent_chores=recent_chores, 
                         balance=balance,
                         recent_expenses=recent_expenses)

@app.route('/chores')
@require_auth
def chores():
    """Chores page"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get flat members
    cursor.execute('''
        SELECT u.id, u.name FROM users u
        JOIN memberships m ON u.id = m.user_id
        WHERE m.flat_id = ?
        ORDER BY u.name
    ''', (session['flat_id'],))
    members = cursor.fetchall()
    
    # Get all chores
    cursor.execute('''
        SELECT c.id, c.title, c.due_date, c.is_done, c.assignee_user_id, c.created_at, u.name as assignee_name
        FROM chores c
        LEFT JOIN users u ON c.assignee_user_id = u.id
        WHERE c.flat_id = ?
        ORDER BY c.due_date ASC, c.created_at DESC
    ''', (session['flat_id'],))
    chores = cursor.fetchall()
    
    conn.close()
    
    return render_template('chores.html', chores=chores, members=members)

@app.route('/chores', methods=['POST'])
@require_auth
def add_chore():
    """Add new chore"""
    title = request.form.get('title', '').strip()
    due_date = request.form.get('due_date') or None
    assignee_id = request.form.get('assignee') or None
    
    if not title:
        flash('Title is required', 'error')
        return redirect(url_for('chores'))
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        INSERT INTO chores (flat_id, title, due_date, assignee_user_id)
        VALUES (?, ?, ?, ?)
    ''', (session['flat_id'], title, due_date, assignee_id))
    
    conn.commit()
    conn.close()
    
    flash('Chore added successfully', 'success')
    return redirect(url_for('chores'))

@app.route('/chores/<int:chore_id>/toggle', methods=['POST'])
@require_auth
def toggle_chore(chore_id):
    """Toggle chore completion status"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get current status
    cursor.execute('SELECT is_done FROM chores WHERE id = ? AND flat_id = ?', 
                   (chore_id, session['flat_id']))
    chore = cursor.fetchone()
    
    if not chore:
        conn.close()
        return jsonify({'success': False, 'error': 'Chore not found'})
    
    # Toggle status
    new_status = not chore['is_done']
    cursor.execute('UPDATE chores SET is_done = ? WHERE id = ?', 
                   (new_status, chore_id))
    
    conn.commit()
    conn.close()
    
    return jsonify({'success': True, 'is_done': new_status})

@app.route('/chores/<int:chore_id>/update', methods=['POST'])
@require_auth
def update_chore(chore_id):
    """Update chore details"""
    data = request.get_json()
    title = data.get('title', '').strip()
    due_date = data.get('due_date') or None
    assignee_id = data.get('assignee') or None
    
    if not title:
        return jsonify({'success': False, 'error': 'Title is required'})
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        UPDATE chores 
        SET title = ?, due_date = ?, assignee_user_id = ?
        WHERE id = ? AND flat_id = ?
    ''', (title, due_date, assignee_id, chore_id, session['flat_id']))
    
    if cursor.rowcount == 0:
        conn.close()
        return jsonify({'success': False, 'error': 'Chore not found'})
    
    conn.commit()
    conn.close()
    
    return jsonify({'success': True})

@app.route('/expenses')
@require_auth
def expenses():
    """Expenses page"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get flat members
    cursor.execute('''
        SELECT u.id, u.name FROM users u
        JOIN memberships m ON u.id = m.user_id
        WHERE m.flat_id = ?
        ORDER BY u.name
    ''', (session['flat_id'],))
    members = cursor.fetchall()
    
    # Get recent expenses with participant count
    cursor.execute('''
        SELECT e.id, e.amount_minor, e.note, e.created_at, u.name as payer_name,
               (SELECT COUNT(*) FROM expense_shares es WHERE es.expense_id = e.id) as participant_count
        FROM expenses e
        JOIN users u ON e.payer_user_id = u.id
        WHERE e.flat_id = ?
        ORDER BY e.created_at DESC
        LIMIT 20
    ''', (session['flat_id'],))
    expenses = cursor.fetchall()
    
    # Get balances for all members
    balances = []
    for member in members:
        balance = get_user_balance(member['id'], session['flat_id'])
        balances.append({
            'user_id': member['id'],
            'name': member['name'],
            'balance': balance
        })
    
    conn.close()
    
    return render_template('expenses.html', expenses=expenses, members=members, balances=balances)

@app.route('/expenses', methods=['POST'])
@require_auth
def add_expense():
    """Add new expense"""
    try:
        amount = float(request.form.get('amount', 0))
        payer_id = int(request.form.get('payer'))
        note = request.form.get('note', '').strip()
        participants = request.form.getlist('participants')
        
        if amount <= 0:
            flash('Amount must be greater than 0', 'error')
            return redirect(url_for('expenses'))
        
        if not participants:
            flash('At least one participant is required', 'error')
            return redirect(url_for('expenses'))
        
        # Convert to minor units (cents)
        amount_minor = int(amount * 100)
        
        # Calculate split amount
        split_amount = amount_minor // len(participants)
        remainder = amount_minor % len(participants)
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Add expense
        cursor.execute('''
            INSERT INTO expenses (flat_id, payer_user_id, amount_minor, note)
            VALUES (?, ?, ?, ?)
        ''', (session['flat_id'], payer_id, amount_minor, note))
        
        expense_id = cursor.lastrowid
        
        # Add expense shares (distribute remainder to first participants)
        for i, participant_id in enumerate(participants):
            share_amount = split_amount
            if i < remainder:  # Distribute remainder cents to first participants
                share_amount += 1
            
            cursor.execute('''
                INSERT INTO expense_shares (expense_id, user_id, amount_minor)
                VALUES (?, ?, ?)
            ''', (expense_id, int(participant_id), share_amount))
        
        conn.commit()
        conn.close()
        
        flash('Expense added successfully', 'success')
        return redirect(url_for('expenses'))
        
    except (ValueError, TypeError):
        flash('Invalid amount or participant data', 'error')
        return redirect(url_for('expenses'))

@app.route('/settlements', methods=['POST'])
@require_auth
def add_settlement():
    """Add settlement record"""
    try:
        from_user_id = int(request.form.get('from_user'))
        to_user_id = int(request.form.get('to_user'))
        amount = float(request.form.get('amount', 0))
        note = request.form.get('note', '').strip()
        
        if amount <= 0:
            flash('Amount must be greater than 0', 'error')
            return redirect(url_for('expenses'))
        
        if from_user_id == to_user_id:
            flash('Cannot settle with yourself', 'error')
            return redirect(url_for('expenses'))
        
        # Convert to minor units
        amount_minor = int(amount * 100)
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO settlements (flat_id, from_user_id, to_user_id, amount_minor, note)
            VALUES (?, ?, ?, ?, ?)
        ''', (session['flat_id'], from_user_id, to_user_id, amount_minor, note))
        
        conn.commit()
        conn.close()
        
        flash('Settlement recorded successfully', 'success')
        return redirect(url_for('expenses'))
        
    except (ValueError, TypeError):
        flash('Invalid settlement data', 'error')
        return redirect(url_for('expenses'))

if __name__ == '__main__':
    init_db()
    seed_data()
    app.run(debug=True, port=5001)
