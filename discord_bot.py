#!/usr/bin/env python3
"""
쿠팡 리포트 에이전트 - Discord 봇 모듈

/report 슬래시 커맨드로 파일을 업로드하면 종합 리포트를 생성하여
HTML 파일 + KPI 요약 Embed를 채팅창에 전송합니다.

사용법:
    python discord_bot.py

사전 설정:
    python setup_guide.py  →  3. Discord 봇 연동 설정
"""

import asyncio
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import discord
from discord import app_commands

# 프로젝트 내부 모듈
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from data_loader import (
    load_ad_report,
    load_daily_sales,
    load_product_sales,
    load_keyword_report,
    analyze_data,
    fmt_money_simple,
)
from report_template import generate_html_report

CONFIG_PATH = Path(os.path.dirname(os.path.abspath(__file__))) / "config.json"


def load_config() -> dict:
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


# ========== 동기 파이프라인 (executor에서 실행) ==========

def _run_pipeline(ad_path: str, daily_path: str, product_path: str, kw_path: str = None):
    """데이터 로딩 → 분석 → HTML 생성 (동기 함수)"""
    ad_df = load_ad_report(ad_path)
    daily_df, _ = load_daily_sales(daily_path)
    product_df = load_product_sales(product_path)

    kw_df = None
    if kw_path:
        kw_df = load_keyword_report(kw_path)

    analysis = analyze_data(ad_df, daily_df, product_df, kw_df)
    html_content = generate_html_report(analysis)

    return analysis, html_content


# ========== Discord Embed 빌더 ==========

def build_summary_embed(analysis: dict) -> discord.Embed:
    """분석 결과를 Discord Embed로 변환"""
    sales = analysis["판매"]
    cross = analysis["교차분석"]
    
    # 📢 광고 데이터 소스 결정
    ad = analysis["광고"]
    ad_ops = analysis.get("광고운영", {})
    
    using_ad = ad.get("사용", False)
    using_ops = ad_ops.get("사용", False)
    
    display_ad = ad
    if not using_ad and using_ops:
        display_ad = {
            "총광고비": ad_ops["총광고비"],
            "총광고매출": ad_ops["광고전환매출"],
            "ROAS": ad_ops["ROAS_광고전환"],
            "일평균광고비": ad_ops.get("일평균광고비", 0),
            "사용": True
        }
    
    insights = analysis.get("인사이트", [])
    checks = analysis.get("필수확인", [])

    # ROAS 기반 Embed 색상
    roas_val = display_ad.get("ROAS", 0)
    if roas_val == 0:
        color = discord.Color.light_grey()
    elif roas_val >= 300:
        color = discord.Color.green()
    elif roas_val >= 200:
        color = discord.Color.gold()
    else:
        color = discord.Color.red()

    embed = discord.Embed(
        title=f"쿠팡 종합 리포트 — {analysis['월']}",
        description=f"분석 기간: {analysis['기간']} ({analysis['일수']}일)",
        color=color,
    )

    # 매출 요약
    embed.add_field(
        name="📦 매출 요약",
        value=(
            f"총매출: **{fmt_money_simple(sales['총매출'])}**\n"
            f"총주문: **{sales['총주문']:,}건**\n"
            f"총방문자: **{sales['총방문자']:,}명**\n"
            f"평균전환율: **{sales['평균전환율']}%**"
        ),
        inline=True,
    )

    # 광고 성과
    embed.add_field(
        name="📢 광고 성과",
        value=(
            f"총광고비: **{fmt_money_simple(display_ad['총광고비'])}**\n"
            f"광고매출: **{fmt_money_simple(display_ad['총광고매출'])}**\n"
            f"ROAS: **{display_ad['ROAS']}%**\n"
            f"일평균광고비: **{fmt_money_simple(display_ad['일평균광고비'])}**"
        ),
        inline=True,
    )

    # 수익 분석
    net_profit = sales["총매출"] - display_ad["총광고비"]
    sign = "+" if net_profit >= 0 else ""
    embed.add_field(
        name="💰 수익 분석",
        value=(
            f"순이익(추정): **{sign}{fmt_money_simple(net_profit)}**\n"
            f"광고비 대비 매출: **{round(sales['총매출'] / display_ad['총광고비'] * 100, 1) if display_ad['총광고비'] > 0 else 0}%**\n"
            f"광고↔매출 상관: **{cross['광고비_매출_상관']}**"
        ),
        inline=True,
    )

    # 핵심 인사이트 (상위 3건)
    if insights:
        icon_map = {"positive": "✅", "warning": "⚠️", "danger": "🚨", "info": "ℹ️"}
        lines = []
        for ins in insights[:3]:
            icon = icon_map.get(ins["유형"], "•")
            lines.append(f'{icon} **{ins["제목"]}**')
        if len(insights) > 3:
            lines.append(f"... 외 {len(insights) - 3}건")
        embed.add_field(
            name=f"🔍 핵심 인사이트 ({len(insights)}건)",
            value="\n".join(lines),
            inline=False,
        )

    # 필수 확인사항 (상위 3건)
    if checks:
        prio_icon = {"긴급": "🔴", "필수": "🟠", "높음": "🟡", "중간": "🟢"}
        lines = []
        for chk in checks[:3]:
            icon = prio_icon.get(chk["중요도"], "⚪")
            lines.append(f'{icon} {chk["항목"]}')
        if len(checks) > 3:
            lines.append(f"... 외 {len(checks) - 3}건")
        embed.add_field(
            name=f"✅ 필수 확인사항 ({len(checks)}건)",
            value="\n".join(lines),
            inline=False,
        )

    embed.set_footer(text="쿠팡 리포트 에이전트 | 상세 내용은 첨부 HTML 파일을 확인하세요")

    return embed


# ========== 파일 검증 ==========

def _validate_files(
    ad_csv: discord.Attachment,
    daily_xlsx: discord.Attachment,
    product_xlsx: discord.Attachment,
    keyword_xlsx: discord.Attachment = None,
):
    """파일 확장자 검증. 오류 시 메시지 반환, 정상이면 None"""
    if not ad_csv.filename.lower().endswith(".csv"):
        return "광고 리포트는 CSV 파일이어야 합니다."

    if not daily_xlsx.filename.lower().endswith(".xlsx"):
        return "일별 판매 데이터는 XLSX 파일이어야 합니다."

    if not product_xlsx.filename.lower().endswith(".xlsx"):
        return "제품별 판매 데이터는 XLSX 파일이어야 합니다."

    if keyword_xlsx and not keyword_xlsx.filename.lower().endswith(".xlsx"):
        return "키워드 리포트는 XLSX 파일이어야 합니다."

    return None


# ========== 에러 메시지 변환 ==========

def _format_error_message(error: Exception) -> str:
    """에러를 사용자 친화적 한국어 메시지로 변환"""
    msg = str(error)

    if "encoding" in msg.lower() or "codec" in msg.lower():
        return "파일 인코딩 오류입니다. 광고 리포트는 UTF-8 CSV, 나머지는 XLSX 형식인지 확인하세요."
    if "sheet" in msg.lower() or "openpyxl" in msg.lower():
        return "엑셀 파일 형식 오류입니다. XLSX 파일이 올바른 셀러 인사이트 데이터인지 확인하세요."
    if "column" in msg.lower() or "key" in msg.lower():
        return f"데이터 컬럼 오류: {msg}\n파일이 올바른 쿠팡 셀러 인사이트 데이터인지 확인하세요."

    return f"리포트 생성 중 오류가 발생했습니다.\n```\n{msg[:500]}\n```"


# ========== 봇 설정 ==========

intents = discord.Intents.default()
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)


@tree.command(name="report", description="쿠팡 셀러 인사이트 데이터로 종합 리포트를 생성합니다")
@app_commands.describe(
    ad_csv="광고 리포트 CSV 파일 (chart.csv)",
    daily_xlsx="일별 판매 데이터 XLSX (DAILY_SUMMARY_METRICS)",
    product_xlsx="제품별 판매 데이터 XLSX (VENDOR_ITEM_METRICS)",
    keyword_xlsx="[선택] 키워드 리포트 XLSX (pa_daily_keyword)",
)
async def report_command(
    interaction: discord.Interaction,
    ad_csv: discord.Attachment,
    daily_xlsx: discord.Attachment,
    product_xlsx: discord.Attachment,
    keyword_xlsx: discord.Attachment = None,
):
    # 1. defer — 분석에 시간이 걸리므로 "생각 중..." 표시
    await interaction.response.defer(thinking=True)

    # 2. 파일 확장자 검증
    error_msg = _validate_files(ad_csv, daily_xlsx, product_xlsx, keyword_xlsx)
    if error_msg:
        await interaction.followup.send(
            embed=discord.Embed(
                title="⚠️ 파일 형식 오류",
                description=error_msg,
                color=discord.Color.orange(),
            )
        )
        return

    # 3. 임시 디렉토리에 파일 다운로드 + 분석 + 결과 전송
    tmp_dir = tempfile.mkdtemp(prefix="coupang_report_")
    try:
        # 파일 다운로드
        ad_path = os.path.join(tmp_dir, ad_csv.filename)
        daily_path = os.path.join(tmp_dir, daily_xlsx.filename)
        product_path = os.path.join(tmp_dir, product_xlsx.filename)

        await ad_csv.save(ad_path)
        await daily_xlsx.save(daily_path)
        await product_xlsx.save(product_path)

        kw_path = None
        if keyword_xlsx:
            kw_path = os.path.join(tmp_dir, keyword_xlsx.filename)
            await keyword_xlsx.save(kw_path)

        # 4. 분석 파이프라인 실행 (동기 코드 → executor)
        loop = asyncio.get_event_loop()
        analysis, html_content = await loop.run_in_executor(
            None, _run_pipeline, ad_path, daily_path, product_path, kw_path
        )

        # 5. HTML 파일 저장
        month_str = analysis["월"].replace("년 ", "_").replace("월", "")
        html_filename = f"쿠팡_종합리포트_{month_str}.html"
        html_path = os.path.join(tmp_dir, html_filename)

        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        # 6. Embed + HTML 파일 전송
        embed = build_summary_embed(analysis)
        await interaction.followup.send(
            embed=embed,
            file=discord.File(html_path, filename=html_filename),
        )

    except Exception as e:
        await interaction.followup.send(
            embed=discord.Embed(
                title="❌ 리포트 생성 실패",
                description=_format_error_message(e),
                color=discord.Color.red(),
            )
        )
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@client.event
async def on_ready():
    await tree.sync()
    print(f"쿠팡 리포트 봇 온라인: {client.user} (서버 {len(client.guilds)}개)")


# ========== 진입점 ==========

def main():
    config = load_config()
    token = config.get("discord", {}).get("bot_token", "")

    if not token:
        print("[오류] Discord 봇 토큰이 설정되지 않았습니다.")
        print()
        print("  방법 1: python setup_guide.py → '3. Discord 봇 연동 설정'")
        print("  방법 2: config.json에 직접 추가:")
        print('    "discord": {"bot_token": "YOUR_BOT_TOKEN", "enabled": true}')
        sys.exit(1)

    print("쿠팡 리포트 봇 시작 중...")
    client.run(token)


if __name__ == "__main__":
    main()
