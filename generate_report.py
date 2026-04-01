#!/usr/bin/env python3
"""
쿠팡 종합 리포트 자동 생성기

매월 3가지 로우 데이터를 분석하여 종합 리포트를 자동 생성합니다.
HTML 리포트 생성 + Notion / Google Sheets 자동 업로드를 지원합니다.

사용법:
    python generate_report.py                              # HTML 리포트만 생성
    python generate_report.py --notion                     # HTML + Notion 업로드
    python generate_report.py --sheets                     # HTML + Google Sheets 업로드
    python generate_report.py --notion --sheets            # HTML + Notion + Sheets 모두
    python generate_report.py --data-dir "2월 데이터"       # 다른 데이터 폴더 지정

초기 설정:
    python setup_guide.py                                  # Notion/Sheets API 연동 설정

필요 파일:
    1) 일별 판매 데이터 (SELLER_INSIGHTS_DAILY_SUMMARY_METRICS_*.xlsx)
    2) 제품별 판매 데이터 (SELLER_INSIGHTS_VENDOR_ITEM_METRICS_*.xlsx)
    3) [선택] 광고 리포트 CSV (chart.csv) - 일별 광고비/매출
    4) [선택] 키워드 리포트 XLSX (pa_daily_keyword_*.xlsx)
"""

import argparse
import json
import sys
import os
import webbrowser
from pathlib import Path

# 스크립트 디렉토리를 path에 추가
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_loader import load_ad_report, load_ad_creative_report, load_daily_sales, load_product_sales, load_keyword_report, analyze_data
from report_template import generate_html_report
from discord_utils import send_discord_notification

CONFIG_PATH = Path(os.path.dirname(os.path.abspath(__file__))) / "config.json"


def load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                config = json.load(f)
            # 필수 구조 검증
            for section in ["notion", "discord"]:
                if section not in config:
                    config[section] = {}
            return config
        except json.JSONDecodeError as e:
            print(f"  [오류] config.json 파싱 실패: {e}")
            print(f"  config.json 형식을 확인해주세요.")
            return {}
    return {}


def find_files_in_dir(data_dir: str) -> dict:
    """데이터 디렉토리에서 파일을 자동 탐색"""
    data_path = Path(data_dir)

    if not data_path.exists():
        print(f"[오류] 데이터 디렉토리를 찾을 수 없습니다: {data_dir}")
        sys.exit(1)

    files = {}

    # 광고 리포트 (선택): CSV 또는 nca_daily_creative XLSX
    csv_files = list(data_path.glob("*.csv"))
    creative_files = list(data_path.glob("*nca_daily_creative*.xlsx"))
    if csv_files:
        files["ad"] = str(csv_files[0])
        files["ad_type"] = "csv"
        print(f"  광고 리포트: {csv_files[0].name}")
    elif creative_files:
        files["ad"] = str(creative_files[0])
        files["ad_type"] = "creative"
        print(f"  광고 리포트: {creative_files[0].name} (크리에이티브)")
    else:
        files["ad"] = None
        files["ad_type"] = None
        print("  광고 리포트: 없음 (선택사항)")

    daily_files = list(data_path.glob("*DAILY*SUMMARY*METRICS*.xlsx"))
    if daily_files:
        files["daily"] = str(daily_files[0])
        print(f"  일별 판매: {daily_files[0].name}")
    else:
        print("[오류] 일별 판매 데이터(DAILY_SUMMARY_METRICS) 파일을 찾을 수 없습니다.")
        sys.exit(1)

    product_files = list(data_path.glob("*VENDOR*ITEM*METRICS*.xlsx"))
    if product_files:
        files["product"] = str(product_files[0])
        print(f"  제품별 판매: {product_files[0].name}")
    else:
        print("[오류] 제품별 판매 데이터(VENDOR_ITEM_METRICS) 파일을 찾을 수 없습니다.")
        sys.exit(1)

    # 키워드 리포트 (선택)
    keyword_files = list(data_path.glob("*keyword*.xlsx")) + list(data_path.glob("*pa_daily*.xlsx"))
    # 중복 제거
    keyword_files = list({str(f): f for f in keyword_files}.values())
    if keyword_files:
        files["keyword"] = str(keyword_files[0])
        print(f"  키워드 리포트: {keyword_files[0].name}")
    else:
        files["keyword"] = None
        print("  키워드 리포트: 없음 (선택사항)")

    return files


def main():
    parser = argparse.ArgumentParser(
        description="쿠팡 종합 리포트 자동 생성기",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    # 파일 지정
    parser.add_argument("--data-dir", "-d", help="데이터 파일 디렉토리 (기본: '리포트 자료')", default=None)
    parser.add_argument("--ad-file", help="광고 리포트 CSV 파일 경로")
    parser.add_argument("--daily-file", help="일별 판매 데이터 XLSX 파일 경로")
    parser.add_argument("--product-file", help="제품별 판매 데이터 XLSX 파일 경로")

    # 출력 설정
    parser.add_argument("--output-dir", "-o", help="리포트 출력 디렉토리 (기본: 'output')", default="output")
    parser.add_argument("--no-open", help="브라우저 자동 열기 비활성화", action="store_true")

    # 연동 옵션
    parser.add_argument("--notion", help="Notion에 리포트 업로드", action="store_true")
    parser.add_argument("--sheets", help="Google Sheets에 데이터 업로드", action="store_true")
    parser.add_argument("--discord", help="Discord Webhook으로 알림 전송", action="store_true")
    parser.add_argument("--force-html", help="기존 HTML 파일이 있어도 강제 재생성", action="store_true", dest="force_html")
    parser.add_argument("--report-title", help="Notion 리포트 페이지 제목 (기본: '쿠팡 종합 리포트 - {월}')")
    parser.add_argument("--target-sales", type=int, help="월 목표 매출 (예: 70000000)", default=None)
    parser.add_argument("--brand", help="브랜드명 (Notion 브랜드 페이지 자동 생성, 미지정 시 data-dir에서 추출)")

    args = parser.parse_args()
    config = load_config()

    # 연동 옵션 검증
    total_steps = 4
    if args.notion:
        total_steps += 1
    if args.sheets:
        total_steps += 1
    if args.discord:
        total_steps += 1

    print("=" * 60)
    print("  쿠팡 종합 리포트 자동 생성기")
    print("=" * 60)

    outputs = []
    if True:
        outputs.append("HTML")
    if args.notion:
        outputs.append("Notion")
    if args.sheets:
        outputs.append("Google Sheets")
    if args.discord:
        outputs.append("Discord")
    print(f"  출력: {' + '.join(outputs)}")
    print()

    step = 1

    # ========== 1. 파일 찾기 ==========
    if args.ad_file and args.daily_file and args.product_file:
        ad_type = "creative" if "nca_daily_creative" in args.ad_file else "csv"
        files = {"ad": args.ad_file, "ad_type": ad_type, "daily": args.daily_file, "product": args.product_file}
        print(f"[{step}/{total_steps}] 파일 확인 완료")
    else:
        data_dir = args.data_dir or "리포트 자료"
        script_dir = Path(os.path.dirname(os.path.abspath(__file__)))
        data_path = Path(data_dir)
        if not data_path.is_absolute():
            data_path = script_dir / data_path
        print(f"[{step}/{total_steps}] 데이터 파일 탐색 중... ({data_path})")
        files = find_files_in_dir(str(data_path))
    step += 1
    print()

    # ========== 2. 데이터 로딩 ==========
    print(f"[{step}/{total_steps}] 데이터 로딩 중...")
    try:
        ad_df = None
        if files.get("ad"):
            if files.get("ad_type") == "creative":
                ad_df = load_ad_creative_report(files["ad"], files.get("keyword"))
                src_label = "크리에이티브+키워드 합산" if files.get("keyword") else "크리에이티브"
                print(f"  광고 리포트: {len(ad_df)}일 데이터 로딩 완료 ({src_label})")
            else:
                ad_df = load_ad_report(files["ad"])
                print(f"  광고 리포트: {len(ad_df)}일 데이터 로딩 완료")
        else:
            print("  광고 리포트: 건너뜀 (파일 없음)")

        daily_df, daily_summary = load_daily_sales(files["daily"])
        print(f"  일별 판매: {len(daily_df)}일 데이터 로딩 완료")

        product_df = load_product_sales(files["product"])
        print(f"  제품별 판매: {len(product_df)}개 제품 데이터 로딩 완료")

        kw_df = None
        if files.get("keyword"):
            kw_df = load_keyword_report(files["keyword"])
            print(f"  키워드 리포트: {len(kw_df)}행 데이터 로딩 완료")
    except Exception as e:
        print(f"\n[오류] 데이터 로딩 실패: {e}")
        sys.exit(1)
    step += 1
    print()

    # ========== 3. 데이터 분석 ==========
    print(f"[{step}/{total_steps}] 데이터 분석 중...")
    try:
        analysis = analyze_data(ad_df, daily_df, product_df, kw_df, target_sales=args.target_sales)
        print(f"  분석 기간: {analysis['기간']}")
        print(f"  총 매출: {analysis['판매']['총매출']:,}원")
        if analysis['광고'].get('사용'):
            print(f"  총 광고비: {analysis['광고']['총광고비']:,}원")
            print(f"  ROAS: {analysis['광고']['ROAS']}%")
        else:
            print("  광고 데이터: 없음 (광고 분석 생략)")
        print(f"  인사이트: {len(analysis.get('인사이트', []))}건 도출")
        print(f"  필수확인: {len(analysis.get('필수확인', []))}건 도출")
        print(f"  개선사항: {len(analysis['개선사항'])}건 도출")
        print(f"  운영플랜: {len(analysis['운영플랜'])}건 수립")
    except Exception as e:
        print(f"\n[오류] 데이터 분석 실패: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    step += 1
    print()

    # ========== 4. HTML 리포트 생성 ==========
    print(f"[{step}/{total_steps}] HTML 리포트 생성 중...")
    try:
        html_content = generate_html_report(analysis)

        script_dir = Path(os.path.dirname(os.path.abspath(__file__)))
        output_path = Path(args.output_dir)
        if not output_path.is_absolute():
            output_path = script_dir / output_path
        output_path.mkdir(parents=True, exist_ok=True)

        # 파일명: 브랜드_광고리포트_날짜.html (브랜드 없으면 기존 형식)
        brand = args.brand
        if not brand and args.data_dir:
            parts = Path(args.data_dir).parts
            if len(parts) >= 2:
                brand = parts[-2] if (parts[-1].isdigit() or len(parts[-1]) == 6) else parts[-1]
        if brand and args.data_dir:
            date_code = Path(args.data_dir).parts[-1]
            if len(date_code) == 6 and date_code.isdigit():
                date_display = f"20{date_code[:2]}.{date_code[2:4]}.{date_code[4:6]}"
            elif len(date_code) == 8 and date_code.isdigit():
                date_display = f"{date_code[:4]}.{date_code[4:6]}.{date_code[6:8]}"
            else:
                date_display = date_code
            filename = f"{brand}_광고리포트_{date_display}.html"
        else:
            month_str = analysis["월"].replace("년 ", "_").replace("월", "")
            filename = f"쿠팡_종합리포트_{month_str}.html"
        filepath = output_path / filename

        # 기존 HTML이 있고 Discord/Notion만 실행하는 경우 덮어쓰지 않음
        only_deploy = (args.discord or args.notion) and not args.force_html
        if filepath.exists() and only_deploy:
            print(f"  기존 HTML 유지: {filepath}")
        else:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(html_content)
            print(f"  HTML 리포트: {filepath}")
    except Exception as e:
        print(f"\n[오류] HTML 리포트 생성 실패: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    step += 1
    print()

    # ========== 5. Notion 업로드 (선택) ==========
    notion_url = None
    if args.notion:
        print(f"[{step}/{total_steps}] Notion 업로드 중...")
        notion_config = config.get("notion", {})

        if not notion_config.get("api_key") or not notion_config.get("database_id"):
            print("  [경고] Notion API가 설정되지 않았습니다.")
            print("  'python setup_guide.py'를 실행하여 Notion 연동을 설정하세요.")
        else:
            try:
                from notion_exporter import export_to_notion
                # 브랜드명: --brand > data-dir 경로에서 추출
                brand = args.brand
                if not brand and args.data_dir:
                    # "리포트 자료/크래프트볼트/260323" → 크래프트볼트
                    parts = Path(args.data_dir).parts
                    if len(parts) >= 2:
                        brand = parts[-2] if parts[-1].isdigit() or len(parts[-1]) == 6 else parts[-1]
                html_file = str(filepath) if 'filepath' in locals() else None
                notion_url = export_to_notion(analysis, config, title=args.report_title, brand_name=brand, html_path=html_file)
                print(f"  Notion 업로드 완료: {notion_url}")
                
                # Save Notion URL alongside the HTML report for Discord bot retrieval
                if notion_url and 'filepath' in locals():
                    url_filepath = str(filepath) + ".url"
                    try:
                        with open(url_filepath, "w", encoding="utf-8") as url_f:
                            url_f.write(notion_url)
                        print(f"  Notion URL 저장 완료: {url_filepath}")
                    except Exception as e:
                        print(f"  [경고] Notion URL 파일 저장 실패: {e}")
            except Exception as e:
                print(f"  [오류] Notion 업로드 실패: {e}")
                import traceback
                traceback.print_exc()
        step += 1
        print()

    # ========== 6. Discord 알림 (선택) ==========
    if args.discord:
        print(f"[{step}/{total_steps}] Discord 알림 전송 중...")
        discord_config = config.get("discord", {})
        webhook_url = discord_config.get("webhook_url")

        # notion_url이 없으면 저장된 .url 파일에서 복원
        if not notion_url and 'filepath' in locals():
            url_filepath = str(filepath) + ".url"
            try:
                if Path(url_filepath).exists():
                    with open(url_filepath, "r", encoding="utf-8") as url_f:
                        notion_url = url_f.read().strip()
                    if notion_url:
                        print(f"  Notion URL 복원: {notion_url}")
            except Exception:
                pass

        if not webhook_url and not discord_config.get("bot_token"):
            print("  [경고] Discord Webhook URL 또는 Bot Token이 설정되지 않았습니다.")
        else:
            try:
                success = send_discord_notification(analysis, notion_url, config, brand=args.brand, html_path=str(filepath))
                if success:
                    print(f"  Discord 알림 전송 완료 (채널: {discord_config.get('channel_name', '쿠팡-리포트')})")
                else:
                    print("  Discord 알림 전송 실패 (로그 확인)")
            except Exception as e:
                print(f"  [오류] Discord 알림 전송 실패: {e}")
        step += 1
        print()

    # ========== 7. Google Sheets 업로드 (선택) ==========
    sheets_url = None
    if args.sheets:
        print(f"[{step}/{total_steps}] Google Sheets 업로드 중...")
        sheets_config = config.get("google_sheets", {})

        cred_file = sheets_config.get("credentials_file", "credentials.json")
        cred_path = Path(cred_file)
        if not cred_path.is_absolute():
            cred_path = Path(os.path.dirname(os.path.abspath(__file__))) / cred_path

        if not cred_path.exists():
            print("  [경고] Google Sheets 인증 파일이 없습니다.")
            print(f"  '{cred_path}' 파일이 필요합니다.")
            print("  'python setup_guide.py'를 실행하여 Google Sheets 연동을 설정하세요.")
        else:
            try:
                from sheets_exporter import export_to_sheets
                sheets_url = export_to_sheets(analysis, config)
                print(f"  Google Sheets 업로드 완료: {sheets_url}")
            except Exception as e:
                print(f"  [오류] Google Sheets 업로드 실패: {e}")
                import traceback
                traceback.print_exc()
        step += 1
        print()

    # ========== 결과 요약 ==========
    print("=" * 60)
    print("  리포트 생성 완료!")
    print("=" * 60)
    print(f"  HTML:   {filepath}")
    if notion_url:
        print(f"  Notion: {notion_url}")
    if sheets_url:
        print(f"  Sheets: {sheets_url}")
    print("=" * 60)

    # 브라우저에서 열기
    if not args.no_open:
        webbrowser.open(f"file://{filepath.resolve()}")

    return str(filepath)


if __name__ == "__main__":
    main()
