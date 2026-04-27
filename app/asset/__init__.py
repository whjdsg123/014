from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify, make_response
from flask_login import login_required, current_user
from app import db
from app.models import (
    Asset, AssetCategory, PurchaseOrder, PurchaseOrderItem,
    UsageRecord, MaintenanceRecord, DisposalRecord, User
)
from app.utils import generate_asset_qr, generate_printable_labels, generate_batch_labels
from datetime import datetime
import uuid

asset = Blueprint('asset', __name__)

def generate_asset_code():
    return f'ASSET-{datetime.now().strftime("%Y%m%d")}-{uuid.uuid4().hex[:6].upper()}'

def generate_order_number():
    return f'PO-{datetime.now().strftime("%Y%m%d")}-{uuid.uuid4().hex[:6].upper()}'

@asset.route('/list')
@login_required
def list_assets():
    assets = Asset.query.order_by(Asset.created_at.desc()).all()
    categories = AssetCategory.query.all()
    return render_template('asset/list.html', assets=assets, categories=categories)

@asset.route('/<int:asset_id>')
@login_required
def asset_detail(asset_id):
    asset_obj = Asset.query.get_or_404(asset_id)
    return render_template('asset/detail.html', asset=asset_obj)

@asset.route('/add', methods=['GET', 'POST'])
@login_required
def add_asset():
    if request.method == 'POST':
        asset_obj = Asset(
            asset_code=generate_asset_code(),
            name=request.form.get('name'),
            category_id=request.form.get('category_id', type=int),
            specification=request.form.get('specification'),
            unit=request.form.get('unit'),
            quantity=request.form.get('quantity', type=int, default=1),
            unit_price=request.form.get('unit_price', type=float, default=0.0),
            location=request.form.get('location'),
            status='in_store',
            purchase_date=datetime.utcnow(),
            depreciable_years=request.form.get('depreciable_years', type=int, default=5)
        )
        asset_obj.total_value = asset_obj.quantity * asset_obj.unit_price
        asset_obj.net_value = asset_obj.total_value
        
        db.session.add(asset_obj)
        db.session.commit()
        flash('资产添加成功！', 'success')
        return redirect(url_for('asset.list_assets'))
    
    categories = AssetCategory.query.all()
    return render_template('asset/add.html', categories=categories)

@asset.route('/purchase/list')
@login_required
def purchase_list():
    orders = PurchaseOrder.query.order_by(PurchaseOrder.created_at.desc()).all()
    return render_template('asset/purchase_list.html', orders=orders)

@asset.route('/purchase/create', methods=['GET', 'POST'])
@login_required
def purchase_create():
    if request.method == 'POST':
        from app.budget import freeze_budget
        
        order = PurchaseOrder(
            order_number=generate_order_number(),
            title=request.form.get('title'),
            description=request.form.get('description'),
            creator_id=current_user.id,
            category_id=request.form.get('category_id', type=int),
            status='draft'
        )
        db.session.add(order)
        db.session.flush()
        
        items_count = request.form.get('items_count', type=int, default=1)
        total_amount = 0.0
        
        for i in range(1, items_count + 1):
            name = request.form.get(f'item_{i}_name')
            if name:
                quantity = request.form.get(f'item_{i}_quantity', type=int, default=1)
                unit_price = request.form.get(f'item_{i}_unit_price', type=float, default=0.0)
                total_price = quantity * unit_price
                total_amount += total_price
                
                item = PurchaseOrderItem(
                    order_id=order.id,
                    name=name,
                    specification=request.form.get(f'item_{i}_specification'),
                    quantity=quantity,
                    unit_price=unit_price,
                    total_price=total_price
                )
                db.session.add(item)
        
        order.total_amount = total_amount
        
        if request.form.get('submit_type') == 'submit':
            category = AssetCategory.query.get(order.category_id)
            if category:
                if freeze_budget(category.id, total_amount):
                    order.status = 'pending_approval'
                    order.budget_frozen = True
                    flash('申购单已提交，预算已冻结，等待审批。', 'success')
                else:
                    flash('预算不足，无法提交申购单。', 'danger')
                    db.session.rollback()
                    return redirect(url_for('asset.purchase_create'))
            else:
                order.status = 'pending_approval'
                flash('申购单已提交，等待审批。', 'success')
        
        db.session.commit()
        return redirect(url_for('asset.purchase_list'))
    
    categories = AssetCategory.query.all()
    return render_template('asset/purchase_create.html', categories=categories)

@asset.route('/purchase/<int:order_id>/approve')
@login_required
def purchase_approve(order_id):
    if not current_user.is_admin():
        flash('您没有审批权限。', 'danger')
        return redirect(url_for('asset.purchase_list'))
    
    order = PurchaseOrder.query.get_or_404(order_id)
    order.status = 'approved'
    order.approved_at = datetime.utcnow()
    db.session.commit()
    flash('申购单已批准。', 'success')
    return redirect(url_for('asset.purchase_list'))

@asset.route('/purchase/<int:order_id>/reject', methods=['POST'])
@login_required
def purchase_reject(order_id):
    if not current_user.is_admin():
        flash('您没有审批权限。', 'danger')
        return redirect(url_for('asset.purchase_list'))
    
    order = PurchaseOrder.query.get_or_404(order_id)
    order.status = 'rejected'
    order.rejected_at = datetime.utcnow()
    order.rejection_reason = request.form.get('reason', '')
    
    if order.budget_frozen:
        from app.budget import unfreeze_budget
        category = AssetCategory.query.get(order.category_id)
        if category:
            unfreeze_budget(category.id, order.total_amount)
        order.budget_frozen = False
    
    db.session.commit()
    flash('申购单已驳回。', 'warning')
    return redirect(url_for('asset.purchase_list'))

@asset.route('/purchase/<int:order_id>/stock_in', methods=['GET', 'POST'])
@login_required
def stock_in(order_id):
    order = PurchaseOrder.query.get_or_404(order_id)
    
    if order.status != 'approved':
        flash('只有已批准的申购单才能入库。', 'danger')
        return redirect(url_for('asset.purchase_list'))
    
    if request.method == 'POST':
        for item in order.items:
            asset_count = request.form.get(f'item_{item.id}_count', type=int, default=1)
            for i in range(asset_count):
                asset_obj = Asset(
                    asset_code=generate_asset_code(),
                    name=item.name,
                    category_id=order.category_id,
                    specification=item.specification,
                    quantity=1,
                    unit_price=item.unit_price / (asset_count if asset_count > 0 else 1),
                    location=request.form.get('location', ''),
                    status='in_store',
                    purchase_order_id=order.id,
                    purchase_date=datetime.utcnow(),
                    depreciable_years=request.form.get('depreciable_years', type=int, default=5)
                )
                asset_obj.total_value = asset_obj.unit_price
                asset_obj.net_value = asset_obj.total_value
                db.session.add(asset_obj)
        
        order.status = 'completed'
        db.session.commit()
        flash('资产入库成功！', 'success')
        return redirect(url_for('asset.list_assets'))
    
    return render_template('asset/stock_in.html', order=order)

@asset.route('/<int:asset_id>/use', methods=['GET', 'POST'])
@login_required
def use_asset(asset_id):
    asset_obj = Asset.query.get_or_404(asset_id)
    
    if asset_obj.status != 'in_store':
        flash('该资产当前不可领用。', 'danger')
        return redirect(url_for('asset.asset_detail', asset_id=asset_id))
    
    if request.method == 'POST':
        usage = UsageRecord(
            asset_id=asset_obj.id,
            user_id=current_user.id,
            action='领用',
            location=request.form.get('location', ''),
            notes=request.form.get('notes', '')
        )
        db.session.add(usage)
        
        asset_obj.status = 'in_use'
        asset_obj.custodian_id = current_user.id
        asset_obj.location = request.form.get('location', asset_obj.location)
        
        db.session.commit()
        flash('资产领用成功！', 'success')
        return redirect(url_for('asset.asset_detail', asset_id=asset_id))
    
    users = User.query.all()
    return render_template('asset/use.html', asset=asset_obj, users=users)

@asset.route('/<int:asset_id>/return', methods=['POST'])
@login_required
def return_asset(asset_id):
    asset_obj = Asset.query.get_or_404(asset_id)
    
    if asset_obj.status != 'in_use':
        flash('该资产当前不在使用中。', 'danger')
        return redirect(url_for('asset.asset_detail', asset_id=asset_id))
    
    active_usage = UsageRecord.query.filter_by(
        asset_id=asset_id,
        action='领用',
        end_time=None
    ).order_by(UsageRecord.id.desc()).first()
    
    if active_usage:
        active_usage.end_time = datetime.utcnow()
        active_usage.usage_duration = (active_usage.end_time - active_usage.start_time).total_seconds() / 3600
    
    asset_obj.status = 'in_store'
    asset_obj.custodian_id = None
    
    db.session.commit()
    flash('资产归还成功！', 'success')
    return redirect(url_for('asset.asset_detail', asset_id=asset_id))

@asset.route('/<int:asset_id>/maintenance/create', methods=['GET', 'POST'])
@login_required
def create_maintenance(asset_id):
    asset_obj = Asset.query.get_or_404(asset_id)
    
    if request.method == 'POST':
        maintenance = MaintenanceRecord(
            asset_id=asset_obj.id,
            report_user_id=current_user.id,
            issue_description=request.form.get('issue_description', ''),
            status='pending'
        )
        db.session.add(maintenance)
        
        asset_obj.status = 'maintenance'
        db.session.commit()
        
        flash('维修申请已提交！', 'success')
        return redirect(url_for('asset.asset_detail', asset_id=asset_id))
    
    return render_template('asset/maintenance_create.html', asset=asset_obj)

@asset.route('/maintenance/list')
@login_required
def maintenance_list():
    records = MaintenanceRecord.query.order_by(MaintenanceRecord.reported_at.desc()).all()
    return render_template('asset/maintenance_list.html', records=records)

@asset.route('/maintenance/<int:record_id>/complete', methods=['POST'])
@login_required
def complete_maintenance(record_id):
    if not current_user.is_admin():
        flash('您没有权限。', 'danger')
        return redirect(url_for('asset.maintenance_list'))
    
    record = MaintenanceRecord.query.get_or_404(record_id)
    record.status = 'completed'
    record.repair_description = request.form.get('repair_description', '')
    record.cost = request.form.get('cost', type=float, default=0.0)
    record.repaired_at = datetime.utcnow()
    record.completed_at = datetime.utcnow()
    
    asset_obj = Asset.query.get(record.asset_id)
    if asset_obj:
        asset_obj.status = 'in_store'
    
    db.session.commit()
    flash('维修已完成！', 'success')
    return redirect(url_for('asset.maintenance_list'))

@asset.route('/<int:asset_id>/disposal/create', methods=['GET', 'POST'])
@login_required
def create_disposal(asset_id):
    asset_obj = Asset.query.get_or_404(asset_id)
    
    if request.method == 'POST':
        disposal = DisposalRecord(
            asset_id=asset_obj.id,
            disposal_type=request.form.get('disposal_type', '报废'),
            reason=request.form.get('reason', ''),
            disposal_value=request.form.get('disposal_value', type=float, default=0.0),
            operator_id=current_user.id,
            status='pending'
        )
        db.session.add(disposal)
        
        asset_obj.status = 'disposal_pending'
        db.session.commit()
        
        flash('处置申请已提交，等待审批！', 'success')
        return redirect(url_for('asset.asset_detail', asset_id=asset_id))
    
    return render_template('asset/disposal_create.html', asset=asset_obj)

@asset.route('/disposal/list')
@login_required
def disposal_list():
    records = DisposalRecord.query.order_by(DisposalRecord.created_at.desc()).all()
    return render_template('asset/disposal_list.html', records=records)

@asset.route('/disposal/<int:record_id>/approve')
@login_required
def approve_disposal(record_id):
    if not current_user.is_admin():
        flash('您没有审批权限。', 'danger')
        return redirect(url_for('asset.disposal_list'))
    
    record = DisposalRecord.query.get_or_404(record_id)
    record.status = 'approved'
    record.approved_by = current_user.id
    record.approved_at = datetime.utcnow()
    
    asset_obj = Asset.query.get(record.asset_id)
    if asset_obj:
        asset_obj.status = 'disposed'
    
    db.session.commit()
    flash('处置申请已批准！', 'success')
    return redirect(url_for('asset.disposal_list'))

@asset.route('/<int:asset_id>/qrcode')
@login_required
def get_asset_qrcode(asset_id):
    asset_obj = Asset.query.get_or_404(asset_id)
    qr_code = generate_asset_qr(asset_obj)
    
    return jsonify({
        'success': True,
        'asset_id': asset_obj.id,
        'asset_code': asset_obj.asset_code,
        'qrcode': qr_code,
        'qrcode_data': f"asset:{asset_obj.id}:{asset_obj.asset_code}"
    })

@asset.route('/<int:asset_id>/label')
@login_required
def get_asset_label(asset_id):
    asset_obj = Asset.query.get_or_404(asset_id)
    qr_code = generate_asset_qr(asset_obj)
    
    return render_template('asset/label.html', asset=asset_obj, qr_code=qr_code)

@asset.route('/<int:asset_id>/label/print')
@login_required
def print_asset_label(asset_id):
    asset_obj = Asset.query.get_or_404(asset_id)
    labels_html = generate_printable_labels([asset_obj])
    
    response = make_response(labels_html)
    response.headers['Content-Type'] = 'text/html; charset=utf-8'
    return response

@asset.route('/batch/labels', methods=['GET', 'POST'])
@login_required
def batch_labels():
    if request.method == 'POST':
        asset_ids = request.form.getlist('asset_ids')
        if not asset_ids:
            flash('请至少选择一个资产。', 'warning')
            return redirect(url_for('asset.batch_labels'))
        
        assets = Asset.query.filter(Asset.id.in_(asset_ids)).all()
        labels_html = generate_printable_labels(assets)
        
        response = make_response(labels_html)
        response.headers['Content-Type'] = 'text/html; charset=utf-8'
        return response
    
    assets = Asset.query.filter(Asset.status != 'disposed').order_by(Asset.created_at.desc()).all()
    categories = AssetCategory.query.all()
    
    return render_template('asset/batch_labels.html', assets=assets, categories=categories)

@asset.route('/batch/labels/by_category', methods=['GET', 'POST'])
@login_required
def batch_labels_by_category():
    if request.method == 'POST':
        category_id = request.form.get('category_id', type=int)
        if not category_id:
            flash('请选择资产类别。', 'warning')
            return redirect(url_for('asset.batch_labels_by_category'))
        
        assets = Asset.query.filter_by(
            category_id=category_id,
            status='in_store'
        ).all()
        
        if not assets:
            flash('该类别下没有可用的资产。', 'warning')
            return redirect(url_for('asset.batch_labels_by_category'))
        
        labels_html = generate_printable_labels(assets)
        
        response = make_response(labels_html)
        response.headers['Content-Type'] = 'text/html; charset=utf-8'
        return response
    
    categories = AssetCategory.query.all()
    return render_template('asset/batch_labels_category.html', categories=categories)

@asset.route('/<int:asset_id>/generate_qrcode', methods=['POST'])
@login_required
def generate_qrcode_for_asset(asset_id):
    if not current_user.is_admin():
        return jsonify({
            'success': False,
            'message': '您没有权限生成二维码。'
        }), 403
    
    asset_obj = Asset.query.get_or_404(asset_id)
    qr_code = generate_asset_qr(asset_obj)
    
    asset_obj.qr_code = qr_code
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '二维码已生成并保存。',
        'qrcode': qr_code
    })

@asset.route('/batch/generate_qrcodes', methods=['POST'])
@login_required
def batch_generate_qrcodes():
    if not current_user.is_admin():
        flash('您没有权限。', 'danger')
        return redirect(url_for('asset.list_assets'))
    
    asset_ids = request.form.getlist('asset_ids')
    if not asset_ids:
        flash('请至少选择一个资产。', 'warning')
        return redirect(url_for('asset.list_assets'))
    
    assets = Asset.query.filter(Asset.id.in_(asset_ids)).all()
    count = 0
    
    for asset_obj in assets:
        qr_code = generate_asset_qr(asset_obj)
        asset_obj.qr_code = qr_code
        count += 1
    
    db.session.commit()
    flash(f'已成功为 {count} 个资产生成二维码。', 'success')
    return redirect(url_for('asset.list_assets'))

@asset.route('/scan', methods=['GET', 'POST'])
@login_required
def scan_asset():
    if request.method == 'POST':
        scan_data = request.form.get('scan_data', '')
        
        if not scan_data.startswith('asset:'):
            flash('无效的资产标签数据。', 'danger')
            return redirect(url_for('asset.scan_asset'))
        
        parts = scan_data.split(':')
        if len(parts) >= 2:
            try:
                asset_id = int(parts[1])
                asset_obj = Asset.query.get(asset_id)
                
                if asset_obj:
                    return redirect(url_for('asset.asset_detail', asset_id=asset_id))
                else:
                    flash('未找到该资产。', 'danger')
            except ValueError:
                flash('无效的资产ID。', 'danger')
        
        flash('扫描数据格式不正确。', 'danger')
        return redirect(url_for('asset.scan_asset'))
    
    return render_template('asset/scan.html')
