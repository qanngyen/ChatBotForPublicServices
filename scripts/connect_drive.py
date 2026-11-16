"""One-time local Google sign-in; keep credentials out of source control."""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--credentials', default=str(ROOT / 'backend/secrets/drive-client.json'))
    args = parser.parse_args()
    from config import Config
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    # Full Drive scope is needed to address an existing user-provided folder
    # without a Google Picker grant. Runtime operations target that folder only.
    flow = InstalledAppFlow.from_client_secrets_file(args.credentials, scopes=['https://www.googleapis.com/auth/drive'], autogenerate_code_verifier=True)
    credentials = flow.run_local_server(host='127.0.0.1', port=0, access_type='offline', prompt='consent')
    if not credentials.refresh_token:
        raise RuntimeError('Google did not return an offline refresh token; reconnect with consent.')
    api = build('drive', 'v3', credentials=credentials, cache_discovery=False)
    folder = api.files().get(fileId=Config.GOOGLE_DRIVE_FOLDER_ID, fields='id,mimeType,capabilities(canAddChildren)', supportsAllDrives=True).execute()
    if folder.get('mimeType') != 'application/vnd.google-apps.folder' or not folder.get('capabilities', {}).get('canAddChildren'):
        raise RuntimeError('This Google account cannot upload to the configured folder.')
    target = Path(Config.GOOGLE_DRIVE_TOKEN_FILE)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix('.tmp')
    temporary.write_text(credentials.to_json(), encoding='utf-8')
    os.replace(temporary, target)
    print('Drive connected. Restart backend. Token saved privately; do not share it.')


if __name__ == '__main__':
    main()
