import os
import time
import requests
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

TARGET_URL = (
    "https://www.toyoko-inn.com/korea/search/result/room_plan/"
    "?hotel=00269&start=2027-02-02&end=2027-02-03&room=1&people=1"
    "&smoking=noSmoking&tab=roomType&sort=recommend"
)
DISCORD_WEBHOOK_URL = os.environ["DISCORD_WEBHOOK_URL"]
STATUS_FILE = "status.txt"

def load_last_status() -> str:
    if not os.path.exists(STATUS_FILE):
        return "FULL"
    with open(STATUS_FILE, "r", encoding="utf-8") as f:
        return f.read().strip()

def save_status(status: str):
    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        f.write(status)

def send_discord_alert(message: str):
    resp = requests.post(DISCORD_WEBHOOK_URL, json={"content": message}, timeout=10)
    resp.raise_for_status()

def check_vacancy() -> bool:
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )

    driver = webdriver.Chrome(options=options)
    try:
        driver.get(TARGET_URL)
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.TAG_NAME, "body"))
        )
        time.sleep(3)

        page_text = driver.find_element(By.TAG_NAME, "body").text

        # 실제 화면 문구에 맞춰 조정 필요
        if "조건에 맞는 객실이 없습니다" in page_text or "만실" in page_text:
            return False

        reserve_buttons = driver.find_elements(
            By.XPATH, "//button[contains(., '예약')] | //a[contains(., '예약')]"
        )
        return len(reserve_buttons) > 0
    finally:
        driver.quit()

def main():
    last_status = load_last_status()
    is_available = check_vacancy()
    current_status = "VACANT" if is_available else "FULL"

    print(f"이전 상태: {last_status} / 현재 상태: {current_status}")

    # 만실 -> 공실로 전환된 순간에만 1회 알림 전송
    if current_status == "VACANT" and last_status != "VACANT":
        send_discord_alert(
            f"🏨 **토요코인 공실 발견!** (2027-02-02 ~ 02-03)\n바로 예약하기: {TARGET_URL}"
        )

    # 상태가 달라졌을 때만 파일 업데이트 (불필요한 커밋 방지)
    if current_status != last_status or not os.path.exists(STATUS_FILE):
        save_status(current_status)

if __name__ == "__main__":
    main()
