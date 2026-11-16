"""Store source bytes in the configured Drive folder using user OAuth."""
import io
import mimetypes
from pathlib import Path

from flask import current_app
from werkzeug.exceptions import ServiceUnavailable


def service():
    token = Path(current_app.config['GOOGLE_DRIVE_TOKEN_FILE'])
    if not token.is_file():
        raise ServiceUnavailable('Chưa kết nối Google Drive. Chạy scripts/connect_drive.py theo docs/GOOGLE_DRIVE.md.')
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        credentials = Credentials.from_authorized_user_file(str(token))
        if credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
        return build('drive', 'v3', credentials=credentials, cache_discovery=False)
    except Exception:
        raise ServiceUnavailable('Không thể xác thực Google Drive. Kiểm tra kết nối hoặc đăng nhập lại.') from None


def upload(filename, data):
    folder = current_app.config['GOOGLE_DRIVE_FOLDER_ID']
    api = service()
    try:
        from googleapiclient.http import MediaIoBaseUpload
        parent = api.files().get(fileId=folder, fields='id,mimeType,capabilities(canAddChildren)', supportsAllDrives=True).execute()
        if parent.get('mimeType') != 'application/vnd.google-apps.folder' or not parent.get('capabilities', {}).get('canAddChildren'):
            raise ServiceUnavailable('Tài khoản Google chưa có quyền tải file vào thư mục đã cấu hình.')
        media = MediaIoBaseUpload(io.BytesIO(data), mimetype=mimetypes.guess_type(filename)[0] or 'application/octet-stream', resumable=True)
        result = api.files().create(body={'name': filename, 'parents': [folder]}, media_body=media,
                                    fields='id', supportsAllDrives=True).execute()
        file_id = result['id']
        return file_id, f'https://drive.google.com/file/d/{file_id}/view'
    except ServiceUnavailable:
        raise
    except Exception:
        raise ServiceUnavailable('Không tải được tài liệu lên Google Drive. Kiểm tra quyền thư mục, dung lượng và kết nối; tài liệu chưa được ghi vào database.') from None


def trash(file_id):
    # Compensate only a file created by this ingestion attempt.
    try:
        service().files().update(fileId=file_id, body={'trashed': True}, supportsAllDrives=True).execute()
    except Exception:
        current_app.logger.error('Drive compensation failed for newly created file %s', file_id)
