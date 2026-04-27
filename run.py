import os
from app import create_app, db
from app.models import (
    User, Asset, AssetCategory, PurchaseOrder, PurchaseOrderItem,
    UsageRecord, MaintenanceRecord, DisposalRecord, Budget,
    InventoryCheck, InventoryItem, Reservation, Notification
)
from datetime import datetime, timedelta

app = create_app(os.getenv('FLASK_CONFIG') or 'default')

@app.shell_context_processor
def make_shell_context():
    return {
        'db': db,
        'User': User,
        'Asset': Asset,
        'AssetCategory': AssetCategory,
        'PurchaseOrder': PurchaseOrder,
        'PurchaseOrderItem': PurchaseOrderItem,
        'UsageRecord': UsageRecord,
        'MaintenanceRecord': MaintenanceRecord,
        'DisposalRecord': DisposalRecord,
        'Budget': Budget,
        'InventoryCheck': InventoryCheck,
        'InventoryItem': InventoryItem,
        'Reservation': Reservation,
        'Notification': Notification
    }

@app.cli.command()
def initdb():
    db.create_all()
    
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        admin = User(
            username='admin',
            email='admin@example.com',
            role='admin',
            department='管理层'
        )
        admin.set_password('admin123')
        db.session.add(admin)
    
    finance = User.query.filter_by(username='finance').first()
    if not finance:
        finance = User(
            username='finance',
            email='finance@example.com',
            role='finance',
            department='财务部'
        )
        finance.set_password('finance123')
        db.session.add(finance)
    
    dept_manager = User.query.filter_by(username='manager').first()
    if not dept_manager:
        dept_manager = User(
            username='manager',
            email='manager@example.com',
            role='dept_manager',
            department='技术部'
        )
        dept_manager.set_password('manager123')
        db.session.add(dept_manager)
    
    regular_user = User.query.filter_by(username='user').first()
    if not regular_user:
        regular_user = User(
            username='user',
            email='user@example.com',
            role='user',
            department='技术部'
        )
        regular_user.set_password('user123')
        db.session.add(regular_user)
    
    categories = [
        {'name': '电子设备', 'depreciable_years': 5, 'is_high_value': True, 'description': '电脑、服务器等电子设备'},
        {'name': '办公家具', 'depreciable_years': 10, 'is_high_value': False, 'description': '办公桌、椅子等'},
        {'name': '运输设备', 'depreciable_years': 8, 'is_high_value': True, 'description': '车辆等运输设备'},
        {'name': '投影仪', 'depreciable_years': 5, 'is_high_value': True, 'description': '会议用投影仪'},
        {'name': '摄像机', 'depreciable_years': 5, 'is_high_value': True, 'description': '摄影摄像设备'},
        {'name': '软件', 'depreciable_years': 3, 'is_high_value': False, 'description': '正版软件授权'},
    ]
    
    for cat in categories:
        existing = AssetCategory.query.filter_by(name=cat['name']).first()
        if not existing:
            db.session.add(AssetCategory(**cat))
    
    db.session.commit()
    print('数据库初始化完成！')
    print('测试账户:')
    print('  管理员: admin / admin123')
    print('  财务: finance / finance123')
    print('  部门经理: manager / manager123')
    print('  普通用户: user / user123')

@app.cli.command()
def sample_data():
    from app.models import Asset, AssetCategory, User, Budget
    
    category = AssetCategory.query.filter_by(name='电子设备').first()
    admin = User.query.filter_by(username='admin').first()
    
    if category and admin:
        for i in range(5):
            asset = Asset(
                asset_code=f'SAMPLE-{20240100 + i}',
                name=f'台式电脑 - 型号{i+1}',
                category_id=category.id,
                specification='Intel i7, 16GB RAM, 512GB SSD',
                unit='台',
                quantity=1,
                unit_price=8000.0 + i * 500,
                total_value=8000.0 + i * 500,
                net_value=8000.0 + i * 500,
                location=f'办公室 {101 + i}',
                status='in_store',
                purchase_date=datetime.now() - timedelta(days=365 * i),
                depreciable_years=5,
                accumulated_depreciation=0.0
            )
            db.session.add(asset)
        
        projector_category = AssetCategory.query.filter_by(name='投影仪').first()
        if projector_category:
            projectors = [
                ('高级投影仪 - 会议室A', 'EPSON CB-L510U', 15000.0),
                ('高级投影仪 - 会议室B', 'EPSON CB-L510U', 15000.0),
                ('便携投影仪', 'EPSON EF-100', 8000.0),
            ]
            for i, (name, spec, price) in enumerate(projectors):
                asset = Asset(
                    asset_code=f'PROJ-{20240200 + i}',
                    name=name,
                    category_id=projector_category.id,
                    specification=spec,
                    unit='台',
                    quantity=1,
                    unit_price=price,
                    total_value=price,
                    net_value=price,
                    location=f'设备库',
                    status='in_store',
                    purchase_date=datetime.now() - timedelta(days=180),
                    depreciable_years=5,
                    accumulated_depreciation=0.0
                )
                db.session.add(asset)
        
        camera_category = AssetCategory.query.filter_by(name='摄像机').first()
        if camera_category:
            cameras = [
                ('专业摄像机 4K', 'SONY FX3', 35000.0),
                ('高清摄像机', 'SONY ZV-E1', 22000.0),
            ]
            for i, (name, spec, price) in enumerate(cameras):
                asset = Asset(
                    asset_code=f'CAM-{20240300 + i}',
                    name=name,
                    category_id=camera_category.id,
                    specification=spec,
                    unit='台',
                    quantity=1,
                    unit_price=price,
                    total_value=price,
                    net_value=price,
                    location=f'设备库',
                    status='in_store',
                    purchase_date=datetime.now() - timedelta(days=90),
                    depreciable_years=5,
                    accumulated_depreciation=0.0
                )
                db.session.add(asset)
        
        year = datetime.now().year
        for month in range(1, 13):
            budget = Budget(
                category_id=category.id,
                year=year,
                month=month,
                total_amount=50000.0,
                used_amount=10000.0,
                frozen_amount=5000.0,
                remaining_amount=35000.0
            )
            budget.calculate_remaining()
            db.session.add(budget)
        
        db.session.commit()
        print('示例数据已添加！')
        print('  - 5台台式电脑')
        print('  - 3台投影仪')
        print('  - 2台摄像机')
    else:
        print('请先运行 initdb 命令初始化数据库。')

@app.cli.command()
def run_reminders():
    from app.utils.scheduler import run_all_checks
    with app.app_context():
        run_all_checks(app)
    print('提醒检查已完成！')

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
