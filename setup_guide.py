#!/usr/bin/env python3
"""
쿠팡 리포트 에이전트 - Notion & Google Sheets & Discord 연동 설정 가이드

이 스크립트를 실행하면 단계별로 API 연동 설정을 안내합니다.
    python3 setup_guide.py
"""

import json
import os
import sys
import webbrowser
from pathlib import Path

CONFIG_PATH = Path(__file__).parent / "config.json"


def load_config() -> dict:
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "notion": {"api_key": "", "database_id": "", "enabled": False},
        "google_sheets": {"credentials_file": "credentials.json", "spreadsheet_name": "쿠팡 종합 리포트", "enabled": False},
    }


def save_config(config: dict):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=4)
    print(f"  설정 저장 완료: {CONFIG_PATH}")


def setup_notion(config: dict):
    print()
    print("=" * 60)
    print("  Notion API 연동 설정")
    print("=" * 60)
    print()
    print("  [설정 순서]")
    print("  1. https://www.notion.so/my-integrations 에서 새 통합 생성")
    print("  2. 통합 이름: '쿠팡 리포트 에이전트' (원하는 이름)")
    print("  3. 생성 후 'Internal Integration Secret' 복사")
    print("  4. Notion에서 리포트를 저장할 페이지 열기")
    print("  5. 해당 페이지에서 '...' → '연결' → 생성한 통합 연결")
    print("  6. 페이지 URL에서 ID 복사 (32자리 영숫자)")
    print("     예: notion.so/My-Page-abc123def456... → abc123def456...")
    print()

    open_browser = input("  Notion Integrations 페이지를 열까요? (y/n): ").strip().lower()
    if open_browser == "y":
        webbrowser.open("https://www.notion.so/my-integrations")

    print()
    api_key = input("  Notion API Key (Secret): ").strip()
    if not api_key:
        print("  API Key가 입력되지 않았습니다. 건너뜁니다.")
        return

    page_id = input("  Notion 페이지 ID (32자리): ").strip().replace("-", "")
    if not page_id:
        print("  페이지 ID가 입력되지 않았습니다. 건너뜁니다.")
        return

    config["notion"]["api_key"] = api_key
    config["notion"]["database_id"] = page_id
    config["notion"]["enabled"] = True

    # 연결 테스트
    print()
    print("  연결 테스트 중...")
    try:
        from notion_client import Client
        notion = Client(auth=api_key)
        page = notion.pages.retrieve(page_id=page_id)
        title = ""
        for prop in page.get("properties", {}).values():
            if prop.get("type") == "title":
                titles = prop.get("title", [])
                if titles:
                    title = titles[0].get("plain_text", "")
                break
        print(f"  연결 성공! 페이지: {title or page_id[:8]}...")
    except Exception as e:
        print(f"  연결 실패: {e}")
        print("  설정은 저장되지만, API Key 또는 페이지 ID를 다시 확인하세요.")
        print("  (페이지에 통합이 연결되어 있는지도 확인하세요)")

    save_config(config)


def setup_google_sheets(config: dict):
    print()
    print("=" * 60)
    print("  Google Sheets API 연동 설정")
    print("=" * 60)
    print()
    print("  [설정 순서 - OAuth 2.0 데스크톱 앱 방식]")
    print("  1. https://console.cloud.google.com 에서 프로젝트 생성/선택")
    print("  2. 'Google Sheets API' + 'Google Drive API' 활성화")
    print("  3. 'OAuth 동의 화면' 구성 (외부, 앱 이름/이메일만 입력)")
    print("  4. '사용자 인증 정보' → 'OAuth 클라이언트 ID' 생성")
    print("     → 애플리케이션 유형: '데스크톱 앱'")
    print("  5. JSON 다운로드 → 프로젝트 폴더에 'credentials.json'으로 저장")
    print("  6. 최초 실행 시 브라우저에서 Google 로그인 (이후 자동)")
    print()

    open_browser = input("  Google Cloud Console을 열까요? (y/n): ").strip().lower()
    if open_browser == "y":
        webbrowser.open("https://console.cloud.google.com/apis/credentials")

    print()
    cred_file = input("  OAuth 클라이언트 JSON 파일 경로 (기본: credentials.json): ").strip()
    if not cred_file:
        cred_file = "credentials.json"

    # 상대경로이면 프로젝트 디렉토리 기준
    cred_path = Path(cred_file)
    if not cred_path.is_absolute():
        cred_path = Path(__file__).parent / cred_path

    if not cred_path.exists():
        print(f"  파일을 찾을 수 없습니다: {cred_path}")
        print(f"  OAuth 클라이언트 JSON 파일을 '{cred_path}' 경로에 복사한 후 다시 실행하세요.")
        config["google_sheets"]["credentials_file"] = cred_file
        save_config(config)
        return

    sheet_name = input("  스프레드시트 이름 (기본: 쿠팡 종합 리포트): ").strip()
    if not sheet_name:
        sheet_name = "쿠팡 종합 리포트"

    config["google_sheets"]["credentials_file"] = cred_file
    config["google_sheets"]["spreadsheet_name"] = sheet_name
    config["google_sheets"]["enabled"] = True

    # 연결 테스트 (OAuth 인증)
    print()
    print("  연결 테스트 중... (브라우저에서 Google 로그인이 필요할 수 있습니다)")
    try:
        from sheets_exporter import _get_oauth_client
        token_path = Path(__file__).parent / "token.json"
        gc, _ = _get_oauth_client(cred_path, token_path)

        import gspread
        try:
            sh = gc.open(sheet_name)
            print(f"  연결 성공! 스프레드시트: '{sheet_name}' (기존)")
        except gspread.SpreadsheetNotFound:
            sh = gc.create(sheet_name)
            print(f"  연결 성공! 스프레드시트: '{sheet_name}' (새로 생성)")
        print(f"  URL: {sh.url}")
    except Exception as e:
        print(f"  연결 실패: {e}")
        print("  설정은 저장되지만, 인증 파일을 다시 확인하세요.")

    save_config(config)


def setup_discord(config: dict):
    print()
    print("=" * 60)
    print("  Discord 봇 연동 설정")
    print("=" * 60)
    print()
    print("  [설정 순서]")
    print("  1. https://discord.com/developers/applications 에서 새 애플리케이션 생성")
    print("  2. 'Bot' 탭에서 봇 생성 후 토큰 복사 (Reset Token)")
    print("  3. 'OAuth2 → URL Generator'에서:")
    print("     → 스코프: bot, applications.commands 선택")
    print("     → 봇 권한: Send Messages, Attach Files, Embed Links 선택")
    print("  4. 생성된 URL로 봇을 서버에 초대")
    print()

    open_browser = input("  Discord Developer Portal을 열까요? (y/n): ").strip().lower()
    if open_browser == "y":
        webbrowser.open("https://discord.com/developers/applications")

    print()
    bot_token = input("  Discord Bot Token: ").strip()
    if not bot_token:
        print("  토큰이 입력되지 않았습니다. 건너뜁니다.")
        return

    config.setdefault("discord", {})
    config["discord"]["bot_token"] = bot_token
    config["discord"]["enabled"] = True

    print()
    print("  설정 완료! 봇을 실행하려면:")
    print("    python discord_bot.py")

    save_config(config)


def show_status(config: dict):
    print()
    print("=" * 60)
    print("  현재 연동 상태")
    print("=" * 60)
    print()

    notion = config.get("notion", {})
    sheets = config.get("google_sheets", {})
    discord_cfg = config.get("discord", {})

    notion_status = "연결됨" if notion.get("enabled") and notion.get("api_key") else "미설정"
    sheets_status = "연결됨" if sheets.get("enabled") and sheets.get("credentials_file") else "미설정"
    discord_status = "연결됨" if discord_cfg.get("enabled") and discord_cfg.get("bot_token") else "미설정"

    print(f"  Notion:        [{notion_status}]")
    if notion.get("api_key"):
        print(f"    API Key:     {notion['api_key'][:8]}...{notion['api_key'][-4:]}")
        print(f"    Page ID:     {notion.get('database_id', 'N/A')[:8]}...")

    print(f"  Google Sheets: [{sheets_status}]")
    if sheets.get("credentials_file"):
        print(f"    인증 파일:   {sheets['credentials_file']}")
        print(f"    시트 이름:   {sheets.get('spreadsheet_name', 'N/A')}")

    print(f"  Discord:       [{discord_status}]")
    if discord_cfg.get("bot_token"):
        token = discord_cfg["bot_token"]
        print(f"    Bot Token:   {token[:8]}...{token[-4:]}")

    print()


def main():
    print()
    print("=" * 60)
    print("  쿠팡 리포트 에이전트 - 연동 설정 가이드")
    print("=" * 60)

    config = load_config()
    show_status(config)

    while True:
        print("  [메뉴]")
        print("  1. Notion 연동 설정")
        print("  2. Google Sheets 연동 설정")
        print("  3. Discord 봇 연동 설정")
        print("  4. 현재 상태 확인")
        print("  q. 종료")
        print()

        choice = input("  선택: ").strip().lower()

        if choice == "1":
            setup_notion(config)
        elif choice == "2":
            setup_google_sheets(config)
        elif choice == "3":
            setup_discord(config)
        elif choice == "4":
            show_status(config)
        elif choice == "q":
            print("  설정을 종료합니다.")
            break
        else:
            print("  잘못된 입력입니다.")


if __name__ == "__main__":
    main()
