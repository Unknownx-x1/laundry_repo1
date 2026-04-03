from flask_sqlalchemy import SQLAlchemy
from flask_marshmallow import Marshmallow
from marshmallow import fields
from datetime import datetime
from sqlalchemy import func

db = SQLAlchemy()
ma = Marshmallow()

class Student(db.Model):
    __tablename__ = 'students'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, nullable=False)
    reg_no = db.Column(db.String, nullable=False, unique=True)
    floor = db.Column(db.Integer, nullable=False)
    room_number = db.Column(db.String, nullable=False)
    phone_number = db.Column(db.String, nullable=False)
    qr_code = db.Column(db.String, nullable=False, unique=True)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now())
    updated_at = db.Column(db.DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

class LaundryBatch(db.Model):
    __tablename__ = 'laundry_batches'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('students.id', ondelete='CASCADE'), nullable=False)
    qr_code = db.Column(db.String, nullable=False, unique=True)
    status = db.Column(db.String, nullable=False, default='pending')
    notes = db.Column(db.String)
    collected_at = db.Column(db.DateTime)
    washed_at = db.Column(db.DateTime)
    picked_up_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now())
    updated_at = db.Column(db.DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    student = db.relationship('Student', backref=db.backref('batches', lazy=True))

class RoomSchedule(db.Model):
    __tablename__ = 'room_schedules'
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.String, nullable=False)
    room_start = db.Column(db.Integer, nullable=False)
    room_end = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now())

class SystemSettings(db.Model):
    __tablename__ = 'system_settings'
    id = db.Column(db.Integer, primary_key=True)
    edit_window_open = db.Column(db.Boolean, nullable=False, default=False)
    updated_at = db.Column(db.DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

class StudentInvite(db.Model):
    __tablename__ = 'student_invites'
    id = db.Column(db.Integer, primary_key=True)
    qr_code = db.Column(db.String, nullable=False, unique=True)
    used_at = db.Column(db.DateTime)
    used_by_student_id = db.Column(db.Integer, db.ForeignKey('students.id'))
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now())

    used_by_student = db.relationship('Student', backref=db.backref('invite', uselist=False))

class Notification(db.Model):
    __tablename__ = 'notifications'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('students.id', ondelete='CASCADE'), nullable=False)
    batch_id = db.Column(db.Integer, db.ForeignKey('laundry_batches.id', ondelete='SET NULL'))
    status = db.Column(db.String, nullable=False)
    message = db.Column(db.String, nullable=False)
    read_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now())

    student = db.relationship('Student', backref=db.backref('notifications', lazy=True))
    batch = db.relationship('LaundryBatch', backref=db.backref('notifications', lazy=True))

class DailyLaundryDetail(db.Model):
    __tablename__ = 'daily_laundry_details'
    __bind_key__ = 'daily'
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.String, nullable=False)
    student_id = db.Column(db.Integer, nullable=False)
    batch_id = db.Column(db.Integer)
    status = db.Column(db.String, nullable=False)
    room_number = db.Column(db.Integer, nullable=False)
    notes = db.Column(db.String)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now())

# Schemas for serialization
class StudentSchema(ma.SQLAlchemyAutoSchema):
    class Meta:
        model = Student
        load_instance = True
        exclude = ('reg_no', 'room_number', 'phone_number', 'qr_code', 'created_at', 'updated_at')
    
    regNo = fields.String(attribute='reg_no', data_key='regNo')
    roomNumber = fields.String(attribute='room_number', data_key='roomNumber')
    phoneNumber = fields.String(attribute='phone_number', data_key='phoneNumber')
    qrCode = fields.String(attribute='qr_code', data_key='qrCode')
    createdAt = fields.DateTime(attribute='created_at', data_key='createdAt')
    updatedAt = fields.DateTime(attribute='updated_at', data_key='updatedAt')

class LaundryBatchSchema(ma.SQLAlchemyAutoSchema):
    class Meta:
        model = LaundryBatch
        load_instance = True
        include_fk = True
        exclude = ('student_id', 'qr_code', 'collected_at', 'washed_at', 'picked_up_at', 'created_at', 'updated_at')
    
    student = ma.Nested(StudentSchema)
    studentId = fields.Integer(attribute='student_id', data_key='studentId')
    qrCode = fields.String(attribute='qr_code', data_key='qrCode')
    collectedAt = fields.DateTime(attribute='collected_at', data_key='collectedAt')
    washedAt = fields.DateTime(attribute='washed_at', data_key='washedAt')
    pickedUpAt = fields.DateTime(attribute='picked_up_at', data_key='pickedUpAt')
    createdAt = fields.DateTime(attribute='created_at', data_key='createdAt')
    updatedAt = fields.DateTime(attribute='updated_at', data_key='updatedAt')

class RoomScheduleSchema(ma.SQLAlchemyAutoSchema):
    class Meta:
        model = RoomSchedule
        load_instance = True
        exclude = ('room_start', 'room_end', 'created_at')
    
    roomStart = fields.Integer(attribute='room_start', data_key='roomStart')
    roomEnd = fields.Integer(attribute='room_end', data_key='roomEnd')
    createdAt = fields.DateTime(attribute='created_at', data_key='createdAt')

class SystemSettingsSchema(ma.SQLAlchemyAutoSchema):
    class Meta:
        model = SystemSettings
        load_instance = True
        exclude = ('edit_window_open', 'updated_at')
        
    editWindowOpen = fields.Boolean(attribute='edit_window_open', data_key='editWindowOpen')
    updatedAt = fields.DateTime(attribute='updated_at', data_key='updatedAt')

class StudentInviteSchema(ma.SQLAlchemyAutoSchema):
    class Meta:
        model = StudentInvite
        load_instance = True
        exclude = ('qr_code', 'used_at', 'used_by_student_id', 'created_at')
    
    qrCode = fields.String(attribute='qr_code', data_key='qrCode')
    usedAt = fields.DateTime(attribute='used_at', data_key='usedAt')
    usedByStudentId = fields.Integer(attribute='used_by_student_id', data_key='usedByStudentId')
    createdAt = fields.DateTime(attribute='created_at', data_key='createdAt')

class NotificationSchema(ma.SQLAlchemyAutoSchema):
    class Meta:
        model = Notification
        load_instance = True
        exclude = ('student_id', 'batch_id', 'read_at', 'created_at')
    
    studentId = fields.Integer(attribute='student_id', data_key='studentId')
    batchId = fields.Integer(attribute='batch_id', data_key='batchId')
    readAt = fields.DateTime(attribute='read_at', data_key='readAt')
    createdAt = fields.DateTime(attribute='created_at', data_key='createdAt')

class DailyLaundryDetailSchema(ma.SQLAlchemyAutoSchema):
    class Meta:
        model = DailyLaundryDetail
        load_instance = True
        exclude = ('student_id', 'batch_id', 'room_number', 'created_at')
    
    studentId = fields.Integer(attribute='student_id', data_key='studentId')
    batchId = fields.Integer(attribute='batch_id', data_key='batchId')
    roomNumber = fields.Integer(attribute='room_number', data_key='roomNumber')
    createdAt = fields.DateTime(attribute='created_at', data_key='createdAt')
