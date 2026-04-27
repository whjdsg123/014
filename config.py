import os

basedir = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'asset-management-secret-key-2024'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, 'asset_management.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    MAIL_SERVER = os.environ.get('MAIL_SERVER') or 'smtp.example.com'
    MAIL_PORT = int(os.environ.get('MAIL_PORT') or 587)
    MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS') is not None
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
    ADMINS = ['admin@example.com']
    
    DEPRECIATION_NOTIFY_DAYS = 30
    INVENTORY_NOTIFY_DAYS = 7
    OVERDUE_NOTIFY_DAYS = 3
    
    SCHEDULER_API_ENABLED = True
    
    RESERVATION_ROLES = {
        'user': {
            'max_duration_hours': 4,
            'max_value_threshold': 0,
            'requires_approval': True,
            'can_approve': False
        },
        'dept_manager': {
            'max_duration_hours': 8,
            'max_value_threshold': 10000,
            'requires_approval': True,
            'approve_threshold': 10000,
            'can_approve': True
        },
        'finance': {
            'max_duration_hours': 24,
            'max_value_threshold': 50000,
            'requires_approval': False,
            'approve_threshold': 50000,
            'can_approve': True
        },
        'admin': {
            'max_duration_hours': 168,
            'max_value_threshold': 0,
            'requires_approval': False,
            'approve_threshold': 0,
            'can_approve': True
        }
    }

class DevelopmentConfig(Config):
    DEBUG = True

class ProductionConfig(Config):
    DEBUG = False

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}
