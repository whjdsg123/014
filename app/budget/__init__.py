from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Budget, AssetCategory, PurchaseOrder
from datetime import datetime

budget = Blueprint('budget', __name__)

def get_or_create_budget(category_id, year=None, month=None):
    if year is None:
        year = datetime.now().year
    
    budget_obj = Budget.query.filter_by(
        category_id=category_id,
        year=year,
        month=month
    ).first()
    
    if not budget_obj:
        budget_obj = Budget(
            category_id=category_id,
            year=year,
            month=month,
            total_amount=0.0,
            used_amount=0.0,
            frozen_amount=0.0,
            remaining_amount=0.0
        )
        db.session.add(budget_obj)
        db.session.flush()
    
    return budget_obj

def freeze_budget(category_id, amount, year=None, month=None):
    if amount <= 0:
        return True
    
    budget_obj = get_or_create_budget(category_id, year, month)
    
    available = budget_obj.total_amount - budget_obj.used_amount - budget_obj.frozen_amount
    
    if amount > available:
        return False
    
    budget_obj.frozen_amount += amount
    budget_obj.calculate_remaining()
    db.session.commit()
    return True

def unfreeze_budget(category_id, amount, year=None, month=None):
    if amount <= 0:
        return True
    
    budget_obj = get_or_create_budget(category_id, year, month)
    
    if budget_obj.frozen_amount >= amount:
        budget_obj.frozen_amount -= amount
    else:
        budget_obj.frozen_amount = 0
    
    budget_obj.calculate_remaining()
    db.session.commit()
    return True

def consume_budget(category_id, amount, year=None, month=None):
    if amount <= 0:
        return True
    
    budget_obj = get_or_create_budget(category_id, year, month)
    
    if budget_obj.frozen_amount >= amount:
        budget_obj.frozen_amount -= amount
    else:
        remaining = amount - budget_obj.frozen_amount
        budget_obj.frozen_amount = 0
        budget_obj.used_amount += remaining
    
    budget_obj.used_amount += (amount if budget_obj.frozen_amount == 0 else 0)
    budget_obj.calculate_remaining()
    db.session.commit()
    return True

@budget.route('/list')
@login_required
def list_budgets():
    budgets = Budget.query.order_by(Budget.year.desc(), Budget.month.asc()).all()
    categories = AssetCategory.query.all()
    return render_template('budget/list.html', budgets=budgets, categories=categories)

@budget.route('/add', methods=['GET', 'POST'])
@login_required
def add_budget():
    if not current_user.is_admin() and not current_user.is_finance():
        flash('您没有权限添加预算。', 'danger')
        return redirect(url_for('budget.list_budgets'))
    
    if request.method == 'POST':
        category_id = request.form.get('category_id', type=int)
        year = request.form.get('year', type=int, default=datetime.now().year)
        month = request.form.get('month', type=int)
        total_amount = request.form.get('total_amount', type=float, default=0.0)
        
        existing = Budget.query.filter_by(
            category_id=category_id,
            year=year,
            month=month
        ).first()
        
        if existing:
            flash('该类别该月份的预算已存在。', 'danger')
            return redirect(url_for('budget.add_budget'))
        
        budget_obj = Budget(
            category_id=category_id,
            year=year,
            month=month,
            total_amount=total_amount,
            used_amount=0.0,
            frozen_amount=0.0,
            remaining_amount=total_amount
        )
        db.session.add(budget_obj)
        db.session.commit()
        
        flash('预算添加成功！', 'success')
        return redirect(url_for('budget.list_budgets'))
    
    categories = AssetCategory.query.all()
    return render_template('budget/add.html', categories=categories)

@budget.route('/<int:budget_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_budget(budget_id):
    if not current_user.is_admin() and not current_user.is_finance():
        flash('您没有权限编辑预算。', 'danger')
        return redirect(url_for('budget.list_budgets'))
    
    budget_obj = Budget.query.get_or_404(budget_id)
    
    if request.method == 'POST':
        total_amount = request.form.get('total_amount', type=float, default=0.0)
        
        if total_amount < budget_obj.used_amount + budget_obj.frozen_amount:
            flash('预算总额不能小于已使用金额加上已冻结金额。', 'danger')
            return redirect(url_for('budget.edit_budget', budget_id=budget_id))
        
        budget_obj.total_amount = total_amount
        budget_obj.calculate_remaining()
        db.session.commit()
        
        flash('预算更新成功！', 'success')
        return redirect(url_for('budget.list_budgets'))
    
    categories = AssetCategory.query.all()
    return render_template('budget/edit.html', budget=budget_obj, categories=categories)

@budget.route('/check', methods=['GET'])
@login_required
def check_budget():
    category_id = request.args.get('category_id', type=int)
    amount = request.args.get('amount', type=float, default=0.0)
    year = request.args.get('year', type=int, default=datetime.now().year)
    month = request.args.get('month', type=int)
    
    if not category_id:
        return jsonify({
            'success': False,
            'message': '请选择资产类别'
        })
    
    budget_obj = get_or_create_budget(category_id, year, month)
    available = budget_obj.total_amount - budget_obj.used_amount - budget_obj.frozen_amount
    
    if amount > available:
        return jsonify({
            'success': False,
            'message': f'预算不足。可用金额: ¥{available:.2f}, 申请金额: ¥{amount:.2f}',
            'available': available,
            'requested': amount
        })
    
    return jsonify({
        'success': True,
        'message': '预算充足',
        'available': available,
        'requested': amount,
        'remaining': available - amount
    })

@budget.route('/category/<int:category_id>')
@login_required
def category_budget_detail(category_id):
    category = AssetCategory.query.get_or_404(category_id)
    year = request.args.get('year', type=int, default=datetime.now().year)
    
    budgets = Budget.query.filter_by(
        category_id=category_id,
        year=year
    ).order_by(Budget.month.asc()).all()
    
    total_budget = sum(b.total_amount for b in budgets)
    total_used = sum(b.used_amount for b in budgets)
    total_frozen = sum(b.frozen_amount for b in budgets)
    total_remaining = total_budget - total_used - total_frozen
    
    return render_template('budget/category_detail.html', 
                          category=category,
                          budgets=budgets,
                          year=year,
                          total_budget=total_budget,
                          total_used=total_used,
                          total_frozen=total_frozen,
                          total_remaining=total_remaining)

@budget.route('/summary')
@login_required
def budget_summary():
    year = request.args.get('year', type=int, default=datetime.now().year)
    
    categories = AssetCategory.query.all()
    summary_data = []
    
    for category in categories:
        budgets = Budget.query.filter_by(
            category_id=category.id,
            year=year
        ).all()
        
        total_budget = sum(b.total_amount for b in budgets)
        total_used = sum(b.used_amount for b in budgets)
        total_frozen = sum(b.frozen_amount for b in budgets)
        total_remaining = total_budget - total_used - total_frozen
        
        usage_percent = (total_used / total_budget * 100) if total_budget > 0 else 0
        
        summary_data.append({
            'category': category,
            'total_budget': total_budget,
            'total_used': total_used,
            'total_frozen': total_frozen,
            'total_remaining': total_remaining,
            'usage_percent': usage_percent
        })
    
    return render_template('budget/summary.html', 
                          summary_data=summary_data,
                          year=year)
