from flask import current_app
from app.models import User, Asset, Reservation

def get_role_config(role):
    reservation_roles = current_app.config.get('RESERVATION_ROLES', {})
    return reservation_roles.get(role, reservation_roles.get('user', {}))

def can_reserve(user, asset, duration_hours):
    role_config = get_role_config(user.role)
    
    max_duration = role_config.get('max_duration_hours', 4)
    if duration_hours > max_duration:
        return False, f"预约时长超过限制。您的权限最大预约时长为 {max_duration} 小时。"
    
    max_value_threshold = role_config.get('max_value_threshold', 0)
    if max_value_threshold > 0 and asset.total_value > max_value_threshold:
        return False, f"资产价值超过您的权限阈值。资产价值: ¥{asset.total_value:,.2f}，您的权限阈值: ¥{max_value_threshold:,.2f}"
    
    return True, "可以预约"

def requires_approval(user, asset, duration_hours):
    role_config = get_role_config(user.role)
    
    if not role_config.get('requires_approval', True):
        return False
    
    max_value = role_config.get('max_value_threshold', 0)
    if max_value == 0:
        return True
    
    if asset.total_value > max_value:
        return True
    
    return False

def can_approve(user, reservation):
    role_config = get_role_config(user.role)
    
    if not role_config.get('can_approve', False):
        return False
    
    if user.role == 'admin':
        return True
    
    asset = Asset.query.get(reservation.asset_id)
    if not asset:
        return False
    
    approve_threshold = role_config.get('approve_threshold', 0)
    
    if approve_threshold == 0:
        return True
    
    return asset.total_value <= approve_threshold

def get_approval_level(user, asset_value):
    role = user.role
    
    if role == 'admin':
        return 'admin'
    elif role == 'finance':
        if asset_value <= 50000:
            return 'finance'
        return 'admin'
    elif role == 'dept_manager':
        if asset_value <= 10000:
            return 'dept_manager'
        return 'finance'
    else:
        return 'dept_manager'

def check_reservation_permission(user, asset, start_time, end_time):
    duration_hours = (end_time - start_time).total_seconds() / 3600
    
    can_do, message = can_reserve(user, asset, duration_hours)
    if not can_do:
        return {
            'can_reserve': False,
            'requires_approval': False,
            'message': message
        }
    
    needs_approval = requires_approval(user, asset, duration_hours)
    
    if needs_approval:
        approval_level = get_approval_level(user, asset.total_value)
        return {
            'can_reserve': True,
            'requires_approval': True,
            'approval_level': approval_level,
            'message': f"预约需要 {approval_level} 级审批"
        }
    
    return {
        'can_reserve': True,
        'requires_approval': False,
        'message': "可以直接预约，无需审批"
    }

def get_user_available_assets(user):
    role_config = get_role_config(user.role)
    max_value = role_config.get('max_value_threshold', 0)
    
    from app.models import Asset, AssetCategory
    
    query = Asset.query.filter(
        Asset.status == 'in_store'
    ).join(AssetCategory).filter(AssetCategory.is_high_value == True)
    
    if max_value > 0 and user.role != 'admin':
        query = query.filter(Asset.total_value <= max_value)
    
    return query.all()

def can_approve_reservation(user, reservation):
    if user.role == 'admin':
        return True
    
    asset = Asset.query.get(reservation.asset_id)
    if not asset:
        return False
    
    role_config = get_role_config(user.role)
    approve_threshold = role_config.get('approve_threshold', 0)
    
    if not role_config.get('can_approve', False):
        return False
    
    if approve_threshold == 0:
        return True
    
    return asset.total_value <= approve_threshold

def get_pending_approvals_for_user(user):
    if user.role == 'admin':
        return Reservation.query.filter(
            Reservation.status == 'pending'
        ).order_by(Reservation.created_at.desc()).all()
    
    from app.models import Asset
    
    role_config = get_role_config(user.role)
    approve_threshold = role_config.get('approve_threshold', 0)
    
    if not role_config.get('can_approve', False):
        return []
    
    pending = Reservation.query.filter(
        Reservation.status == 'pending'
    ).all()
    
    approvable = []
    for r in pending:
        asset = Asset.query.get(r.asset_id)
        if asset:
            if approve_threshold == 0 or asset.total_value <= approve_threshold:
                approvable.append(r)
    
    return approvable
