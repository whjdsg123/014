from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from app import db
from app.models import (
    InventoryCheck, InventoryItem, Asset, AssetCategory, User
)
from datetime import datetime
import uuid

inventory = Blueprint('inventory', __name__)

def generate_check_number():
    return f'INV-{datetime.now().strftime("%Y%m%d")}-{uuid.uuid4().hex[:6].upper()}'

def detect_duplicates(check_id):
    check = InventoryCheck.query.get(check_id)
    if not check:
        return []
    
    items = InventoryItem.query.filter_by(check_id=check_id).all()
    asset_counts = {}
    
    for item in items:
        if item.asset_id not in asset_counts:
            asset_counts[item.asset_id] = []
        asset_counts[item.asset_id].append(item.id)
    
    duplicates = []
    for asset_id, item_ids in asset_counts.items():
        if len(item_ids) > 1:
            for item_id in item_ids:
                item = InventoryItem.query.get(item_id)
                if item:
                    item.is_duplicate = True
                    duplicates.append(item)
    
    db.session.commit()
    return duplicates

@inventory.route('/list')
@login_required
def list_checks():
    checks = InventoryCheck.query.order_by(InventoryCheck.created_at.desc()).all()
    return render_template('inventory/list.html', checks=checks)

@inventory.route('/<int:check_id>')
@login_required
def check_detail(check_id):
    check = InventoryCheck.query.get_or_404(check_id)
    items = InventoryItem.query.filter_by(check_id=check_id).order_by(
        InventoryItem.difference_type.desc(),
        InventoryItem.id
    ).all()
    
    surplus_items = [i for i in items if i.difference_type == 'surplus']
    shortage_items = [i for i in items if i.difference_type == 'shortage']
    matched_items = [i for i in items if i.difference_type == 'matched']
    duplicate_items = [i for i in items if i.is_duplicate]
    
    return render_template('inventory/detail.html', 
                          check=check,
                          items=items,
                          surplus_items=surplus_items,
                          shortage_items=shortage_items,
                          matched_items=matched_items,
                          duplicate_items=duplicate_items)

@inventory.route('/create', methods=['GET', 'POST'])
@login_required
def create_check():
    if not current_user.is_admin():
        flash('您没有创建盘点单的权限。', 'danger')
        return redirect(url_for('inventory.list_checks'))
    
    if request.method == 'POST':
        check = InventoryCheck(
            check_number=generate_check_number(),
            title=request.form.get('title', ''),
            operator_id=current_user.id,
            status='draft'
        )
        db.session.add(check)
        db.session.flush()
        
        assets = Asset.query.filter(Asset.status != 'disposed').all()
        total_assets = 0
        matched_count = 0
        surplus_count = 0
        shortage_count = 0
        
        for asset in assets:
            expected_quantity = asset.quantity if asset.quantity else 1
            actual_quantity = request.form.get(f'asset_{asset.id}_actual', type=int, default=0)
            
            item = InventoryItem(
                check_id=check.id,
                asset_id=asset.id,
                expected_quantity=expected_quantity,
                actual_quantity=actual_quantity,
                status='pending'
            )
            
            if actual_quantity > expected_quantity:
                item.difference_type = 'surplus'
                surplus_count += 1
            elif actual_quantity < expected_quantity:
                item.difference_type = 'shortage'
                shortage_count += 1
            else:
                item.difference_type = 'matched'
                matched_count += 1
            
            total_assets += 1
            db.session.add(item)
        
        check.total_assets = total_assets
        check.matched_count = matched_count
        check.surplus_count = surplus_count
        check.shortage_count = shortage_count
        
        db.session.commit()
        
        flash('盘点单创建成功！', 'success')
        return redirect(url_for('inventory.check_detail', check_id=check.id))
    
    assets = Asset.query.filter(Asset.status != 'disposed').all()
    categories = AssetCategory.query.all()
    
    return render_template('inventory/create.html', assets=assets, categories=categories)

@inventory.route('/<int:check_id>/submit', methods=['POST'])
@login_required
def submit_check(check_id):
    check = InventoryCheck.query.get_or_404(check_id)
    
    if check.status != 'draft':
        flash('该盘点单已提交过。', 'warning')
        return redirect(url_for('inventory.check_detail', check_id=check_id))
    
    duplicates = detect_duplicates(check_id)
    
    if duplicates:
        flash(f'检测到 {len(duplicates)} 条重复记录，请核实后再提交。', 'warning')
        return redirect(url_for('inventory.check_detail', check_id=check_id))
    
    check.status = 'submitted'
    check.submitted_at = datetime.utcnow()
    check.finance_review_status = 'pending'
    db.session.commit()
    
    flash('盘点单已提交，等待财务审核。', 'success')
    return redirect(url_for('inventory.check_detail', check_id=check_id))

@inventory.route('/<int:check_id>/finance/review', methods=['GET', 'POST'])
@login_required
def finance_review(check_id):
    if not current_user.is_finance() and not current_user.is_admin():
        flash('您没有财务审核权限。', 'danger')
        return redirect(url_for('inventory.list_checks'))
    
    check = InventoryCheck.query.get_or_404(check_id)
    
    if check.status != 'submitted' or check.finance_review_status != 'pending':
        flash('该盘点单当前不可审核。', 'warning')
        return redirect(url_for('inventory.check_detail', check_id=check_id))
    
    if request.method == 'POST':
        action = request.form.get('action')
        notes = request.form.get('notes', '')
        
        if action == 'approve':
            check.finance_review_status = 'approved'
            check.finance_review_notes = notes
            check.finance_reviewed_at = datetime.utcnow()
            check.status = 'completed'
            
            items = InventoryItem.query.filter_by(check_id=check_id).all()
            for item in items:
                item.status = 'reviewed'
            
            db.session.commit()
            flash('财务审核通过，盘点单已完成入账。', 'success')
        elif action == 'reject':
            check.finance_review_status = 'rejected'
            check.finance_review_notes = notes
            check.finance_reviewed_at = datetime.utcnow()
            check.status = 'rejected'
            
            db.session.commit()
            flash('财务审核已驳回。', 'warning')
        
        return redirect(url_for('inventory.check_detail', check_id=check_id))
    
    items = InventoryItem.query.filter_by(check_id=check_id).all()
    surplus_items = [i for i in items if i.difference_type == 'surplus']
    shortage_items = [i for i in items if i.difference_type == 'shortage']
    
    return render_template('inventory/finance_review.html',
                          check=check,
                          items=items,
                          surplus_items=surplus_items,
                          shortage_items=shortage_items)

@inventory.route('/pending_review')
@login_required
def pending_review():
    if not current_user.is_finance() and not current_user.is_admin():
        flash('您没有查看权限。', 'danger')
        return redirect(url_for('inventory.list_checks'))
    
    pending_checks = InventoryCheck.query.filter_by(
        status='submitted',
        finance_review_status='pending'
    ).order_by(InventoryCheck.submitted_at.desc()).all()
    
    return render_template('inventory/pending_review.html', checks=pending_checks)

@inventory.route('/<int:check_id>/item/<int:item_id>/update', methods=['POST'])
@login_required
def update_inventory_item(check_id, item_id):
    if not current_user.is_admin():
        flash('您没有权限。', 'danger')
        return redirect(url_for('inventory.check_detail', check_id=check_id))
    
    check = InventoryCheck.query.get_or_404(check_id)
    
    if check.status != 'draft':
        flash('只能编辑草稿状态的盘点单。', 'warning')
        return redirect(url_for('inventory.check_detail', check_id=check_id))
    
    item = InventoryItem.query.get_or_404(item_id)
    
    expected_quantity = request.form.get('expected_quantity', type=int, default=1)
    actual_quantity = request.form.get('actual_quantity', type=int, default=0)
    notes = request.form.get('notes', '')
    
    item.expected_quantity = expected_quantity
    item.actual_quantity = actual_quantity
    item.notes = notes
    
    if actual_quantity > expected_quantity:
        item.difference_type = 'surplus'
    elif actual_quantity < expected_quantity:
        item.difference_type = 'shortage'
    else:
        item.difference_type = 'matched'
    
    db.session.commit()
    
    check.matched_count = InventoryItem.query.filter_by(
        check_id=check_id, difference_type='matched'
    ).count()
    check.surplus_count = InventoryItem.query.filter_by(
        check_id=check_id, difference_type='surplus'
    ).count()
    check.shortage_count = InventoryItem.query.filter_by(
        check_id=check_id, difference_type='shortage'
    ).count()
    db.session.commit()
    
    flash('盘点项已更新。', 'success')
    return redirect(url_for('inventory.check_detail', check_id=check_id))

@inventory.route('/reports')
@login_required
def inventory_reports():
    year = request.args.get('year', type=int, default=datetime.now().year)
    
    checks = InventoryCheck.query.filter(
        db.func.strftime('%Y', InventoryCheck.created_at) == str(year)
    ).order_by(InventoryCheck.created_at.desc()).all()
    
    total_checks = len(checks)
    completed_checks = sum(1 for c in checks if c.status == 'completed')
    total_assets = sum(c.total_assets for c in checks)
    total_surplus = sum(c.surplus_count for c in checks)
    total_shortage = sum(c.shortage_count for c in checks)
    
    return render_template('inventory/reports.html',
                          checks=checks,
                          year=year,
                          total_checks=total_checks,
                          completed_checks=completed_checks,
                          total_assets=total_assets,
                          total_surplus=total_surplus,
                          total_shortage=total_shortage)
