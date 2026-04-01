# 쿠팡 리포트 에이전트

쿠팡 셀러 인사이트 로우 데이터 3~4종 → HTML + Notion + Discord 리포트 자동 생성. LLM 미사용, 룰 기반 인사이트 엔진 (비용 0).

## 실행 명령

```bash
source .venv/bin/activate

# HTML 리포트만
python generate_report.py --data-dir "리포트 자료/크래프트볼트/260323" --brand "크래프트볼트"

# Notion + Discord 배포 (기존 HTML 보호, 덮어쓰지 않음)
python generate_report.py --data-dir "리포트 자료/크래프트볼트/260323" --brand "크래프트볼트" --notion --discord --no-open

# HTML 강제 재생성 (수동 추가 섹션 초기화됨)
python generate_report.py --data-dir "리포트 자료/크래프트볼트/260323" --brand "크래프트볼트" --force-html

# 폴더 감시 자동 스케줄러 (1차 초안만 생성, 완료 시 Discord 알림)
python scheduler.py

# 테스트
python -m unittest test_scheduler.py
```

## 리포트 작성 방법

Claude Code에서 `/start` 입력 → 7단계 워크플로우가 자동 실행됩니다.
각 Step 완료 시 사용자 확인을 받고 다음으로 진행합니다.

## 7단계 워크플로우 (/start)

```
Step 1. 데이터 분석 & 1차 리포트 (자동: scheduler.py / 수동: generate_report.py)
Step 2. 목표 & 마케팅 플랜 수집 (이번달 목표, 마케팅 플랜, 다음달 목표)
Step 3. 최종 리포트 + 수동 섹션 추가 (광고운영 3열, 마케팅 플랜, 데이터 분석)
Step 4. Notion + HTML 배포 (HTML 보호 모드 + 다운로드 파일 첨부)
Step 5. Discord 알림 ([브랜드명] 표시, channel_id 직접 접근)
Step 6. 수정 대응 (3곳 동시: HTML + Notion 페이지 + Notion 다운로드 파일)
Step 7. 메신저 보고용 요약 (카톡/슬랙 복사용)
```

## 데이터 흐름

```
리포트 자료/{브랜드}/{날짜}/
  → data_loader.py: load_*() 4종 → analyze_data() → analysis dict
    → report_template.py → HTML
    → notion_exporter.py → Notion (+ HTML 다운로드 파일 첨부)
    → discord_utils.py → Discord ([브랜드명] Embed)
```

## 입력 파일 패턴

- `*.csv` → 광고 리포트 (선택). 컬럼: 날짜, 광고비, 광고매출
- `*DAILY*SUMMARY*METRICS*.xlsx` → 일별 판매 (필수)
- `*VENDOR*ITEM*METRICS*.xlsx` → 제품별 판매 (필수)
- `*nca_daily_creative*.xlsx` → 크리에이티브 리포트 (선택)
- `*pa_daily_keyword*.xlsx` → 키워드 리포트 (선택)

## 주요 플래그

| 플래그 | 설명 |
|--------|------|
| `--brand` | 브랜드명 (파일명 + Discord 알림에 반영) |
| `--target-sales` | 월 목표 매출 (원 단위) |
| `--force-html` | 기존 HTML 강제 재생성 (수동 섹션 초기화) |
| `--no-open` | 브라우저 자동 열기 비활성화 |

> ⚠️ `--discord`/`--notion` 단독 실행 시 기존 HTML 보호 (수동 추가 섹션 유지)

## 자연어 데이터 분석

`/start` 외에 데이터 경로를 지정하면 자연어로 자유 분석 가능:
- 매출/트래픽 분석, 제품 분석, 광고 효율, 키워드 TOP, 목표 달성 시뮬레이션
- Notion/Discord 직접 수정, 제품 트렌드 분석
- 예: `리포트 자료/크래프트볼트/2월 리포트 데이터 분석해` → 즉시 분석

## 코딩 규칙

- Python 3.9+ 호환, venv: `.venv/`
- 금액 포맷: >= 1억 → "1.2억원" / >= 1만 → "123만원" / < 1만 → "9,999원"
- 에러 격리: Notion/Discord 실패해도 HTML은 항상 생성
- 한국어 우선: 모든 라벨, 인사이트, UI 텍스트
- ROAS 계산: 전체 매출 / 총 광고비 (광고매출 기준 아님)
- 월간 예측: 최근 7일 가중 평균 50% + 전체 평균 50%
- 수정 시 3곳 동시: HTML + Notion 페이지 + Notion 다운로드 파일
- 인증 정보: `config.json` (Notion API key, Discord bot token/channel_id)
- 내부 자료: GitHub 등 외부 업로드 금지
