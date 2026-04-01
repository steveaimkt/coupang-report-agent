import json
import urllib.request
import logging
import asyncio
import os
import sys

# For proactive bot messaging
import discord

def fmt_money_simple(value: int) -> str:
    """금액 포맷 (만원 단위 간소화)"""
    if abs(value) >= 10000:
        return f"{value / 10000:,.1f}만원"
    return f"{value:,}원"

def build_summary_payload(analysis: dict, notion_url: str = None, brand: str = None) -> dict:
    """분석 결과를 Discord Webhook/Embed용 페이로드로 변환"""
    sales = analysis["판매"]
    cross = analysis["교차분석"]
    
    # 📢 광고 데이터 소스 결정 (메인 광고 리포트 우선, 없으면 키워드 기반 광고운영 데이터 사용)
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
            "사용": True
        }
    
    insights = analysis.get("인사이트", [])
    checks = analysis.get("필수확인", [])

    # 색상 결정 (ROAS 기준)
    color = 0x27ae60 # Green (기본)
    roas_val = display_ad.get("ROAS", 0)
    
    if roas_val == 0:
        color = 0x95a5a6 # Gray (광고 없음)
    elif roas_val < 200:
        color = 0xe74c3c # Red
    elif roas_val < 300:
        color = 0xf1c40f # Gold

    embed = {
        "title": f"🚀 [{brand}] 쿠팡 종합 리포트 — {analysis['월']}" if brand else f"🚀 쿠팡 종합 리포트 — {analysis['월']}",
        "description": f"분석 기간: {analysis['기간']} ({analysis['일수']}일)",
        "color": color,
        "fields": [
            {
                "name": "📦 매출 요약",
                "value": (
                    f"총매출: **{fmt_money_simple(sales['총매출'])}**\n"
                    f"총주문: **{sales['총주문']:,}건**\n"
                    f"평균전환율: **{sales['평균전환율']}%**"
                ),
                "inline": True
            },
            {
                "name": "📢 광고 성과",
                "value": (
                    f"총광고비: **{fmt_money_simple(display_ad['총광고비'])}**\n"
                    f"ROAS: **{display_ad['ROAS']}%**\n"
                    f"순이익(추정): **{fmt_money_simple(sales['총매출'] - display_ad['총광고비'])}**"
                ),
                "inline": True
            }
        ],
        "footer": {"text": "쿠팡 리포트 에이전트 자동 알림"}
    }

    # 핵심 인사이트 추가
    if insights:
        icon_map = {"positive": "✅", "warning": "⚠️", "danger": "🚨", "info": "ℹ️"}
        lines = []
        for ins in insights[:3]:
            icon = icon_map.get(ins["유형"], "•")
            lines.append(f'{icon} **{ins["제목"]}**')
        embed["fields"].append({
            "name": f"🔍 핵심 인사이트 ({len(insights)}건)",
            "value": "\n".join(lines),
            "inline": False
        })

    # 노션 링크가 있다면 추가
    if notion_url:
        embed["url"] = notion_url
        embed["description"] += f"\n\n🔗 [Notion에서 상세보기]({notion_url})"

    return {"embeds": [embed]}

def send_discord_webhook(analysis: dict, notion_url: str, webhook_url: str, brand: str = None):
    """Discord Webhook으로 리포트 요약 전송"""
    if not webhook_url:
        logging.warning("Discord Webhook URL이 설정되지 않아 알림을 건너뜁니다.")
        return False

    payload = build_summary_payload(analysis, notion_url, brand=brand)
    
    try:
        req = urllib.request.Request(
            webhook_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
            }
        )
        with urllib.request.urlopen(req) as resp:
            if resp.status in (200, 204):
                logging.info("Discord 알림 전송 성공")
                return True
            else:
                logging.error(f"Discord 알림 전송 실패 (상태 코드: {resp.status})")
    except Exception as e:
        logging.error(f"Discord 알림 전송 중 오류 발생: {e}")
    
    return False

async def _send_via_bot(token: str, channel_id: str, analysis: dict, notion_url: str, channel_name: str = None, brand: str = None, html_path: str = None):
    """Discord 봇을 사용하여 채널 ID로 메시지 전송 (ID 우선, 없으면 이름 검색)"""
    intents = discord.Intents.default()
    intents.guilds = True
    client = discord.Client(intents=intents)

    @client.event
    async def on_ready():
        try:
            target_channel = None

            # 1. channel_id로 직접 접근
            if channel_id:
                try:
                    target_channel = await client.fetch_channel(int(channel_id))
                except Exception as e:
                    logging.warning(f"channel_id({channel_id})로 채널 접근 실패: {e}")

            # 2. channel_name으로 폴백 검색
            if not target_channel and channel_name:
                for guild in client.guilds:
                    for channel in guild.text_channels:
                        if channel.name == channel_name:
                            target_channel = channel
                            break
                    if target_channel:
                        break

            if target_channel:
                payload = build_summary_payload(analysis, notion_url, brand=brand)
                embed_data = payload["embeds"][0]

                # discord.Embed 객체로 변환
                embed = discord.Embed(
                    title=embed_data["title"],
                    description=embed_data["description"],
                    color=embed_data["color"],
                    url=embed_data.get("url")
                )
                for field in embed_data["fields"]:
                    embed.add_field(name=field["name"], value=field["value"], inline=field["inline"])
                embed.set_footer(text=embed_data["footer"]["text"])

                # HTML 파일 첨부
                file_attachment = None
                if html_path and os.path.exists(html_path):
                    file_attachment = discord.File(html_path, filename=os.path.basename(html_path))

                await target_channel.send(embed=embed, file=file_attachment)
                logging.info(f"Discord 봇 알림 전송 성공 (채널: {target_channel.name})" + (" + HTML 첨부" if file_attachment else ""))
            else:
                logging.error(f"Discord 채널을 찾을 수 없습니다: id={channel_id}, name={channel_name}")
        finally:
            await client.close()

    try:
        await client.start(token)
        return True
    except Exception as e:
        logging.error(f"Discord 봇 알림 전송 중 오류 발생: {e}")
        return False

def send_discord_notification(analysis: dict, notion_url: str, config: dict, brand: str = None, html_path: str = None):
    """Discord 알림 통합 발송 (Webhook 우선, 실패 시 Bot 시도). html_path 지정 시 HTML 파일 첨부."""
    discord_cfg = config.get("discord", {})
    if not discord_cfg.get("enabled", True):
        return False

    # 1. Webhook 시도
    webhook_url = discord_cfg.get("webhook_url")
    if webhook_url:
        return send_discord_webhook(analysis, notion_url, webhook_url, brand=brand)

    # 2. Bot Token 시도
    bot_token = discord_cfg.get("bot_token")
    channel_id = discord_cfg.get("channel_id", "")
    channel_name = discord_cfg.get("channel_name", "")

    if bot_token:
        # 동기 환경에서 비동기 호출
        try:
            return asyncio.run(_send_via_bot(bot_token, channel_id, analysis, notion_url, channel_name, brand=brand, html_path=html_path))
        except Exception as e:
            logging.error(f"비동기 봇 호출 중 오류 발생: {e}")
            return False

    logging.warning("Discord 알림 수단(Webhook 또는 Bot Token)이 설정되지 않았습니다.")
    return False
