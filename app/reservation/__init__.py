from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import (
    Reservation, Asset, AssetCategory, User, UsageRecord
)
from app.utils import (
    get_role_config,
    check_reservation_permission,
    get_user_available_assets,
    can_approve_reservation,
    get_pending_approvals_for_user
)
from datetime import datetime, timedelta
import uuid
from dateutil.parser import parse as date_parse

reservation = Blueprint('reservation', __name__)

def generate_scan_code():
    return f'SCAN-{uuid.uuid4().hex[:12].upper()}'

def check_asset_available(asset_id, start_time, end_time, exclude_reservation_id=None):
    overlapping = Reservation.query.filter(
        Reservation.asset_id == asset_id,
        Reservation.status.in_(['pending', 'approved', 'in_use']),
        Reservation.start_time < end_time,
        Reservation.end_time > start_time
    )
    
    if exclude_reservation_id:
        overlapping = overlapping.filter(Reservation.id != exclude_reservation_id)
    
    return overlapping.count() == 0

@reservation.route('/list')
@login_required
def list_reservations():
    if current_user.is_admin():
        reservations = Reservation.query.order_by(Reservation.created_at.desc()).all()
    else:
        reservations = Reservation.query.filter_by(
            user_id=current_user.id
        ).order_by(Reservation.created_at.desc()).all()
    
    return render_template('reservation/list.html', reservations=reservations)

@reservation.route('/<int:reservation_id>')
@login_required
def reservation_detail(reservation_id):
    reservation_obj = Reservation.query.get_or_404(reservation_id)
    
    if not current_user.is_admin() and reservation_obj.user_id != current_user.id:
        flash('您没有权限查看此预约。', 'danger')
        return redirect(url_for('reservation.list_reservations'))
    
    return render_template('reservation/detail.html', reservation=reservation_obj)

@reservation.route('/high_value_assets')
@login_required
def high_value_assets():
    high_value_categories = AssetCategory.query.filter_by(is_high_value=True).all()
    
    assets = []
    for category in high_value_categories:
        category_assets = Asset.query.filter_by(
            category_id=category.id,
            status='in_store'
        ).all()
        assets.extend(category_assets)
    
    return render_template('reservation/high_value_assets.html', 
                          assets=assets,
                          categories=high_value_categories)

@reservation.route('/create', methods=['GET', 'POST'])
@login_required
def create_reservation():
    if request.method == 'POST':
        asset_id = request.form.get('asset_id', type=int)
        purpose = request.form.get('purpose', '')
        start_time_str = request.form.get('start_time', '')
        end_time_str = request.form.get('end_time', '')
        
        try:
            start_time = date_parse(start_time_str)
            end_time = date_parse(end_time_str)
        except:
            flash('请输入正确的时间格式。', 'danger')
            return redirect(url_for('reservation.create_reservation'))
        
        if start_time >= end_time:
            flash('结束时间必须晚于开始时间。', 'danger')
            return redirect(url_for('reservation.create_reservation'))
        
        if start_time < datetime.now():
            flash('预约开始时间不能早于当前时间。', 'danger')
            return redirect(url_for('reservation.create_reservation'))
        
        asset = Asset.query.get(asset_id)
        if not asset or asset.status != 'in_store':
            flash('所选资产不可用。', 'danger')
            return redirect(url_for('reservation.create_reservation'))
        
        permission_result = check_reservation_permission(
            current_user, 
            asset, 
            start_time, 
            end_time
        )
        
        if not permission_result['can_reserve']:
            flash(permission_result['message'], 'danger')
            return redirect(url_for('reservation.create_reservation'))
        
        if not check_asset_available(asset_id, start_time, end_time):
            flash('该资产在所选时间段已被预约，请选择其他时间。', 'danger')
            return redirect(url_for('reservation.create_reservation'))
        
        if permission_result['requires_approval']:
            status = 'pending'
            approval_level = permission_result.get('approval_level', 'dept_manager')
            message = f'预约申请已提交，需要 {approval_level} 级别审批。'
        else:
            status = 'approved'
            message = '预约已自动批准（无需审批）。'
        
        reservation_obj = Reservation(
            asset_id=asset_id,
            user_id=current_user.id,
            purpose=purpose,
            start_time=start_time,
            end_time=end_time,
            status=status
        )
        
        if status == 'approved':
            reservation_obj.approved_by = current_user.id
            reservation_obj.approved_at = datetime.utcnow()
            reservation_obj.scan_code = generate_scan_code()
        
        db.session.add(reservation_obj)
        db.session.commit()
        
        flash(message, 'success')
        return redirect(url_for('reservation.reservation_detail', reservation_id=reservation_obj.id))
    
    assets = get_user_available_assets(current_user)
    role_config = get_role_config(current_user.role)
    
    return render_template('reservation/create.html', 
                          assets=assets,
                          role_config=role_config,
                          user_role=current_user.role)

@reservation.route('/<int:reservation_id>/approve')
@login_required
def approve_reservation(reservation_id):
    reservation_obj = Reservation.query.get_or_404(reservation_id)
    
    if not can_approve_reservation(current_user, reservation_obj):
        role_config = get_role_config(current_user.role)
        approve_threshold = role_config.get('approve_threshold', 0)
        asset = Asset.query.get(reservation_obj.asset_id)
        asset_value = asset.total_value if asset else 0
        
        if approve_threshold > 0 and asset_value > approve_threshold:
            flash(f'您的审批权限不足。您可审批的最大资产价值为 ¥{approve_threshold:,.2f}，此资产价值为 ¥{asset_value:,.2f}', 'danger')
        else:
            flash('您没有审批权限。', 'danger')
        return redirect(url_for('reservation.list_reservations'))
    
    if reservation_obj.status != 'pending':
        flash('只能审批待审批状态的预约。', 'warning')
        return redirect(url_for('reservation.reservation_detail', reservation_id=reservation_id))
    
    if not check_asset_available(
        reservation_obj.asset_id, 
        reservation_obj.start_time, 
        reservation_obj.end_time,
        exclude_reservation_id=reservation_obj.id
    ):
        flash('该资产在预约时间段已被占用，请拒绝此预约。', 'danger')
        return redirect(url_for('reservation.reservation_detail', reservation_id=reservation_id))
    
    reservation_obj.status = 'approved'
    reservation_obj.approved_by = current_user.id
    reservation_obj.approved_at = datetime.utcnow()
    reservation_obj.scan_code = generate_scan_code()
    db.session.commit()
    
    flash('预约已批准，已生成领用扫码。', 'success')
    return redirect(url_for('reservation.reservation_detail', reservation_id=reservation_id))

@reservation.route('/<int:reservation_id>/reject', methods=['POST'])
@login_required
def reject_reservation(reservation_id):
    reservation_obj = Reservation.query.get_or_404(reservation_id)
    
    if not can_approve_reservation(current_user, reservation_obj):
        flash('您没有审批权限。', 'danger')
        return redirect(url_for('reservation.list_reservations'))
    
    if reservation_obj.status != 'pending':
        flash('只能拒绝待审批状态的预约。', 'warning')
        return redirect(url_for('reservation.reservation_detail', reservation_id=reservation_id))
    
    reservation_obj.status = 'rejected'
    db.session.commit()
    
    flash('预约已拒绝。', 'warning')
    return redirect(url_for('reservation.list_reservations'))

@reservation.route('/<int:reservation_id>/scan_use', methods=['POST'])
@login_required
def scan_use(reservation_id):
    reservation_obj = Reservation.query.get_or_404(reservation_id)
    
    if not current_user.is_admin() and reservation_obj.user_id != current_user.id:
        flash('您没有权限操作此预约。', 'danger')
        return redirect(url_for('reservation.list_reservations'))
    
    if reservation_obj.status != 'approved':
        flash('该预约状态不正确，无法领用。', 'warning')
        return redirect(url_for('reservation.reservation_detail', reservation_id=reservation_id))
    
    scan_code = request.form.get('scan_code', '')
    if scan_code != reservation_obj.scan_code:
        flash('扫码不正确，请重试。', 'danger')
        return redirect(url_for('reservation.reservation_detail', reservation_id=reservation_id))
    
    asset = Asset.query.get(reservation_obj.asset_id)
    if not asset or asset.status != 'in_store':
        flash('资产状态异常，无法领用。', 'danger')
        return redirect(url_for('reservation.reservation_detail', reservation_id=reservation_id))
    
    reservation_obj.status = 'in_use'
    reservation_obj.actual_start_time = datetime.utcnow()
    asset.status = 'in_use'
    asset.custodian_id = reservation_obj.user_id
    
    usage = UsageRecord(
        asset_id=asset.id,
        user_id=reservation_obj.user_id,
        action='领用',
        start_time=datetime.utcnow()
    )
    db.session.add(usage)
    
    db.session.commit()
    
    flash('领用成功！开始记录使用时长。', 'success')
    return redirect(url_for('reservation.reservation_detail', reservation_id=reservation_id))

@reservation.route('/<int:reservation_id>/return', methods=['POST'])
@login_required
def return_reservation(reservation_id):
    reservation_obj = Reservation.query.get_or_404(reservation_id)
    
    if not current_user.is_admin() and reservation_obj.user_id != current_user.id:
        flash('您没有权限操作此预约。', 'danger')
        return redirect(url_for('reservation.list_reservations'))
    
    if reservation_obj.status != 'in_use':
        flash('该预约不在使用中。', 'warning')
        return redirect(url_for('reservation.reservation_detail', reservation_id=reservation_id))
    
    asset = Asset.query.get(reservation_obj.asset_id)
    
    reservation_obj.status = 'completed'
    reservation_obj.actual_end_time = datetime.utcnow()
    
    if reservation_obj.actual_start_time:
        duration = (reservation_obj.actual_end_time - reservation_obj.actual_start_time).total_seconds() / 3600
        reservation_obj.usage_duration = round(duration, 2)
    
    if asset:
        asset.status = 'in_store'
        asset.custodian_id = None
    
    active_usage = UsageRecord.query.filter_by(
        asset_id=asset.id,
        action='领用',
        end_time=None
    ).order_by(UsageRecord.id.desc()).first()
    
    if active_usage:
        active_usage.end_time = datetime.utcnow()
        active_usage.usage_duration = (active_usage.end_time - active_usage.start_time).total_seconds() / 3600
    
    db.session.commit()
    
    flash(f'归还成功！实际使用时长：{reservation_obj.usage_duration} 小时', 'success')
    return redirect(url_for('reservation.reservation_detail', reservation_id=reservation_id))

@reservation.route('/check_availability', methods=['GET'])
@login_required
def check_availability():
    asset_id = request.args.get('asset_id', type=int)
    start_time_str = request.args.get('start_time', '')
    end_time_str = request.args.get('end_time', '')
    
    if not asset_id or not start_time_str or not end_time_str:
        return jsonify({
            'success': False,
            'message': '参数不完整'
        })
    
    try:
        start_time = date_parse(start_time_str)
        end_time = date_parse(end_time_str)
    except:
        return jsonify({
            'success': False,
            'message': '时间格式错误'
        })
    
    if start_time >= end_time:
        return jsonify({
            'success': False,
            'message': '结束时间必须晚于开始时间'
        })
    
    available = check_asset_available(asset_id, start_time, end_time)
    
    if available:
        return jsonify({
            'success': True,
            'message': '该时间段可用',
            'available': True
        })
    else:
        conflicting = Reservation.query.filter(
            Reservation.asset_id == asset_id,
            Reservation.status.in_(['pending', 'approved', 'in_use']),
            Reservation.start_time < end_time,
            Reservation.end_time > start_time
        ).all()
        
        conflicts = []
        for c in conflicting:
            conflicts.append({
                'start_time': c.start_time.strftime('%Y-%m-%d %H:%M'),
                'end_time': c.end_time.strftime('%Y-%m-%d %H:%M'),
                'user': c.user.username if c.user else '未知'
            })
        
        return jsonify({
            'success': False,
            'message': '该时间段已被占用',
            'available': False,
            'conflicts': conflicts
        })

@reservation.route('/my_reservations')
@login_required
def my_reservations():
    reservations = Reservation.query.filter_by(
        user_id=current_user.id
    ).order_by(Reservation.created_at.desc()).all()
    
    pending = [r for r in reservations if r.status == 'pending']
    approved = [r for r in reservations if r.status == 'approved']
    in_use = [r for r in reservations if r.status == 'in_use']
    completed = [r for r in reservations if r.status == 'completed']
    
    return render_template('reservation/my_reservations.html',
                          reservations=reservations,
                          pending=pending,
                          approved=approved,
                          in_use=in_use,
                          completed=completed)

@reservation.route('/<int:reservation_id>/cancel')
@login_required
def cancel_reservation(reservation_id):
    reservation_obj = Reservation.query.get_or_404(reservation_id)
    
    if reservation_obj.user_id != current_user.id and not current_user.is_admin():
        flash('您没有权限取消此预约。', 'danger')
        return redirect(url_for('reservation.list_reservations'))
    
    if reservation_obj.status not in ['pending', 'approved']:
        flash('只能取消待审批或已批准的预约。', 'warning')
        return redirect(url_for('reservation.reservation_detail', reservation_id=reservation_id))
    
    reservation_obj.status = 'cancelled'
    db.session.commit()
    
    flash('预约已取消。', 'info')
    return redirect(url_for('reservation.list_reservations'))

@reservation.route('/pending_approvals')
@login_required
def pending_approvals():
    if current_user.role == 'user':
        flash('您没有审批权限。', 'danger')
        return redirect(url_for('reservation.my_reservations'))
    
    approvable_reservations = get_pending_approvals_for_user(current_user)
    
    role_config = get_role_config(current_user.role)
    approve_threshold = role_config.get('approve_threshold', 0)
    
    return render_template('reservation/pending_approvals.html',
                          reservations=approvable_reservations,
                          approve_threshold=approve_threshold,
                          user_role=current_user.role)

@reservation.route('/check_permission', methods=['GET'])
@login_required
def check_permission():
    asset_id = request.args.get('asset_id', type=int)
    start_time_str = request.args.get('start_time', '')
    end_time_str = request.args.get('end_time', '')
    
    if not all([asset_id, start_time_str, end_time_str]):
        return jsonify({
            'success': False,
            'message': '参数不完整'
        })
    
    try:
        start_time = date_parse(start_time_str)
        end_time = date_parse(end_time_str)
    except:
        return jsonify({
            'success': False,
            'message': '时间格式错误'
        })
    
    asset = Asset.query.get(asset_id)
    if not asset:
        return jsonify({
            'success': False,
            'message': '资产不存在'
        })
    
    result = check_reservation_permission(current_user, asset, start_time, end_time)
    
    return jsonify({
        'success': True,
        'data': result
    })

@reservation.route('/permission_info')
@login_required
def permission_info():
    role_config = get_role_config(current_user.role)
    
    return jsonify({
        'success': True,
        'role': current_user.role,
        'permissions': {
            'max_duration_hours': role_config.get('max_duration_hours', 4),
            'max_value_threshold': role_config.get('max_value_threshold', 0),
            'requires_approval': role_config.get('requires_approval', True),
            'can_approve': role_config.get('can_approve', False),
            'approve_threshold': role_config.get('approve_threshold', 0)
        }
    })
