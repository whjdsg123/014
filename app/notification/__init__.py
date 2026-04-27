from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from flask_mail import Message
from app import db, mail
from app.models import (
    Notification, Asset, UsageRecord, Reservation,
    InventoryCheck, PurchaseOrder, User
)
from datetime import datetime, timedelta
from flask import current_app

notification = Blueprint('notification', __name__)

def send_notification(user_id, title, message, notification_type, related_id=None, related_type=None, send_email=False):
    notification_obj = Notification(
        user_id=user_id,
        title=title,
        message=message,
        notification_type=notification_type,
        related_id=related_id,
        related_type=related_type
    )
    db.session.add(notification_obj)
    db.session.commit()
    
    if send_email:
        user = User.query.get(user_id)
        if user and user.email:
            try:
                msg = Message(
                    title,
                    recipients=[user.email]
                )
                msg.body = message
                mail.send(msg)
                notification_obj.sent_via_email = True
                db.session.commit()
            except Exception as e:
                print(f"邮件发送失败: {e}")
    
    return notification_obj

def notify_admins(title, message, notification_type, related_id=None, related_type=None):
    admins = User.query.filter(User.role.in_(['admin', 'finance'])).all()
    for admin in admins:
        send_notification(
            admin.id,
            title,
            message,
            notification_type,
            related_id,
            related_type
        )

def check_depreciation_notification():
    notify_days = current_app.config.get('DEPRECIATION_NOTIFY_DAYS', 30)
    cutoff_date = datetime.now() + timedelta(days=notify_days)
    
    assets = Asset.query.filter(
        Asset.status != 'disposed',
        Asset.purchase_date != None
    ).all()
    
    for asset in assets:
        if asset.depreciable_years and asset.purchase_date:
            depreciation_end = asset.purchase_date + timedelta(days=asset.depreciable_years * 365)
            
            if depreciation_end <= cutoff_date and depreciation_end > datetime.now():
                existing = Notification.query.filter_by(
                    user_id=current_user.id if current_user.is_authenticated else 1,
                    related_id=asset.id,
                    related_type='depreciation_expiry'
                ).first()
                
                if not existing:
                    notify_admins(
                        f'折旧到期提醒: {asset.name}',
                        f'资产 {asset.name} (编码: {asset.asset_code}) 将在 {depreciation_end.strftime("%Y-%m-%d")} 折旧到期，距离现在还有 {notify_days} 天。',
                        'depreciation_reminder',
                        related_id=asset.id,
                        related_type='depreciation_expiry'
                    )

def check_inventory_reminder():
    notify_days = current_app.config.get('INVENTORY_NOTIFY_DAYS', 7)
    cutoff_date = datetime.now() + timedelta(days=notify_days)
    
    pending_checks = InventoryCheck.query.filter_by(
        status='draft'
    ).all()
    
    for check in pending_checks:
        if check.created_at:
            deadline = check.created_at + timedelta(days=notify_days)
            
            if deadline <= cutoff_date and deadline > datetime.now():
                notify_admins(
                    f'盘点提醒: {check.title}',
                    f'盘点单 {check.title} (单号: {check.check_number}) 需要在 {deadline.strftime("%Y-%m-%d")} 前完成，距离现在还有 {notify_days} 天。',
                    'inventory_reminder',
                    related_id=check.id,
                    related_type='inventory_pending'
                )

def check_overdue_reminder():
    overdue_days = current_app.config.get('OVERDUE_NOTIFY_DAYS', 3)
    cutoff_date = datetime.now() - timedelta(days=overdue_days)
    
    active_usages = UsageRecord.query.filter(
        UsageRecord.action == '领用',
        UsageRecord.end_time == None
    ).all()
    
    for usage in active_usages:
        if usage.start_time < cutoff_date:
            existing = Notification.query.filter_by(
                user_id=usage.user_id,
                related_id=usage.id,
                related_type='usage_overdue',
                is_read=False
            ).first()
            
            if not existing:
                overdue_duration = (datetime.now() - usage.start_time).days
                send_notification(
                    usage.user_id,
                    f'领用逾期提醒: {usage.asset.name}',
                    f'您领用的资产 {usage.asset.name} (编码: {usage.asset.asset_code}) 已领用 {overdue_duration} 天未归还，请尽快归还。',
                    'overdue_reminder',
                    related_id=usage.id,
                    related_type='usage_overdue'
                )

def check_reservation_reminder():
    cutoff_start = datetime.now()
    cutoff_end = datetime.now() + timedelta(hours=1)
    
    upcoming_reservations = Reservation.query.filter(
        Reservation.status == 'approved',
        Reservation.start_time >= cutoff_start,
        Reservation.start_time <= cutoff_end
    ).all()
    
    for reservation in upcoming_reservations:
        existing = Notification.query.filter_by(
            user_id=reservation.user_id,
            related_id=reservation.id,
            related_type='reservation_upcoming',
            is_read=False
        ).first()
        
        if not existing:
            time_remaining = int((reservation.start_time - datetime.now()).total_seconds() / 60)
            send_notification(
                reservation.user_id,
                f'预约提醒: {reservation.asset.name}',
                f'您预约的资产 {reservation.asset.name} 将在 {time_remaining} 分钟后开始使用，预约时间: {reservation.start_time.strftime("%Y-%m-%d %H:%M")} 至 {reservation.end_time.strftime("%Y-%m-%d %H:%M")}。',
                'reservation_reminder',
                related_id=reservation.id,
                related_type='reservation_upcoming'
            )

@notification.route('/list')
@login_required
def list_notifications():
    notifications = Notification.query.filter_by(
        user_id=current_user.id
    ).order_by(Notification.created_at.desc()).all()
    
    unread_count = Notification.query.filter_by(
        user_id=current_user.id,
        is_read=False
    ).count()
    
    return render_template('notification/list.html', 
                          notifications=notifications,
                          unread_count=unread_count)

@notification.route('/unread')
@login_required
def unread_notifications():
    notifications = Notification.query.filter_by(
        user_id=current_user.id,
        is_read=False
    ).order_by(Notification.created_at.desc()).all()
    
    return render_template('notification/unread.html', notifications=notifications)

@notification.route('/<int:notification_id>/read')
@login_required
def mark_as_read(notification_id):
    notification_obj = Notification.query.get_or_404(notification_id)
    
    if notification_obj.user_id != current_user.id and not current_user.is_admin():
        flash('您没有权限操作此通知。', 'danger')
        return redirect(url_for('notification.list_notifications'))
    
    notification_obj.is_read = True
    notification_obj.read_at = datetime.utcnow()
    db.session.commit()
    
    return redirect(notification_obj.message if notification_obj.related_type else url_for('notification.list_notifications'))

@notification.route('/mark_all_read')
@login_required
def mark_all_read():
    notifications = Notification.query.filter_by(
        user_id=current_user.id,
        is_read=False
    ).all()
    
    for n in notifications:
        n.is_read = True
        n.read_at = datetime.utcnow()
    
    db.session.commit()
    flash('所有通知已标记为已读。', 'success')
    return redirect(url_for('notification.list_notifications'))

@notification.route('/unread_count')
@login_required
def unread_count():
    count = Notification.query.filter_by(
        user_id=current_user.id,
        is_read=False
    ).count()
    
    return jsonify({
        'success': True,
        'unread_count': count
    })

@notification.route('/todos')
@login_required
def todos():
    todos_list = []
    
    if current_user.is_admin():
        pending_purchases = PurchaseOrder.query.filter_by(
            status='pending_approval'
        ).order_by(PurchaseOrder.created_at.desc()).all()
        
        for p in pending_purchases:
            todos_list.append({
                'type': 'purchase_approval',
                'title': f'申购单待审批: {p.title}',
                'url': url_for('asset.purchase_list'),
                'created_at': p.created_at
            })
        
        pending_disposals = Notification.query.filter_by(
            notification_type='disposal_request',
            is_read=False
        ).all()
        
        for n in pending_disposals:
            todos_list.append({
                'type': 'disposal_approval',
                'title': n.title,
                'url': url_for('asset.disposal_list'),
                'created_at': n.created_at
            })
    
    if current_user.is_finance() or current_user.is_admin():
        pending_inventories = InventoryCheck.query.filter_by(
            status='submitted',
            finance_review_status='pending'
        ).order_by(InventoryCheck.submitted_at.desc()).all()
        
        for i in pending_inventories:
            todos_list.append({
                'type': 'finance_review',
                'title': f'盘点单待财务审核: {i.title}',
                'url': url_for('inventory.finance_review', check_id=i.id),
                'created_at': i.submitted_at
            })
    
    if current_user.is_admin():
        pending_reservations = Reservation.query.filter_by(
            status='pending'
        ).order_by(Reservation.created_at.desc()).all()
        
        for r in pending_reservations:
            todos_list.append({
                'type': 'reservation_approval',
                'title': f'预约待审批: {r.asset.name}',
                'url': url_for('reservation.list_reservations'),
                'created_at': r.created_at
            })
    
    my_reservations = Reservation.query.filter_by(
        user_id=current_user.id,
        status='approved'
    ).filter(Reservation.start_time > datetime.now()).all()
    
    for r in my_reservations:
        todos_list.append({
            'type': 'upcoming_reservation',
            'title': f'预约即将开始: {r.asset.name}',
            'url': url_for('reservation.reservation_detail', reservation_id=r.id),
            'created_at': r.start_time,
            'is_upcoming': True
        })
    
    active_usages = UsageRecord.query.filter_by(
        user_id=current_user.id,
        action='领用',
        end_time=None
    ).all()
    
    for u in active_usages:
        todos_list.append({
            'type': 'active_usage',
            'title': f'正在使用中: {u.asset.name}',
            'url': url_for('asset.asset_detail', asset_id=u.asset_id),
            'created_at': u.start_time
        })
    
    todos_list.sort(key=lambda x: x['created_at'], reverse=True)
    
    return render_template('notification/todos.html', todos=todos_list)

@notification.route('/run_checks')
@login_required
def run_reminder_checks():
    if not current_user.is_admin():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('main.index'))
    
    check_depreciation_notification()
    check_inventory_reminder()
    check_overdue_reminder()
    check_reservation_reminder()
    
    flash('提醒检查完成。', 'success')
    return redirect(url_for('notification.list_notifications'))

@notification.route('/types')
@login_required
def notification_types():
    return render_template('notification/types.html')
