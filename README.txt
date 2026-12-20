SCHOOLDESK — SCHOOL MANAGEMENT SYSTEM (ACADEMIC MVP)
====================================================

Included modules:
- Role-based login: admin, teacher, student
- Admin: student and teacher records, fee payments, reports, notices
- Admin/Teacher: daily attendance and exam marks
- Student: own attendance percentage, own results, own recorded fee payments, notices
- CSV fee export (opens in Excel)

REQUIREMENTS
- Kali Linux
- Python 3
- Internet connection for first-time package installation

INSTALL
1. Open Terminal and enter the extracted project folder.
2. Create a virtual environment:
   python3 -m venv .venv
3. Activate it:
   source .venv/bin/activate
4. Install dependencies:
   pip install -r requirements.txt
5. Initialize database and demo users:
   flask --app app init-db
6. Run:
   python app.py
7. Open Firefox/Chrome at:
   http://127.0.0.1:5000

DEMO LOGINS
Admin:   admin / Admin@123
Teacher: teacher / Teacher@123
Student: student / Student@123

IMPORTANT
- This is a local academic MVP, not production-ready school software.
- Change SECRET_KEY and all demo passwords before deployment.
- Add CSRF protection, HTTPS, database backups, audit logs, account-management
  screens, password reset, stronger validation, and automated tests before real use.
- Passwords are stored as salted password hashes (not reversible AES encryption).
- The current fee module records payments; it does not implement fee plans,
  outstanding-balance calculation, payment gateway integration, or printable receipts.
- Teacher permissions are role-level in this starter. Add class/subject assignment
  checks before using it with real student data.
- The local SQLite database file is created as instance/school.db.
