import asyncio
import bcrypt
from sqlalchemy import select
from database import (
    AsyncSessionLocal, 
    User, Skill, CareerGroup, SemesterConfig,
    UserRole, SkillType, Branch, AcademicYear
)
from datetime import datetime, timedelta


# Career Groups for each branch
CAREER_GROUPS = {
    "CS": [
        {"name": "Web Developer", "description": "Full-stack web development and modern frameworks", "icon": "💻"},
        {"name": "Cybersecurity", "description": "Security, ethical hacking, and network protection", "icon": "🔒"},
        {"name": "Data Science", "description": "Data analysis, machine learning, and AI", "icon": "📊"},
        {"name": "Cloud Computing", "description": "AWS, Azure, Google Cloud, and DevOps", "icon": "☁️"},
        {"name": "Mobile Development", "description": "Android, iOS, Flutter, React Native", "icon": "📱"},
        {"name": "Blockchain", "description": "Blockchain technology and smart contracts", "icon": "⛓️"},
    ],
    "IT": [
        {"name": "Web Developer", "description": "Full-stack web development", "icon": "💻"},
        {"name": "Network Engineering", "description": "Network design and administration", "icon": "🌐"},
        {"name": "System Administration", "description": "Server management and infrastructure", "icon": "🖥️"},
        {"name": "UI/UX Designer", "description": "User interface and experience design", "icon": "🎨"},
        {"name": "Cloud Services", "description": "Cloud platform management", "icon": "☁️"},
    ],
    "AI_DS": [
        {"name": "Machine Learning Engineer", "description": "ML algorithms and model development", "icon": "🤖"},
        {"name": "Data Engineer", "description": "Data pipelines and infrastructure", "icon": "🔧"},
        {"name": "Computer Vision", "description": "Image processing and visual recognition", "icon": "👁️"},
        {"name": "NLP Specialist", "description": "Natural language processing", "icon": "💬"},
        {"name": "Business Intelligence", "description": "Analytics and data visualization", "icon": "📈"},
        {"name": "Big Data", "description": "Large-scale data processing", "icon": "💾"},
    ]
}


# Skills data with career group mapping
SKILLS_DATA = {
    "CS": {
        "common": [
            {"name": "Data Structures and Algorithms", "description": "Master fundamental DSA concepts", "group": None},
            {"name": "Object-Oriented Programming", "description": "Learn OOP principles using Java/Python", "group": None},
            {"name": "Database Management Systems", "description": "SQL, NoSQL, database design", "group": None},
            {"name": "Operating Systems Fundamentals", "description": "Core OS concepts", "group": None},
            {"name": "Computer Networks", "description": "Networking fundamentals", "group": None},
        ],
        "advancement": [
            {"name": "React.js", "description": "Modern frontend library", "group": "Web Developer"},
            {"name": "Node.js", "description": "Backend JavaScript runtime", "group": "Web Developer"},
            {"name": "FastAPI", "description": "Modern Python web framework", "group": "Web Developer"},
            {"name": "Django", "description": "Full-stack Python framework", "group": "Web Developer"},
            {"name": "MongoDB", "description": "NoSQL database", "group": "Web Developer"},
            
            {"name": "Ethical Hacking", "description": "Penetration testing and security", "group": "Cybersecurity"},
            {"name": "Network Security", "description": "Firewall and security protocols", "group": "Cybersecurity"},
            {"name": "Cryptography", "description": "Encryption and secure communication", "group": "Cybersecurity"},
            
            {"name": "Machine Learning", "description": "ML algorithms and models", "group": "Data Science"},
            {"name": "TensorFlow", "description": "Deep learning framework", "group": "Data Science"},
            {"name": "Data Analysis with Python", "description": "Pandas, NumPy analysis", "group": "Data Science"},
            
            {"name": "AWS Cloud Services", "description": "Amazon Web Services", "group": "Cloud Computing"},
            {"name": "Docker & Kubernetes", "description": "Container orchestration", "group": "Cloud Computing"},
            {"name": "CI/CD Pipelines", "description": "Automated deployment", "group": "Cloud Computing"},
            
            {"name": "Flutter", "description": "Cross-platform mobile development", "group": "Mobile Development"},
            {"name": "React Native", "description": "Mobile apps with React", "group": "Mobile Development"},
            {"name": "Android Development", "description": "Native Android apps", "group": "Mobile Development"},
            
            {"name": "Blockchain Fundamentals", "description": "Blockchain technology basics", "group": "Blockchain"},
            {"name": "Smart Contracts", "description": "Ethereum and Solidity", "group": "Blockchain"},
        ]
    },
    "IT": {
        "common": [
            {"name": "Programming Fundamentals", "description": "Core programming with Python/Java", "group": None},
            {"name": "Web Technologies", "description": "HTML, CSS, JavaScript basics", "group": None},
            {"name": "Database Systems", "description": "SQL and database design", "group": None},
            {"name": "Computer Networks Basics", "description": "Network protocols and IP", "group": None},
            {"name": "Software Engineering", "description": "SDLC and Agile", "group": None},
        ],
        "advancement": [
            {"name": "MERN Stack", "description": "MongoDB, Express, React, Node", "group": "Web Developer"},
            {"name": "PHP & Laravel", "description": "Backend web development", "group": "Web Developer"},
            {"name": "WordPress Development", "description": "CMS development", "group": "Web Developer"},
            
            {"name": "Network Administration", "description": "Advanced networking", "group": "Network Engineering"},
            {"name": "Cisco CCNA", "description": "Cisco networking certification", "group": "Network Engineering"},
            {"name": "Firewall Configuration", "description": "Network security setup", "group": "Network Engineering"},
            
            {"name": "Linux System Administration", "description": "Server management", "group": "System Administration"},
            {"name": "Windows Server", "description": "Microsoft server management", "group": "System Administration"},
            {"name": "Bash Scripting", "description": "Shell automation", "group": "System Administration"},
            
            {"name": "Figma", "description": "UI/UX design tool", "group": "UI/UX Designer"},
            {"name": "Adobe XD", "description": "Design and prototyping", "group": "UI/UX Designer"},
            {"name": "User Research", "description": "UX research methods", "group": "UI/UX Designer"},
            
            {"name": "Azure Cloud", "description": "Microsoft cloud platform", "group": "Cloud Services"},
            {"name": "Google Cloud Platform", "description": "GCP services", "group": "Cloud Services"},
        ]
    },
    "AI_DS": {
        "common": [
            {"name": "Python Programming", "description": "Master Python with NumPy, Pandas", "group": None},
            {"name": "Statistics and Probability", "description": "Statistical analysis", "group": None},
            {"name": "Data Structures", "description": "Essential DSA concepts", "group": None},
            {"name": "SQL for Data Analysis", "description": "Database queries", "group": None},
            {"name": "Mathematics for AI", "description": "Linear algebra and calculus", "group": None},
            {"name": "Data Visualization", "description": "Matplotlib, Seaborn, Plotly", "group": None},
        ],
        "advancement": [
            {"name": "Scikit-learn", "description": "Machine learning library", "group": "Machine Learning Engineer"},
            {"name": "PyTorch", "description": "Deep learning framework", "group": "Machine Learning Engineer"},
            {"name": "Model Deployment", "description": "ML model deployment", "group": "Machine Learning Engineer"},
            {"name": "XGBoost & LightGBM", "description": "Gradient boosting", "group": "Machine Learning Engineer"},
            
            {"name": "Apache Spark", "description": "Big data processing", "group": "Data Engineer"},
            {"name": "Apache Airflow", "description": "Workflow orchestration", "group": "Data Engineer"},
            {"name": "ETL Pipelines", "description": "Data pipeline design", "group": "Data Engineer"},
            
            {"name": "OpenCV", "description": "Computer vision library", "group": "Computer Vision"},
            {"name": "Object Detection (YOLO)", "description": "Real-time detection", "group": "Computer Vision"},
            {"name": "Image Segmentation", "description": "Image analysis", "group": "Computer Vision"},
            
            {"name": "NLTK & spaCy", "description": "NLP libraries", "group": "NLP Specialist"},
            {"name": "Transformers & BERT", "description": "Language models", "group": "NLP Specialist"},
            {"name": "Text Classification", "description": "Text analysis", "group": "NLP Specialist"},
            
            {"name": "Power BI", "description": "Business analytics tool", "group": "Business Intelligence"},
            {"name": "Tableau", "description": "Data visualization", "group": "Business Intelligence"},
            {"name": "Advanced SQL", "description": "Complex queries", "group": "Business Intelligence"},
            
            {"name": "Hadoop", "description": "Distributed storage", "group": "Big Data"},
            {"name": "Kafka", "description": "Stream processing", "group": "Big Data"},
        ]
    }
}


async def create_admin_user():
    """Create default admin user"""
    async with AsyncSessionLocal() as db:
        try:
            # Check if admin exists
            result = await db.execute(select(User).where(User.email == "admin@strack.com"))
            if result.scalar_one_or_none():
                print("⏭️  Admin user already exists")
                return
            
            password_hash = bcrypt.hashpw("admin123".encode(), bcrypt.gensalt()).decode()
            admin = User(
                email="admin@strack.com",
                password_hash=password_hash,
                name="System Administrator",
                role=UserRole.ADMIN
            )
            db.add(admin)
            await db.commit()
            print("✅ Admin user created (admin@strack.com / admin123)")
        except Exception as e:
            print(f"❌ Error creating admin: {e}")


async def create_career_groups():
    """Create career groups for all branches"""
    async with AsyncSessionLocal() as db:
        try:
            career_group_map = {}
            
            for branch, groups in CAREER_GROUPS.items():
                print(f"\n📁 Creating career groups for {branch}...")
                for group_data in groups:
                    # Check if exists
                    result = await db.execute(
                        select(CareerGroup).where(
                            CareerGroup.name == group_data["name"],
                            CareerGroup.branch == Branch[branch]
                        )
                    )
                    existing = result.scalar_one_or_none()
                    
                    if existing:
                        print(f"   ⏭️  {group_data['name']} already exists")
                        career_group_map[f"{branch}_{group_data['name']}"] = existing.id
                        continue
                    
                    career_group = CareerGroup(
                        name=group_data["name"],
                        description=group_data["description"],
                        branch=Branch[branch],
                        icon=group_data["icon"]
                    )
                    db.add(career_group)
                    await db.flush()
                    career_group_map[f"{branch}_{group_data['name']}"] = career_group.id
                    print(f"   ✅ Created: {group_data['icon']} {group_data['name']}")
            
            await db.commit()
            print(f"\n✅ Total career groups created: {len(career_group_map)}")
            return career_group_map
        except Exception as e:
            print(f"❌ Error creating career groups: {e}")
            return {}


async def create_skills(career_group_map):
    """Create skills with career group mapping"""
    async with AsyncSessionLocal() as db:
        try:
            total_added = 0
            
            for branch, skill_types in SKILLS_DATA.items():
                print(f"\n📚 Creating skills for {branch}...")
                
                # Common skills (no career group)
                print(f"   Common Skills:")
                for skill_data in skill_types["common"]:
                    result = await db.execute(
                        select(Skill).where(
                            Skill.name == skill_data["name"],
                            Skill.branch == Branch[branch]
                        )
                    )
                    if result.scalar_one_or_none():
                        print(f"      ⏭️  {skill_data['name']}")
                        continue
                    
                    skill = Skill(
                        name=skill_data["name"],
                        description=skill_data["description"],
                        skill_type=SkillType.COMMON,
                        branch=Branch[branch],
                        career_group_id=None
                    )
                    db.add(skill)
                    total_added += 1
                    print(f"      ✅ {skill_data['name']}")
                
                # Advancement skills (with career groups)
                print(f"   Advancement Skills:")
                for skill_data in skill_types["advancement"]:
                    result = await db.execute(
                        select(Skill).where(
                            Skill.name == skill_data["name"],
                            Skill.branch == Branch[branch]
                        )
                    )
                    if result.scalar_one_or_none():
                        print(f"      ⏭️  {skill_data['name']}")
                        continue
                    
                    # Get career group ID
                    career_group_id = None
                    if skill_data["group"]:
                        key = f"{branch}_{skill_data['group']}"
                        career_group_id = career_group_map.get(key)
                    
                    skill = Skill(
                        name=skill_data["name"],
                        description=skill_data["description"],
                        skill_type=SkillType.ADVANCEMENT,
                        branch=Branch[branch],
                        career_group_id=career_group_id
                    )
                    db.add(skill)
                    total_added += 1
                    group_name = f" → {skill_data['group']}" if skill_data['group'] else ""
                    print(f"      ✅ {skill_data['name']}{group_name}")
            
            await db.commit()
            print(f"\n✅ Total skills created: {total_added}")
        except Exception as e:
            print(f"❌ Error creating skills: {e}")


async def create_test_semester():
    """Create a test semester"""
    async with AsyncSessionLocal() as db:
        try:
            # Check if semester exists
            result = await db.execute(
                select(SemesterConfig).where(SemesterConfig.semester_number == 5)
            )
            if result.scalar_one_or_none():
                print("⏭️  Test semester already exists")
                return
            
            semester = SemesterConfig(
                semester_number=5,
                year=AcademicYear.TE,
                academic_year="2025-26",
                start_date=datetime.now(),
                end_date=datetime.now() + timedelta(days=120),
                skill_selection_enabled=True,
                is_active=True
            )
            db.add(semester)
            await db.commit()
            print("✅ Test semester created (Sem 5, TE, 2025-26)")
        except Exception as e:
            print(f"❌ Error creating semester: {e}")


async def main():
    print("=" * 80)
    print("🚀 SKILL MANAGEMENT SYSTEM - DATABASE INITIALIZATION")
    print("=" * 80)
    
    # Step 1: Create admin user
    print("\n📋 Step 1: Creating Admin User")
    print("-" * 80)
    await create_admin_user()
    
    # Step 2: Create career groups
    print("\n📋 Step 2: Creating Career Groups")
    print("-" * 80)
    career_group_map = await create_career_groups()
    
    # Step 3: Create skills
    print("\n📋 Step 3: Creating Skills")
    print("-" * 80)
    await create_skills(career_group_map)
    
    # Step 4: Create test semester
    print("\n📋 Step 4: Creating Test Semester")
    print("-" * 80)
    await create_test_semester()
    
    # Summary
    print("\n" + "=" * 80)
    print("✅ DATABASE INITIALIZATION COMPLETE!")
    print("=" * 80)
    print("\n📊 Summary:")
    print(f"   • Career Groups: {len(career_group_map)}")
    print(f"   • Total Skills: CS(~25) + IT(~20) + AI_DS(~25) ≈ 70 skills")
    print(f"   • Admin Login: admin@strack.com / admin123")
    print(f"   • Active Semester: Semester 5 (TE, 2025-26)")
    print("\n🎯 Next Steps:")
    print("   1. Login as admin")
    print("   2. Create more semesters if needed")
    print("   3. Register students")
    print("   4. Enable skill selection for students")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
