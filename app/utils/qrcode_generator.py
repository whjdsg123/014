import qrcode
from io import BytesIO
import base64
from flask import url_for

def generate_qr_code(data, box_size=10, border=4, fill_color='black', back_color='white'):
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=box_size,
        border=border,
    )
    qr.add_data(data)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color=fill_color, back_color=back_color)
    
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode()
    
    return img_str

def generate_asset_qr(asset):
    asset_info = {
        'asset_code': asset.asset_code,
        'name': asset.name,
        'id': asset.id,
        'type': 'asset'
    }
    
    data = f"asset:{asset.id}:{asset.asset_code}"
    qr_code = generate_qr_code(data)
    
    return qr_code

def generate_reservation_qr(reservation):
    data = f"reservation:{reservation.id}:{reservation.scan_code}"
    qr_code = generate_qr_code(data)
    
    return qr_code

def generate_asset_label_data(asset):
    qr_code = generate_asset_qr(asset)
    
    label_data = {
        'asset': asset,
        'qr_code': qr_code,
        'qr_code_data': f"asset:{asset.id}:{asset.asset_code}"
    }
    
    return label_data

def generate_batch_labels(assets):
    labels = []
    for asset in assets:
        labels.append(generate_asset_label_data(asset))
    return labels

def get_label_template(asset, qr_code):
    template = f"""
    <div class="asset-label" style="width: 300px; border: 1px solid #000; padding: 10px; margin: 10px; page-break-inside: avoid;">
        <div style="text-align: center; margin-bottom: 10px;">
            <h3 style="margin: 0; font-size: 16px;">资产标签</h3>
        </div>
        <div style="display: flex; justify-content: center; margin-bottom: 10px;">
            <img src="data:image/png;base64,{qr_code}" alt="QR Code" style="width: 120px; height: 120px;"/>
        </div>
        <div style="font-size: 12px; line-height: 1.5;">
            <div><strong>资产编码:</strong> {asset.asset_code}</div>
            <div><strong>资产名称:</strong> {asset.name}</div>
            <div><strong>规格型号:</strong> {asset.specification or '-'}</div>
            <div><strong>存放位置:</strong> {asset.location or '-'}</div>
            <div><strong>资产价值:</strong> ¥{asset.total_value:,.2f}</div>
            <div><strong>购入日期:</strong> {asset.purchase_date.strftime('%Y-%m-%d') if asset.purchase_date else '-'}</div>
        </div>
    </div>
    """
    return template

def generate_printable_labels(assets):
    labels_html = '<div style="display: flex; flex-wrap: wrap; justify-content: center;">'
    
    for asset in assets:
        qr_code = generate_asset_qr(asset)
        labels_html += get_label_template(asset, qr_code)
    
    labels_html += '</div>'
    
    print_style = """
    <style>
        @media print {
            body { margin: 0; padding: 0; }
            .asset-label { page-break-inside: avoid; }
            .no-print { display: none !important; }
        }
    </style>
    """
    
    full_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>资产标签打印</title>
        <meta charset="UTF-8">
        {print_style}
    </head>
    <body>
        <div class="no-print" style="text-align: center; padding: 20px;">
            <button onclick="window.print()">打印标签</button>
            <button onclick="window.close()">关闭</button>
        </div>
        {labels_html}
    </body>
    </html>
    """
    
    return full_html
