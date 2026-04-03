from flask import Flask, request, jsonify, render_template, make_response
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from models import db, ma, Student, LaundryBatch, RoomSchedule, StudentInvite, Notification, DailyLaundryDetail, Announcement, StudentSchema, LaundryBatchSchema, RoomScheduleSchema, StudentInviteSchema, NotificationSchema, DailyLaundryDetailSchema, AnnouncementSchema
from laundry_store import ensure_data_file, getLaundryByToken, updateLaundryStatus, getAllLaundry, VALID_STATUSES
from utils import generate_qr_code
from datetime import datetime
import os
from marshmallow import ValidationError
from sqlalchemy import func

app = Flask(__name__)
CORS(app)

# SQLite setup
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'student.db')
app.config['SQLALCHEMY_BINDS'] = {
    'daily': 'sqlite:///' + os.path.join(basedir, 'daily.db')
}
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
ma.init_app(app)

# Schemas
student_schema = StudentSchema()
students_schema = StudentSchema(many=True)
batch_schema = LaundryBatchSchema()
batches_schema = LaundryBatchSchema(many=True)
schedule_schema = RoomScheduleSchema()
schedules_schema = RoomScheduleSchema(many=True)
invite_schema = StudentInviteSchema()
invites_schema = StudentInviteSchema(many=True)
notification_schema = NotificationSchema()
notifications_schema = NotificationSchema(many=True)
daily_detail_schema = DailyLaundryDetailSchema()
daily_details_schema = DailyLaundryDetailSchema(many=True)
announcement_schema = AnnouncementSchema()
announcements_schema = AnnouncementSchema(many=True)

# Create database tables
with app.app_context():
    db.create_all()
    db.create_all(bind_key='daily')

ensure_data_file()

def _today_str():
    return datetime.now().strftime('%Y-%m-%d')

def _parse_room_number(room_value):
    if room_value is None:
        return None
    room_str = str(room_value).strip()
    digits = ''.join([c for c in room_str if c.isdigit()])
    if not digits:
        return None
    return int(digits)

def _get_scheduled_rooms_for_date(date_str):
    schedules = RoomSchedule.query.filter_by(date=date_str).all()
    scheduled_rooms = set()
    for s in schedules:
        for r in range(s.room_start, s.room_end + 1):
            scheduled_rooms.add(r)
    return scheduled_rooms

def _get_scheduled_rooms_for_today():
    return _get_scheduled_rooms_for_date(_today_str())

def _create_notification(student_id, batch_id, status):
    messages = {
        "collected": "Your laundry has been collected.",
        "washing": "Your laundry is being washed.",
        "washed": "Your laundry has been washed and is ready.",
        "pickedUp": "Your laundry has been picked up. Thank you!"
    }
    message = messages.get(status)
    if not message:
        return None
    notification = Notification(
        student_id=student_id,
        batch_id=batch_id,
        status=status,
        message=message
    )
    db.session.add(notification)
    return notification

def _upsert_daily_detail(student_id, batch_id, status, room_number, notes=None):
    today = _today_str()
    detail = DailyLaundryDetail.query.filter_by(date=today, student_id=student_id).first()
    if not detail:
        detail = DailyLaundryDetail(
            date=today,
            student_id=student_id,
            batch_id=batch_id,
            status=status,
            room_number=room_number,
            notes=notes
        )
        db.session.add(detail)
    else:
        detail.batch_id = batch_id
        detail.status = status
        detail.room_number = room_number
        if notes:
            detail.notes = notes
    return detail

def _clear_daily_detail(student_id):
    DailyLaundryDetail.query.filter_by(date=_today_str(), student_id=student_id).delete()

# --- Frontend Routes ---
@app.route('/', methods=['GET'])
def index():
    return render_template('landing.html')

@app.route('/staff', methods=['GET'])
def staff_portal():
    return render_template('staff/dashboard.html')

@app.route('/student', methods=['GET'])
def student_portal():
    return render_template('student/home.html')

@app.route('/student/register', methods=['GET'])
def student_register():
    return render_template('student/register.html')

@app.route('/api/dashboard/summary', methods=['GET'])
def get_dashboard_summary():
    total_students = Student.query.count()
    active_batches = LaundryBatch.query.filter(LaundryBatch.status != 'pickedUp').count()
    pending_collection = LaundryBatch.query.filter_by(status='collected').count()
    in_washing = LaundryBatch.query.filter_by(status='washing').count()
    ready_for_pickup = LaundryBatch.query.filter_by(status='washed').count()
    
    today = _today_str()
    completed_today = LaundryBatch.query.filter(
        LaundryBatch.status == 'pickedUp',
        func.date(LaundryBatch.picked_up_at) == today
    ).count()

    return jsonify({
        "totalStudents": total_students,
        "activeBatches": active_batches,
        "pendingCollection": pending_collection,
        "inWashing": in_washing,
        "readyForPickup": ready_for_pickup,
        "completedToday": completed_today
    })

@app.route('/api/stats', methods=['GET'])
def get_stats_alias():
    return get_dashboard_summary()

@app.route('/api/daily-loads', methods=['GET'])
def get_daily_loads():
    details = DailyLaundryDetail.query.filter_by(date=_today_str()).order_by(DailyLaundryDetail.created_at.desc()).all()
    payload = daily_details_schema.dump(details)
    student_ids = [d["studentId"] for d in payload if d.get("studentId")]
    students = Student.query.filter(Student.id.in_(student_ids)).all() if student_ids else []
    student_map = {s.id: student_schema.dump(s) for s in students}
    for item in payload:
        item["student"] = student_map.get(item.get("studentId"))
    return jsonify(payload)

@app.route('/student/profile', methods=['GET'])
def student_profile():
    return render_template('student/profile.html')

@app.route('/student/submit', methods=['GET'])
def student_submit():
    return render_template('student/submit.html')

@app.route('/student/batches/<int:id>', methods=['GET'])
def student_batch_detail(id):
    return render_template('student/batch_detail.html', batch_id=id)

@app.route('/staff/students', methods=['GET'])
def staff_students():
    return render_template('staff/students.html')

@app.route('/staff/students/<int:id>', methods=['GET'])
def staff_student_detail(id):
    return render_template('staff/student_detail.html', student_id=id)

@app.route('/staff/scan', methods=['GET'])
def staff_scan():
    return render_template('staff/scan.html')

@app.route('/staff/schedules', methods=['GET'])
def staff_schedules():
    return render_template('staff/schedules.html')

@app.route('/staff/notifications', methods=['GET'])
def staff_notifications():
    return render_template('staff/notifications.html')

@app.route('/api/students/<int:id>', methods=['DELETE'])
def delete_student(id):
    student = Student.query.get_or_404(id)
    # Clean up related records to avoid FK issues in SQLite
    StudentInvite.query.filter_by(used_by_student_id=student.id).update(
        {"used_by_student_id": None, "used_at": None}
    )
    Notification.query.filter_by(student_id=student.id).delete()
    DailyLaundryDetail.query.filter_by(student_id=student.id).delete()
    LaundryBatch.query.filter_by(student_id=student.id).delete()
    db.session.delete(student)
    db.session.commit()
    return '', 204

import csv
from io import StringIO
from flask import make_response

@app.route('/api/students/export/csv', methods=['GET'])
def export_students_csv():
    students = Student.query.all()
    si = StringIO()
    cw = csv.writer(si)
    cw.writerow(['ID', 'Name', 'Reg No', 'Floor', 'Room', 'Phone', 'QR Code'])
    for s in students:
        cw.writerow([s.id, s.name, s.reg_no, s.floor, s.room_number, s.phone_number, s.qr_code])
    
    output = make_response(si.getvalue())
    output.headers["Content-Disposition"] = "attachment; filename=students.csv"
    output.headers["Content-type"] = "text/csv"
    return output

# --- Routes: Health ---
@app.route('/api/healthz', methods=['GET'])
def health():
    return jsonify({"status": "ok"})

# --- Routes: Socket.IO placeholder (prevents noisy 404s if a client still pings) ---
@app.route('/socket.io/', methods=['GET', 'POST'])
@app.route('/socket.io', methods=['GET', 'POST'])
def socketio_placeholder():
    return make_response('', 204)

# --- Routes: Students ---
@app.route('/api/students', methods=['GET'])
def list_students():
    students = Student.query.all()
    return jsonify(students_schema.dump(students))

@app.route('/api/students', methods=['POST'])
def create_student():
    try:
        data = request.json
        qr_code = generate_qr_code("student", data['regNo'])
        
        new_student = Student(
            name=data['name'],
            reg_no=data['regNo'],
            floor=data['floor'],
            room_number=data['roomNumber'],
            phone_number=data['phoneNumber'],
            qr_code=qr_code
        )
        db.session.add(new_student)
        db.session.commit()
        return jsonify(student_schema.dump(new_student)), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 400

@app.route('/api/student-invites', methods=['POST'])
def create_student_invite():
    qr_code = generate_qr_code("invite", str(int(datetime.now().timestamp())))
    invite = StudentInvite(qr_code=qr_code)
    db.session.add(invite)
    db.session.commit()
    return jsonify(invite_schema.dump(invite)), 201

@app.route('/api/student-invites/by-qr/<qr_code>', methods=['GET'])
def get_invite_by_qr(qr_code):
    invite = StudentInvite.query.filter_by(qr_code=qr_code).first()
    if not invite or invite.used_at:
        return jsonify({"error": "Invite not found or already used"}), 404
    return jsonify(invite_schema.dump(invite))

@app.route('/api/student-invites/claim', methods=['POST'])
def claim_student_invite():
    data = request.json
    qr_code = data.get('qrCode')
    invite = StudentInvite.query.filter_by(qr_code=qr_code).first()
    if not invite or invite.used_at:
        return jsonify({"error": "Invite not found or already used"}), 404

    existing = Student.query.filter_by(reg_no=data.get('regNo')).first()
    if existing:
        return jsonify({"error": "Reg No already exists"}), 400

    qr = generate_qr_code("student", data['regNo'])
    student = Student(
        name=data['name'],
        reg_no=data['regNo'],
        floor=data['floor'],
        room_number=data['roomNumber'],
        phone_number=data['phoneNumber'],
        qr_code=qr
    )
    db.session.add(student)
    db.session.flush()

    invite.used_at = datetime.now()
    invite.used_by_student_id = student.id

    db.session.commit()
    return jsonify(student_schema.dump(student)), 201

@app.route('/api/students/<int:id>', methods=['GET'])
def get_student(id):
    student = Student.query.get_or_404(id)
    return jsonify(student_schema.dump(student))

@app.route('/api/students/by-qr/<qr_code>', methods=['GET'])
def get_student_by_qr(qr_code):
    student = Student.query.filter_by(qr_code=qr_code).first_or_404()
    return jsonify(student_schema.dump(student))

@app.route('/api/students/by-qr/<qr_code>/collect', methods=['POST'])
def collect_from_student_qr(qr_code):
    student = Student.query.filter_by(qr_code=qr_code).first()
    if not student:
        return jsonify({"error": "Student not found"}), 404

    student_room = _parse_room_number(student.room_number)
    if student_room is None:
        return jsonify({"error": "Student room number is invalid."}), 400

    scheduled_rooms = _get_scheduled_rooms_for_today()
    if not scheduled_rooms:
        return jsonify({
            "error": "No rooms are scheduled for today.",
            "conflict": True,
            "scheduledRooms": [],
            "studentRoom": student_room
        }), 400
    if student_room not in scheduled_rooms:
        return jsonify({
            "error": f"Room {student_room} is not scheduled for today.",
            "conflict": True,
            "scheduledRooms": list(scheduled_rooms),
            "studentRoom": student_room
        }), 400

    existing = LaundryBatch.query.filter(
        LaundryBatch.student_id == student.id,
        LaundryBatch.status != 'pickedUp'
    ).first()
    if existing:
        return jsonify({"error": "Student already has an active laundry batch."}), 400

    data = request.json or {}
    notes = data.get('notes')

    qr_code_batch = generate_qr_code("batch", f"{student.id}-{int(datetime.now().timestamp())}")
    batch = LaundryBatch(
        student_id=student.id,
        qr_code=qr_code_batch,
        notes=notes,
        status='collected',
        collected_at=datetime.now()
    )
    db.session.add(batch)
    db.session.flush()

    _upsert_daily_detail(student.id, batch.id, "collected", student_room, notes=notes)
    _create_notification(student.id, batch.id, "collected")

    db.session.commit()
    return jsonify(batch_schema.dump(batch)), 201

@app.route('/api/students/by-qr/<qr_code>/status', methods=['POST'])
def update_status_by_student_qr(qr_code):
    student = Student.query.filter_by(qr_code=qr_code).first()
    if not student:
        return jsonify({"error": "Student not found"}), 404

    data = request.json or {}
    new_status = data.get('status')
    if new_status not in ['washing', 'washed', 'pickedUp']:
        return jsonify({"error": "Invalid status"}), 400

    batch = LaundryBatch.query.filter(
        LaundryBatch.student_id == student.id,
        LaundryBatch.status != 'pickedUp'
    ).order_by(LaundryBatch.created_at.desc()).first()
    if not batch:
        return jsonify({"error": "No active laundry batch for this student."}), 404

    now = datetime.now()
    batch.status = new_status
    if new_status == "washed": batch.washed_at = now
    if new_status == "pickedUp": batch.picked_up_at = now

    _create_notification(student.id, batch.id, new_status)
    student_room = _parse_room_number(student.room_number) or 0
    _upsert_daily_detail(student.id, batch.id, new_status, student_room)
    if new_status == "pickedUp":
        _clear_daily_detail(student.id)

    db.session.commit()
    return jsonify(batch_schema.dump(batch)), 200

@app.route('/api/students/<int:id>', methods=['PATCH'])
def update_student(id):
    student = Student.query.get_or_404(id)
    data = request.json
    
    if 'name' in data: student.name = data['name']
    if 'regNo' in data: student.reg_no = data['regNo']
    if 'floor' in data: student.floor = data['floor']
    if 'roomNumber' in data: student.room_number = data['roomNumber']
    if 'phoneNumber' in data: student.phone_number = data['phoneNumber']
    
    db.session.commit()
    return jsonify(student_schema.dump(student))

# --- Routes: Batches ---
@app.route('/api/batches', methods=['GET'])
def list_batches():
    status = request.args.get('status')
    student_id = request.args.get('studentId')
    query = LaundryBatch.query
    if status:
        query = query.filter_by(status=status)
    if student_id:
        query = query.filter_by(student_id=int(student_id))
    batches = query.order_by(LaundryBatch.created_at).all()
    return jsonify(batches_schema.dump(batches))

@app.route('/api/batches', methods=['POST'])
def create_batch():
    data = request.json or {}
    student_id = data.get('studentId')
    student = Student.query.get(student_id)
    if not student:
        return jsonify({"error": "Student not found"}), 404

    student_room = _parse_room_number(student.room_number)
    if student_room is None:
        return jsonify({"error": "Student room number is invalid."}), 400

    scheduled_rooms = _get_scheduled_rooms_for_today()
    if not scheduled_rooms:
        return jsonify({
            "error": "No rooms are scheduled for today.",
            "conflict": True,
            "scheduledRooms": [],
            "studentRoom": student_room
        }), 400
    if student_room not in scheduled_rooms:
        return jsonify({
            "error": f"Room {student_room} is not scheduled for today.",
            "conflict": True,
            "scheduledRooms": list(scheduled_rooms),
            "studentRoom": student_room
        }), 400
    
    qr_code = generate_qr_code("batch", f"{student.id}-{int(datetime.now().timestamp())}")
    new_batch = LaundryBatch(
        student_id=student.id,
        qr_code=qr_code,
        notes=data.get('notes'),
        status='collected',
        collected_at=datetime.now()
    )
    db.session.add(new_batch)
    db.session.flush()
    _upsert_daily_detail(student.id, new_batch.id, "collected", student_room, notes=data.get('notes'))
    _create_notification(student.id, new_batch.id, "collected")
    db.session.commit()
    return jsonify(batch_schema.dump(new_batch)), 201

@app.route('/api/batches/by-qr/<qr_code>', methods=['GET'])
def get_batch_by_qr(qr_code):
    batch = LaundryBatch.query.filter_by(qr_code=qr_code).first_or_404()
    return jsonify(batch_schema.dump(batch))

@app.route('/api/batches/<int:id>', methods=['GET'])
def get_batch(id):
    batch = LaundryBatch.query.get_or_404(id)
    return jsonify(batch_schema.dump(batch))

@app.route('/api/qr/resolve/<qr_code>', methods=['GET'])
def resolve_qr(qr_code):
    if qr_code.startswith('batch:'):
        batch = LaundryBatch.query.filter_by(qr_code=qr_code).first()
        if batch:
            return jsonify({"type": "batch", "batch": batch_schema.dump(batch)}), 200
        return jsonify({"error": "Batch not found"}), 404

    if qr_code.startswith('student:'):
        student = Student.query.filter_by(qr_code=qr_code).first()
        if student:
            return jsonify({"type": "student", "student": student_schema.dump(student)}), 200
        return jsonify({"error": "Student not found"}), 404

    if qr_code.startswith('invite:'):
        invite = StudentInvite.query.filter_by(qr_code=qr_code).first()
        if invite and not invite.used_at:
            return jsonify({"type": "invite", "invite": invite_schema.dump(invite)}), 200
        return jsonify({"error": "Invite not found or already used"}), 404

    return jsonify({"error": "Unknown QR type"}), 400

@app.route('/api/batches/<int:id>/status', methods=['PATCH'])
def update_batch_status(id):
    batch = LaundryBatch.query.get_or_404(id)
    data = request.json
    new_status = data['status']
    override = data.get('override', False)

    if new_status == "collected" and not override:
        student_room = _parse_room_number(batch.student.room_number)
        if student_room is None:
            return jsonify({"error": "Student room number is invalid."}), 400
        scheduled_rooms = _get_scheduled_rooms_for_today()
        if not scheduled_rooms:
            return jsonify({
                "error": "No rooms are scheduled for today.",
                "conflict": True,
                "scheduledRooms": [],
                "studentRoom": student_room
            }), 400
        if student_room not in scheduled_rooms:
            return jsonify({
                "error": f"Room {student_room} is not scheduled for today.",
                "conflict": True,
                "scheduledRooms": list(scheduled_rooms),
                "studentRoom": student_room
            }), 400

    now = datetime.now()
    batch.status = new_status
    if new_status == "collected": batch.collected_at = now
    if new_status == "washing": pass
    if new_status == "washed": batch.washed_at = now
    if new_status == "pickedUp": batch.picked_up_at = now
    
    _create_notification(batch.student_id, batch.id, new_status)
    student_room = _parse_room_number(batch.student.room_number) or 0
    _upsert_daily_detail(batch.student_id, batch.id, new_status, student_room)
    if new_status == "pickedUp":
        _clear_daily_detail(batch.student_id)
    db.session.commit()
    return jsonify(batch_schema.dump(batch))

# --- Routes: Schedules ---
@app.route('/api/schedules', methods=['GET'])
def list_schedules():
    schedules = RoomSchedule.query.all()
    return jsonify(schedules_schema.dump(schedules))

@app.route('/api/schedules/by-date', methods=['GET'])
def get_schedule_by_date():
    date = request.args.get('date')
    if not date:
        return jsonify({"error": "date query param is required"}), 400
    schedules = RoomSchedule.query.filter_by(date=date).all()
    return jsonify(schedules_schema.dump(schedules))

@app.route('/api/schedule/by-date', methods=['GET'])
def get_schedule_by_date_alias():
    return get_schedule_by_date()

@app.route('/api/schedules/today', methods=['GET'])
def get_today_schedule():
    today = _today_str()
    schedules = RoomSchedule.query.filter_by(date=today).all()
    return jsonify(schedules_schema.dump(schedules))

@app.route('/api/schedules', methods=['POST'])
def create_schedule():
    data = request.json
    new_schedule = RoomSchedule(
        date=data['date'],
        room_start=data['roomStart'],
        room_end=data['roomEnd']
    )
    db.session.add(new_schedule)
    db.session.commit()
    return jsonify(schedule_schema.dump(new_schedule)), 201

@app.route('/api/schedules/<int:id>', methods=['DELETE'])
def delete_schedule(id):
    schedule = RoomSchedule.query.get_or_404(id)
    db.session.delete(schedule)
    db.session.commit()
    return '', 204

@app.route('/api/notifications', methods=['GET'])
def list_notifications():
    student_id = request.args.get('studentId')
    query = Notification.query
    if student_id:
        query = query.filter_by(student_id=int(student_id))
    notifications = query.order_by(Notification.created_at.desc()).all()
    return jsonify(notifications_schema.dump(notifications))

@app.route('/api/laundry', methods=['GET'])
def list_laundry_records():
    block = request.args.get('block')
    status = request.args.get('status')
    return jsonify(getAllLaundry(block=block, status=status))

@app.route('/api/laundry/<token>', methods=['GET'])
def get_laundry_record(token):
    record = getLaundryByToken(token)
    if not record:
        return jsonify({"error": "Laundry record not found"}), 404
    return jsonify(record)

@app.route('/api/laundry/<token>/status', methods=['PATCH'])
def update_laundry_record_status(token):
    data = request.json or {}
    status = data.get('status')

    try:
        record = updateLaundryStatus(token, status)
    except ValueError as error:
        return jsonify({"error": str(error), "validStatuses": VALID_STATUSES}), 400

    if not record:
        return jsonify({"error": "Laundry record not found"}), 404

    return jsonify(record)

@app.route('/api/announcements', methods=['GET'])
def list_announcements():
    announcements = Announcement.query.order_by(Announcement.created_at.desc()).all()
    return jsonify(announcements_schema.dump(announcements))

@app.route('/api/announcements', methods=['POST'])
def create_announcement():
    data = request.json or {}
    title = (data.get('title') or '').strip()
    message = (data.get('message') or '').strip()

    if not title:
        return jsonify({"error": "Title is required"}), 400
    if not message:
        return jsonify({"error": "Message is required"}), 400

    announcement = Announcement(title=title, message=message)
    db.session.add(announcement)
    db.session.commit()
    return jsonify(announcement_schema.dump(announcement)), 201

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
