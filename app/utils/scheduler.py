from flask_apscheduler import APScheduler
from datetime import datetime, timedelta
from app import db
from app.models import (
    Notification, User, Asset, UsageRecord, Reservation,
    InventoryCheck, PurchaseOrder
)

scheduler = APScheduler()

def check_depreciation_notification(app):
    with app.app_context():
        notify_days = app.config.get('DEPRECIATION_NOTIFY_DAYS', 30)
        cutoff_date = datetime.now() + timedelta(days=notify_days)
        
        assets = Asset.query.filter(
            Asset.status != 'disposed',
            Asset.purchase_date != None
        ).all()
        
        for asset in assets:
            if asset.depreciable_years and asset.purchase_date:
                depreciation_end = asset.purchase_date + timedelta(days=asset.depreciable_years * 365)
                
                if depreciation_end <= cutoff_date and depreciation_end > datetime.now():
                    existing = Notification.query.filter(
                        Notification.related_id == asset.id,
                        Notification.related_type == 'depreciation_expiry',
                        Notification.created_at >= datetime.now() - timedelta(hours=24)
                    ).first()
                    
                    if not existing:
                        admins = User.query.filter(
                            User.role.in_(['admin', 'finance'])
                        ).all()
                        
                        for admin in admins:
                            notification = Notification(
                                user_id=admin.id,
                                title=f'折旧到期提醒: {asset.name}',
                                message=f'资产 {asset.name} (编码: {asset.asset_code}) 将在 {depreciation_end.strftime("%Y-%m-%d")} 折旧到期，距离现在还有 {notify_days} 天。',
                                notification_type='depreciation_reminder',
                                related_id=asset.id,
                                related_type='depreciation_expiry'
                            )
                            db.session.add(notification)
                        
                        db.session.commit()
                        print(f"[{datetime.now()}] 折旧提醒已发送: {asset.name}")

def check_inventory_reminder(app):
    with app.app_context():
        notify_days = app.config.get('INVENTORY_NOTIFY_DAYS', 7)
        cutoff_date = datetime.now() + timedelta(days=notify_days)
        
        pending_checks = InventoryCheck.query.filter_by(
            status='draft'
        ).all()
        
        for check in pending_checks:
            if check.created_at:
                deadline = check.created_at + timedelta(days=notify_days)
                
                if deadline <= cutoff_date and deadline > datetime.now():
                    existing = Notification.query.filter(
                        Notification.related_id == check.id,
                        Notification.related_type == 'inventory_pending',
                        Notification.created_at >= datetime.now() - timedelta(hours=24)
                    ).first()
                    
                    if not existing:
                        admins = User.query.filter(
                            User.role.in_(['admin', 'finance'])
                        ).all()
                        
                        for admin in admins:
                            notification = Notification(
                                user_id=admin.id,
                                title=f'盘点提醒: {check.title}',
                                message=f'盘点单 {check.title} (单号: {check.check_number}) 需要在 {deadline.strftime("%Y-%m-%d")} 前完成，距离现在还有 {notify_days} 天。',
                                notification_type='inventory_reminder',
                                related_id=check.id,
                                related_type='inventory_pending'
                            )
                            db.session.add(notification)
                        
                        db.session.commit()
                        print(f"[{datetime.now()}] 盘点提醒已发送: {check.title}")

def check_overdue_reminder(app):
    with app.app_context():
        overdue_days = app.config.get('OVERDUE_NOTIFY_DAYS', 3)
        cutoff_date = datetime.now() - timedelta(days=overdue_days)
        
        active_usages = UsageRecord.query.filter(
            UsageRecord.action == '领用',
            UsageRecord.end_time == None
        ).all()
        
        for usage in active_usages:
            if usage.start_time < cutoff_date:
                existing = Notification.query.filter(
                    Notification.user_id == usage.user_id,
                    Notification.related_id == usage.id,
                    Notification.related_type == 'usage_overdue',
                    Notification.is_read == False
                ).first()
                
                if not existing:
                    overdue_duration = (datetime.now() - usage.start_time).days
                    notification = Notification(
                        user_id=usage.user_id,
                        title=f'领用逾期提醒: {usage.asset.name}',
                        message=f'您领用的资产 {usage.asset.name} (编码: {usage.asset.asset_code}) 已领用 {overdue_duration} 天未归还，请尽快归还。',
                        notification_type='overdue_reminder',
                        related_id=usage.id,
                        related_type='usage_overdue'
                    )
                    db.session.add(notification)
                    db.session.commit()
                    print(f"[{datetime.now()}] 领用逾期提醒已发送: {usage.asset.name}")

def check_reservation_reminder(app):
    with app.app_context():
        cutoff_start = datetime.now()
        cutoff_end = datetime.now() + timedelta(hours=1)
        
        upcoming_reservations = Reservation.query.filter(
            Reservation.status == 'approved',
            Reservation.start_time >= cutoff_start,
            Reservation.start_time <= cutoff_end
        ).all()
        
        for reservation in upcoming_reservations:
            existing = Notification.query.filter(
                Notification.user_id == reservation.user_id,
                Notification.related_id == reservation.id,
                Notification.related_type == 'reservation_upcoming',
                Notification.created_at >= datetime.now() - timedelta(minutes=30)
            ).first()
            
            if not existing:
                time_remaining = int((reservation.start_time - datetime.now()).total_seconds() / 60)
                notification = Notification(
                    user_id=reservation.user_id,
                    title=f'预约提醒: {reservation.asset.name}',
                    message=f'您预约的资产 {reservation.asset.name} 将在 {time_remaining} 分钟后开始使用，预约时间: {reservation.start_time.strftime("%Y-%m-%d %H:%M")} 至 {reservation.end_time.strftime("%Y-%m-%d %H:%M")}。',
                    notification_type='reservation_reminder',
                    related_id=reservation.id,
                    related_type='reservation_upcoming'
                )
                db.session.add(notification)
                db.session.commit()
                print(f"[{datetime.now()}] 预约提醒已发送: {reservation.asset.name}")

def check_purchase_order_reminder(app):
    with app.app_context():
        pending_orders = PurchaseOrder.query.filter_by(
            status='pending_approval'
        ).all()
        
        for order in pending_orders:
            if order.created_at and (datetime.now() - order.created_at).total_seconds() > 3600:
                existing = Notification.query.filter(
                    Notification.related_id == order.id,
                    Notification.related_type == 'purchase_pending',
                    Notification.created_at >= datetime.now() - timedelta(hours=24)
                ).first()
                
                if not existing:
                    admins = User.query.filter(
                        User.role == 'admin'
                    ).all()
                    
                    for admin in admins:
                        notification = Notification(
                            user_id=admin.id,
                            title=f'申购单待审批: {order.title}',
                            message=f'申购单 {order.title} (单号: {order.order_number}) 等待审批，申请金额: ¥{order.total_amount:,.2f}。',
                            notification_type='purchase_reminder',
                            related_id=order.id,
                            related_type='purchase_pending'
                        )
                        db.session.add(notification)
                    
                    db.session.commit()
                    print(f"[{datetime.now()}] 申购单待审批提醒已发送: {order.title}")

def check_finance_review_reminder(app):
    with app.app_context():
        pending_reviews = InventoryCheck.query.filter_by(
            status='submitted',
            finance_review_status='pending'
        ).all()
        
        for check in pending_reviews:
            if check.submitted_at and (datetime.now() - check.submitted_at).total_seconds() > 3600:
                existing = Notification.query.filter(
                    Notification.related_id == check.id,
                    Notification.related_type == 'finance_review',
                    Notification.created_at >= datetime.now() - timedelta(hours=24)
                ).first()
                
                if not existing:
                    finance_users = User.query.filter(
                        User.role.in_(['finance', 'admin'])
                    ).all()
                    
                    for user in finance_users:
                        notification = Notification(
                            user_id=user.id,
                            title=f'盘点单待财务审核: {check.title}',
                            message=f'盘点单 {check.title} (单号: {check.check_number}) 等待财务审核。盘盈: {check.surplus_count} 项，盘亏: {check.shortage_count} 项。',
                            notification_type='finance_reminder',
                            related_id=check.id,
                            related_type='finance_review'
                        )
                        db.session.add(notification)
                    
                    db.session.commit()
                    print(f"[{datetime.now()}] 财务审核提醒已发送: {check.title}")

def check_reservation_overdue(app):
    with app.app_context():
        now = datetime.now()
        overdue_reservations = Reservation.query.filter(
            Reservation.status == 'approved',
            Reservation.end_time < now
        ).all()
        
        for reservation in overdue_reservations:
            existing = Notification.query.filter(
                Notification.user_id == reservation.user_id,
                Notification.related_id == reservation.id,
                Notification.related_type == 'reservation_overdue',
                Notification.is_read == False
            ).first()
            
            if not existing:
                overdue_hours = int((now - reservation.end_time).total_seconds() / 3600)
                notification = Notification(
                    user_id=reservation.user_id,
                    title=f'预约逾期提醒: {reservation.asset.name}',
                    message=f'您预约的资产 {reservation.asset.name} 应在 {reservation.end_time.strftime("%Y-%m-%d %H:%M")} 归还，现已逾期 {overdue_hours} 小时。请尽快归还资产。',
                    notification_type='overdue_reminder',
                    related_id=reservation.id,
                    related_type='reservation_overdue'
                )
                db.session.add(notification)
                db.session.commit()
                print(f"[{datetime.now()}] 预约逾期提醒已发送: {reservation.asset.name}")

def run_all_checks(app):
    print(f"[{datetime.now()}] 开始执行定时提醒检查...")
    check_depreciation_notification(app)
    check_inventory_reminder(app)
    check_overdue_reminder(app)
    check_reservation_reminder(app)
    check_purchase_order_reminder(app)
    check_finance_review_reminder(app)
    check_reservation_overdue(app)
    print(f"[{datetime.now()}] 定时提醒检查完成。")

def init_scheduler(app):
    if not scheduler.running:
        scheduler.init_app(app)
        
        scheduler.add_job(
            id='check_depreciation',
            func=check_depreciation_notification,
            args=[app],
            trigger='cron',
            hour=9,
            minute=0
        )
        
        scheduler.add_job(
            id='check_inventory',
            func=check_inventory_reminder,
            args=[app],
            trigger='cron',
            hour=10,
            minute=0
        )
        
        scheduler.add_job(
            id='check_overdue',
            func=check_overdue_reminder,
            args=[app],
            trigger='cron',
            hour='9,14,18',
            minute=0
        )
        
        scheduler.add_job(
            id='check_reservation',
            func=check_reservation_reminder,
            args=[app],
            trigger='interval',
            minutes=30
        )
        
        scheduler.add_job(
            id='check_purchase',
            func=check_purchase_order_reminder,
            args=[app],
            trigger='cron',
            hour='9,15',
            minute=0
        )
        
        scheduler.add_job(
            id='check_finance',
            func=check_finance_review_reminder,
            args=[app],
            trigger='cron',
            hour='10,16',
            minute=0
        )
        
        scheduler.add_job(
            id='check_reservation_overdue',
            func=check_reservation_overdue,
            args=[app],
            trigger='cron',
            hour='10,16',
            minute=30
        )
        
        scheduler.start()
        print(f"[{datetime.now()}] 定时任务调度器已启动")
