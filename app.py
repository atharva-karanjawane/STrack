from flask import Flask, render_template, redirect, url_for, request, flash, session, jsonify
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
import requests
import os
from functools import wraps

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "your-secret-key-change-in-production")

# Flask-Login setup
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# FastAPI backend URL
FASTAPI_URL = os.getenv("FASTAPI_URL", "http://localhost:8000")

# User class for Flask-Login
class User(UserMixin):
    def __init__(self, user_id, email, name, role, branch=None, current_semester=None):
        self.id = user_id
        self.email = email
        self.name = name
        self.role = role
        self.branch = branch
        self.current_semester = current_semester

@login_manager.user_loader
def load_user(user_id):
    if 'user_data' in session:
        user_data = session['user_data']
        return User(
            user_data['user_id'],
            user_data['email'],
            user_data['name'],
            user_data['role'],
            user_data.get('branch'),
            user_data.get('current_semester')
        )
    return None

# Role-based access decorator
def role_required(role):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('login'))
            if current_user.role != role:
                flash('Access denied', 'error')
                return redirect(url_for('index'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# Routes
@app.route('/')
def index():
    if current_user.is_authenticated:
        if current_user.role == 'student':
            return redirect(url_for('student_dashboard'))
        elif current_user.role == 'faculty':
            return redirect(url_for('faculty_dashboard'))
        elif current_user.role == 'admin':
            return redirect(url_for('admin_dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        # Call FastAPI login endpoint
        response = requests.post(
            f"{FASTAPI_URL}/api/auth/login",
            json={"email": email, "password": password}
        )
        
        if response.status_code == 200:
            user_data = response.json()
            session['user_data'] = user_data
            
            user = User(
                user_data['user_id'],
                user_data['email'],
                user_data['name'],
                user_data['role'],
                user_data.get('branch'),
                user_data.get('current_semester')
            )
            login_user(user)
            flash('Login successful!', 'success')
            return redirect(url_for('index'))
        else:
            flash('Invalid credentials', 'error')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        data = {
            "email": request.form.get('email'),
            "password": request.form.get('password'),
            "name": request.form.get('name'),
            "role": request.form.get('role'),
            "branch": request.form.get('branch'),
            "current_semester": int(request.form.get('current_semester', 1))
        }
        
        response = requests.post(f"{FASTAPI_URL}/api/auth/register", json=data)
        
        if response.status_code == 201:
            flash('Registration successful! Please login.', 'success')
            return redirect(url_for('login'))
        else:
            flash('Registration failed', 'error')
    
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    session.clear()
    flash('Logged out successfully', 'success')
    return redirect(url_for('login'))

# Student routes
@app.route('/student/dashboard')
@login_required
@role_required('student')
def student_dashboard():
    # Get assigned skills
    response = requests.get(f"{FASTAPI_URL}/api/student/skills/assigned?student_id={current_user.id}")
    assignments = response.json() if response.status_code == 200 else {"assignments": []}
    
    # Get submissions
    submissions_response = requests.get(f"{FASTAPI_URL}/api/student/submissions?student_id={current_user.id}")
    submissions = submissions_response.json() if submissions_response.status_code == 200 else {"submissions": []}
    
    return render_template(
        'student_dashboard.html',
        user=current_user,
        assignments=assignments['assignments'],
        submissions=submissions['submissions']
    )

@app.route('/student/skills/select', methods=['GET', 'POST'])
@login_required
@role_required('student')
def select_skills():
    if request.method == 'POST':
        skill_id = request.form.get('skill_id')
        deadline = request.form.get('deadline')
        
        response = requests.post(
            f"{FASTAPI_URL}/api/student/skills/assign?student_id={current_user.id}",
            json={"skill_id": int(skill_id), "deadline": deadline}
        )
        
        if response.status_code == 200:
            flash('Skill assigned successfully!', 'success')
            return redirect(url_for('student_dashboard'))
        else:
            flash(response.json().get('detail', 'Error assigning skill'), 'error')
    
    # Get available skills
    response = requests.get(f"{FASTAPI_URL}/api/student/skills/available?student_id={current_user.id}")
    
    if response.status_code == 200:
        data = response.json()
        
        # Calculate max deadline (1 month after semester end)
        from datetime import datetime, timedelta
        semester_end = datetime.fromisoformat(data['semester']['end_date'])
        max_deadline = semester_end + timedelta(days=30)
        data['max_deadline'] = max_deadline.strftime('%Y-%m-%d')
        
        return render_template('select_skills.html', user=current_user, data=data)
    else:
        flash(response.json().get('detail', 'Cannot access skills'), 'error')
        return redirect(url_for('student_dashboard'))


@app.route('/student/skills/submit/<int:assignment_id>', methods=['GET', 'POST'])
@login_required
@role_required('student')
def submit_skill(assignment_id):
    if request.method == 'POST':
        data = {
            "student_skill_id": assignment_id,
            "summary": request.form.get('summary'),
            "certificate_url": request.form.get('certificate_url'),
            "project_url": request.form.get('project_url')
        }
        
        response = requests.post(f"{FASTAPI_URL}/api/student/skills/submit", json=data)
        
        if response.status_code == 200:
            flash('Submission successful! Awaiting faculty approval.', 'success')
            return redirect(url_for('student_dashboard'))
        else:
            flash('Submission failed', 'error')
    
    return render_template('submit_skill.html', user=current_user, assignment_id=assignment_id)

@app.route('/student/test/<int:submission_id>')
@login_required
@role_required('student')
def take_test(submission_id):
    # Get test details
    response = requests.get(
        f"{FASTAPI_URL}/api/student/test/{submission_id}?student_id={current_user.id}"
    )
    
    if response.status_code == 200:
        test_data = response.json()
        return render_template('take_test.html', user=current_user, test=test_data, submission_id=submission_id)
    else:
        flash(response.json().get('detail', 'Test not available'), 'error')
        return redirect(url_for('student_dashboard'))

# Faculty routes
@app.route('/faculty/dashboard')
@login_required
@role_required('faculty')
def faculty_dashboard():
    # Get pending submissions
    response = requests.get(f"{FASTAPI_URL}/api/faculty/submissions/pending")
    pending = response.json() if response.status_code == 200 else {"submissions": []}
    
    # Get all submissions
    all_response = requests.get(f"{FASTAPI_URL}/api/faculty/submissions/all")
    all_submissions = all_response.json() if all_response.status_code == 200 else {"submissions": []}
    
    return render_template(
        'faculty_dashboard.html',
        user=current_user,
        pending_submissions=pending['submissions'],
        all_submissions=all_submissions['submissions']
    )

@app.route('/faculty/submission/review/<int:submission_id>', methods=['GET', 'POST'])
@login_required
@role_required('faculty')
def review_submission(submission_id):
    if request.method == 'POST':
        data = {
            "submission_id": submission_id,
            "test_date": request.form.get('test_date'),
            "remarks": request.form.get('remarks')
        }
        
        response = requests.post(
            f"{FASTAPI_URL}/api/faculty/submissions/approve?faculty_id={current_user.id}",
            json=data
        )
        
        if response.status_code == 200:
            flash('Submission approved!', 'success')
            return redirect(url_for('faculty_dashboard'))
        else:
            flash('Approval failed', 'error')
    
    return render_template('review_submission.html', user=current_user, submission_id=submission_id)

# Admin routes
@app.route('/admin/dashboard')
@login_required
@role_required('admin')
def admin_dashboard():
    # Get analytics
    response = requests.get(f"{FASTAPI_URL}/api/admin/analytics/overview")
    analytics = response.json() if response.status_code == 200 else {}
    
    return render_template('admin_dashboard.html', user=current_user, analytics=analytics)

@app.route('/admin/semester/manage', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def manage_semester():
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'create':
            try:
                # Get form data
                semester_number = int(request.form.get('semester_number'))
                academic_year = request.form.get('academic_year')
                start_date = request.form.get('start_date')
                end_date = request.form.get('end_date')
                
                # Validate data
                if not all([semester_number, academic_year, start_date, end_date]):
                    flash('All fields are required!', 'error')
                    return render_template('manage_semester.html', user=current_user)
                
                # Convert dates to ISO format with time
                start_datetime = f"{start_date}T00:00:00"
                end_datetime = f"{end_date}T23:59:59"
                
                # Prepare data for API
                data = {
                    "semester_number": semester_number,
                    "academic_year": academic_year,
                    "start_date": start_datetime,
                    "end_date": end_datetime
                }
                
                print(f"Sending semester data: {data}")  # Debug log
                
                # Call API
                response = requests.post(
                    f"{FASTAPI_URL}/api/admin/semester/create",
                    json=data,
                    timeout=10
                )
                
                print(f"API Response: {response.status_code} - {response.text}")  # Debug log
                
                if response.status_code == 200:
                    result = response.json()
                    flash(f'Semester {result["semester_number"]} created successfully!', 'success')
                else:
                    error_detail = response.json().get('detail', 'Unknown error')
                    flash(f'Failed to create semester: {error_detail}', 'error')
                    
            except requests.exceptions.RequestException as e:
                print(f"Request error: {str(e)}")
                flash(f'Connection error: Cannot reach API server', 'error')
            except Exception as e:
                print(f"Error: {str(e)}")
                flash(f'Error creating semester: {str(e)}', 'error')
                
        elif action == 'toggle':
            try:
                semester_id = request.form.get('semester_id')
                enable = request.form.get('enable') == 'true'
                
                if not semester_id:
                    flash('Semester ID is required!', 'error')
                    return render_template('manage_semester.html', user=current_user)
                
                response = requests.post(
                    f"{FASTAPI_URL}/api/admin/semester/{semester_id}/toggle-selection?enable={enable}",
                    timeout=10
                )
                
                if response.status_code == 200:
                    flash(f'Skill selection {"enabled" if enable else "disabled"} successfully!', 'success')
                else:
                    flash('Failed to toggle skill selection', 'error')
                    
            except Exception as e:
                print(f"Toggle error: {str(e)}")
                flash(f'Error: {str(e)}', 'error')
    
    return render_template('manage_semester.html', user=current_user)


@app.route('/admin/skills/manage', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def manage_skills():
    if request.method == 'POST':
        data = {
            "name": request.form.get('name'),
            "description": request.form.get('description'),
            "skill_type": request.form.get('skill_type'),
            "branch": request.form.get('branch')
        }
        
        response = requests.post(f"{FASTAPI_URL}/api/admin/skills/create", json=data)
        
        if response.status_code == 200:
            flash('Skill created successfully!', 'success')
        else:
            flash('Skill creation failed', 'error')
    
    return render_template('manage_skills.html', user=current_user)

if __name__ == '__main__':
    app.run(debug=True, port=5000)
