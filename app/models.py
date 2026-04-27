from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from app import db, login_manager

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, index=True)
    email = db.Column(db.String(120), unique=True, index=True)
    password_hash = db.Column(db.String(256))
    role = db.Column(db.String(20), default='user')
    department = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    assets = db.relationship('Asset', backref='custodian', lazy='dynamic')
    purchase_orders = db.relationship('PurchaseOrder', backref='creator', lazy='dynamic')
    reservations = db.relationship('Reservation', backref='user', lazy='dynamic')
    notifications = db.relationship('Notification', backref='user', lazy='dynamic')
    inventory_checks = db.relationship('InventoryCheck', backref='operator', lazy='dynamic')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def is_admin(self):
        return self.role == 'admin'

    def is_finance(self):
        return self.role == 'finance'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

class AssetCategory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text)
    depreciable_years = db.Column(db.Integer, default=5)
    is_high_value = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    assets = db.relationship('Asset', backref='category', lazy='dynamic')
    budgets = db.relationship('Budget', backref='category', lazy='dynamic')

class Asset(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    asset_code = db.Column(db.String(50), unique=True, index=True, nullable=False)
    name = db.Column(db.String(200), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('asset_category.id'))
    specification = db.Column(db.String(200))
    unit = db.Column(db.String(20))
    quantity = db.Column(db.Integer, default=1)
    unit_price = db.Column(db.Float, default=0.0)
    total_value = db.Column(db.Float, default=0.0)
    location = db.Column(db.String(200))
    status = db.Column(db.String(20), default='in_store')
    custodian_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    purchase_date = db.Column(db.DateTime)
    warranty_end = db.Column(db.DateTime)
    depreciable_years = db.Column(db.Integer, default=5)
    accumulated_depreciation = db.Column(db.Float, default=0.0)
    net_value = db.Column(db.Float, default=0.0)
    qr_code = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    purchase_order_id = db.Column(db.Integer, db.ForeignKey('purchase_order.id'))
    usage_records = db.relationship('UsageRecord', backref='asset', lazy='dynamic')
    maintenance_records = db.relationship('MaintenanceRecord', backref='asset', lazy='dynamic')
    disposal_records = db.relationship('DisposalRecord', backref='asset', lazy='dynamic')
    inventory_items = db.relationship('InventoryItem', backref='asset', lazy='dynamic')
    reservations = db.relationship('Reservation', backref='asset', lazy='dynamic')

class PurchaseOrder(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(50), unique=True, index=True, nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    creator_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    category_id = db.Column(db.Integer, db.ForeignKey('asset_category.id'))
    total_amount = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(20), default='draft')
    budget_frozen = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    approved_at = db.Column(db.DateTime)
    rejected_at = db.Column(db.DateTime)
    rejection_reason = db.Column(db.String(500))
    
    assets = db.relationship('Asset', backref='purchase_order', lazy='dynamic')
    items = db.relationship('PurchaseOrderItem', backref='order', lazy='dynamic')

class PurchaseOrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('purchase_order.id'))
    name = db.Column(db.String(200), nullable=False)
    specification = db.Column(db.String(200))
    quantity = db.Column(db.Integer, default=1)
    unit_price = db.Column(db.Float, default=0.0)
    total_price = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class UsageRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey('asset.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    action = db.Column(db.String(20), nullable=False)
    location = db.Column(db.String(200))
    start_time = db.Column(db.DateTime, default=datetime.utcnow)
    end_time = db.Column(db.DateTime)
    usage_duration = db.Column(db.Float, default=0.0)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User', backref='usage_records')

class MaintenanceRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey('asset.id'))
    report_user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    issue_description = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='pending')
    repair_description = db.Column(db.Text)
    cost = db.Column(db.Float, default=0.0)
    reported_at = db.Column(db.DateTime, default=datetime.utcnow)
    repaired_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    
    reporter = db.relationship('User', backref='maintenance_reports')

class DisposalRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey('asset.id'))
    disposal_type = db.Column(db.String(20), nullable=False)
    reason = db.Column(db.Text, nullable=False)
    disposal_value = db.Column(db.Float, default=0.0)
    operator_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    status = db.Column(db.String(20), default='pending')
    approved_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    approved_at = db.Column(db.DateTime)
    
    operator = db.relationship('User', foreign_keys=[operator_id], backref='disposal_ops')
    approver = db.relationship('User', foreign_keys=[approved_by], backref='disposal_approvals')

class Budget(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey('asset_category.id'))
    year = db.Column(db.Integer, nullable=False)
    month = db.Column(db.Integer)
    total_amount = db.Column(db.Float, default=0.0)
    used_amount = db.Column(db.Float, default=0.0)
    frozen_amount = db.Column(db.Float, default=0.0)
    remaining_amount = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    __table_args__ = (db.UniqueConstraint('category_id', 'year', 'month', name='_category_year_month_uc'),)

    def calculate_remaining(self):
        self.remaining_amount = self.total_amount - self.used_amount - self.frozen_amount
        return self.remaining_amount

class InventoryCheck(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    check_number = db.Column(db.String(50), unique=True, index=True, nullable=False)
    title = db.Column(db.String(200), nullable=False)
    operator_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    status = db.Column(db.String(20), default='draft')
    total_assets = db.Column(db.Integer, default=0)
    matched_count = db.Column(db.Integer, default=0)
    surplus_count = db.Column(db.Integer, default=0)
    shortage_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    submitted_at = db.Column(db.DateTime)
    finance_reviewed_at = db.Column(db.DateTime)
    finance_review_status = db.Column(db.String(20), default='pending')
    finance_review_notes = db.Column(db.Text)
    
    items = db.relationship('InventoryItem', backref='check', lazy='dynamic')

class InventoryItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    check_id = db.Column(db.Integer, db.ForeignKey('inventory_check.id'))
    asset_id = db.Column(db.Integer, db.ForeignKey('asset.id'))
    expected_quantity = db.Column(db.Integer, default=1)
    actual_quantity = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), default='pending')
    difference_type = db.Column(db.String(20))
    notes = db.Column(db.Text)
    is_duplicate = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Reservation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey('asset.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    purpose = db.Column(db.String(500), nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), default='pending')
    approved_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    scan_code = db.Column(db.String(100))
    actual_start_time = db.Column(db.DateTime)
    actual_end_time = db.Column(db.DateTime)
    usage_duration = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    approved_at = db.Column(db.DateTime)
    
    approver = db.relationship('User', foreign_keys=[approved_by], backref='reservation_approvals')

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(50), nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    related_id = db.Column(db.Integer)
    related_type = db.Column(db.String(50))
    sent_via_email = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    read_at = db.Column(db.DateTime)
