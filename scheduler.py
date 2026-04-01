#!/usr/bin/env python3
"""
쿠팡 종합 리포트 자동 스케줄러
매주 월요일 오전 10시에 실행되어, 아침 9시~10시 사이에 추가된 파일을 찾아 리포트를 생성합니다.
"""

import os
import sys
import time
import datetime
import subprocess
import math
import json
import unicodedata
from pathlib import Path
import logging

# 로깅 설정
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("scheduler.log", encoding='utf-8'),
        logging.StreamHandler()
    ]
)

DATA_DIR = Path("리포트 자료")
GENERATE_REPORT_SCRIPT = "generate_report.py"
PROCESSED_FILES_DB = Path("processed_files.json")
CONFIG_PATH = Path("config.json")

def notify_draft_complete(brand_name, data_dir, week_str):
    """초안 생성 완료 시 Discord 알림 전송"""
    try:
        if not CONFIG_PATH.exists():
            return
        config = json.load(open(CONFIG_PATH, "r", encoding="utf-8"))
        discord_cfg = config.get("discord", {})
        bot_token = discord_cfg.get("bot_token")
        channel_id = discord_cfg.get("channel_id")
        if not bot_token or not channel_id:
            return

        import discord as discord_lib
        import asyncio

        async def send():
            intents = discord_lib.Intents.default()
            client = discord_lib.Client(intents=intents)

            @client.event
            async def on_ready():
                try:
                    channel = await client.fetch_channel(int(channel_id))
                    embed = discord_lib.Embed(
                        title=f"📋 [{brand_name}] 1차 초안 생성 완료",
                        description=f"데이터: `{data_dir}`\n주차: {week_str}\n\n`/start`로 목표 설정 & 배포를 진행해주세요.",
                        color=0x3498db
                    )
                    embed.set_footer(text="scheduler.py 자동 알림")
                    await channel.send(embed=embed)
                    logging.info(f"Discord 초안 알림 전송 완료: {brand_name}")
                finally:
                    await client.close()

            await client.start(bot_token)

        asyncio.run(send())
    except Exception as e:
        logging.warning(f"Discord 초안 알림 전송 실패 (무시): {e}")

def load_processed_files():
    """기존에 처리된 파일 목록을 로드합니다."""
    if PROCESSED_FILES_DB.exists():
        try:
            with open(PROCESSED_FILES_DB, "r", encoding="utf-8") as f:
                data = json.load(f)
                # 로드 시 경로 정규화 (NFC)
                return {unicodedata.normalize('NFC', k): v for k, v in data.items()}
        except Exception as e:
            logging.error(f"상세 파일 로그 로드 실패: {e}")
    return {}

def save_processed_files(processed_files):
    """처리된 파일 목록을 저장합니다."""
    try:
        # 저장 전 모든 키 정규화 (NFC)
        normalized_data = {unicodedata.normalize('NFC', k): v for k, v in processed_files.items()}
        with open(PROCESSED_FILES_DB, "w", encoding="utf-8") as f:
            json.dump(normalized_data, f, ensure_ascii=False, indent=4)
    except Exception as e:
        logging.error(f"상세 파일 로그 저장 실패: {e}")

def get_new_files(data_dir, processed_files):
    """데이터 디렉토리를 스캔하여 신규 또는 업데이트된 파일을 찾습니다."""
    new_files = []
    current_files_state = {}
    
    for root, dirs, files in os.walk(data_dir):
        for file in files:
            file_path = Path(root) / file
            # 숨김 파일 제외
            if file.startswith('.'):
                continue
                
            mtime = file_path.stat().st_mtime
            # 경로 정규화 (macOS NFD 대응)
            path_str = unicodedata.normalize('NFC', str(file_path))
            current_files_state[path_str] = mtime
            
            # DB에 없거나 수정 시간이 변경된 경우
            if path_str not in processed_files or abs(processed_files[path_str] - mtime) > 1.0:
                new_files.append(file_path)
                
    return new_files, current_files_state

def group_files_by_brand(files):
    """파일들을 브랜드(최상위 디렉토리)별로 그룹화합니다."""
    brands = {}
    for file_path in files:
        # DATA_DIR 바로 아래의 디렉토리 이름을 브랜드로 간주
        relative_path = file_path.relative_to(DATA_DIR)
        parts = relative_path.parts
        if parts:
            brand_name = parts[0]
            if brand_name not in brands:
                brands[brand_name] = []
            brands[brand_name].append(file_path)
    return brands

def run_report_for_brand(brand_name, brand_files, week_str):
    """특정 브랜드에 대해 리포트 생성 스크립트를 실행합니다."""
    logging.info(f"브랜드 '{brand_name}'에 대한 리포트 생성을 시작합니다. (감지된 신규 파일 {len(brand_files)}개, 주차: {week_str})")
    
    if not brand_files:
        return

    # 파일들이 들어있는 디렉토리들 추출 (실제 데이터가 있는 폴더)
    data_dirs = set(Path(f).parent for f in brand_files)
    
    # 출력 경로 설정: output/주차/브랜드명
    output_base_dir = Path("output") / week_str / brand_name
    report_title = f"{brand_name} 쿠팡 종합 리포트 - {week_str}"
    
    for d in data_dirs:
        logging.info(f"리포트 생성 실행 디렉토리: {d}")
        try:
            # generate_report.py 실행 (1차 HTML 초안만 생성)
            # Notion/Discord/Sheets 배포는 /start 워크플로우에서 수동 진행
            cmd = [
                sys.executable,
                GENERATE_REPORT_SCRIPT,
                "--data-dir", str(d),
                "--output-dir", str(output_base_dir),
                "--report-title", report_title,
                "--brand", brand_name,
                "--force-html",
                "--no-open"
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')
            
            if result.returncode == 0:
                logging.info(f"성공: {brand_name} ({d})")
                logging.info(result.stdout)
                # 초안 완료 Discord 알림
                notify_draft_complete(brand_name, d, week_str)
            else:
                logging.error(f"실패: {brand_name} ({d})")
                logging.error(result.stderr)
        except Exception as e:
            logging.error(f"실행 중 오류 발생: {e}")

def scan_and_process():
    """디렉토리를 스캔하고 신규 파일을 처리합니다."""
    processed_files = load_processed_files()
    new_files, current_state = get_new_files(DATA_DIR, processed_files)
    
    if not new_files:
        return
        
    logging.info(f"신규 파일 감지: {len(new_files)}개")
    
    # 파일이 아직 쓰여지는 중일 수 있으므로 잠깐 대기 (Settle time)
    time.sleep(2)
    
    now = datetime.datetime.now()
    # 주차 문자열 생성
    first_day = now.replace(day=1)
    dom = now.day
    adjusted_dom = dom + first_day.weekday()
    week_num = math.ceil(adjusted_dom / 7.0)
    week_str = now.strftime("%Y년 %m월") + f" {week_num}주차"
    
    brands = group_files_by_brand(new_files)
    for brand_name, brand_files in brands.items():
        run_report_for_brand(brand_name, brand_files, week_str)
        
    # 처리 완료 후 DB 업데이트 (파일 mtime을 현재 시점 상태로 저장)
    processed_files.update(current_state)
    save_processed_files(processed_files)

def main():
    logging.info("쿠팡 리포트 실시간 모니터링 스케줄러가 시작되었습니다.")
    
    # 초기 실행 시 현재 모든 파일을 등록
    if not PROCESSED_FILES_DB.exists():
        logging.info("초기 상태를 생성합니다. 기존 파일들은 처리된 것으로 간주합니다.")
        _, current_state = get_new_files(DATA_DIR, {})
        save_processed_files(current_state)
    
    last_heartbeat = time.time()
    while True:
        try:
            scan_and_process()
            
            # 5분마다 하트비트 로그 출력
            if time.time() - last_heartbeat > 300:
                logging.info("모니터링 중... (신규 파일 대기 중)")
                last_heartbeat = time.time()
                
        except Exception as e:
            logging.error(f"모니터링 중 오류 발생: {e}")
        
        # 10초마다 체크
        time.sleep(10)

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--now":
        # 현재 신규 파일이 있다면 즉시 처리
        scan_and_process()
    else:
        main()
