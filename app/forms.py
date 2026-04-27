from flask_wtf import FlaskForm
from wtforms import (
    StringField, PasswordField, BooleanField, SubmitField,
    TextAreaField, FloatField, IntegerField, SelectField,
    DateTimeField, DateField
)
from wtforms.validators import (
    DataRequired, Email, EqualTo, Length, Optional, NumberRange
)
from app.models import User, AssetCategory

class LoginForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired()])
    password = PasswordField('密码', validators=[DataRequired()])
    remember = BooleanField('记住我')
    submit = SubmitField('登录')

class RegistrationForm(FlaskForm):
    username = StringField('用户名', validators=[
        DataRequired(), Length(min=4, max=64)
    ])
    email = StringField('邮箱', validators=[
        DataRequired(), Email(), Length(max=120)
    ])
    password = PasswordField('密码', validators=[
        DataRequired(), Length(min=6)
    ])
    password2 = PasswordField('确认密码', validators=[
        DataRequired(), EqualTo('password', message='两次密码输入不一致')
    ])
    department = StringField('部门', validators=[Length(max=100)])
    submit = SubmitField('注册')

    def validate_username(self, username):
        user = User.query.filter_by(username=username.data).first()
        if user:
            raise ValueError('用户名已被使用')

    def validate_email(self, email):
        user = User.query.filter_by(email=email.data).first()
        if user:
            raise ValueError('邮箱已被注册')

class AssetForm(FlaskForm):
    name = StringField('资产名称', validators=[
        DataRequired(), Length(max=200)
    ])
    category_id = SelectField('资产类别', coerce=int, validators=[DataRequired()])
    specification = StringField('规格型号', validators=[Length(max=200)])
    unit = StringField('单位', validators=[Length(max=20)])
    quantity = IntegerField('数量', validators=[
        DataRequired(), NumberRange(min=1)
    ])
    unit_price = FloatField('单价', validators=[
        DataRequired(), NumberRange(min=0)
    ])
    location = StringField('存放位置', validators=[Length(max=200)])
    depreciable_years = IntegerField('折旧年限', validators=[
        Optional(), NumberRange(min=1)
    ])
    submit = SubmitField('提交')

    def __init__(self, *args, **kwargs):
        super(AssetForm, self).__init__(*args, **kwargs)
        self.category_id.choices = [
            (c.id, c.name) for c in AssetCategory.query.order_by(AssetCategory.name).all()
        ]

class PurchaseOrderForm(FlaskForm):
    title = StringField('申购单标题', validators=[
        DataRequired(), Length(max=200)
    ])
    description = TextAreaField('描述', validators=[Length(max=500)])
    category_id = SelectField('资产类别', coerce=int, validators=[DataRequired()])
    submit = SubmitField('保存')

    def __init__(self, *args, **kwargs):
        super(PurchaseOrderForm, self).__init__(*args, **kwargs)
        self.category_id.choices = [
            (c.id, c.name) for c in AssetCategory.query.order_by(AssetCategory.name).all()
        ]

class BudgetForm(FlaskForm):
    category_id = SelectField('资产类别', coerce=int, validators=[DataRequired()])
    year = IntegerField('年度', validators=[
        DataRequired(), NumberRange(min=2000, max=2100)
    ])
    month = SelectField('月份', coerce=int, validators=[Optional()], choices=[
        (None, '全年'), (1, '1月'), (2, '2月'), (3, '3月'), (4, '4月'),
        (5, '5月'), (6, '6月'), (7, '7月'), (8, '8月'), (9, '9月'),
        (10, '10月'), (11, '11月'), (12, '12月')
    ])
    total_amount = FloatField('预算总额', validators=[
        DataRequired(), NumberRange(min=0)
    ])
    submit = SubmitField('提交')

    def __init__(self, *args, **kwargs):
        super(BudgetForm, self).__init__(*args, **kwargs)
        self.category_id.choices = [
            (c.id, c.name) for c in AssetCategory.query.order_by(AssetCategory.name).all()
        ]

class ReservationForm(FlaskForm):
    asset_id = SelectField('选择资产', coerce=int, validators=[DataRequired()])
    purpose = TextAreaField('使用目的', validators=[
        DataRequired(), Length(max=500)
    ])
    start_time = DateTimeField('开始时间', validators=[DataRequired()], format='%Y-%m-%d %H:%M')
    end_time = DateTimeField('结束时间', validators=[DataRequired()], format='%Y-%m-%d %H:%M')
    submit = SubmitField('提交预约')

    def __init__(self, *args, **kwargs):
        super(ReservationForm, self).__init__(*args, **kwargs)
        from app.models import Asset
        self.asset_id.choices = [
            (a.id, f'{a.asset_code} - {a.name}') 
            for a in Asset.query.filter_by(status='in_store').order_by(Asset.name).all()
        ]

class MaintenanceForm(FlaskForm):
    issue_description = TextAreaField('问题描述', validators=[
        DataRequired(), Length(max=1000)
    ])
    submit = SubmitField('提交维修申请')

class DisposalForm(FlaskForm):
    disposal_type = SelectField('处置类型', validators=[DataRequired()], choices=[
        ('报废', '报废'),
        ('出售', '出售'),
        ('捐赠', '捐赠'),
        ('丢失', '丢失'),
        ('其他', '其他')
    ])
    reason = TextAreaField('处置原因', validators=[
        DataRequired(), Length(max=1000)
    ])
    disposal_value = FloatField('处置价值', validators=[
        Optional(), NumberRange(min=0)
    ])
    submit = SubmitField('提交处置申请')

class InventoryCheckForm(FlaskForm):
    title = StringField('盘点标题', validators=[
        DataRequired(), Length(max=200)
    ])
    submit = SubmitField('创建盘点单')

class FinanceReviewForm(FlaskForm):
    notes = TextAreaField('审核意见', validators=[Length(max=500)])
    action = SelectField('审核结果', validators=[DataRequired()], choices=[
        ('approve', '审核通过'),
        ('reject', '驳回')
    ])
    submit = SubmitField('提交审核')
