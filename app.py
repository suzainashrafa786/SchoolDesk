from datetime import date
from functools import wraps
from io import StringIO
import csv
import os

from flask import Flask, render_template, request, redirect, url_for, flash, session, Response, abort
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get('SCHOOLDESK_SECRET_KEY', 'dev-only-change-this-secret-key'),
    SQLALCHEMY_DATABASE_URI='sqlite:///school.db',
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
)
db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=True)

class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    class_name = db.Column(db.String(30), nullable=False)
    roll_no = db.Column(db.String(30), nullable=False)
    guardian = db.Column(db.String(120), default='')
    phone = db.Column(db.String(30), default='')

class Teacher(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    subject = db.Column(db.String(80), nullable=False)
    class_name = db.Column(db.String(30), nullable=False)
    phone = db.Column(db.String(30), default='')

class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    day = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(10), nullable=False)
    student = db.relationship('Student')

class Fee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    paid_on = db.Column(db.Date, default=date.today)
    note = db.Column(db.String(150), default='')
    student = db.relationship('Student')

class FeePlan(db.Model):
    """A reusable class-wide or individual fee definition."""
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    class_name = db.Column(db.String(30), nullable=True)
    period = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    academic_year = db.Column(db.String(20), nullable=False)
    due_date = db.Column(db.Date, nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=True)
    student = db.relationship('Student')


class StudentFee(db.Model):
    """A fee obligation assigned to one student from a fee plan."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    plan_id = db.Column(db.Integer, db.ForeignKey('fee_plan.id'), nullable=False)
    total_amount = db.Column(db.Float, nullable=False)
    due_date = db.Column(db.Date, nullable=False)
    student = db.relationship('Student')
    plan = db.relationship('FeePlan')
    payments = db.relationship('FeePayment', backref='student_fee', lazy=True, cascade='all, delete-orphan')

    @property
    def paid_amount(self):
        return round(sum(p.amount for p in self.payments), 2)

    @property
    def balance(self):
        return round(max(0, self.total_amount - self.paid_amount), 2)

    @property
    def status(self):
        if self.balance <= 0:
            return 'Paid'
        if self.paid_amount > 0:
            return 'Partially paid'
        return 'Overdue' if self.due_date < date.today() else 'Unpaid'


class FeePayment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_fee_id = db.Column(db.Integer, db.ForeignKey('student_fee.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    paid_on = db.Column(db.Date, nullable=False, default=date.today)
    note = db.Column(db.String(150), default='')


class Result(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    subject = db.Column(db.String(80), nullable=False)
    exam = db.Column(db.String(80), nullable=False)
    marks = db.Column(db.Float, nullable=False)
    out_of = db.Column(db.Float, default=100)
    student = db.relationship('Student')

class Notice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_on = db.Column(db.Date, default=date.today)


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapper


def roles(*allowed):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if session.get('role') not in allowed:
                flash('You do not have permission to access that page.', 'error')
                return redirect(url_for('dashboard'))
            return fn(*args, **kwargs)
        return wrapper
    return decorator


@app.context_processor
def inject_user():
    return {'current_user': session, 'today': date.today().isoformat()}

@app.template_filter('grade')
def grade(value):
    if value >= 80: return 'A'
    if value >= 70: return 'B'
    if value >= 60: return 'C'
    if value >= 40: return 'D'
    return 'F'

@app.route('/')
def home():
    return redirect(url_for('dashboard') if 'user_id' in session else url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, request.form.get('password', '')):
            session.clear()
            session.update(user_id=user.id, username=user.username, role=user.role, student_id=user.student_id)
            return redirect(url_for('dashboard'))
        flash('Invalid username or password.', 'error')
    return render_template('login.html')

@app.route('/logout', methods=['POST'])
@login_required
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    role = session['role']
    notices = Notice.query.order_by(Notice.id.desc()).limit(4).all()
    if role == 'student':
        sid = session.get('student_id')
        student = db.session.get(Student, sid) if sid else None
        total = Attendance.query.filter_by(student_id=sid).count() if sid else 0
        present = Attendance.query.filter_by(student_id=sid, status='Present').count() if sid else 0
        pct = round(present * 100 / total, 1) if total else 0
        return render_template('dashboard.html', role=role, student=student, students=1 if student else 0,
            teachers=Teacher.query.count(), attendance_pct=pct, attendance_total=total,
            fees=Fee.query.filter_by(student_id=sid).order_by(Fee.id.desc()).all() if sid else [],
            results=Result.query.filter_by(student_id=sid).order_by(Result.id.desc()).all() if sid else [], notices=notices)
    total_att = Attendance.query.count()
    present_att = Attendance.query.filter_by(status='Present').count()
    pct = round(present_att * 100 / total_att, 1) if total_att else 0
    low_ids = []
    for s in Student.query.all():
        records = Attendance.query.filter_by(student_id=s.id).all()
        if records and sum(a.status == 'Present' for a in records) * 100 / len(records) < 75:
            low_ids.append(s.id)
    return render_template('dashboard.html', role=role, student=None,
        students=Student.query.count(), teachers=Teacher.query.count(), attendance_pct=pct,
        attendance_total=total_att, fees=[], results=[], notices=notices,
        fee_total=sum(f.amount for f in Fee.query.all()), low_attendance=len(low_ids))

@app.route('/students', methods=['GET', 'POST'])
@roles('admin')
def students():
    if request.method == 'POST':
        name = request.form.get('name', '').strip(); cls = request.form.get('class_name', '').strip(); roll = request.form.get('roll_no', '').strip()
        if not name or not cls or not roll:
            flash('Name, class and roll number are required.', 'error')
        elif Student.query.filter_by(class_name=cls, roll_no=roll).first():
            flash('That roll number already exists in this class.', 'error')
        else:
            db.session.add(Student(name=name, class_name=cls, roll_no=roll,
                guardian=request.form.get('guardian','').strip(), phone=request.form.get('phone','').strip()))
            db.session.commit(); flash('Student added successfully.', 'success')
        return redirect(url_for('students'))
    q = request.args.get('q', '').strip()
    query = Student.query
    if q:
        query = query.filter(db.or_(Student.name.ilike(f'%{q}%'), Student.class_name.ilike(f'%{q}%'), Student.roll_no.ilike(f'%{q}%')))
    return render_template('students.html', students=query.order_by(Student.class_name, Student.roll_no).all(), q=q)

@app.route('/students/<int:sid>/edit', methods=['GET', 'POST'])
@roles('admin')
def edit_student(sid):
    student = db.get_or_404(Student, sid)
    if request.method == 'POST':
        name=request.form.get('name','').strip(); cls=request.form.get('class_name','').strip(); roll=request.form.get('roll_no','').strip()
        duplicate = Student.query.filter(Student.id != sid, Student.class_name == cls, Student.roll_no == roll).first()
        if not name or not cls or not roll or duplicate:
            flash('Enter valid details. Roll number must be unique within the class.', 'error')
        else:
            student.name=name; student.class_name=cls; student.roll_no=roll
            student.guardian=request.form.get('guardian','').strip(); student.phone=request.form.get('phone','').strip()
            db.session.commit(); flash('Student details updated.', 'success'); return redirect(url_for('students'))
    return render_template('edit_student.html', student=student)

@app.route('/students/<int:sid>/delete', methods=['POST'])
@roles('admin')
def delete_student(sid):
    s = db.session.get(Student, sid)
    if s:
        User.query.filter_by(student_id=sid).delete(); Attendance.query.filter_by(student_id=sid).delete()
        Fee.query.filter_by(student_id=sid).delete(); Result.query.filter_by(student_id=sid).delete()
        for student_fee in StudentFee.query.filter_by(student_id=sid).all(): db.session.delete(student_fee)
        for custom_plan in FeePlan.query.filter_by(student_id=sid).all(): db.session.delete(custom_plan)
        db.session.delete(s); db.session.commit(); flash('Student and linked records deleted.', 'success')
    return redirect(url_for('students'))

@app.route('/teachers', methods=['GET', 'POST'])
@roles('admin')
def teachers():
    if request.method == 'POST':
        db.session.add(Teacher(name=request.form['name'].strip(), subject=request.form['subject'].strip(),
            class_name=request.form['class_name'].strip(), phone=request.form.get('phone','').strip()))
        db.session.commit(); flash('Teacher added successfully.', 'success'); return redirect(url_for('teachers'))
    q=request.args.get('q','').strip(); query=Teacher.query
    if q: query=query.filter(db.or_(Teacher.name.ilike(f'%{q}%'), Teacher.subject.ilike(f'%{q}%'), Teacher.class_name.ilike(f'%{q}%')))
    return render_template('teachers.html', teachers=query.order_by(Teacher.name).all(), q=q)

@app.route('/teachers/<int:tid>/delete', methods=['POST'])
@roles('admin')
def delete_teacher(tid):
    teacher=db.get_or_404(Teacher,tid); db.session.delete(teacher); db.session.commit()
    flash('Teacher record deleted.', 'success'); return redirect(url_for('teachers'))

@app.route('/attendance', methods=['GET', 'POST'])
@roles('admin', 'teacher')
def attendance():
    classes=sorted({s.class_name for s in Student.query.all()})
    selected=request.values.get('class_name', classes[0] if classes else '')
    day_text=request.values.get('day', date.today().isoformat())
    try: selected_day=date.fromisoformat(day_text)
    except ValueError: selected_day=date.today(); day_text=selected_day.isoformat(); flash('Invalid date; showing today.', 'error')
    roster=Student.query.filter_by(class_name=selected).order_by(Student.roll_no).all()
    if request.method == 'POST':
        for s in roster:
            status=request.form.get(f'student_{s.id}', 'Absent')
            if status not in ('Present','Absent'): status='Absent'
            record=Attendance.query.filter_by(student_id=s.id, day=selected_day).first()
            if record: record.status=status
            else: db.session.add(Attendance(student_id=s.id, day=selected_day, status=status))
        db.session.commit(); flash('Attendance saved successfully.', 'success')
    existing={a.student_id:a.status for a in Attendance.query.filter_by(day=selected_day).all()}
    present=sum(existing.get(s.id)=='Present' for s in roster); absent=sum(existing.get(s.id)=='Absent' for s in roster)
    return render_template('attendance.html', roster=roster, classes=classes, selected=selected, day=day_text,
        existing=existing, present=present, absent=absent, total=len(roster))

@app.route('/fees', methods=['GET', 'POST'])
@roles('admin')
def fees():
    # Keep the original Fee payment form working for historical/simple receipts.
    if request.method == 'POST' and request.form.get('action') == 'legacy_payment':
        try:
            sid=int(request.form['student_id']); amount=float(request.form['amount']); paid_on=date.fromisoformat(request.form['paid_on'])
            if amount <= 0 or not db.session.get(Student,sid): raise ValueError
        except (ValueError, KeyError):
            flash('Select a student and enter a valid positive amount and date.', 'error'); return redirect(url_for('fees'))
        fee=Fee(student_id=sid, amount=amount, paid_on=paid_on, note=request.form.get('note','').strip())
        db.session.add(fee); db.session.commit(); flash(f'Payment recorded. Receipt #{fee.id} generated.', 'success')
        return redirect(url_for('fee_receipt', fid=fee.id))

    if request.method == 'POST' and request.form.get('action') == 'create_plan':
        try:
            title=request.form['title'].strip(); period=request.form['period']; amount=float(request.form['amount'])
            academic_year=request.form['academic_year'].strip(); due_date=date.fromisoformat(request.form['due_date'])
            class_name=request.form.get('class_name','').strip() or None
            student_id=int(request.form['student_id']) if request.form.get('student_id') else None
            if not title or amount <= 0 or period not in ('Monthly','Quarterly','Term-wise','Annual','Custom') or not academic_year: raise ValueError
            if student_id and not db.session.get(Student, student_id): raise ValueError
            if not student_id and not class_name: raise ValueError
            plan=FeePlan(title=title, period=period, amount=amount, academic_year=academic_year,
                         due_date=due_date, class_name=class_name, student_id=student_id)
            db.session.add(plan); db.session.flush()
            targets=[db.session.get(Student, student_id)] if student_id else Student.query.filter_by(class_name=class_name).all()
            made=0
            for student in targets:
                if student and not StudentFee.query.filter_by(student_id=student.id, plan_id=plan.id).first():
                    db.session.add(StudentFee(student_id=student.id, plan_id=plan.id, total_amount=amount, due_date=due_date)); made += 1
            if made == 0:
                db.session.rollback(); flash('No matching students found, or this fee plan was already assigned.', 'error')
            else:
                db.session.commit(); flash(f'Fee plan created and assigned to {made} student(s).', 'success')
        except (ValueError, KeyError):
            db.session.rollback(); flash('Enter a valid fee plan, amount, academic year and due date.', 'error')
        return redirect(url_for('fees'))

    if request.method == 'POST' and request.form.get('action') == 'record_new_payment':
        try:
            due=db.get_or_404(StudentFee, int(request.form['student_fee_id']))
            amount=float(request.form['amount']); paid_on=date.fromisoformat(request.form['paid_on'])
            if amount <= 0 or amount > due.balance or due.balance <= 0: raise ValueError
            payment=FeePayment(student_fee_id=due.id, amount=amount, paid_on=paid_on, note=request.form.get('note','').strip())
            db.session.add(payment); db.session.commit()
            flash(f'Payment recorded. New receipt #{payment.id} generated.', 'success')
            return redirect(url_for('new_fee_receipt', pid=payment.id))
        except (ValueError, KeyError):
            db.session.rollback(); flash('Payment must be positive and cannot exceed the outstanding balance.', 'error')
            return redirect(url_for('fees'))

    dues=StudentFee.query.order_by(StudentFee.due_date, StudentFee.id).all()
    legacy=Fee.query.order_by(Fee.id.desc()).all()
    return render_template('fees.html', students=Student.query.order_by(Student.name).all(), fees=legacy,
        total_collected=round(sum(f.amount for f in legacy),2), plans=FeePlan.query.order_by(FeePlan.id.desc()).all(),
        dues=dues, new_collected=round(sum(d.paid_amount for d in dues),2),
        new_due=round(sum(d.balance for d in dues),2))

@app.route('/fees/receipt/<int:fid>')
@roles('admin')
def fee_receipt(fid):
    return render_template('receipt.html', fee=db.get_or_404(Fee,fid))

@app.route('/fees/new-receipt/<int:pid>')
@roles('admin')
def new_fee_receipt(pid):
    payment=db.get_or_404(FeePayment,pid)
    return render_template('fee_payment_receipt.html', payment=payment)

@app.route('/results', methods=['GET', 'POST'])
@roles('admin', 'teacher')
def results():
    if request.method == 'POST':
        try:
            sid=int(request.form['student_id']); marks=float(request.form['marks']); out_of=float(request.form['out_of'])
            if not db.session.get(Student,sid) or out_of <= 0 or marks < 0 or marks > out_of: raise ValueError
        except (ValueError, KeyError):
            flash('Enter valid marks: marks must be between zero and the maximum marks.', 'error'); return redirect(url_for('results'))
        db.session.add(Result(student_id=sid, subject=request.form['subject'].strip(), exam=request.form['exam'].strip(), marks=marks, out_of=out_of))
        db.session.commit(); flash('Result saved successfully.', 'success'); return redirect(url_for('results'))
    return render_template('results.html', students=Student.query.order_by(Student.name).all(), results=Result.query.order_by(Result.id.desc()).all())

@app.route('/notices', methods=['GET', 'POST'])
@login_required
def notices():
    if request.method == 'POST':
        if session['role'] != 'admin': flash('Only admin can publish notices.', 'error')
        else:
            db.session.add(Notice(title=request.form['title'].strip(), body=request.form['body'].strip()))
            db.session.commit(); flash('Notice published.', 'success')
        return redirect(url_for('notices'))
    return render_template('notices.html', notices=Notice.query.order_by(Notice.id.desc()).all())

@app.route('/notices/<int:nid>/delete', methods=['POST'])
@roles('admin')
def delete_notice(nid):
    notice=db.get_or_404(Notice,nid); db.session.delete(notice); db.session.commit()
    flash('Notice deleted.', 'success'); return redirect(url_for('notices'))

@app.route('/reports')
@roles('admin')
def reports():
    fees=Fee.query.all(); records=Attendance.query.all(); present=sum(a.status=='Present' for a in records)
    return render_template('reports.html', students=Student.query.count(), teachers=Teacher.query.count(),
        attendance=len(records), present=present, attendance_pct=round(present*100/len(records),1) if records else 0,
        fees=fees, results=Result.query.count())

def csv_response(filename, headers, rows):
    stream=StringIO(); writer=csv.writer(stream); writer.writerow(headers); writer.writerows(rows)
    return Response('\ufeff'+stream.getvalue(), mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename={filename}'})

@app.route('/reports/fees.csv')
@roles('admin')
def fee_csv():
    rows=[[f.student.name, f.student.class_name, f.amount, f.paid_on, f.note] for f in Fee.query.order_by(Fee.id).all()]
    return csv_response('school_fee_report.csv',['Student','Class','Amount','Paid on','Note'],rows)

@app.route('/reports/attendance.csv')
@roles('admin')
def attendance_csv():
    rows=[[a.student.name,a.student.class_name,a.student.roll_no,a.day,a.status] for a in Attendance.query.order_by(Attendance.day,a.student_id).all()]
    return csv_response('school_attendance_report.csv',['Student','Class','Roll number','Date','Status'],rows)

@app.route('/reports/results.csv')
@roles('admin')
def results_csv():
    rows=[[r.student.name,r.student.class_name,r.exam,r.subject,r.marks,r.out_of,round(r.marks*100/r.out_of,1)] for r in Result.query.order_by(Result.id).all()]
    return csv_response('school_results_report.csv',['Student','Class','Exam','Subject','Marks','Maximum','Percentage'],rows)

@app.cli.command('init-db')
def init_db():
    db.create_all()
    if not User.query.filter_by(username='admin').first(): db.session.add(User(username='admin',password_hash=generate_password_hash('Admin@123'),role='admin'))
    if not User.query.filter_by(username='teacher').first(): db.session.add(User(username='teacher',password_hash=generate_password_hash('Teacher@123'),role='teacher'))
    if not User.query.filter_by(username='student').first():
        s=Student(name='Demo Student',class_name='10',roll_no='01',guardian='Parent',phone=''); db.session.add(s); db.session.flush()
        db.session.add(User(username='student',password_hash=generate_password_hash('Student@123'),role='student',student_id=s.id))
    db.session.commit(); print('Database initialized. Existing records were preserved.')

if __name__ == '__main__':
    with app.app_context(): db.create_all()
    app.run(host='127.0.0.1',port=5000,debug=False)
