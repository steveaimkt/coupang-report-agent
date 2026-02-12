"""
쿠팡 종합 리포트 - Google Sheets 연동 모듈
분석 데이터를 Google 스프레드시트에 자동 업로드합니다.

인증 방식: OAuth 2.0 (데스크톱 앱)
  - 최초 실행 시 브라우저에서 Google 로그인 필요
  - 이후 자동으로 토큰 갱신

Drive 폴더 구조:
  쿠팡 리포트/
    └── 2026년 1월/
        └── 쿠팡 종합 리포트 - 2026년 1월
    └── 2026년 2월/
        └── 쿠팡 종합 리포트 - 2026년 2월

시트 구조:
  1. 종합 리포트 (전체 내용 한눈에)
  2. 일별 광고 데이터
  3. 일별 판매 데이터
  4. 제품별 상세
"""

import json
from pathlib import Path
import gspread
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def _fmt_money(value: int) -> str:
    if abs(value) >= 10000:
        man = value / 10000
        if man == int(man):
            return f"{int(man):,}만원"
        return f"{man:,.1f}만원"
    return f"{value:,}원"


def _get_oauth_client(cred_path: Path, token_path: Path):
    """OAuth 2.0 인증으로 gspread 클라이언트 생성"""
    creds = None

    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not cred_path.exists():
                raise FileNotFoundError(
                    f"OAuth 클라이언트 인증 파일을 찾을 수 없습니다: {cred_path}\n"
                    "Google Cloud Console에서 OAuth 클라이언트 ID(데스크톱 앱)를 생성하고\n"
                    f"JSON 파일을 다운로드하여 '{cred_path.name}'으로 저장하세요."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(cred_path), SCOPES)
            creds = flow.run_local_server(port=0)

        with open(token_path, "w") as f:
            f.write(creds.to_json())

    return gspread.authorize(creds), creds


# ========== Drive 폴더 관리 ==========

def _get_or_create_folder(drive_service, folder_name: str, parent_id: str = None) -> str:
    """Drive 폴더 가져오기 또는 생성, 폴더 ID 반환"""
    query = f"name='{folder_name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    if parent_id:
        query += f" and '{parent_id}' in parents"

    results = drive_service.files().list(q=query, fields="files(id, name)").execute()
    files = results.get("files", [])

    if files:
        return files[0]["id"]

    metadata = {
        "name": folder_name,
        "mimeType": "application/vnd.google-apps.folder",
    }
    if parent_id:
        metadata["parents"] = [parent_id]

    folder = drive_service.files().create(body=metadata, fields="id").execute()
    return folder["id"]


def _move_file_to_folder(drive_service, file_id: str, folder_id: str):
    """파일을 특정 폴더로 이동"""
    file = drive_service.files().get(fileId=file_id, fields="parents").execute()
    previous_parents = ",".join(file.get("parents", []))
    drive_service.files().update(
        fileId=file_id,
        addParents=folder_id,
        removeParents=previous_parents,
        fields="id, parents",
    ).execute()


# ========== 종합 리포트 시트 (Sheet1) ==========

def _build_full_report_sheet(data: dict) -> list:
    """종합 리포트 - 전체 내용을 하나의 시트에 정리"""
    ad = data["광고"]
    sales = data["판매"]
    products = data["제품"]
    cross = data["교차분석"]
    insights = data.get("인사이트", [])
    must_checks = data.get("필수확인", [])
    improvements = data.get("개선사항", [])
    plans = data.get("운영플랜", [])

    rows = []
    E = ""  # 빈 셀

    # ===== 제목 =====
    rows.append([f"쿠팡 종합 리포트 - {data['월']}", E, E, E, E, E, E, E])
    rows.append([f"{data['월']} 성과 분석 및 {data['다음월']} 운영 플랜", E, E, E, E, E, E, E])
    rows.append([f"분석 기간: {data['기간']} ({data['일수']}일)", E, E, E, E, E, E, E])
    rows.append([E] * 8)

    # ===== 섹션 1: 핵심 인사이트 =====
    rows.append(["■ 핵심 인사이트", E, E, E, E, E, E, E])
    rows.append(["유형", "제목", "내용", E, E, E, E, E])
    type_label = {"positive": "✅ 긍정", "warning": "⚠️ 주의", "danger": "🚨 위험", "info": "ℹ️ 참고"}
    for ins in insights:
        rows.append([type_label.get(ins["유형"], "참고"), ins["제목"], ins["내용"], E, E, E, E, E])
    rows.append([E] * 8)

    # ===== 섹션 2: 필수 확인사항 =====
    rows.append(["■ 이번 달 필수 확인사항", E, E, E, E, E, E, E])
    rows.append(["중요도", "항목", "설명", E, E, E, E, E])
    priority_icon = {"긴급": "🔴 긴급", "필수": "🟠 필수", "높음": "🟡 높음", "중간": "🟢 중간"}
    for chk in must_checks:
        rows.append([priority_icon.get(chk["중요도"], chk["중요도"]), chk["항목"], chk["설명"], E, E, E, E, E])
    rows.append([E] * 8)

    # ===== 섹션 3: Executive Summary =====
    rows.append(["■ Executive Summary", E, E, E, E, E, E, E])
    rows.append(["지표", "값", "비고", E, "지표", "값", "비고", E])
    rows.append([
        "총 매출", f'{sales["총매출"]:,}원', f'일평균 {_fmt_money(sales["일평균매출"])}', E,
        "총 광고비", f'{ad["총광고비"]:,}원', f'일평균 {_fmt_money(ad["일평균광고비"])}', E,
    ])
    rows.append([
        "ROAS", f'{ad["ROAS"]}%', f'광고매출 {_fmt_money(ad["총광고매출"])}', E,
        "순이익 추정", f'{cross["순이익추정"]:,}원', "매출 - 광고비", E,
    ])
    rows.append([
        "총 주문", f'{sales["총주문"]}건', f'일평균 {sales["일평균주문"]}건', E,
        "총 방문자", f'{sales["총방문자"]:,}명', f'일평균 {sales["일평균방문자"]:,}명', E,
    ])
    rows.append([
        "평균 전환율", f'{sales["평균전환율"]}%', f'총 판매량 {sales["총판매량"]}개', E,
        "퍼널", f'조회→장바구니 {sales["조회당장바구니율"]}%', f'장바구니→주문 {sales["장바구니당주문율"]}%', E,
    ])
    rows.append([E] * 8)

    # ===== 섹션 4: 광고 성과 요약 =====
    rows.append(["■ 광고 성과 분석", E, E, E, E, E, E, E])
    rows.append([
        f'광고비 최대일: {ad["광고비최대일"]} ({_fmt_money(ad["광고비최대금액"])})',
        E,
        f'광고비 최소일: {ad["광고비최소일"]} ({_fmt_money(ad["광고비최소금액"])})',
        E,
        f'ROAS 최고일: {ad["ROAS최고일"]} ({ad["ROAS최고값"]}%)',
        E,
        f'ROAS 최저일: {ad["ROAS최저일"]} ({ad["ROAS최저값"]}%)',
        E,
    ])
    rows.append([E] * 8)

    # 주간별 성과
    rows.append(["■ 주간별 성과", E, E, E, E, E, E, E])
    rows.append(["주차", "광고비", "광고매출", "ROAS(%)", "매출", "주문", "방문자", "전환율(%)"])
    for w_ad, w_sales in zip(ad["주간별"], sales["주간별"]):
        rows.append([
            f'{w_ad["주차"]}주차',
            _fmt_money(int(w_ad["광고비"])),
            _fmt_money(int(w_ad["광고매출"])),
            f'{w_ad["ROAS"]}%',
            _fmt_money(int(w_sales["매출"])),
            f'{int(w_sales["주문"])}건',
            f'{int(w_sales["방문자"])}명',
            f'{w_sales["전환율"]}%',
        ])
    rows.append([E] * 8)

    # ===== 섹션 5: 판매 성과 요약 =====
    rows.append(["■ 판매 성과 분석", E, E, E, E, E, E, E])
    rows.append([
        f'매출 최고일: {sales["매출최고일"]} ({_fmt_money(sales["매출최고금액"])})',
        E,
        f'매출 최저일: {sales["매출최저일"]} ({_fmt_money(sales["매출최저금액"])})',
        E,
        f'전환율 최고일: {sales["전환율최고일"]} ({sales["전환율최고값"]}%)',
        E, E, E,
    ])
    rows.append([E] * 8)

    # ===== 섹션 6: 제품별 매출 TOP =====
    rows.append(["■ 제품별 매출 분석", E, E, E, E, E, E, E])
    rows.append(["순위", "상품명", "방문자", "주문", "판매량", "매출", "전환율(%)", "비고"])
    top_products = [p for p in products["상품별요약"] if p["매출"] > 0]
    for i, p in enumerate(top_products[:15], 1):
        name = p["상품명"][:30] + ("..." if len(p["상품명"]) > 30 else "")
        ratio = round(p["매출"] / sales["총매출"] * 100, 1) if sales["총매출"] > 0 else 0
        rows.append([
            i, name, int(p["방문자"]), int(p["주문"]),
            int(p["판매량"]), _fmt_money(int(p["매출"])),
            f'{p["전환율"]}%', f'매출비중 {ratio}%',
        ])
    rows.append([E] * 8)

    # ===== 섹션 7: 교차 분석 =====
    rows.append(["■ 광고-판매 교차 분석", E, E, E, E, E, E, E])
    rows.append(["분석 항목", "상관계수", "해석", E, E, E, E, E])
    def _interpret(val):
        abs_val = abs(val)
        if abs_val >= 0.7:
            return "강한 양의 상관" if val > 0 else "강한 음의 상관"
        elif abs_val >= 0.4:
            return "보통 양의 상관" if val > 0 else "보통 음의 상관"
        elif abs_val >= 0.2:
            return "약한 양의 상관" if val > 0 else "약한 음의 상관"
        return "상관관계 없음"
    rows.append(["광고비 ↔ 방문자", cross["광고비_방문자_상관"], _interpret(cross["광고비_방문자_상관"]), E, E, E, E, E])
    rows.append(["광고비 ↔ 주문", cross["광고비_주문_상관"], _interpret(cross["광고비_주문_상관"]), E, E, E, E, E])
    rows.append(["광고비 ↔ 매출", cross["광고비_매출_상관"], _interpret(cross["광고비_매출_상관"]), E, E, E, E, E])
    rows.append([E] * 8)

    # ===== 섹션 8: 개선사항 =====
    rows.append([f"■ {data['다음월']} 개선사항", E, E, E, E, E, E, E])
    rows.append(["우선순위", "카테고리", "현황", "개선안", E, E, E, E])
    priority_emoji = {"높음": "🔴 높음", "중간": "🟡 중간", "낮음": "🟢 낮음"}
    for imp in improvements:
        rows.append([
            priority_emoji.get(imp["우선순위"], imp["우선순위"]),
            imp["카테고리"], imp["현황"], imp["개선안"], E, E, E, E,
        ])
    rows.append([E] * 8)

    # ===== 섹션 9: 운영 플랜 =====
    rows.append([f"■ {data['다음월']} 운영 플랜", E, E, E, E, E, E, E])
    rows.append(["영역", "목표", "세부 계획", "KPI", E, E, E, E])
    for plan in plans:
        rows.append([plan["영역"], plan["목표"], plan["세부계획"], plan["KPI"], E, E, E, E])

    return rows


# ========== 상세 데이터 시트 ==========

def _build_ad_daily_sheet(data: dict) -> list:
    ad = data["광고"]
    rows = [["날짜", "광고비", "광고매출", "ROAS(%)"]]
    for d in ad["일별"]:
        rows.append([d["날짜str"], int(d["광고비"]), int(d["광고매출"]), float(d["ROAS"])])
    rows.append(["합계", ad["총광고비"], ad["총광고매출"], ad["ROAS"]])
    return rows


def _build_sales_daily_sheet(data: dict) -> list:
    sales = data["판매"]
    rows = [["날짜", "방문자", "조회", "장바구니", "주문", "전환율(%)", "판매량", "매출"]]
    for d in sales["일별"]:
        rows.append([
            d["날짜str"], int(d["방문자"]), int(d["조회"]), int(d["장바구니"]),
            int(d["주문"]), float(d["구매전환율"]), int(d["판매량"]), int(d["매출"]),
        ])
    rows.append([
        "합계", sales["총방문자"], sales["총조회"], sales["총장바구니"],
        sales["총주문"], sales["평균전환율"], sales["총판매량"], sales["총매출"],
    ])
    return rows


def _build_product_sheet(data: dict) -> list:
    products = data["제품"]
    rows = [["상품명", "방문자", "조회", "장바구니", "주문", "판매량", "매출", "전환율(%)", "취소금액", "취소수"]]
    for p in products["상품별요약"]:
        rows.append([
            p["상품명"], int(p["방문자"]), int(p["조회"]), int(p["장바구니"]),
            int(p["주문"]), int(p["판매량"]), int(p["매출"]), float(p["전환율"]),
            int(p.get("취소금액", 0)), int(p.get("취소수", 0)),
        ])
    return rows


# ========== 서식 적용 ==========

def _apply_report_formatting(ws, total_rows: int):
    """종합 리포트 시트에 서식 적용"""
    # 제목 행 (1행)
    ws.format("A1:H1", {
        "textFormat": {"bold": True, "fontSize": 14},
        "backgroundColor": {"red": 0.13, "green": 0.13, "blue": 0.24},
    })
    # 부제목 (2~3행)
    ws.format("A2:H3", {
        "textFormat": {"fontSize": 10, "foregroundColor": {"red": 0.6, "green": 0.6, "blue": 0.6}},
    })

    # 섹션 헤더 찾아서 서식 적용 (■ 로 시작하는 행)
    # batch_format으로 한번에 처리
    section_fmt = {
        "textFormat": {"bold": True, "fontSize": 11},
        "backgroundColor": {"red": 0.95, "green": 0.95, "blue": 1.0},
    }
    sub_header_fmt = {
        "textFormat": {"bold": True, "fontSize": 10},
        "backgroundColor": {"red": 0.93, "green": 0.93, "blue": 0.93},
        "horizontalAlignment": "CENTER",
    }

    batch = []
    # 전체 데이터를 읽어서 섹션 행 찾기
    all_values = ws.get_all_values()
    for i, row in enumerate(all_values):
        if row and row[0] and row[0].startswith("■"):
            batch.append({"range": f"A{i+1}:H{i+1}", "format": section_fmt})
            # 바로 다음 행은 서브 헤더
            if i + 1 < len(all_values):
                next_row = all_values[i + 1]
                if next_row and next_row[0] and not next_row[0].startswith("■"):
                    batch.append({"range": f"A{i+2}:H{i+2}", "format": sub_header_fmt})

    if batch:
        ws.batch_format(batch)

    # 열 너비 조정
    try:
        ws.columns_auto_resize(0, 8)
    except Exception:
        pass


def _apply_data_formatting(ws, row_count: int, col_count: int):
    """데이터 시트에 서식 적용"""
    col_letter = chr(64 + min(col_count, 26))
    ws.format(f"A1:{col_letter}1", {
        "textFormat": {"bold": True},
        "backgroundColor": {"red": 0.93, "green": 0.93, "blue": 0.93},
        "horizontalAlignment": "CENTER",
    })
    # 합계 행
    ws.format(f"A{row_count}:{col_letter}{row_count}", {
        "textFormat": {"bold": True},
        "backgroundColor": {"red": 0.95, "green": 0.95, "blue": 1.0},
    })
    try:
        ws.columns_auto_resize(0, col_count)
    except Exception:
        pass


# ========== 워크시트 관리 ==========

def _get_or_create_worksheet(spreadsheet, title: str, rows: int = 100, cols: int = 20):
    try:
        ws = spreadsheet.worksheet(title)
        ws.clear()
        return ws
    except gspread.WorksheetNotFound:
        return spreadsheet.add_worksheet(title=title, rows=rows, cols=cols)


# ========== 메인 내보내기 ==========

def export_to_sheets(data: dict, config: dict) -> str:
    """분석 데이터를 Google Sheets에 업로드 (Drive 폴더 구조 포함)"""
    cred_file = config["google_sheets"]["credentials_file"]

    project_dir = Path(__file__).parent
    cred_path = Path(cred_file)
    if not cred_path.is_absolute():
        cred_path = project_dir / cred_path
    token_path = project_dir / "token.json"

    gc, creds = _get_oauth_client(cred_path, token_path)
    drive_service = build("drive", "v3", credentials=creds)

    month_label = data["월"]  # e.g. "2026년 1월"

    # ===== 1. Drive 폴더 구조 생성 =====
    root_folder_id = _get_or_create_folder(drive_service, "쿠팡 리포트")
    month_folder_id = _get_or_create_folder(drive_service, month_label, parent_id=root_folder_id)

    # ===== 2. 스프레드시트 생성 =====
    sheet_title = f"쿠팡 종합 리포트 - {month_label}"

    # 기존 스프레드시트가 월별 폴더에 있는지 확인
    query = (
        f"name='{sheet_title}' "
        f"and mimeType='application/vnd.google-apps.spreadsheet' "
        f"and '{month_folder_id}' in parents "
        f"and trashed=false"
    )
    existing = drive_service.files().list(q=query, fields="files(id)").execute().get("files", [])

    if existing:
        spreadsheet = gc.open_by_key(existing[0]["id"])
    else:
        spreadsheet = gc.create(sheet_title)
        _move_file_to_folder(drive_service, spreadsheet.id, month_folder_id)

    # ===== 3. 종합 리포트 시트 (Sheet1) =====
    report_rows = _build_full_report_sheet(data)

    # 첫 번째 시트를 "종합 리포트"로 사용
    first_sheet = spreadsheet.sheet1
    first_sheet.clear()
    try:
        first_sheet.update_title("종합 리포트")
    except Exception:
        pass
    first_sheet.resize(rows=len(report_rows) + 10, cols=8)
    first_sheet.update("A1", report_rows)

    try:
        _apply_report_formatting(first_sheet, len(report_rows))
    except Exception:
        pass

    # ===== 4. 상세 데이터 시트 =====
    detail_sheets = {
        "일별 광고 데이터": _build_ad_daily_sheet(data),
        "일별 판매 데이터": _build_sales_daily_sheet(data),
        "제품별 상세": _build_product_sheet(data),
    }

    for ws_title, rows in detail_sheets.items():
        ws = _get_or_create_worksheet(
            spreadsheet, ws_title,
            rows=len(rows) + 5,
            cols=max(len(r) for r in rows) + 2,
        )
        ws.update("A1", rows)
        try:
            _apply_data_formatting(ws, len(rows), max(len(r) for r in rows))
        except Exception:
            pass

    # 기본 Sheet1 삭제 (이름이 Sheet1인 시트가 남아있으면)
    try:
        default_sheet = spreadsheet.worksheet("Sheet1")
        if len(spreadsheet.worksheets()) > 1:
            spreadsheet.del_worksheet(default_sheet)
    except (gspread.WorksheetNotFound, gspread.exceptions.APIError):
        pass

    return spreadsheet.url
