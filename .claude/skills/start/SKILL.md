---
name: start
description: "쿠팡 광고 리포트 7단계 워크플로우. 데이터 분석 → 목표 수집 → 최종 리포트 → 수동 섹션 추가 → Notion/HTML 배포 → Discord 알림 → 메신저 보고용 요약. /start, 리포트 작성해줘, 리포트 시작 등으로 호출."
---

# 쿠팡 광고 리포트 워크플로우

아래 7단계를 순서대로 실행합니다. 각 Step 완료 시 사용자 확인을 받고 다음으로 진행합니다.

## 변수 설정

사용자가 데이터 경로를 제공하면 아래 변수를 추출합니다:
- `{data_path}`: 데이터 폴더 경로 (예: `리포트 자료/크래프트볼트/260323`)
- `{brand}`: 경로에서 추출 (끝에서 두 번째 세그먼트, 예: `크래프트볼트`)
- `{date_code}`: 경로 마지막 세그먼트 (예: `260323`, YYMMDD 형식)
- `{date_display}`: date_code를 파싱하여 표시용 날짜 생성 (예: `260323` → `2026.03.23`)
- `{report_title}`: `{brand} 광고 리포트 {date_display}` (예: `크래프트볼트 광고 리포트 2026.03.23`)
- `{html_filename}`: `{brand}_광고리포트_{date_display}.html` (예: `크래프트볼트_광고리포트_2026.03.23.html`)

### date_code 파싱 규칙
- YYMMDD 6자리: `260323` → `2026.03.23`
- YYYYMMDD 8자리: `20260323` → `2026.03.23`
- 그 외: 그대로 사용

경로가 없으면 `리포트 자료/` 하위 폴더를 `ls`로 보여주고 사용자에게 선택을 요청합니다.

---

## Step 1. 데이터 분석 & 1차 리포트

Step 1은 두 가지 방식 중 하나로 진행됩니다:

### 방식 A: 자동 초안 (scheduler.py)

`scheduler.py`가 백그라운드에서 `리포트 자료/` 폴더를 10초마다 감시합니다.
새 파일이 추가되면 자동으로 1차 HTML 초안을 생성합니다.

```bash
# 터미널에서 스케줄러 실행 (백그라운드 상시 가동)
cd "/Users/stevehan/Desktop/패캠 에이전트/쿠팡 종합 리포트 에이전트" && source .venv/bin/activate && python scheduler.py
```

- 사용자가 `리포트 자료/{brand}/{date_code}/` 폴더에 데이터 파일을 넣으면 자동 감지
- HTML 초안이 `output/{주차}/{brand}/` 에 자동 생성
- 초안 생성 완료 후 `/start`로 Step 2부터 이어서 진행

### 방식 B: 수동 생성

사용자가 데이터 경로를 직접 지정하여 1차 리포트를 생성합니다.

1. 데이터 폴더의 파일 목록을 확인합니다:
   ```bash
   ls "{data_path}/"
   ```

2. 1차 HTML 리포트를 생성합니다:
   ```bash
   cd "/Users/stevehan/Desktop/패캠 에이전트/쿠팡 종합 리포트 에이전트" && source .venv/bin/activate && python generate_report.py --data-dir "{data_path}" --report-title "{report_title}" --brand "{brand}" --no-open
   ```

### 공통: 결과 확인

어느 방식이든 1차 리포트 생성 후 핵심 수치를 사용자에게 요약 표시합니다:

```
--- Step 1/7 완료: 데이터 분석 ---
  브랜드: {brand}
  분석 기간: {기간} ({일수}일)
  총 매출: {총매출}
  총 광고비: {총광고비}
  ROAS: {ROAS}%
  인사이트: {N}건 / 필수확인: {N}건
```

### 사용자 확인

> 1차 분석 결과입니다. 확인 후 다음 단계로 진행하겠습니다.

---

## Step 2. 목표 & 마케팅 플랜 수집

### 사용자에게 질문

아래 3가지를 한 번에 질문합니다:

> Step 2로 진행합니다. 아래 정보를 알려주세요:
>
> 1. **이번 달 목표 매출**은 얼마인가요? (예: 7000만원, 1.5억) — 없으면 "없음"
> 2. **마케팅 플랜이나 특이사항**이 있나요? (예: 광고비 증액 계획, 신제품 런칭, 프로모션 등) — 없으면 "없음"
> 3. **다음 달 목표 매출**은 얼마인가요? — 없으면 "없음"

### 금액 파싱 규칙
- "7000만원" 또는 "7000만" → 70000000
- "1.5억" 또는 "1억5000만" → 150000000
- 숫자만 → 그대로 사용

### 사용자 응답 대기

응답을 받으면 Step 3로 진행합니다.

---

## Step 3. 최종 리포트 생성 & 수동 섹션 추가

### 실행

1. 목표 매출이 있으면 `--target-sales` 포함하여 재생성합니다:
   ```bash
   cd "/Users/stevehan/Desktop/패캠 에이전트/쿠팡 종합 리포트 에이전트" && source .venv/bin/activate && python generate_report.py --data-dir "{data_path}" --report-title "{report_title}" --target-sales {목표매출} --force-html
   ```

2. 생성된 HTML 파일에 아래 수동 섹션을 직접 추가합니다 (개선사항 섹션 앞에 삽입):

   **[목표 매출 달성 분석]** — `--target-sales`로 자동 생성되므로 수치 확인만
   - 이번달 목표 기준으로 달성률, 잔여 필요 매출, 목표 일매출, 권장 광고비 정확한지 확인

   **[광고 운영 요약 테이블]** — 자동 생성된 2열 테이블을 3열(구분 | 이번달 실적 | 다음달 목표)로 교체
   - 다음달 목표 매출 기준으로 광고비, 전환매출, ROAS, CTR, CVR 목표 산출

   **[마케팅 플랜 섹션]** — 사용자가 제공한 마케팅 플랜 + 데이터 분석 기반으로 구성:
   - 제품별 매출 목표 테이블 (이번달 매출 | 다음달 목표 | 전략)
   - 리뷰 작업 등 마케팅 액션 테이블 (있는 경우)
   - 핵심 실행 플랜 (3~5개 항목)
   - 데이터 분석 요약 (최근 7일 추이, 매출 집중도, 광고 효율)

3. 브라우저에서 HTML을 열어 사용자에게 보여줍니다:
   ```bash
   open "output/{html_filename}"
   ```

### 사용자 확인

> Step 3/7 완료: 최종 리포트가 생성되었습니다. 브라우저에서 확인해주세요.
> 수정할 내용이 있으면 말씀해주세요. 확인되면 Notion/Discord 배포를 진행합니다.

수정 요청이 있으면 반영 후 재확인합니다.

### ⚠️ 중요: 수동 섹션 보호

이 단계 이후로는 `generate_report.py`를 `--force-html` 없이 실행해야 합니다.
`--discord`나 `--notion`만 실행할 때는 기존 HTML을 덮어쓰지 않습니다.
수동 추가한 마케팅 플랜 등의 섹션이 날아가지 않도록 보호됩니다.

---

## Step 4. Notion + HTML 배포

### 실행

1. Notion에 업로드합니다 (`--notion --brand` 포함, HTML 보호):
   ```bash
   cd "/Users/stevehan/Desktop/패캠 에이전트/쿠팡 종합 리포트 에이전트" && source .venv/bin/activate && python generate_report.py --data-dir "{data_path}" --report-title "{report_title}" --target-sales {목표매출} --brand "{brand}" --notion --no-open
   ```
   - Notion 구조: `광고 리포트 에이전트 > {brand} > {report_title}`
   - 기존 동일 제목 페이지는 자동 아카이브
   - **`--force-html` 없이 실행** → 수동 추가 섹션이 포함된 HTML 유지

2. Notion 페이지 상단(요약 callout 바로 뒤)에 HTML 다운로드 블록을 추가합니다:
   - Notion File Upload API로 HTML 파일 업로드: POST /v1/file_uploads → POST .../send (multipart)
   - 파일명: `{html_filename}` (예: `크래프트볼트_광고리포트_2026.03.23.html`)
   - 📥 callout + file 블록을 요약 callout 바로 뒤에 배치 (after 파라미터 사용)

3. Notion 페이지에도 수동 섹션 내용을 반영합니다:
   - 광고 운영 요약 테이블 → 3열로 교체 (기존 삭제 후 새 테이블 생성)
   - 마케팅 플랜 섹션 → 개선사항 앞에 추가 (heading + table + numbered_list)
   - 목표 매출 달성 분석 → 당월 예상 실적 테이블에 목표 대비 분석 반영

### 에러 처리
- Notion 실패 → 경고 후 계속 (HTML은 유지)

### 사용자 확인

```
--- Step 4/7 완료: 배포 ---
  HTML: output/{html_filename}
  Notion: {notion_url}
  HTML 다운로드: Notion 페이지 상단에서 가능
```

---

## Step 5. Discord 배포

### 실행

1. Discord 채널에 리포트 요약을 전송합니다 (HTML 보호):
   ```bash
   cd "/Users/stevehan/Desktop/패캠 에이전트/쿠팡 종합 리포트 에이전트" && source .venv/bin/activate && python generate_report.py --data-dir "{data_path}" --report-title "{report_title}" --target-sales {목표매출} --brand "{brand}" --discord --no-open
   ```
   - **`--force-html` 없이 실행** → 수동 추가 섹션이 포함된 HTML 유지
   - Discord 채널 `1484826334986506410` (c-리포트-관리)로 전송
   - 봇 토큰 기반 전송 (channel_id로 직접 접근)
   - 메시지 제목에 `[{brand}]` 브랜드명 표시
   - Discord 미설정 시 경고 후 스킵

### 사용자 확인

```
--- Step 5/7 완료: Discord ---
  Discord: 전송 완료 / 미설정으로 스킵
```

---

## Step 6. 리포트 수정 대응

### 수정 요청 시 3곳 동시 수정 (필수)

사용자가 리포트 내용 수정을 요청하면 반드시 아래 3곳을 한 번에 수정합니다:

1. **로컬 HTML** (`output/{html_filename}`) — Edit 도구로 직접 수정
2. **Notion 페이지** — Notion API로 해당 블록 수정
   - 테이블 열 수 변경 시: 기존 테이블 삭제 → 새 테이블 생성
   - 텍스트 수정: PATCH /v1/blocks/{block_id}
3. **Notion 다운로드 HTML** — 수정된 HTML 파일로 교체
   - 기존 file 블록 삭제 → File Upload API로 새 파일 업로드 → callout 뒤에 추가

### 수정 완료 보고

```
3곳 모두 수정 완료:
  - HTML: 수정 완료
  - Notion 페이지: 수정 완료
  - Notion 다운로드 파일: 교체 완료
```

---

## Step 7. 메신저 보고용 요약

### 실행

리포트 완료 후 아래 형식으로 요약을 작성하여 사용자에게 전달합니다.
사용자가 메신저(카톡, 슬랙 등)에 바로 복사하여 보고할 수 있는 형태입니다.

### 요약 형식 (카톡 공유용)

```
[{brand}] {월} 광고 리포트 ({분석기간})

▸ 매출 {총매출} / 광고비 {총광고비}
▸ ROAS {ROAS}% / 주문 {총주문}건 / 전환율 {전환율}%

▸ 목표 {목표매출} 대비 {달성률}% 달성
▸ 예상 매출 {예상매출} ({해당월일수}일 환산)

▸ 매출 TOP 3
  1) {1위 상품명} — {매출}
  2) {2위 상품명} — {매출}
  3) {3위 상품명} — {매출}

▸ 쿠팡 매출 플랜
  - {마케팅 플랜 핵심 항목 2~3개}
  - {필수 확인사항 중 긴급 항목 1개}

▸ {다음월} 목표: {다음달목표}

📎 {notion_url}
```

### 규칙
- 금액은 만원 단위 (4,369만원)
- 상품명은 전체 표시
- 목표/다음달 목표 없으면 해당 줄 생략
- Notion URL 항상 포함

---

## 제품 트렌드 분석 (리포트 내 포함)

리포트 생성 시 아래 제품 분석을 자동 수행하여 리포트에 포함합니다.
데이터가 7일 이상일 때 최근 7일 vs 이전 기간 비교로 분석합니다.

### 매출 급등/급락 제품
- **최근 7일 매출 급등 제품**: 이전 기간 대비 매출이 크게 증가한 제품 TOP 5
- **최근 7일 매출 급락 제품**: 이전 기간 대비 매출이 크게 감소한 제품 TOP 5

### 판매량 상위/하위 제품
- **판매량 상위 5개 제품**: 전체 기간 기준 판매량 TOP 5 (매출, 전환율 포함)
- **판매량 하위 5개 제품**: 매출 발생 제품 중 판매량 하위 5개 (개선 필요 제품)

### 판매 추세 변화 제품 (알림 대상)
- **판매량 증가 추세 제품**: 최근 7일 판매량이 이전 대비 30% 이상 증가 → 프로모션 확대 검토
- **판매량 감소 추세 제품**: 최근 7일 판매량이 이전 대비 30% 이상 감소 → 원인 파악 필요

분석 결과는 리포트의 "제품 트렌드" 섹션에 표시하고, 급등/급락 제품은 Discord 알림에도 포함합니다.

---

## 참고사항

- ROAS 계산: 전체 매출 / 총 광고비 (광고매출 기준 아님)
- 광고 데이터: nca_daily_creative + pa_daily_keyword 날짜별 합산 (날짜가 int형 YYYYMMDD일 수 있음)
- HTML 파일명: `{brand}_광고리포트_{date_display}.html` (Notion 다운로드용)
- Notion 루트 페이지: `305d6f058339803f9795c65914019b06`
- Discord 채널 ID: `1484826334986506410` (채널명: `c-리포트-관리`)
- Discord 봇: `ClaudeAssistant#9235` (channel_id 기반 직접 접근, 브랜드명 표시)
- 에러 격리 원칙: Notion/Discord 실패해도 HTML은 항상 생성
- 제품명: 전체 표시 (말줄임 금지)
- HTML 보호: `--discord`/`--notion`만 실행 시 기존 HTML 덮어쓰지 않음 (`--force-html`로 강제 재생성)
- 수정 시 3곳 동시: HTML + Notion 페이지 + Notion 다운로드 파일 항상 함께 수정

---

## /start 단축어 트러블슈팅

`/start` 입력 시 워크플로우가 실행되지 않을 때 아래를 확인합니다.

### 1. SKILL.md 파일 위치 확인

```
프로젝트 루트/.claude/skills/start/SKILL.md
```

반드시 `.claude/skills/start/` 폴더 안에 `SKILL.md` 파일이 있어야 합니다.

```bash
# 확인
ls .claude/skills/start/SKILL.md
```

### 2. SKILL.md frontmatter 확인

파일 최상단에 아래 형식의 frontmatter가 있어야 합니다:

```yaml
---
name: start
description: "설명 텍스트"
---
```

- `name`: 슬래시 명령어 이름 (`/start`에서 `start` 부분)
- `description`: 트리거 조건 설명 (이 텍스트로 자동 매칭)
- frontmatter가 없거나 형식이 틀리면 단축어가 등록되지 않음

### 3. Claude Code 재시작

SKILL.md를 새로 만들거나 수정한 경우, Claude Code를 재시작해야 반영됩니다:

```bash
# 터미널에서 Claude Code 재시작
claude

# 또는 VS Code에서: Cmd+Shift+P → "Claude: Restart"
```

### 4. 프로젝트 루트 확인

Claude Code가 실행되는 작업 디렉토리가 프로젝트 루트인지 확인합니다:

```bash
# 현재 디렉토리 확인
pwd

# 프로젝트 루트여야 함:
# /Users/stevehan/Desktop/패캠 에이전트/쿠팡 종합 리포트 에이전트
```

다른 디렉토리에서 Claude Code를 실행하면 `.claude/skills/` 폴더를 찾지 못합니다.

### 5. 대체 호출 방법

`/start`가 안 되면 자연어로도 동일하게 동작합니다:

```
"리포트 작성해줘"
"리포트 시작"
"리포트 자료/크래프트볼트/260323 리포트 만들어줘"
```

description에 포함된 키워드로 자동 매칭됩니다.
