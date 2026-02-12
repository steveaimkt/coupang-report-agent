"""
쿠팡 종합 리포트 - Notion 연동 모듈
분석 데이터를 Notion 페이지에 자동 업로드합니다.
"""

import json
from pathlib import Path
from notion_client import Client


def _rich_text(text: str, bold: bool = False, color: str = "default") -> dict:
    """Notion rich_text 객체 생성"""
    rt = {
        "type": "text",
        "text": {"content": text},
        "annotations": {
            "bold": bold,
            "italic": False,
            "strikethrough": False,
            "underline": False,
            "code": False,
            "color": color,
        },
    }
    return rt


def _heading(text: str, level: int = 2) -> dict:
    """Notion heading 블록"""
    block_type = f"heading_{level}"
    return {
        "object": "block",
        "type": block_type,
        block_type: {
            "rich_text": [_rich_text(text)],
            "color": "default",
        },
    }


def _paragraph(text: str, bold: bool = False, color: str = "default") -> dict:
    """Notion paragraph 블록"""
    return {
        "object": "block",
        "type": "paragraph",
        "paragraph": {
            "rich_text": [_rich_text(text, bold=bold, color=color)],
        },
    }


def _bulleted(text: str, bold_prefix: str = "", color: str = "default") -> dict:
    """Notion bulleted list 블록"""
    rich = []
    if bold_prefix:
        rich.append(_rich_text(bold_prefix, bold=True, color=color))
        rich.append(_rich_text(text))
    else:
        rich.append(_rich_text(text, color=color))

    return {
        "object": "block",
        "type": "bulleted_list_item",
        "bulleted_list_item": {"rich_text": rich},
    }


def _divider() -> dict:
    return {"object": "block", "type": "divider", "divider": {}}


def _callout(text: str, emoji: str = "💡", color: str = "blue_background") -> dict:
    """Notion callout 블록"""
    return {
        "object": "block",
        "type": "callout",
        "callout": {
            "rich_text": [_rich_text(text)],
            "icon": {"type": "emoji", "emoji": emoji},
            "color": color,
        },
    }


def _table_row(cells: list) -> dict:
    """Notion table row"""
    return {
        "type": "table_row",
        "table_row": {
            "cells": [[_rich_text(str(c))] for c in cells],
        },
    }


def _fmt_money(value: int) -> str:
    """금액 포맷"""
    if abs(value) >= 10000:
        man = value / 10000
        if man == int(man):
            return f"{int(man):,}만원"
        return f"{man:,.1f}만원"
    return f"{value:,}원"


def build_notion_blocks(data: dict) -> list:
    """분석 데이터로 Notion 블록 리스트 생성"""
    blocks = []
    ad = data["광고"]
    sales = data["판매"]
    products = data["제품"]
    cross = data["교차분석"]
    insights = data.get("인사이트", [])
    must_checks = data.get("필수확인", [])
    improvements = data.get("개선사항", [])
    plans = data.get("운영플랜", [])

    # ===== 헤더 =====
    blocks.append(_callout(
        f'{data["월"]} 성과 분석 및 {data["다음월"]} 운영 플랜  |  분석 기간: {data["기간"]} ({data["일수"]}일)',
        emoji="📊",
        color="blue_background",
    ))
    blocks.append(_paragraph(""))

    # ===== 핵심 인사이트 =====
    blocks.append(_heading("핵심 인사이트", level=2))
    insight_emoji = {"positive": "✅", "warning": "⚠️", "danger": "🚨", "info": "ℹ️"}
    insight_color = {"positive": "green", "warning": "orange", "danger": "red", "info": "blue"}
    for ins in insights:
        emoji = insight_emoji.get(ins["유형"], "ℹ️")
        color = insight_color.get(ins["유형"], "default")
        blocks.append(_callout(
            f'{ins["제목"]}\n{ins["내용"]}',
            emoji=emoji,
            color=f"{color}_background",
        ))
    blocks.append(_paragraph(""))

    # ===== 필수 확인사항 =====
    blocks.append(_heading("이번 달 필수 확인사항", level=2))
    check_emoji = {"긴급": "🔴", "필수": "🟠", "높음": "🟡", "중간": "🟢"}
    for chk in must_checks:
        emoji = check_emoji.get(chk["중요도"], "⚪")
        blocks.append(_bulleted(
            f' {chk["항목"]}  —  {chk["설명"]}',
            bold_prefix=f'{emoji} [{chk["중요도"]}]',
        ))
    blocks.append(_paragraph(""))
    blocks.append(_divider())

    # ===== Executive Summary =====
    blocks.append(_heading("Executive Summary", level=2))

    summary_table_children = [
        _table_row(["지표", "값", "비고"]),
        _table_row(["총 매출", _fmt_money(sales["총매출"]), f"일평균 {_fmt_money(sales['일평균매출'])}"]),
        _table_row(["총 광고비", _fmt_money(ad["총광고비"]), f"일평균 {_fmt_money(ad['일평균광고비'])}"]),
        _table_row(["ROAS", f'{ad["ROAS"]}%', f"광고매출 {_fmt_money(ad['총광고매출'])}"]),
        _table_row(["총 주문", f'{sales["총주문"]}건', f"일평균 {sales['일평균주문']}건"]),
        _table_row(["총 방문자", f'{sales["총방문자"]:,}명', f"일평균 {sales['일평균방문자']:,}명"]),
        _table_row(["평균 전환율", f'{sales["평균전환율"]}%', f"총 판매량 {sales['총판매량']}개"]),
        _table_row(["순이익 추정", _fmt_money(cross["순이익추정"]), "매출 - 광고비"]),
    ]
    blocks.append({
        "object": "block",
        "type": "table",
        "table": {
            "table_width": 3,
            "has_column_header": True,
            "has_row_header": False,
            "children": summary_table_children,
        },
    })
    blocks.append(_paragraph(""))

    # ===== 광고 성과 분석 =====
    blocks.append(_heading(f'{data["월"]} 광고 성과 분석', level=2))
    blocks.append(_bulleted(f'총 광고비: {_fmt_money(ad["총광고비"])}  |  총 광고매출: {_fmt_money(ad["총광고매출"])}  |  ROAS: {ad["ROAS"]}%'))
    blocks.append(_bulleted(f'광고비 최대일: {ad["광고비최대일"]} ({_fmt_money(ad["광고비최대금액"])})  |  최소일: {ad["광고비최소일"]} ({_fmt_money(ad["광고비최소금액"])})'))
    blocks.append(_bulleted(f'ROAS 최고일: {ad["ROAS최고일"]} ({ad["ROAS최고값"]}%)  |  최저일: {ad["ROAS최저일"]} ({ad["ROAS최저값"]}%)'))

    # 주간별 테이블
    blocks.append(_paragraph(""))
    blocks.append(_heading("주간별 성과", level=3))
    weekly_children = [_table_row(["주차", "광고비", "광고매출", "ROAS", "매출", "주문", "전환율"])]
    for w_ad, w_sales in zip(ad["주간별"], sales["주간별"]):
        weekly_children.append(_table_row([
            f'{w_ad["주차"]}주차',
            _fmt_money(int(w_ad["광고비"])),
            _fmt_money(int(w_ad["광고매출"])),
            f'{w_ad["ROAS"]}%',
            _fmt_money(int(w_sales["매출"])),
            str(int(w_sales["주문"])),
            f'{w_sales["전환율"]}%',
        ]))
    blocks.append({
        "object": "block",
        "type": "table",
        "table": {
            "table_width": 7,
            "has_column_header": True,
            "has_row_header": False,
            "children": weekly_children,
        },
    })
    blocks.append(_paragraph(""))

    # ===== 판매 성과 분석 =====
    blocks.append(_heading(f'{data["월"]} 판매 성과 분석', level=2))
    blocks.append(_bulleted(f'매출 최고일: {sales["매출최고일"]} ({_fmt_money(sales["매출최고금액"])})  |  최저일: {sales["매출최저일"]} ({_fmt_money(sales["매출최저금액"])})'))
    blocks.append(_bulleted(f'전환율 최고일: {sales["전환율최고일"]} ({sales["전환율최고값"]}%)'))
    blocks.append(_bulleted(f'퍼널: 조회→장바구니 {sales["조회당장바구니율"]}%  |  장바구니→주문 {sales["장바구니당주문율"]}%'))
    blocks.append(_paragraph(""))

    # ===== 제품별 분석 =====
    blocks.append(_heading("제품별 판매 분석", level=2))
    product_children = [_table_row(["상품명", "방문자", "주문", "판매량", "매출", "전환율"])]
    for p in products["상품별요약"][:15]:
        name = p["상품명"][:25] + ("..." if len(p["상품명"]) > 25 else "")
        product_children.append(_table_row([
            name,
            str(int(p["방문자"])),
            str(int(p["주문"])),
            str(int(p["판매량"])),
            _fmt_money(int(p["매출"])),
            f'{p["전환율"]}%',
        ]))
    blocks.append({
        "object": "block",
        "type": "table",
        "table": {
            "table_width": 6,
            "has_column_header": True,
            "has_row_header": False,
            "children": product_children,
        },
    })
    blocks.append(_paragraph(""))

    # ===== 교차 분석 =====
    blocks.append(_heading("광고-판매 교차 분석", level=2))
    blocks.append(_bulleted(f'광고비↔방문자 상관계수: {cross["광고비_방문자_상관"]}'))
    blocks.append(_bulleted(f'광고비↔주문 상관계수: {cross["광고비_주문_상관"]}'))
    blocks.append(_bulleted(f'광고비↔매출 상관계수: {cross["광고비_매출_상관"]}'))
    blocks.append(_paragraph(""))
    blocks.append(_divider())

    # ===== 개선사항 =====
    blocks.append(_heading(f'{data["다음월"]} 개선사항', level=2))
    priority_emoji = {"높음": "🔴", "중간": "🟡", "낮음": "🟢"}
    for imp in improvements:
        emoji = priority_emoji.get(imp["우선순위"], "⚪")
        blocks.append(_callout(
            f'[{imp["카테고리"]}] {imp["현황"]}\n→ 개선안: {imp["개선안"]}',
            emoji=emoji,
            color="yellow_background" if imp["우선순위"] == "높음" else "default",
        ))
    blocks.append(_paragraph(""))

    # ===== 운영 플랜 =====
    blocks.append(_heading(f'{data["다음월"]} 운영 플랜', level=2))
    plan_children = [_table_row(["영역", "목표", "세부 계획", "KPI"])]
    for plan in plans:
        plan_children.append(_table_row([
            plan["영역"],
            plan["목표"],
            plan["세부계획"][:50] + ("..." if len(plan["세부계획"]) > 50 else ""),
            plan["KPI"],
        ]))
    blocks.append({
        "object": "block",
        "type": "table",
        "table": {
            "table_width": 4,
            "has_column_header": True,
            "has_row_header": False,
            "children": plan_children,
        },
    })

    return blocks


def export_to_notion(data: dict, config: dict) -> str:
    """분석 데이터를 Notion 페이지에 업로드"""
    api_key = config["notion"]["api_key"]
    parent_page_id = config["notion"]["database_id"]

    if not api_key or not parent_page_id:
        raise ValueError("Notion API Key 또는 페이지 ID가 설정되지 않았습니다. setup_guide.py를 실행하세요.")

    notion = Client(auth=api_key)

    # 새 하위 페이지 생성
    page_title = f'쿠팡 종합 리포트 - {data["월"]}'

    blocks = build_notion_blocks(data)

    # Notion API는 한 번에 최대 100개 블록만 추가 가능
    # 먼저 페이지를 생성하고, 블록을 나눠서 추가
    new_page = notion.pages.create(
        parent={"page_id": parent_page_id},
        properties={
            "title": [{"text": {"content": page_title}}],
        },
    )

    page_id = new_page["id"]

    # 블록을 100개씩 나눠서 추가
    for i in range(0, len(blocks), 100):
        chunk = blocks[i : i + 100]
        notion.blocks.children.append(block_id=page_id, children=chunk)

    page_url = new_page.get("url", f"https://notion.so/{page_id.replace('-', '')}")
    return page_url
