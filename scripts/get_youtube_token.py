"""One-time local helper to generate YOUTUBE_REFRESH_TOKEN for headless GitHub Actions uploads.

Usage:
1. In Google Cloud Console, enable "YouTube Data API v3".
2. Create an OAuth 2.0 Client ID of type "Desktop app" and download client_secret.json.
3. Run:
   python scripts/get_youtube_token.py path/to/client_secret.json
4. Save the printed CLIENT_ID, CLIENT_SECRET, and REFRESH_TOKEN into .env or GitHub Secrets.
"""

from __future__ import annotations

import sys
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python scripts/get_youtube_token.py <path-to-client_secret.json>")
        return 1

    secret_file = Path(sys.argv[1])
    if not secret_file.exists():
        print(f"File not found: {secret_file}")
        return 1

    flow = InstalledAppFlow.from_client_secrets_file(str(secret_file), SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")

    print("\n=== Add these to your .env or GitHub Repository Secrets ===")
    print(f"YOUTUBE_CLIENT_ID={creds.client_id}")
    print(f"YOUTUBE_CLIENT_SECRET={creds.client_secret}")
    print(f"YOUTUBE_REFRESH_TOKEN={creds.refresh_token}")
    print("===========================================================\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
