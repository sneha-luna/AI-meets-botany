import os
from flask import Flask, render_template, request, redirect, url_for, flash, session
from werkzeug.utils import secure_filename
from prediction_model.prediction import predict_disease
import sqlite3
from datetime import datetime

# Flask App Configuration
app = Flask(__name__)
app.config['SECRET_KEY'] = 'your_secret_key'
# Save uploads under static so they are directly served by Flask's static route
app.config['UPLOAD_FOLDER'] = 'static/uploads/'
ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}

# Basic User "Database" (for demonstration)
users = {}

# Make current user available in all templates
@app.context_processor
def inject_current_user():
    user_email = session.get('user_email')
    user_data = get_user_by_email(user_email)
    return {
        'current_user': user_data,
        'is_logged_in': bool(session.get('logged_in'))
    }

# Landing Page Route
@app.route('/')
def landing():
    return render_template('landing.html')
# --- SQLite storage for recent diagnoses ---
DB_PATH = os.path.join(os.path.dirname(__file__), 'diagnoses.db')

def init_db():
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS diagnoses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                filename TEXT NOT NULL,
                disease_name TEXT NOT NULL,
                accuracy REAL,
                timestamp TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                email TEXT PRIMARY KEY,
                fullname TEXT NOT NULL,
                password TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS login_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                ip_address TEXT,
                FOREIGN KEY (email) REFERENCES users(email)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS community_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_email TEXT NOT NULL,
                user_name TEXT NOT NULL,
                image_filename TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                timestamp TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS community_comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id INTEGER NOT NULL,
                user_email TEXT NOT NULL,
                user_name TEXT NOT NULL,
                comment_text TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                FOREIGN KEY (post_id) REFERENCES community_posts (id)
            )
            """
        )
        conn.commit()
    finally:
        conn.close()

def add_diagnosis(email: str, filename: str, disease_name: str, accuracy: float, ts_iso: str) -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            "INSERT INTO diagnoses (email, filename, disease_name, accuracy, timestamp) VALUES (?, ?, ?, ?, ?)",
            (email, filename, disease_name, accuracy, ts_iso)
        )
        conn.commit()
    finally:
        conn.close()

def get_recent_diagnoses(email: str, limit: int = 10):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(
            "SELECT email, filename, disease_name, accuracy, timestamp FROM diagnoses WHERE email = ? ORDER BY timestamp DESC LIMIT ?",
            (email, limit)
        )
        rows = cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()

# Community database functions
def add_community_post(user_email: str, user_name: str, image_filename: str, title: str, description: str, ts_iso: str) -> int:
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.execute(
            "INSERT INTO community_posts (user_email, user_name, image_filename, title, description, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
            (user_email, user_name, image_filename, title, description, ts_iso)
        )
        post_id = cur.lastrowid
        conn.commit()
        return post_id
    finally:
        conn.close()

def get_community_posts(limit: int = 20):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(
            "SELECT * FROM community_posts ORDER BY timestamp DESC LIMIT ?",
            (limit,)
        )
        rows = cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()

def add_community_comment(post_id: int, user_email: str, user_name: str, comment_text: str, ts_iso: str) -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            "INSERT INTO community_comments (post_id, user_email, user_name, comment_text, timestamp) VALUES (?, ?, ?, ?, ?)",
            (post_id, user_email, user_name, comment_text, ts_iso)
        )
        conn.commit()
    finally:
        conn.close()

def get_community_comments(post_id: int):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(
            "SELECT * FROM community_comments WHERE post_id = ? ORDER BY timestamp ASC",
            (post_id,)
        )
        rows = cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()

# Users & Auth (DB-backed)

def get_user_by_email(email: str):
    if not email:
        return None
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute("SELECT email, fullname, password FROM users WHERE email = ?", (email,))
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_user(fullname: str, email: str, password: str) -> bool:
    conn = sqlite3.connect(DB_PATH)
    try:
        exists = conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone()
        if exists:
            return False
        conn.execute(
            "INSERT INTO users (email, fullname, password) VALUES (?, ?, ?)",
            (email, fullname, password)
        )
        conn.commit()
        return True
    finally:
        conn.close()


def validate_user_password(email: str, password: str) -> bool:
    user = get_user_by_email(email)
    return bool(user and user.get('password') == password)


def record_login_event(email: str, ip_address: str | None) -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            "INSERT INTO login_events (email, timestamp, ip_address) VALUES (?, ?, ?)",
            (email, datetime.utcnow().isoformat(), ip_address)
        )
        conn.commit()
    finally:
        conn.close()

# Login Route
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        if validate_user_password(email, password):
            session['logged_in'] = True
            session['user_email'] = email
            record_login_event(email, request.remote_addr)
            return redirect(url_for('home'))
        else:
            flash('Invalid credentials. Please try again.')
    return render_template('login.html')

# Signup Route
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        fullname = request.form['fullname']
        email = request.form['email']
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        if password != confirm_password:
            flash('Passwords do not match.')
        elif get_user_by_email(email):
            flash('Email already registered.')
        else:
            if create_user(fullname=fullname, email=email, password=password):
                flash('Registration successful! Please log in.')
                return redirect(url_for('login'))
            else:
                flash('Email already registered.')
    return render_template('signup.html')

# Home Page Route
@app.route('/home')
def home():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    user_data = get_user_by_email(session.get('user_email')) or {}
    # Load recent diagnoses from SQLite for the current user
    email = session.get('user_email')
    recent_diagnoses = get_recent_diagnoses(email, limit=10)
    return render_template('home.html', prediction=None, uploaded_filename=None, user=user_data, recent_diagnoses=recent_diagnoses)

# Plant Diseases Page
@app.route('/plant_diseases')
def plant_diseases():
    # simple in-memory catalog used by list and detail pages
    diseases_catalog = {
        'leaf-scorch': {
            'name': 'Leaf Scorch',
            'image': 'images/plant_image.jpg',
            'symptoms': [
                'Brown, crispy edges on leaves',
                'Leaf curling and yellowing',
                'Worse during hot, dry, or windy weather'
            ],
            'treatments': [
                'Increase and regularize deep watering',
                'Apply mulch to retain soil moisture',
                'Provide partial shade during peak heat'
            ],
            'prevention': [
                'Avoid overhead watering at midday',
                'Improve soil with organic matter for water retention',
                'Shelter plants from strong hot winds'
            ]
        },
        'root-rot': {
            'name': 'Root Rot',
            'image': 'images/plant_image.jpg',
            'symptoms': [
                'Wilting despite wet soil',
                'Brown, mushy roots with foul odor',
                'Stunted growth and yellowing leaves'
            ],
            'treatments': [
                'Improve drainage; repot with fresh, well-draining mix',
                'Prune affected roots and sterilize tools',
                'Reduce watering frequency'
            ],
            'prevention': [
                'Use pots/soils with excellent drainage',
                'Water only when the topsoil is dry',
                'Avoid waterlogging and saucer pooling'
            ]
        },
        'bacterial-blight': {
            'name': 'Bacterial Blight',
            'image': 'images/plant_image.jpg',
            'symptoms': [
                'Water-soaked lesions turning brown/black',
                'Leaf drop and dieback of shoots',
                'Dark streaks on stems'
            ],
            'treatments': [
                'Remove and destroy infected material',
                'Improve air circulation; avoid wetting foliage',
                'Apply copper-based bactericide as labeled'
            ],
            'prevention': [
                'Disinfect tools regularly',
                'Space plants properly to reduce humidity',
                'Avoid working plants when wet'
            ]
        },
        'healthy': {
            'name': 'Healthy',
            'image': 'images/plant_image.jpg',
            'symptoms': [
                'Vibrant green foliage with no lesions',
                'Consistent new growth and bud formation'
            ],
            'treatments': [
                'Maintain balanced watering and nutrition',
                'Periodic inspection to catch early issues'
            ],
            'prevention': [
                'Follow good hygiene and pruning practices',
                'Fertilize appropriately for hibiscus'
            ]
        }
    }
    return render_template('disease_list.html', diseases=diseases_catalog)


# Disease Detail Page
@app.route('/plant_diseases/<slug>')
def disease_detail(slug: str):
    # Access the same in-memory catalog; if missing, redirect to list
    # (In a larger app, move this to a separate module/storage)
    diseases_catalog = {
        'leaf-scorch': 'Leaf Scorch',
        'root-rot': 'Root Rot',
        'bacterial-blight': 'Bacterial Blight',
        'healthy': 'Healthy'
    }
    # For simplicity, reuse the list builder to get full data
    with app.test_request_context():
        pass
    # Build full data inline (duplication avoided by function in real app)
    full = {
        'leaf-scorch': {
            'name': 'Leaf Scorch',
            'image': 'images/plant_image.jpg',
            'symptoms': ['Brown, crispy edges on leaves', 'Leaf curling and yellowing', 'Worse during hot, dry, or windy weather'],
            'treatments': ['Increase and regularize deep watering', 'Apply mulch to retain soil moisture', 'Provide partial shade during peak heat'],
            'prevention': ['Avoid overhead watering at midday', 'Improve soil with organic matter for water retention', 'Shelter plants from strong hot winds']
        },
        'root-rot': {
            'name': 'Root Rot',
            'image': 'images/plant_image.jpg',
            'symptoms': ['Wilting despite wet soil', 'Brown, mushy roots with foul odor', 'Stunted growth and yellowing leaves'],
            'treatments': ['Improve drainage; repot with fresh, well-draining mix', 'Prune affected roots and sterilize tools', 'Reduce watering frequency'],
            'prevention': ['Use pots/soils with excellent drainage', 'Water only when the topsoil is dry', 'Avoid waterlogging and saucer pooling']
        },
        'bacterial-blight': {
            'name': 'Bacterial Blight',
            'image': 'images/plant_image.jpg',
            'symptoms': ['Water-soaked lesions turning brown/black', 'Leaf drop and dieback of shoots', 'Dark streaks on stems'],
            'treatments': ['Remove and destroy infected material', 'Improve air circulation; avoid wetting foliage', 'Apply copper-based bactericide as labeled'],
            'prevention': ['Disinfect tools regularly', 'Space plants properly to reduce humidity', 'Avoid working plants when wet']
        },
        'healthy': {
            'name': 'Healthy',
            'image': 'images/plant_image.jpg',
            'symptoms': ['Vibrant green foliage with no lesions', 'Consistent new growth and bud formation'],
            'treatments': ['Maintain balanced watering and nutrition', 'Periodic inspection to catch early issues'],
            'prevention': ['Follow good hygiene and pruning practices', 'Fertilize appropriately for hibiscus']
        }
    }
    disease = full.get(slug)
    if not disease:
        return redirect(url_for('plant_diseases'))
    return render_template('disease_detail.html', disease=disease)

# Profile Page Route
@app.route('/profile')
def profile():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    user_email = session.get('user_email')
    # Fetch from DB with safe defaults
    user_data = get_user_by_email(user_email) or {
        'fullname': 'John Doe',
        'email': user_email or 'user@example.com'
    }
    return render_template('profile.html', user=user_data)

# Signout Route
@app.route('/signout')
def signout():
    session.clear()
    return redirect(url_for('landing'))

# Help & Support Route
@app.route('/help')
def help_support():
    return render_template('help.html')

# Community Routes
@app.route('/community')
def community():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    posts = get_community_posts()
    # Load comments for each post
    for post in posts:
        post['comments'] = get_community_comments(post['id'])
    return render_template('community.html', posts=posts)

@app.route('/community/upload', methods=['POST'])
def community_upload():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    
    if 'image' not in request.files:
        flash('No image file provided.')
        return redirect(url_for('community'))
    
    file = request.files['image']
    title = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip()
    
    if file.filename == '':
        flash('No image selected.')
        return redirect(url_for('community'))
    
    if not title:
        flash('Title is required.')
        return redirect(url_for('community'))
    
    if file and title:
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        
        if not os.path.exists(app.config['UPLOAD_FOLDER']):
            os.makedirs(app.config['UPLOAD_FOLDER'])
        
        file.save(filepath)
        
        user_email = session.get('user_email')
        user_data = get_user_by_email(user_email) or {}
        user_name = (user_data.get('fullname') if isinstance(user_data, dict) else None) or 'Anonymous'
        
        # Add post to database
        add_community_post(
            user_email=user_email,
            user_name=user_name,
            image_filename=filename,
            title=title,
            description=description,
            ts_iso=datetime.utcnow().isoformat()
        )
        
        flash('Your post has been shared with the community!')
        return redirect(url_for('community'))

@app.route('/community/comment', methods=['POST'])
def community_comment():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    
    post_id = request.form.get('post_id')
    comment_text = request.form.get('comment_text', '').strip()
    
    if not post_id or not comment_text:
        flash('Comment text is required.')
        return redirect(url_for('community'))
    
    user_email = session.get('user_email')
    user_data = get_user_by_email(user_email) or {}
    user_name = (user_data.get('fullname') if isinstance(user_data, dict) else None) or 'Anonymous'
    
    # Add comment to database
    add_community_comment(
        post_id=int(post_id),
        user_email=user_email,
        user_name=user_name,
        comment_text=comment_text,
        ts_iso=datetime.utcnow().isoformat()
    )
    
    flash('Your comment has been added!')
    return redirect(url_for('community'))

# Prediction Route
@app.route('/predict', methods=['POST'])
def predict():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    if 'image' not in request.files:
        flash('No file part in the request.')
        return redirect(url_for('home'))

    file = request.files['image']
    if file.filename == '':
        flash('No image selected.')
        return redirect(url_for('home'))

    if file:
        # Validate file extension
        _, ext = os.path.splitext(file.filename.lower())
        if ext not in ALLOWED_EXTENSIONS:
            flash('Unsupported file type. Please upload JPG, JPEG, PNG, or WEBP images.')
            return redirect(url_for('home'))
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        
        if not os.path.exists(app.config['UPLOAD_FOLDER']):
            os.makedirs(app.config['UPLOAD_FOLDER'])
        
        file.save(filepath)
        
        # use the single default model
        prediction_result = predict_disease(filepath)
        user_email = session.get('user_email')
        user_data = get_user_by_email(user_email) or {}

        # Persist diagnosis to SQLite (robust against non-numeric accuracy)
        try:
            accuracy_value = float(prediction_result.get('accuracy') or 0)
        except Exception:
            accuracy_value = 0.0
        add_diagnosis(
            email=user_email,
            filename=filename,
            disease_name=prediction_result.get('disease_name'),
            accuracy=accuracy_value,
            ts_iso=datetime.utcnow().isoformat()
        )

        # Save details in session for separate result page
        session['last_prediction'] = prediction_result
        session['last_uploaded_filename'] = filename
        return redirect(url_for('result'))


# Separate Result Page
@app.route('/result')
def result():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    prediction_result = session.get('last_prediction')
    filename = session.get('last_uploaded_filename')
    # Fallback to home if nothing in session
    if not prediction_result or not filename:
        return redirect(url_for('home'))
    user_data = get_user_by_email(session.get('user_email')) or {}
    return render_template('result.html', prediction=prediction_result, uploaded_filename=filename, user=user_data)

if __name__ == '__main__':
    if not os.path.exists(app.config['UPLOAD_FOLDER']):
        os.makedirs(app.config['UPLOAD_FOLDER'])
    init_db()
    app.run(debug=True)
