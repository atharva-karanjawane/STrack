import os
from datetime import datetime, timedelta
from typing import Optional, List, Dict
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean, Text, ForeignKey, Enum as SQLEnum, Float, Index
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import declarative_base, relationship
import enum
from dotenv import load_dotenv
from sqlalchemy import select, func, and_, case
    
load_dotenv()

# Database configuration
SUPABASE_URL = os.getenv("SUPABASE_DB_URL")

if not SUPABASE_URL:
    raise ValueError("SUPABASE_DB_URL not found in environment variables")

print("✓ Database configuration loaded successfully")

# Optimized async engine for high concurrency (500+ users)
async_engine = create_async_engine(
    SUPABASE_URL,
    echo=False,  # Disable in production for performance
    pool_pre_ping=True,
    pool_size=20,  # Base connection pool
    max_overflow=30,  # Burst capacity for peak loads
    pool_timeout=30,
    pool_recycle=3600,  # Recycle connections hourly
    connect_args={
        "statement_cache_size": 0,  # Required for Supabase pooler
        "prepared_statement_cache_size": 0,
        "server_settings": {
            "application_name": "skill_mgmt",
            "jit": "off"
        }
    }
)

# Session maker
AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False
)

Base = declarative_base()

# ==================== ENUMS ====================

class UserRole(enum.Enum):
    STUDENT = "student"
    FACULTY = "faculty"
    ADMIN = "admin"

class SkillType(enum.Enum):
    COMMON = "common"
    ADVANCEMENT = "advancement"

class SubmissionStatus(enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"

class Branch(enum.Enum):
    CS = "CS"
    IT = "IT"
    AI_DS = "AI_DS"

class AcademicYear(enum.Enum):
    """FE, SE, TE, BE"""
    FE = "FE"  # First Year
    SE = "SE"  # Second Year
    TE = "TE"  # Third Year
    BE = "BE"  # Fourth Year (Final Year)
# ==================== DATABASE MODELS ====================

class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        Index('idx_user_email', 'email'),
        Index('idx_user_role_branch', 'role', 'branch'),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    name = Column(String(255), nullable=False)
    role = Column(SQLEnum(UserRole), nullable=False)
    branch = Column(SQLEnum(Branch), nullable=True)
    current_semester = Column(Integer, nullable=True)
    year = Column(SQLEnum(AcademicYear), nullable=True)  
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    student_skills = relationship("StudentSkill", back_populates="student", foreign_keys="StudentSkill.student_id")
    submissions = relationship("SkillSubmission", back_populates="student", foreign_keys="SkillSubmission.student_id")
    test_attempts = relationship("TestAttempt", back_populates="student")

class CareerGroup(Base):
    '''Career Groups/Skill Groups for categorizing skills'''
    __tablename__ = "career_groups"
    __table_args__ = (
        Index('idx_career_group_branch', 'branch'),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)  # e.g., "Web Developer", "Cybersecurity"
    description = Column(Text, nullable=True)
    branch = Column(SQLEnum(Branch), nullable=False)
    icon = Column(String(100), nullable=True)  # Optional: for UI icons
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    skills = relationship("Skill", back_populates="career_group")

class Skill(Base):
    __tablename__ = "skills"
    __table_args__ = (
        Index('idx_skill_branch_type', 'branch', 'skill_type', 'is_active'),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    skill_type = Column(SQLEnum(SkillType), nullable=False)
    branch = Column(SQLEnum(Branch), nullable=False)
    career_group_id = Column(Integer, ForeignKey('career_groups.id'), nullable=True) 
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    student_skills = relationship("StudentSkill", back_populates="skill")
    career_group = relationship("CareerGroup", back_populates="skills")

class SemesterConfig(Base):
    __tablename__ = "semester_config"
    __table_args__ = (
        Index('idx_semester_active', 'is_active'),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    semester_number = Column(Integer, nullable=False)
    year = Column(SQLEnum(AcademicYear), nullable=False)
    academic_year = Column(String(20), nullable=False)
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    skill_selection_enabled = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class StudentSkill(Base):
    __tablename__ = "student_skills"
    __table_args__ = (
        Index('idx_student_skill_lookup', 'student_id', 'semester_id'),
        Index('idx_student_skill_submitted', 'is_submitted'),
    )

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    skill_id = Column(Integer, ForeignKey('skills.id'), nullable=False)
    semester_id = Column(Integer, ForeignKey('semester_config.id'), nullable=False)
    assigned_date = Column(DateTime, default=datetime.utcnow)
    deadline = Column(DateTime, nullable=False, index=True)
    is_submitted = Column(Boolean, default=False)
    
    # NEW: Score tracking
    test_score = Column(Float, nullable=True)  # Score from test (0-100)
    max_points = Column(Integer, default=100)  # 100 for mandatory, 80 for complementary
    earned_points = Column(Integer, default=0)  # Points earned based on score
    
    # Relationships
    student = relationship("User", back_populates="student_skills", foreign_keys=[student_id])
    skill = relationship("Skill", back_populates="student_skills")
    semester = relationship("SemesterConfig")
    submissions = relationship("SkillSubmission", back_populates="student_skill")


class SkillSubmission(Base):
    __tablename__ = "skill_submissions"
    __table_args__ = (
        Index('idx_submission_status', 'status', 'student_id'),
        Index('idx_submission_student', 'student_id', 'submission_date'),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    student_skill_id = Column(Integer, ForeignKey("student_skills.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    summary = Column(Text, nullable=False)
    certificate_url = Column(String(500), nullable=True)
    project_url = Column(String(500), nullable=True)
    submission_date = Column(DateTime, default=datetime.utcnow)
    status = Column(SQLEnum(SubmissionStatus), default=SubmissionStatus.PENDING)
    faculty_remarks = Column(Text, nullable=True)
    test_assigned_date = Column(DateTime, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    
    # Relationships
    student = relationship("User", back_populates="submissions", foreign_keys=[student_id])
    student_skill = relationship("StudentSkill", back_populates="submissions")
    test_attempts = relationship("TestAttempt", back_populates="submission")

class Test(Base):
    __tablename__ = "tests"
    __table_args__ = (
        Index('idx_test_skill', 'skill_id', 'is_active'),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    skill_id = Column(Integer, ForeignKey("skills.id"), nullable=False)
    title = Column(String(255), nullable=False)
    test_type = Column(String(50), nullable=False)  # MCQ or PROBLEM_STATEMENT
    duration_minutes = Column(Integer, default=30)
    total_marks = Column(Integer, default=100)
    passing_marks = Column(Integer, default=40)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    skill = relationship("Skill")
    questions = relationship("TestQuestion", back_populates="test")

class TestQuestion(Base):
    __tablename__ = "test_questions"
    __table_args__ = (
        Index('idx_question_test', 'test_id'),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    test_id = Column(Integer, ForeignKey("tests.id"), nullable=False)
    question_text = Column(Text, nullable=False)
    question_type = Column(String(50), nullable=False)  # MCQ or PROBLEM
    option_a = Column(Text, nullable=True)
    option_b = Column(Text, nullable=True)
    option_c = Column(Text, nullable=True)
    option_d = Column(Text, nullable=True)
    correct_answer = Column(String(10), nullable=True)  # For MCQ: A/B/C/D
    marks = Column(Integer, default=10)
    
    # Relationships
    test = relationship("Test", back_populates="questions")

class TestAttempt(Base):
    __tablename__ = "test_attempts"
    __table_args__ = (
        Index('idx_attempt_student', 'student_id', 'submission_id'),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    submission_id = Column(Integer, ForeignKey("skill_submissions.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    test_id = Column(Integer, ForeignKey("tests.id"), nullable=False)
    start_time = Column(DateTime, default=datetime.utcnow)
    end_time = Column(DateTime, nullable=True)
    score = Column(Float, nullable=True)
    total_marks = Column(Integer, default=100)
    is_completed = Column(Boolean, default=False)
    answers = Column(Text, nullable=True)  # JSON string of answers
    
    # Relationships
    student = relationship("User", back_populates="test_attempts")
    submission = relationship("SkillSubmission", back_populates="test_attempts")
    test = relationship("Test")



# ==================== DEPENDENCY INJECTION ====================

async def get_db():
    """Dependency for FastAPI routes"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

# ==================== DATABASE INITIALIZATION ====================

async def init_db():
    """Create all database tables"""
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("✓ Database tables created successfully")

# ==================== HELPER FUNCTIONS ====================

async def validate_deadline(semester_end_date: datetime, proposed_deadline: datetime) -> bool:
    """Validate that deadline is within 1 month post semester"""
    max_allowed_deadline = semester_end_date + timedelta(days=30)
    return proposed_deadline <= max_allowed_deadline

async def get_active_semester(db: AsyncSession, student_year: AcademicYear, student_semester: int) -> Optional[SemesterConfig]:
    """Get active semester for specific year and semester number"""
    from sqlalchemy import select
    result = await db.execute(
        select(SemesterConfig).where(
            SemesterConfig.is_active == True,
            SemesterConfig.year == student_year,
            SemesterConfig.semester_number == student_semester
        )
    )
    return result.scalar_one_or_none()


async def can_student_access_skills(db: AsyncSession, semester_id: int) -> bool:
    """Check if skill selection is enabled for semester"""
    from sqlalchemy import select
    result = await db.execute(
        select(SemesterConfig).where(SemesterConfig.id == semester_id)
    )
    semester = result.scalar_one_or_none()
    return semester.skill_selection_enabled if semester else False

async def get_student_skills_count(db: AsyncSession, student_id: int, semester_id: int) -> int:
    """Count skills assigned by student in current semester"""
    from sqlalchemy import select, func
    result = await db.execute(
        select(func.count(StudentSkill.id)).where(
            StudentSkill.student_id == student_id,
            StudentSkill.semester_id == semester_id
        )
    )
    return result.scalar_one()

async def get_available_skills(db: AsyncSession, branch: Branch, skill_type: Optional[SkillType] = None) -> List[Skill]:
    """Get available skills for a branch"""
    from sqlalchemy import select
    query = select(Skill).where(
        Skill.branch == branch,
        Skill.is_active == True
    )
    if skill_type:
        query = query.where(Skill.skill_type == skill_type)
    
    result = await db.execute(query)
    return result.scalars().all()

async def create_student_skill_assignment(
    db: AsyncSession,
    student_id: int,
    skill_id: int,
    semester_id: int,
    deadline: datetime
) -> StudentSkill:
    """Create new skill assignment for student"""
    student_skill = StudentSkill(
        student_id=student_id,
        skill_id=skill_id,
        semester_id=semester_id,
        deadline=deadline
    )
    db.add(student_skill)
    await db.flush()
    return student_skill

async def submit_skill_completion(
    db: AsyncSession,
    student_skill_id: int,
    student_id: int,
    summary: str,
    certificate_url: Optional[str] = None,
    project_url: Optional[str] = None
) -> SkillSubmission:
    """Submit skill completion"""
    submission = SkillSubmission(
        student_skill_id=student_skill_id,
        student_id=student_id,
        summary=summary,
        certificate_url=certificate_url,
        project_url=project_url
    )
    db.add(submission)
    
    # Update student_skill status
    from sqlalchemy import update
    await db.execute(
        update(StudentSkill)
        .where(StudentSkill.id == student_skill_id)
        .values(is_submitted=True)
    )
    
    await db.flush()
    return submission

async def get_pending_submissions(db: AsyncSession, branch: Optional[Branch] = None) -> List[SkillSubmission]:
    """Get pending submissions for faculty review"""
    from sqlalchemy import select
    query = select(SkillSubmission).where(
        SkillSubmission.status == SubmissionStatus.PENDING
    )
    result = await db.execute(query)
    return result.scalars().all()

async def approve_submission_for_test(
    db: AsyncSession,
    submission_id: int,
    faculty_id: int,
    test_date: datetime,
    remarks: Optional[str] = None
) -> SkillSubmission:
    """Approve submission and assign test date"""
    from sqlalchemy import select, update
    await db.execute(
        update(SkillSubmission)
        .where(SkillSubmission.id == submission_id)
        .values(
            status=SubmissionStatus.APPROVED,
            test_assigned_date=test_date,
            faculty_remarks=remarks,
            reviewed_by=faculty_id,
            reviewed_at=datetime.utcnow()
        )
    )
    await db.flush()
    
    result = await db.execute(select(SkillSubmission).where(SkillSubmission.id == submission_id))
    return result.scalar_one()

async def create_test_attempt(
    db: AsyncSession,
    submission_id: int,
    student_id: int,
    test_id: int
) -> TestAttempt:
    """Create test attempt"""
    attempt = TestAttempt(
        submission_id=submission_id,
        student_id=student_id,
        test_id=test_id
    )
    db.add(attempt)
    await db.flush()
    return attempt

async def complete_test_attempt(
    db: AsyncSession,
    attempt_id: int,
    answers: Dict,
    score: float
) -> TestAttempt:
    """Complete test and update score"""
    import json
    from sqlalchemy import update, select
    
    await db.execute(
        update(TestAttempt)
        .where(TestAttempt.id == attempt_id)
        .values(
            end_time=datetime.utcnow(),
            answers=json.dumps(answers),
            score=score,
            is_completed=True
        )
    )
    await db.flush()
    
    result = await db.execute(select(TestAttempt).where(TestAttempt.id == attempt_id))
    return result.scalar_one()

# ==================== OPTIMIZED QUERY FUNCTIONS ====================

async def get_student_dashboard_data(db: AsyncSession, student_id: int) -> Dict:
    """Optimized single query for student dashboard"""
    from sqlalchemy import select
    
    # Get all student data in parallel
    user_result = await db.execute(select(User).where(User.id == student_id))
    assignments_result = await db.execute(
        select(StudentSkill)
        .where(StudentSkill.student_id == student_id)
        .order_by(StudentSkill.assigned_date.desc())
    )
    submissions_result = await db.execute(
        select(SkillSubmission)
        .where(SkillSubmission.student_id == student_id)
        .order_by(SkillSubmission.submission_date.desc())
    )
    
    return {
        "user": user_result.scalar_one(),
        "assignments": assignments_result.scalars().all(),
        "submissions": submissions_result.scalars().all()
    }

async def get_faculty_dashboard_data(db: AsyncSession) -> Dict:
    """Optimized queries for faculty dashboard"""
    from sqlalchemy import select
    
    pending_result = await db.execute(
        select(SkillSubmission)
        .where(SkillSubmission.status == SubmissionStatus.PENDING)
        .order_by(SkillSubmission.submission_date.desc())
    )
    all_result = await db.execute(
        select(SkillSubmission).order_by(SkillSubmission.submission_date.desc()).limit(50)
    )
    
    return {
        "pending_submissions": pending_result.scalars().all(),
        "all_submissions": all_result.scalars().all()
    }

async def get_admin_analytics(db: AsyncSession) -> Dict:
    """Optimized analytics for admin dashboard"""
    from sqlalchemy import select, func
    
    students_count = await db.execute(select(func.count(User.id)).where(User.role == UserRole.STUDENT))
    submissions_count = await db.execute(select(func.count(SkillSubmission.id)))
    pending_count = await db.execute(select(func.count(SkillSubmission.id)).where(SkillSubmission.status == SubmissionStatus.PENDING))
    skills_count = await db.execute(select(func.count(Skill.id)).where(Skill.is_active == True))
    
    return {
        "total_students": students_count.scalar_one(),
        "total_submissions": submissions_count.scalar_one(),
        "pending_submissions": pending_count.scalar_one(),
        "total_skills": skills_count.scalar_one()
    }

async def get_student_profile_data(db: AsyncSession, student_id: int) -> Dict:
    """Get comprehensive student profile with stats"""
    from sqlalchemy import select, func
    
    # Get user info
    user_result = await db.execute(select(User).where(User.id == student_id))
    user = user_result.scalar_one()
    
    # Get all skills with scores
    skills_result = await db.execute(
        select(StudentSkill, Skill, SkillSubmission)
        .join(Skill, StudentSkill.skill_id == Skill.id)
        .outerjoin(SkillSubmission, StudentSkill.id == SkillSubmission.student_skill_id)
        .where(StudentSkill.student_id == student_id)
        .order_by(StudentSkill.assigned_date.desc())
    )
    skills_data = skills_result.all()
    
    # Calculate stats
    total_skills = len(skills_data)
    completed_skills = sum(1 for sk, _, sub in skills_data if sub and sub.status == SubmissionStatus.COMPLETED)
    pending_skills = sum(1 for sk, _, sub in skills_data if not sub or sub.status == SubmissionStatus.PENDING)
    
    total_points = sum(sk.max_points for sk, _, _ in skills_data)
    earned_points = sum(sk.earned_points or 0 for sk, _, _ in skills_data)
    
    completion_rate = (completed_skills / total_skills * 100) if total_skills > 0 else 0
    
    return {
        'user': user,
        'skills': skills_data,
        'stats': {
            'total_skills': total_skills,
            'completed': completed_skills,
            'pending': pending_skills,
            'in_progress': total_skills - completed_skills - pending_skills,
            'total_points': total_points,
            'earned_points': earned_points,
            'completion_rate': round(completion_rate, 1)
        }
    }


async def get_admin_analytics_advanced(
    db: AsyncSession,
    year: Optional[AcademicYear] = None,
    branch: Optional[Branch] = None,
    semester: Optional[int] = None,
    academic_year: Optional[str] = None
) -> Dict:
    """Get advanced analytics with comprehensive filters"""
    
    # Build base filters
    filters = [User.role == UserRole.STUDENT]
    if year:
        filters.append(User.year == year)
    if branch:
        filters.append(User.branch == branch)
    
    # Get filtered students
    student_query = select(User).where(and_(*filters))
    students_result = await db.execute(student_query)
    students = students_result.scalars().all()
    student_ids = [s.id for s in students]
    
    # Students by Year (only non-zero)
    students_by_year = {}
    for s in students:
        if s.year:
            year_key = s.year.value if hasattr(s.year, 'value') else s.year
            students_by_year[year_key] = students_by_year.get(year_key, 0) + 1
    
    # Students by Branch (only non-zero)
    students_by_branch = {}
    for s in students:
        if s.branch:
            branch_key = s.branch.value if hasattr(s.branch, 'value') else s.branch
            students_by_branch[branch_key] = students_by_branch.get(branch_key, 0) + 1
    
    # Skill distribution with filters
    skill_query = select(
        Skill.name,
        Skill.skill_type,
        func.count(StudentSkill.id).label('student_count')
    ).join(StudentSkill, Skill.id == StudentSkill.skill_id)
    
    if student_ids:
        skill_query = skill_query.where(StudentSkill.student_id.in_(student_ids))
    
    skill_query = skill_query.group_by(Skill.name, Skill.skill_type).order_by(
        func.count(StudentSkill.id).desc()
    )
    
    skill_stats = await db.execute(skill_query)
    
    # Top performers with full details
    top_performers_query = select(
        User.id,
        User.name,
        User.email,
        User.year,
        User.branch,
        func.sum(StudentSkill.earned_points).label('total_points'),
        func.count(StudentSkill.id).label('total_skills'),
        func.sum(
            case(
                (StudentSkill.earned_points > 0, 1),
                else_=0
            )
        ).label('completed_skills')
    ).join(StudentSkill, User.id == StudentSkill.student_id)\
     .where(and_(*filters))\
     .group_by(User.id, User.name, User.email, User.year, User.branch)\
     .order_by(func.sum(StudentSkill.earned_points).desc())\
     .limit(20)
    
    top_performers = await db.execute(top_performers_query)
    
    # Average completion rate
    if students:
        total_assigned_result = await db.execute(
            select(func.count(StudentSkill.id))
            .where(StudentSkill.student_id.in_(student_ids))
        )
        total_assigned = total_assigned_result.scalar()
        
        total_completed_result = await db.execute(
            select(func.count(StudentSkill.id))
            .where(
                StudentSkill.student_id.in_(student_ids),
                StudentSkill.earned_points > 0
            )
        )
        total_completed = total_completed_result.scalar()
        
        avg_completion = (total_completed / total_assigned * 100) if total_assigned > 0 else 0
    else:
        avg_completion = 0
    
    return {
        'total_students': len(students),
        'students_by_year': students_by_year,
        'students_by_branch': students_by_branch,
        'skill_distribution': skill_stats.all(),
        'top_performers': top_performers.all(),
        'avg_completion_rate': round(avg_completion, 1),
        'filters': {
            'year': year.value if year else 'All',
            'branch': branch.value if branch else 'All',
            'semester': semester or 'All',
            'academic_year': academic_year or '2025-26'
        }
    }

async def search_students(db: AsyncSession, query: str) -> List[User]:
    """Search students by name or ID"""
    from sqlalchemy import select, or_, cast, String
    
    result = await db.execute(
        select(User)
        .where(
            User.role == UserRole.STUDENT,
            or_(
                User.name.ilike(f'%{query}%'),
                cast(User.id, String).like(f'%{query}%'),
                User.email.ilike(f'%{query}%')
            )
        )
        .limit(20)
    )
    return result.scalars().all()

# ==================== CAREER GROUP FUNCTIONS ====================

async def get_career_groups_by_branch(db: AsyncSession, branch: Branch) -> List[CareerGroup]:
    '''Get all active career groups for a specific branch'''
    result = await db.execute(
        select(CareerGroup).where(
            CareerGroup.branch == branch,
            CareerGroup.is_active == True
        ).order_by(CareerGroup.name)
    )
    return result.scalars().all()


async def get_skills_by_career_group(db: AsyncSession, branch: Branch) -> Dict:
    '''Get skills grouped by career groups + common skills without group'''
    
    # Get common skills (not assigned to any career group)
    common_skills_result = await db.execute(
        select(Skill).where(
            Skill.branch == branch,
            Skill.is_active == True,
            Skill.career_group_id == None  # Skills without career group
        ).order_by(Skill.name)
    )
    common_skills = common_skills_result.scalars().all()
    
    # Get all career groups for this branch
    career_groups_result = await db.execute(
        select(CareerGroup).where(
            CareerGroup.branch == branch,
            CareerGroup.is_active == True
        ).order_by(CareerGroup.name)
    )
    career_groups = career_groups_result.scalars().all()
    
    # Get skills for each career group
    grouped_skills = {}
    for group in career_groups:
        skills_result = await db.execute(
            select(Skill).where(
                Skill.career_group_id == group.id,
                Skill.is_active == True
            ).order_by(Skill.name)
        )
        grouped_skills[group.id] = {
            'group': group,
            'skills': skills_result.scalars().all()
        }
    
    return {
        'common_skills': common_skills,
        'career_groups': grouped_skills
    }


async def create_career_group(
    db: AsyncSession,
    name: str,
    branch: Branch,
    description: Optional[str] = None,
    icon: Optional[str] = None
) -> CareerGroup:
    '''Create a new career group'''
    career_group = CareerGroup(
        name=name,
        description=description,
        branch=branch,
        icon=icon
    )
    db.add(career_group)
    await db.flush()
    return career_group
