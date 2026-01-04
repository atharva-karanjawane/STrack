from fastapi import FastAPI, Request, Depends, HTTPException, Form, status
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse, JSONResponse
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, func
from datetime import datetime, timedelta
from typing import Optional, List
import bcrypt
import os

from database import (
    get_db, init_db, async_engine,
    User, Skill, StudentSkill, SkillSubmission, Test, TestQuestion, TestAttempt, SemesterConfig,
    UserRole, SkillType, Branch, SubmissionStatus, AcademicYear,
    CareerGroup,  # ← ADD THIS
    validate_deadline, get_active_semester, can_student_access_skills,
    get_student_skills_count, get_available_skills, create_student_skill_assignment,
    submit_skill_completion, get_pending_submissions, approve_submission_for_test,
    create_test_attempt, complete_test_attempt,
    get_student_dashboard_data, get_faculty_dashboard_data, get_admin_analytics,
    get_student_profile_data, get_admin_analytics_advanced, search_students,
    get_career_groups_by_branch,  # ← ADD THIS
    get_skills_by_career_group,   # ← ADD THIS
    create_career_group            # ← ADD THIS
)



# Initialize FastAPI app
app = FastAPI(
    title="Skill Management System",
    version="2.0.0",
    description="High-performance skill tracking system for educational institutions"
)

# Session middleware
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SECRET_KEY", "your-secret-key-change-in-production-use-env"),
    max_age=86400,
    same_site="lax",
    https_only=False
)

# Templates and static files
templates = Jinja2Templates(directory="templates")
#app.mount("/static", StaticFiles(directory="static"), name="static")

# ==================== FLASH MESSAGE & TEMPLATE CONTEXT ====================

def flash(request: Request, message: str, category: str = "info"):
    """Add flash message to session"""
    if "_messages" not in request.session:
        request.session["_messages"] = []
    request.session["_messages"].append({"message": message, "category": category})

from jinja2 import pass_context

@pass_context
def get_flashed_messages(context, with_categories=False):
    """Get flash messages from session"""
    request = context.get('request')
    if not request:
        return [] if not with_categories else []
    
    messages = request.session.pop("_messages", [])
    
    if with_categories:
        return [(msg["category"], msg["message"]) for msg in messages]
    return [msg["message"] for msg in messages]

@pass_context
def get_current_user_jinja(context):
    """Get current user from session - performance optimized"""
    request = context.get('request')
    if not request:
        return {"is_authenticated": False}
    
    user_id = request.session.get("user_id")
    if user_id:
        return {
            "id": user_id,
            "name": request.session.get("user_name"),
            "role": request.session.get("user_role"),
            "branch": request.session.get("user_branch"),
            "is_authenticated": True
        }
    return {"is_authenticated": False}

# Register Jinja2 globals
templates.env.globals['get_flashed_messages'] = get_flashed_messages
templates.env.globals['current_user'] = get_current_user_jinja

# ==================== STARTUP/SHUTDOWN ====================

@app.on_event("startup")
async def startup():
    """Initialize database on startup"""
    await init_db()
    print("✓ FastAPI application started successfully")
    print(f"✓ Running on: http://0.0.0.0:8000")
    print(f"✓ API Docs: http://0.0.0.0:8000/docs")

@app.on_event("shutdown")
async def shutdown():
    """Cleanup on shutdown"""
    await async_engine.dispose()
    print("✓ Application shutdown complete")

@app.get("/health")
async def health_check():
    """Health check for monitoring"""
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}

# ==================== AUTH DEPENDENCIES ====================

async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)) -> Optional[User]:
    """Get current authenticated user"""
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()

async def require_auth(request: Request) -> int:
    """Require authentication - returns user_id"""
    user_id = request.session.get("user_id")
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user_id

def require_role(role: str):
    """Require specific role"""
    async def role_checker(request: Request):
        user_role = request.session.get("user_role")
        if user_role != role:
            raise HTTPException(status_code=403, detail="Access denied")
        return user_role
    return role_checker

# ==================== PUBLIC ROUTES ====================

@app.get("/", name="home")
async def home(request: Request):
    """Home page - redirect based on role"""
    user_role = request.session.get("user_role")
    
    if not user_role:
        return RedirectResponse("/login", status_code=303)
    
    redirects = {
        "student": "/student/dashboard",
        "faculty": "/faculty/dashboard",
        "admin": "/admin/dashboard"
    }
    
    return RedirectResponse(redirects.get(user_role, "/login"), status_code=303)

@app.get("/login", name="login")
async def login_page(request: Request):
    """Login page"""
    if request.session.get("user_id"):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
async def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    """Handle login submission"""
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    
    if not user or not bcrypt.checkpw(password.encode(), user.password_hash.encode()):
        flash(request, "Invalid email or password", "error")
        return templates.TemplateResponse("login.html", {"request": request}, status_code=401)
    
    request.session["user_id"] = user.id
    request.session["user_role"] = user.role.value
    request.session["user_name"] = user.name
    request.session["user_branch"] = user.branch.value if user.branch else None
    
    flash(request, "Login successful!", "success")
    return RedirectResponse("/", status_code=303)

@app.get("/register", name="register")
async def register_page(request: Request):
    """Registration page"""
    if request.session.get("user_id"):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse("register.html", {"request": request})

@app.post("/register")
async def register(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    name: str = Form(...),
    role: str = Form(...),
    branch: Optional[str] = Form(None),
    current_semester: Optional[int] = Form(None),
    db: AsyncSession = Depends(get_db)
):
    """Handle registration"""
    result = await db.execute(select(User).where(User.email == email))
    if result.scalar_one_or_none():
        flash(request, "Email already registered", "error")
        return templates.TemplateResponse("register.html", {"request": request}, status_code=400)
    
    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    
    new_user = User(
        email=email,
        password_hash=password_hash,
        name=name,
        role=UserRole(role),
        branch=Branch(branch) if branch else None,
        current_semester=current_semester
    )
    db.add(new_user)
    await db.commit()
    
    flash(request, "Registration successful! Please login.", "success")
    return RedirectResponse("/login", status_code=303)

@app.get("/logout", name="logout")
async def logout(request: Request):
    """Logout user"""
    request.session.clear()
    return RedirectResponse("/login", status_code=303)

# ==================== STUDENT ROUTES ====================

@app.get("/student/dashboard", name="student_dashboard")
async def student_dashboard(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("student"))
):
    """Student dashboard"""
    data = await get_student_dashboard_data(db, user_id)
    
    return templates.TemplateResponse(
        "student_dashboard.html",
        {"request": request, "user": data["user"], "assignments": data["assignments"], "submissions": data["submissions"]}
    )

@app.get("/student/skills/select", name="select_skills")
async def select_skills_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("student"))
):
    """Skills selection page with career groups"""
    user = await get_current_user(request, db)
    semester = await get_active_semester(db, user.year, user.current_semester)
    
    if not semester:
        flash(request, "No active semester found", "error")
        return RedirectResponse("/student/dashboard", status_code=303)
    
    if not semester.skill_selection_enabled:
        flash(request, "Skill selection is not enabled", "error")
        return RedirectResponse("/student/dashboard", status_code=303)
    
    skills_count = await get_student_skills_count(db, user_id, semester.id)
    if skills_count >= 2:
        flash(request, "You have already selected maximum 2 skills", "error")
        return RedirectResponse("/student/dashboard", status_code=303)
    
    # ← NEW: Get skills grouped by career groups
    skills_data = await get_skills_by_career_group(db, user.branch)
    
    max_deadline = (semester.end_date + timedelta(days=30)).strftime('%Y-%m-%d')
    
    data = {
        "semester": {
            "id": semester.id, 
            "number": semester.semester_number, 
            "end_date": semester.end_date.strftime('%Y-%m-%d')
        },
        # ← NEW: Common skills without career group
        "common_skills": [
            {
                "id": s.id, 
                "name": s.name, 
                "description": s.description, 
                "type": s.skill_type.value
            } 
            for s in skills_data['common_skills']
        ],
        # ← NEW: Career groups with their skills
        "career_groups": [
            {
                "id": group_id,
                "name": data['group'].name,
                "description": data['group'].description,
                "icon": data['group'].icon,
                "skills": [
                    {
                        "id": s.id,
                        "name": s.name,
                        "description": s.description,
                        "type": s.skill_type.value
                    }
                    for s in data['skills']
                ]
            }
            for group_id, data in skills_data['career_groups'].items()
        ],
        "remaining_selections": 2 - skills_count,
        "max_deadline": max_deadline
    }
    
    return templates.TemplateResponse(
        "select_skills.html", 
        {"request": request, "user": user, "data": data}
    )


@app.post("/student/skills/select")
async def assign_skill(
    request: Request,
    skill_id: int = Form(...),
    deadline: str = Form(...),
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("student"))
):
    """Assign skill to student"""
    # Get current user to access their year and semester
    user = await get_current_user(request, db)
    
    if not user:
        flash(request, "User not found", "error")
        return RedirectResponse("/student/dashboard", status_code=303)
    
    # Get active semester with user's year and current_semester
    semester = await get_active_semester(db, user.year, user.current_semester)
    
    if not semester or not semester.skill_selection_enabled:
        flash(request, "Skill selection not available", "error")
        return RedirectResponse("/student/dashboard", status_code=303)
    
    # Parse deadline
    deadline_dt = datetime.fromisoformat(deadline + "T23:59:59")
    
    # Validate deadline
    if not await validate_deadline(semester.end_date, deadline_dt):
        flash(request, "Invalid deadline", "error")
        return RedirectResponse("/student/skills/select", status_code=303)
    
    # Check skills count
    skills_count = await get_student_skills_count(db, user_id, semester.id)
    if skills_count >= 2:
        flash(request, "Maximum 2 skills per semester", "error")
        return RedirectResponse("/student/dashboard", status_code=303)
    
    # Create assignment
    await create_student_skill_assignment(db, user_id, skill_id, semester.id, deadline_dt)
    await db.commit()
    
    flash(request, "Skill assigned successfully!", "success")
    return RedirectResponse("/student/dashboard", status_code=303)


@app.get("/student/skills/submit/{assignment_id}", name="submit_skill_page")
async def submit_skill_page(
    request: Request,
    assignment_id: int,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("student"))
):
    """Submit skill page"""
    user = await get_current_user(request, db)
    
    result = await db.execute(select(StudentSkill).where(StudentSkill.id == assignment_id, StudentSkill.student_id == user_id))
    assignment = result.scalar_one_or_none()
    
    if not assignment or assignment.is_submitted:
        flash(request, "Invalid assignment or already submitted", "error")
        return RedirectResponse("/student/dashboard", status_code=303)
    
    return templates.TemplateResponse("submit_skill.html", {"request": request, "user": user, "assignment_id": assignment_id})

@app.post("/student/skills/submit/{assignment_id}")
async def submit_skill(
    request: Request,
    assignment_id: int,
    summary: str = Form(...),
    certificate_url: Optional[str] = Form(None),
    project_url: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("student"))
):
    """Handle skill submission"""
    result = await db.execute(select(StudentSkill).where(StudentSkill.id == assignment_id, StudentSkill.student_id == user_id))
    assignment = result.scalar_one_or_none()
    
    if not assignment or assignment.is_submitted:
        flash(request, "Invalid submission", "error")
        return RedirectResponse("/student/dashboard", status_code=303)
    
    await submit_skill_completion(db, assignment_id, user_id, summary, certificate_url, project_url)
    await db.commit()
    
    flash(request, "Skill submitted successfully!", "success")
    return RedirectResponse("/student/dashboard", status_code=303)

@app.get("/student/test/{submission_id}", name="take_test")
async def take_test_page(
    request: Request,
    submission_id: int,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("student"))
):
    """Take test page"""
    user = await get_current_user(request, db)
    
    result = await db.execute(select(SkillSubmission).where(SkillSubmission.id == submission_id, SkillSubmission.student_id == user_id))
    submission = result.scalar_one_or_none()
    
    if not submission or submission.status != SubmissionStatus.APPROVED:
        flash(request, "Test not available", "error")
        return RedirectResponse("/student/dashboard", status_code=303)
    
    skill_result = await db.execute(select(StudentSkill).where(StudentSkill.id == submission.student_skill_id))
    student_skill = skill_result.scalar_one()
    
    test_result = await db.execute(select(Test).where(Test.skill_id == student_skill.skill_id, Test.is_active == True))
    test = test_result.scalar_one_or_none()
    
    if not test:
        flash(request, "No test available", "error")
        return RedirectResponse("/student/dashboard", status_code=303)
    
    questions_result = await db.execute(select(TestQuestion).where(TestQuestion.test_id == test.id))
    questions = questions_result.scalars().all()
    
    test_data = {
        "id": test.id,
        "title": test.title,
        "duration_minutes": test.duration_minutes,
        "total_marks": test.total_marks,
        "test_date": submission.test_assigned_date.strftime('%Y-%m-%d') if submission.test_assigned_date else None,
        "questions": [
            {"id": q.id, "question_text": q.question_text, "option_a": q.option_a, "option_b": q.option_b, "option_c": q.option_c, "option_d": q.option_d, "marks": q.marks}
            for q in questions
        ]
    }
    
    return templates.TemplateResponse("take_test.html", {"request": request, "user": user, "test": test_data, "submission_id": submission_id})

@app.get("/student/profile", name="student_profile")
async def student_profile(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("student"))
):
    """Student profile and progress page"""
    profile_data = await get_student_profile_data(db, user_id)
    
    return templates.TemplateResponse(
        "student_profile.html",
        {
            "request": request,
            "user": profile_data['user'],
            "skills": profile_data['skills'],
            "stats": profile_data['stats']
        }
    )
# ==================== FACULTY ROUTES ====================

@app.get("/faculty/dashboard", name="faculty_dashboard")
async def faculty_dashboard(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("faculty"))
):
    """Faculty dashboard"""
    user = await get_current_user(request, db)
    data = await get_faculty_dashboard_data(db)
    
    return templates.TemplateResponse(
        "faculty_dashboard.html",
        {"request": request, "user": user, "pending_submissions": data["pending_submissions"], "all_submissions": data["all_submissions"]}
    )

@app.get("/faculty/submission/review/{submission_id}", name="review_submission")
async def review_submission_page(
    request: Request,
    submission_id: int,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("faculty"))
):
    """Review submission page"""
    user = await get_current_user(request, db)
    
    result = await db.execute(select(SkillSubmission).where(SkillSubmission.id == submission_id))
    submission = result.scalar_one_or_none()
    
    if not submission:
        flash(request, "Submission not found", "error")
        return RedirectResponse("/faculty/dashboard", status_code=303)
    
    return templates.TemplateResponse("review_submission.html", {"request": request, "user": user, "submission_id": submission_id})

@app.post("/faculty/submission/approve/{submission_id}")
async def approve_submission(
    request: Request,
    submission_id: int,
    test_date: str = Form(...),
    remarks: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("faculty"))
):
    """Approve submission"""
    test_datetime = datetime.fromisoformat(test_date)
    
    await approve_submission_for_test(db, submission_id, user_id, test_datetime, remarks)
    await db.commit()
    
    flash(request, "Submission approved successfully!", "success")
    return RedirectResponse("/faculty/dashboard", status_code=303)

# ==================== ADMIN ROUTES ====================

@app.get("/admin/dashboard", name="admin_dashboard")
async def admin_dashboard(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("admin"))
):
    """Admin dashboard"""
    user = await get_current_user(request, db)
    analytics = await get_admin_analytics(db)
    
    return templates.TemplateResponse("admin_dashboard.html", {"request": request, "user": user, "analytics": analytics})

@app.get("/admin/semester/manage", name="manage_semester")
async def manage_semester_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("admin"))
):
    """Manage semester page"""
    user = await get_current_user(request, db)
    return templates.TemplateResponse("manage_semester.html", {"request": request, "user": user})

@app.post("/admin/semester/manage")
async def manage_semester(
    request: Request,
    action: str = Form(...),
    semester_number: Optional[int] = Form(None),
    year: Optional[str] = Form(None),  # This receives the year from form
    academic_year: Optional[str] = Form(None),
    start_date: Optional[str] = Form(None),
    end_date: Optional[str] = Form(None),
    semester_id: Optional[int] = Form(None),
    enable: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("admin"))
):
    """Handle semester management"""
    if action == "create":
        # Convert year string to AcademicYear enum
        try:
            year_enum = AcademicYear[year]  # Convert "FE" to AcademicYear.FE
        except (KeyError, TypeError):
            flash(request, "Invalid year selected", "error")
            return RedirectResponse("/admin/semester/manage", status_code=303)
        
        start_dt = datetime.fromisoformat(start_date + "T00:00:00")
        end_dt = datetime.fromisoformat(end_date + "T23:59:59")
        
        new_semester = SemesterConfig(
            semester_number=semester_number,
            year=year_enum,  # Use the enum instead of string
            academic_year=academic_year,
            start_date=start_dt,
            end_date=end_dt
        )
        db.add(new_semester)
        await db.commit()
        
        flash(request, f"Semester {semester_number} ({year}) created successfully!", "success")
    
    elif action == "toggle":
        enable_bool = (enable == "true")
        await db.execute(
            update(SemesterConfig)
            .where(SemesterConfig.id == semester_id)
            .values(skill_selection_enabled=enable_bool)
        )
        await db.commit()
        
        flash(request, f"Skill selection {'enabled' if enable_bool else 'disabled'} successfully!", "success")
    
    return RedirectResponse("/admin/semester/manage", status_code=303)

@app.get("/admin/skills/manage", name="manage_skills")
async def manage_skills_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("admin"))
):
    """Manage skills page"""
    user = await get_current_user(request, db)
    
    # ← NEW: Get all career groups grouped by branch for the dropdown
    all_groups_result = await db.execute(
        select(CareerGroup).where(CareerGroup.is_active == True)
        .order_by(CareerGroup.branch, CareerGroup.name)
    )
    all_groups = all_groups_result.scalars().all()
    
    career_groups_by_branch = {}
    for group in all_groups:
        branch_key = group.branch.value
        if branch_key not in career_groups_by_branch:
            career_groups_by_branch[branch_key] = []
        career_groups_by_branch[branch_key].append({
            'id': group.id,
            'name': group.name
        })
    
    return templates.TemplateResponse(
        "manage_skills.html", 
        {
            "request": request, 
            "user": user,
            "career_groups": career_groups_by_branch  # ← PASS THIS TO TEMPLATE
        }
    )

@app.post("/admin/skills/manage")
async def create_skill(
    request: Request,
    name: str = Form(...),
    description: Optional[str] = Form(None),
    skill_type: str = Form(...),
    branch: str = Form(...),
    career_group_id: Optional[int] = Form(None),  # ← ADD THIS LINE
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("admin"))
):
    """Create new skill"""
    new_skill = Skill(
        name=name,
        description=description,
        skill_type=SkillType(skill_type),
        branch=Branch(branch),
        career_group_id=career_group_id  # ← ADD THIS LINE
    )
    db.add(new_skill)
    await db.commit()
    flash(request, f"Skill '{name}' created successfully!", "success")
    return RedirectResponse("/admin/skills/manage", status_code=303)


@app.get("/admin/students", name="admin_students")
async def admin_students(
    request: Request,
    q: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("admin"))
):
    """Admin student search and listing"""
    students = []
    if q:
        students = await search_students(db, q)
    
    return templates.TemplateResponse(
        "admin_students.html",
        {
            "request": request,
            "students": students,
            "query": q
        }
    )


@app.get("/admin/student/{student_id}", name="admin_student_profile")
async def admin_student_profile(
    request: Request,
    student_id: int,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("admin"))
):
    """View student profile as admin"""
    profile_data = await get_student_profile_data(db, student_id)
    
    return templates.TemplateResponse(
        "admin_student_profile.html",
        {
            "request": request,
            "student": profile_data['user'],
            "skills": profile_data['skills'],
            "stats": profile_data['stats'],
            "is_admin_view": True
        }
    )

@app.get("/admin/analytics", name="admin_analytics")
async def admin_analytics_page(
    request: Request,
    year: Optional[str] = None,
    branch: Optional[str] = None,
    semester: Optional[str] = None,
    academic_year: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("admin"))
):
    """Advanced analytics with comprehensive filters"""
    # Convert year string to enum if provided
    year_enum = None
    if year and year.strip():
        try:
            year_enum = AcademicYear[year.upper()]
        except (KeyError, AttributeError):
            pass
    
    # Convert branch string to enum if provided
    branch_enum = None
    if branch and branch.strip():
        try:
            branch_enum = Branch[branch.upper()]
        except (KeyError, AttributeError):
            pass
    
    # Convert semester string to int if provided
    semester_int = None
    if semester and semester.strip():
        try:
            semester_int = int(semester)
        except ValueError:
            pass
    
    analytics = await get_admin_analytics_advanced(
        db, 
        year=year_enum,
        branch=branch_enum,
        semester=semester_int,
        academic_year=academic_year or "2025-26"
    )
    
    return templates.TemplateResponse(
        "admin_analytics.html",
        {
            "request": request,
            "analytics": analytics
        }
    )

@app.get("/admin/career-groups/manage", name="manage_career_groups")
async def manage_career_groups_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("admin"))
):
    """Manage career groups page"""
    user = await get_current_user(request, db)
    
    # Get all career groups grouped by branch
    all_groups_result = await db.execute(
        select(CareerGroup).order_by(CareerGroup.branch, CareerGroup.name)
    )
    all_groups = all_groups_result.scalars().all()
    
    # Group by branch for display
    groups_by_branch = {}
    for group in all_groups:
        branch_key = group.branch.value
        if branch_key not in groups_by_branch:
            groups_by_branch[branch_key] = []
        groups_by_branch[branch_key].append(group)
    
    return templates.TemplateResponse(
        "manage_career_groups.html", 
        {
            "request": request, 
            "user": user,
            "groups_by_branch": groups_by_branch,
            "branches": [b.value for b in Branch]
        }
    )


@app.post("/admin/career-groups/create")
async def create_career_group_post(
    request: Request,
    name: str = Form(...),
    description: Optional[str] = Form(None),
    branch: str = Form(...),
    icon: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(require_auth),
    _: str = Depends(require_role("admin"))
):
    """Create new career group"""
    await create_career_group(db, name, Branch(branch), description, icon)
    await db.commit()
    flash(request, f"Career group '{name}' created successfully!", "success")
    return RedirectResponse("/admin/career-groups/manage", status_code=303)


# ==================== ERROR HANDLERS ====================

@app.exception_handler(404)
async def not_found_handler(request: Request, exc):
    """Handle 404 errors"""
    flash(request, "Page not found", "error")
    return RedirectResponse("/", status_code=303)

@app.exception_handler(500)
async def server_error_handler(request: Request, exc):
    """Handle 500 errors"""
    flash(request, "Internal server error", "error")
    return RedirectResponse("/", status_code=303)


# ==================== RUN APPLICATION ====================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True, log_level="info", access_log=True)
