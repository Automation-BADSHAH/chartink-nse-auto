import os
import time
import zipfile
import logging
import requests
from datetime import date
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service

# ============================ CONFIG ============================
# Credentials come from environment variables (set as GitHub Secrets),
# NOT hardcoded, and NOT interactively typed — this runs unattended on a
# server with nobody watching the terminal.
CHARTINK_EMAIL = os.environ.get("CHARTINK_EMAIL", "")
CHARTINK_PASSWORD = os.environ.get("CHARTINK_PASSWORD", "")

# All paths are relative to the working directory the workflow checks out —
# this is a Linux runner, not the Windows PC, so no C:\Users\... paths.
BASE_DIR = os.path.join(os.getcwd(), "downloads")

SCREENER_CONFIGS = [
    {
        "url": "https://chartink.com/screener/badsha-long",
        "download_dir": os.path.join(BASE_DIR, "chartink1"),
        "filename_prefix": "badsha long",
        "expected_ext": ".xlsx",
    },
    {
        "url": "https://chartink.com/screener/badsha-short",
        "download_dir": os.path.join(BASE_DIR, "chartink2"),
        "filename_prefix": "badsha short",
        "expected_ext": ".xlsx",
    },
]

MAX_DOWNLOAD_RETRIES = 3

NSE_CONFIG = {
    "url": "https://www.nseindia.com/all-reports",
    "download_dir": os.path.join(BASE_DIR, "price_file"),
    "filename_prefix": "CM-UDiFF Bhavcopy",
    "card_label_text": "CM-UDiFF Common Bhavcopy Final",
    "expected_ext": ".csv",
}

LOGIN_URL = "https://chartink.com/login"
DEBUG_DIR = os.path.join(os.getcwd(), "debug")
HEADLESS = True  # must stay True — a cloud runner has no display

logger = logging.getLogger("chartink_nse")
logger.setLevel(logging.INFO)
file_handler = logging.FileHandler("chartink_nse.log")
file_handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
logger.addHandler(file_handler)
console_handler = logging.StreamHandler()
console_handler.setFormatter(logging.Formatter("%(message)s"))
logger.addHandler(console_handler)

# ==================================================================


def get_driver():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--start-maximized")
    options.add_argument("--disable-notifications")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")  # GitHub runners have tiny /dev/shm
    options.add_argument(
        "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    prefs = {
        "download.default_directory": BASE_DIR,
        "download.prompt_for_download": False,
        "download.directory_upgrade": True,
        "safebrowsing.enabled": True,
    }
    options.add_experimental_option("prefs", prefs)
    # webdriver-manager auto-downloads the matching chromedriver for
    # whatever Chrome version the runner has — avoids version-mismatch errors.
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    })
    return driver


def save_debug_snapshot(driver, label):
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        png_path = os.path.join(DEBUG_DIR, f"{label}_{ts}.png")
        html_path = os.path.join(DEBUG_DIR, f"{label}_{ts}.html")
        driver.save_screenshot(png_path)
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(driver.page_source)
        logger.info(f"[DEBUG] Snapshot saved: {png_path}")
    except Exception:
        logger.error("[DEBUG] Could not save debug snapshot", exc_info=True)


def login(driver, email, password):
    driver.get(LOGIN_URL)
    wait = WebDriverWait(driver, 20)
    email_field = wait.until(EC.presence_of_element_located((By.ID, "login-email")))
    email_field.clear()
    email_field.send_keys(email)
    password_field = driver.find_element(By.ID, "login-password")
    password_field.clear()
    password_field.send_keys(password)
    login_btn = driver.find_element(By.XPATH, "//button[.//span[contains(text(),'Log in')]]")
    login_btn.click()
    try:
        WebDriverWait(driver, 20).until(lambda d: "login" not in d.current_url.lower())
        logger.info("[OK] Chartink login successful.")
        return True
    except TimeoutException:
        page_text = ""
        try:
            page_text = driver.find_element(By.TAG_NAME, "body").text.lower()
        except Exception:
            pass
        if "invalid" in page_text or "incorrect" in page_text:
            logger.error("[FAIL] Chartink login rejected: invalid email or password (check GitHub Secrets).")
        elif "captcha" in page_text or "recaptcha" in page_text:
            logger.error("[FAIL] Chartink login blocked by a CAPTCHA/bot-check.")
        else:
            logger.error("[FAIL] Chartink login did not complete. Check debug snapshot.")
        save_debug_snapshot(driver, "login_fail")
        return False


def set_download_directory(driver, path):
    os.makedirs(path, exist_ok=True)
    driver.execute_cdp_cmd("Page.setDownloadBehavior", {"behavior": "allow", "downloadPath": path})


def cleanup_stray_files(directory):
    if not os.path.isdir(directory):
        return
    for f in os.listdir(directory):
        if f.lower().endswith((".crdownload", ".tmp", ".html", ".htm")):
            try:
                os.remove(os.path.join(directory, f))
                logger.info(f"[CLEANUP] Removed stray/broken file: {f}")
            except Exception:
                pass


def verify_file(filepath, expected_ext):
    if not filepath or not os.path.exists(filepath):
        return False, "file does not exist"
    if os.path.getsize(filepath) == 0:
        return False, "file is empty (0 bytes)"
    _, ext = os.path.splitext(filepath)
    if ext.lower() != expected_ext.lower():
        return False, f"wrong file type — expected {expected_ext}, got {ext or '(none)'}"
    return True, ""


def verify_final_filename(filepath):
    if not filepath or not os.path.exists(filepath):
        return False, "file does not exist"
    today_str = date.today().strftime("%Y-%m-%d")
    if today_str not in os.path.basename(filepath):
        return False, f"filename missing today's date ({today_str})"
    return True, ""


def wait_for_new_file(directory, before_files, timeout=30):
    end_time = time.time() + timeout
    while time.time() < end_time:
        current_files = set(os.listdir(directory))
        candidates = [f for f in (current_files - before_files) if not f.endswith((".crdownload", ".tmp"))]
        if candidates:
            full_paths = [os.path.join(directory, f) for f in candidates]
            new_file = max(full_paths, key=os.path.getmtime)
            size1 = os.path.getsize(new_file)
            time.sleep(1)
            if not os.path.exists(new_file):
                continue
            size2 = os.path.getsize(new_file)
            if size1 == size2 and size1 > 0:
                return new_file
        time.sleep(1)
    return None


def rename_with_date(filepath, custom_name):
    if not filepath or not os.path.exists(filepath):
        return None
    directory, filename = os.path.split(filepath)
    _, ext = os.path.splitext(filename)
    date_str = date.today().strftime("%Y-%m-%d")
    new_name = f"{custom_name} ({date_str}){ext}"
    new_path = os.path.join(directory, new_name)
    counter = 1
    while os.path.exists(new_path):
        new_name = f"{custom_name} ({date_str})_{counter}{ext}"
        new_path = os.path.join(directory, new_name)
        counter += 1
    os.rename(filepath, new_path)
    return new_path


def unzip_and_keep_csv(zip_path, custom_name):
    if not os.path.exists(zip_path):
        return None
    directory = os.path.dirname(zip_path)
    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        zip_ref.extractall(directory)
        extracted_files = zip_ref.namelist()
    csv_candidates = [f for f in extracted_files if f.lower().endswith(".csv")]
    target = csv_candidates[0] if csv_candidates else extracted_files[0]
    extracted_file = os.path.join(directory, target)
    if not os.path.exists(extracted_file):
        return None
    date_str = date.today().strftime("%Y-%m-%d")
    _, ext = os.path.splitext(extracted_file)
    new_name = f"{custom_name} ({date_str}){ext}"
    new_path = os.path.join(directory, new_name)
    counter = 1
    while os.path.exists(new_path):
        new_name = f"{custom_name} ({date_str})_{counter}{ext}"
        new_path = os.path.join(directory, new_name)
        counter += 1
    os.rename(extracted_file, new_path)
    os.remove(zip_path)
    return new_path


def _try_download_screener_once(driver, screener_url, download_dir, filename_prefix, expected_ext):
    cleanup_stray_files(download_dir)
    set_download_directory(driver, download_dir)
    before_files = set(os.listdir(download_dir))
    driver.get(screener_url)
    wait = WebDriverWait(driver, 20)
    try:
        download_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[@aria-label='Excel']")))
    except TimeoutException:
        return None, "Excel download button not found"
    download_btn.click()
    new_file = wait_for_new_file(download_dir, before_files, timeout=30)
    if not new_file:
        return None, "no new file appeared"
    ok, reason = verify_file(new_file, expected_ext)
    if not ok:
        try:
            os.remove(new_file)
        except Exception:
            pass
        return None, reason
    renamed = rename_with_date(new_file, filename_prefix)
    ok, reason = verify_final_filename(renamed)
    if not ok:
        return None, f"renamed file failed verification: {reason}"
    return renamed, None


def download_screener_result(driver, screener_url, download_dir, filename_prefix, expected_ext=".xlsx"):
    last_reason = "unknown error"
    for attempt in range(1, MAX_DOWNLOAD_RETRIES + 1):
        path, reason = _try_download_screener_once(driver, screener_url, download_dir, filename_prefix, expected_ext)
        if path:
            logger.info(f"[OK] Chartink file saved and verified: {path}")
            return path
        last_reason = reason
        logger.error(f"[RETRY {attempt}/{MAX_DOWNLOAD_RETRIES}] {filename_prefix} failed: {reason}")
        time.sleep(3)
    logger.error(f"[FAIL] {filename_prefix}: giving up after {MAX_DOWNLOAD_RETRIES} attempts ({last_reason})")
    return None


def _try_download_nse_once(driver, config):
    cleanup_stray_files(config["download_dir"])
    set_download_directory(driver, config["download_dir"])
    before_files = set(os.listdir(config["download_dir"]))
    driver.get("https://www.nseindia.com/")
    time.sleep(3)
    driver.get(config["url"])
    wait = WebDriverWait(driver, 30)
    card_xpath = (
        "//div[contains(@class,'card')]"
        f"[.//label[contains(., '{config['card_label_text']}')]]"
        "//a[@aria-label='Download File']"
    )
    try:
        download_link = wait.until(EC.element_to_be_clickable((By.XPATH, card_xpath)))
        driver.execute_script("arguments[0].click();", download_link)
        logger.info("NSE Bhavcopy download triggered.")
    except Exception:
        save_debug_snapshot(driver, "nse_fail")
        return None, "download link not found/clickable (selector or bot-block)"
    new_file = wait_for_new_file(config["download_dir"], before_files, timeout=60)
    ok, reason = verify_file(new_file, ".zip") if new_file else (False, "no new file appeared")
    if not ok:
        if new_file and os.path.exists(new_file):
            try:
                os.remove(new_file)
            except Exception:
                pass
        return None, reason
    extracted = unzip_and_keep_csv(new_file, config["filename_prefix"])
    ok, reason = verify_file(extracted, config["expected_ext"]) if extracted else (False, "zip extraction failed")
    if not ok:
        return None, reason
    ok, reason = verify_final_filename(extracted)
    if not ok:
        return None, f"renamed file failed verification: {reason}"
    return extracted, None


def download_nse_bhavcopy(driver, config):
    """NSE website GitHub server ko block karti hai, isliye archive se seedha download."""
    today = date.today()
    url = ("https://nsearchives.nseindia.com/content/cm/"
           f"BhavCopy_NSE_CM_0_0_0_{today:%Y%m%d}_F_0000.csv.zip")
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "*/*",
        "Referer": "https://www.nseindia.com/",
    }
    os.makedirs(config["download_dir"], exist_ok=True)
    zip_path = os.path.join(config["download_dir"], "bhavcopy.zip")
    for attempt in range(1, MAX_DOWNLOAD_RETRIES + 1):
        try:
            r = requests.get(url, headers=headers, timeout=60)
            if r.status_code == 200:
                with open(zip_path, "wb") as f:
                    f.write(r.content)
                path = unzip_and_keep_csv(zip_path, config["filename_prefix"])
                ok, reason = verify_file(path, config["expected_ext"])
                if ok:
                    logger.info(f"[OK] NSE CSV file saved: {path}")
                    return path
            else:
                reason = f"HTTP {r.status_code} (404 = file abhi publish nahi hui / holiday, 403 = block)"
        except Exception as e:
            reason = str(e)
        logger.error(f"[RETRY {attempt}/{MAX_DOWNLOAD_RETRIES}] NSE Bhavcopy failed: {reason}")
        time.sleep(5)
    return None


def main():
    if not CHARTINK_EMAIL or not CHARTINK_PASSWORD:
        raise SystemExit(
            "CHARTINK_EMAIL / CHARTINK_PASSWORD environment variables are not set. "
            "Set them as GitHub Secrets (see setup guide)."
        )

    os.makedirs(BASE_DIR, exist_ok=True)
    results = []

    driver = get_driver()
    try:
        logged_in = login(driver, CHARTINK_EMAIL, CHARTINK_PASSWORD)
        if not logged_in:
            print("\n[STOPPED] Login fail hua isliye screener downloads skip kiye ja rahe hain.")
            results.append(("Chartink Login", "FAILED", None))
        else:
            results.append(("Chartink Login", "OK", None))
            for config in SCREENER_CONFIGS:
                label = config["filename_prefix"]
                try:
                    path = download_screener_result(
                        driver, config["url"], config["download_dir"],
                        config["filename_prefix"], config["expected_ext"]
                    )
                    results.append((label, "OK" if path else "FAILED", path))
                except Exception:
                    logger.error(f"Screener error ({label})", exc_info=True)
                    results.append((label, "FAILED", None))

        try:
            nse_path = download_nse_bhavcopy(driver, NSE_CONFIG)
        except Exception:
            logger.error("NSE download failed with an unexpected error", exc_info=True)
            nse_path = None
        results.append(("NSE Bhavcopy", "OK" if nse_path else "FAILED", nse_path))

        logger.info("[VERIFY] Running final confirmation check on all downloaded files...")
        for i, (label, status, path) in enumerate(results):
            if status == "OK" and path:
                expected_ext = os.path.splitext(path)[1]
                ok, reason = verify_file(path, expected_ext)
                if ok:
                    ok, reason = verify_final_filename(path)
                if not ok:
                    logger.error(f"[VERIFY] {label}: final check FAILED ({reason}) -> {path}")
                    results[i] = (label, "FAILED", path)
                else:
                    logger.info(f"[VERIFY] {label}: confirmed OK -> {path}")
    finally:
        time.sleep(3)
        driver.quit()

    print("\n" + "=" * 60)
    print("PROCESS COMPLETE — SUMMARY")
    print("=" * 60)
    any_failed = False
    for label, status, path in results:
        if status == "OK" and path:
            print(f"[OK]     {label}\n         -> {path}")
        else:
            any_failed = True
            print(f"[FAILED] {label}")
    print("=" * 60)
    if any_failed:
        print("Kuch steps fail hue hain — 'chartink_nse.log' mein detail hai.")
        raise SystemExit(1)  # non-zero exit tells GitHub Actions this run had failures
    else:
        print("Sab files successfully download aur save ho gayi hain.")


if __name__ == "__main__":
    main()
