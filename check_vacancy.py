import os
import re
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

ROOM_TYPES = [
    "싱글",
    "이코노미 더블",
    "프리미엄 플러스 더블",
    "하트풀룸 싱글",
]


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


def find_open_room_names(page_text: str) -> list[str]:
    """만실 안내 문구가 붙지 않은 객실명 추정 (알림 보조 정보용)"""
    lines = [" ".join(line.split()) for line in page_text.splitlines() if line.strip()]
    open_rooms = []

    for room in ROOM_TYPES:
        # 해당 객실이 화면에 아예 로드되지 않았으면 스킵
        if not any(room in line for line in lines):
            continue

        # "[객실명]은(는) 예약 가능한 객실이 없습니다." 패턴 확인
        full_pattern = re.compile(
            rf"^{re.escape(room)}(?:은\(는\)|은|는)\s*예약 가능한 객실이 없습니다\.?$"
        )
        is_room_full = any(full_pattern.match(line) for line in lines)
        if not is_room_full:
            open_rooms.append(room)

    return open_rooms


def check_vacancy() -> tuple[bool, list[str], list[str]]:
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--lang=ko-KR")
    options.add_argument("--window-size=1920,1080")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )

    driver = webdriver.Chrome(options=options)
    try:
        driver.get(TARGET_URL)
        WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.TAG_NAME, "body"))
        )
        time.sleep(7)  # 객실 목록 비동기 렌더링 대기

        main_elements = driver.find_elements(By.TAG_NAME, "main")
        scope = main_elements[0] if main_elements else driver.find_element(By.TAG_NAME, "body")
        page_text = scope.text

        # 1) 헤더/네비게이션/푸터를 제외한 클릭 가능 요소 중 '예약' 또는 '잔여 n객실' 완전 일치 탐색
        candidates = driver.find_elements(
            By.XPATH,
            "//*[self::button or self::a or @role='button']"
            "[not(ancestor::header) and not(ancestor::nav) and not(ancestor::footer)]",
        )

        matched_buttons = []
        for el in candidates:
            if not el.is_displayed() or not el.is_enabled():
                continue
            text = " ".join(el.text.split())
            if text == "예약" or re.fullmatch(r"잔여\s*\d+\s*객실", text):
                matched_buttons.append(text)

        # 2) 버튼이 div/span 등 일반 태그일 경우 대비해 본문 텍스트에서도 '잔여 n객실' 패턴 확인
        remaining_badges = re.findall(r"잔여\s*\d+\s*객실", page_text)
        for badge in remaining_badges:
            normalized = " ".join(badge.split())
            if normalized not in matched_buttons:
                matched_buttons.append(normalized)

        open_rooms = find_open_room_names(page_text)

        print("감지된 예약/잔여 버튼:", matched_buttons)
        print("만실 문구가 없는 객실:", open_rooms)

        is_available = len(matched_buttons) > 0
        return is_available, matched_buttons, open_rooms
    finally:
        driver.quit()


def main():
    last_status = load_last_status()
    is_available, matched_buttons, open_rooms = check_vacancy()
    current_status = "VACANT" if is_available else "FULL"

    print(f"이전 상태: {last_status} / 현재 상태: {current_status}")

    if current_status == "VACANT" and last_status != "VACANT":
        room_info = ", ".join(open_rooms) if open_rooms else "확인 필요"
        button_info = ", ".join(matched_buttons[:4])
        send_discord_alert(
            f"🏨 **토요코인 공실 발견!** (2027-02-02 ~ 02-03)\n"
            f"- 추정 객실: {room_info}\n"
            f"- 감지 버튼: {button_info}\n"
            f"- 바로 예약하기: {TARGET_URL}"
        )

    if current_status != last_status or not os.path.exists(STATUS_FILE):
        save_status(current_status)


if __name__ == "__main__":
    main()
