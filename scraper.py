import time
import random
import re
import csv
import pandas as pd
from urllib.parse import urlsplit, urlunsplit

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from selenium_stealth import stealth

def load_config_from_excel(path="config.xlsx"):
    df = pd.read_excel(path)

    config = []
    for _, row in df.iterrows():
        if int(row.get("enabled", 1)) != 1:
            continue

        config.append({
            "url": row["url"],
            "start_page": int(row["start_page"]),
            "end_page": int(row["end_page"])
        })

    return config

# ==========================
# CONFIG
# ==========================

OUTPUT_CSV = "hotline_offers.csv"

# Тонкая настройка антибот-этики
MAX_RETRIES_PER_PAGE = 3
BACKOFF_BASE_SEC = 1.2
JITTER_SEC_RANGE = (0.2, 0.6)
PAUSE_BETWEEN_PAGES = (0.4, 0.9)
PAUSE_BETWEEN_CATS = (0.8, 1.6)

# Пауза между товарами
PAUSE_BETWEEN_PRODUCTS_BASE = 2  # будет 2..4 сек (2 + i%3)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/99.0.4844.84 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/98.0.4758.102 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:91.0) Gecko/20100101 Firefox/91.0",
    "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:91.0) Gecko/20100101 Firefox/91.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/98.0.1108.56 Safari/537.36 Edg/98.0.1108.56",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.1 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/98.0.4758.102 Safari/537.36 OPR/84.0.4316.21",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/98.0.4758.102 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:91.0) Gecko/20100101 Firefox/91.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/98.0.4758.102 Safari/537.36 Edg/98.0.1108.56",
    "Mozilla/5.0 (Linux; Android 10; SM-G975F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/98.0.4758.102 Mobile Safari/537.36",
    "Mozilla/5.0 (Android 10; Mobile; rv:91.0) Gecko/91.0 Firefox/91.0",
    "Mozilla/5.0 (Linux; Android 10; SM-G975F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/98.0.4758.102 Mobile Safari/537.36 OPR/63.3.3216.58675",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.0 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 10; SM-G975F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/98.0.4758.102 Mobile Safari/537.36 EdgA/46.03.4.5155",
]

# ==========================
# GLOBALS / NORMALIZATION
# ==========================
driver = None

THIN_NBSP = "\u202F"
HARD_NBSP = "\u00A0"
ZERO_WIDTH = ["\u200B", "\u200C", "\u200D", "\u2060", "\uFEFF", "\u2009"]
MAX_PLAUSIBLE = 2_000_000


def norm(s: str) -> str:
    if not s:
        return ""
    for z in ZERO_WIDTH:
        s = s.replace(z, "")
    return (s.replace(THIN_NBSP, " ")
            .replace(HARD_NBSP, " ")
            .replace("\xa0", " ")
            .strip())


def normalize_url(u: str) -> str:
    u = (u or "").strip()
    if not u:
        return u
    sp = urlsplit(u)
    query = sp.query
    if "%3F=" in query and len(query) <= 4:
        query = ""
    return urlunsplit((sp.scheme, sp.netloc, sp.path, query, sp.fragment))


def human_sleep(a=0.4, b=1.0):
    time.sleep(random.uniform(a, b))


def create_driver():
    chrome_options = Options()
    chrome_options.add_argument("start-maximized")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_argument(f"--user-agent={random.choice(USER_AGENTS)}")

    # Selenium Manager сам подберёт драйвер под текущий Chrome
    d = webdriver.Chrome(options=chrome_options)

    stealth(
        d,
        languages=["en-US", "en"],
        vendor="Google Inc.",
        platform="Win64",
        webgl_vendor="Intel Inc.",
        renderer="Intel Iris OpenGL Engine",
        fix_hairline=True
    )

    try:
        d.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    except Exception:
        pass

    return d


# ==========================
# CATEGORY -> PRODUCT LINKS
# ==========================
def get_product_links(category_url, page_number):
    global driver
    wait = WebDriverWait(driver, 20)

    driver.get(category_url)

    # ждём карточки
    try:
        wait.until(EC.presence_of_all_elements_located((By.CLASS_NAME, "list-item__title-container")))
    except Exception:
        print(f"⚠️ На странице {page_number} категории {category_url} не найдено товаров — пропускаем.")
        return set()
    human_sleep(0.7, 1.0)

    # если нужна не первая страница — кликаем пагинацию
    if page_number > 1:
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        human_sleep(0.7, 1.0)

        # сначала пробуем прямой href
        try:
            btn = driver.find_element(By.XPATH, f'//a[@href="?p={page_number}"]')
            driver.execute_script("arguments[0].click();", btn)
            wait.until(EC.text_to_be_present_in_element((By.CSS_SELECTOR, ".page.page--active"), str(page_number)))
            human_sleep(0.6, 1.0)
        except Exception:
            # fallback: "следующая"
            try:
                next_btn = driver.find_element(By.CLASS_NAME, "page--next")
                for _ in range(10):
                    driver.execute_script("arguments[0].click();", next_btn)
                    human_sleep(0.6, 1.0)
                    try:
                        active = driver.find_element(By.CSS_SELECTOR, ".page.page--active").text.strip()
                        if active == str(page_number):
                            break
                    except Exception:
                        pass

                active = driver.find_element(By.CSS_SELECTOR, ".page.page--active").text.strip()
                if active != str(page_number):
                    print(f"❗ Не удалось перейти на страницу {page_number} (активная: {active})")
                    return set()
            except Exception as e:
                print(f"❗ Не удалось перейти на страницу {page_number}: {e}")
                return set()

    # доскролл, чтобы карточки догрузились
    for _ in range(3):
        driver.execute_script("window.scrollBy(0, 800);")
        human_sleep(0.5, 0.8)

    elems = driver.find_elements(By.CLASS_NAME, "list-item__title-container")
    links = set()
    for el in elems:
        try:
            href = el.find_element(By.TAG_NAME, "a").get_attribute("href")
            href = (href or "").strip()
            if not href:
                continue
            if href.startswith("/"):
                href = "https://hotline.ua" + href
            links.add(href.rstrip("/"))
        except Exception:
            continue

    return links


# ==========================
# PRODUCT PAGE -> OFFERS (SHOP+PRICE)
# ==========================
def parse_product_offers(url):
    """
    Возвращает:
      article (str), product_name (str), offers (list[tuple(shop, price_float)])
    """
    global driver
    wait = WebDriverWait(driver, 20)

    def get_offer_id_from_href(href: str):
        m = re.search(r"/go/price/(\d+)/", href or "")
        return m.group(1) if m else None

    def visible_text(el):
        js = """
        const root = arguments[0];
        const isVisible = (node) => {
          if (!(node instanceof Element)) return true;
          const s = getComputedStyle(node);
          if (!s) return true;
          if (s.display === 'none' || s.visibility === 'hidden' || +s.opacity === 0) return false;
          return true;
        };
        function walk(n){
          let out = '';
          for (const c of n.childNodes){
            if (c.nodeType === 3){ out += c.textContent || ''; }
            else if (c.nodeType === 1 && isVisible(c)){ out += walk(c); }
          }
          return out;
        }
        return walk(root);
        """
        try:
            t = driver.execute_script(js, el) or ""
        except Exception:
            t = el.get_attribute("innerText") or el.text or ""
        return norm(t)

    def parse_price_from_text(t: str):
        # Берём КОНКРЕТНОЕ число цены рядом с валютой, а не любые цифры.
        # 1) сначала пытаемся вытащить число "перед ₴/грн"
        t2 = norm(t)
        m = re.findall(r"([\d\s\u00A0\u202F]{2,})\s*(?:₴|грн|UAH)\b", t2, flags=re.I)
        if m:
            # берём последний матч (обычно цена последняя)
            raw = m[-1]
            digits = re.sub(r"[^\d]", "", raw)
            if digits:
                try:
                    iv = int(digits)
                    if 1 <= iv <= MAX_PLAUSIBLE:
                        return float(iv)
                except Exception:
                    pass

        # 2) fallback (очень осторожный): берём большие числа, но отсекаем "кусок артикула"
        nums = re.findall(r"\d[\d\s\u00A0\u202F]{1,}", t2)
        best = None
        for n in nums:
            digits = re.sub(r"[^\d]", "", n)
            if not digits:
                continue
            try:
                iv = int(digits)
                if 1 <= iv <= MAX_PLAUSIBLE:
                    best = iv if best is None else max(best, iv)
            except Exception:
                pass
        return float(best) if best is not None else None

    def find_offer_container_from_buy(buy_btn, offer_id: str):
        node = buy_btn
        xp_shop = f".//a[@data-tracking-id='goprice-2' and contains(@href,'/go/price/{offer_id}/')]"
        for _ in range(35):
            try:
                node = node.find_element(By.XPATH, "./..")
            except Exception:
                break
            try:
                if node.find_elements(By.XPATH, xp_shop):
                    return node
            except Exception:
                pass
        return None

    def extract_shop(container, offer_id: str):
        try:
            el = container.find_element(
                By.XPATH,
                f".//a[@data-tracking-id='goprice-2' and contains(@href,'/go/price/{offer_id}/')]"
            )
            t = norm(el.get_attribute("innerText") or el.text)
            if t:
                return t
        except Exception:
            pass
        return "Магазин не определен"

    def extract_price(container, offer_id: str):
        # Берём только "ценовые" якоря с валютой в DOM по данному offer_id
        try:
            candidates = container.find_elements(
                By.XPATH,
                f".//a[contains(@href,'/go/price/{offer_id}/') and (contains(.,'₴') or contains(.,'грн') or contains(.,'UAH'))]"
            )
        except Exception:
            candidates = []

        best_price = None
        for a in candidates:
            txt = visible_text(a)
            if not txt or not re.search(r"\d", txt):
                continue
            p = parse_price_from_text(txt)
            if p is None or p < 1 or p > 2000000:
                continue
            best_price = p if best_price is None else min(best_price, p)

        return best_price

    # === go ===
    driver.get(url)
    time.sleep(random.uniform(0.7, 1.2))
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, ".title__main, h1")))
    time.sleep(0.25)

    # название / артикул
    try:
        product_name_el = driver.find_element(By.CLASS_NAME, "title__main")
        product_name = product_name_el.text.strip()
        article = product_name.split()[-1] if " " in product_name else product_name
    except Exception:
        product_name = "Ошибка получения названия"
        article = "неизвестен"

    # доскролл до офферов + ленивой подгрузки
    for _ in range(10):
        driver.execute_script("window.scrollBy(0, 900);")
        time.sleep(0.22)

    # ключевое: берём ВСЕ кнопки "Купить" (каждая = оффер)
    buy_buttons = driver.find_elements(By.CSS_SELECTOR, "a.btn.btn--orange[href*='/go/price/']")
    if not buy_buttons:
        return article, product_name, []

    offers = []
    seen = set()

    for buy in buy_buttons:
        href = buy.get_attribute("href") or ""
        offer_id = get_offer_id_from_href(href)
        if not offer_id:
            continue

        container = find_offer_container_from_buy(buy, offer_id)
        if not container:
            continue

        shop = extract_shop(container, offer_id)
        price_val = extract_price(container, offer_id)
        if price_val is None:
            continue

        key = (shop, price_val, offer_id)
        if key in seen:
            continue
        seen.add(key)
        offers.append((shop, price_val))

    return article, product_name, offers

def main():
    global driver
    driver = create_driver()

    CATEGORY_CONFIG = load_config_from_excel()

    all_product_links = set()
    rows_for_csv = []

    try:
        # --- 1) Сбор ссылок ---
        for idx, cat in enumerate(CATEGORY_CONFIG, 1):
            cat_url = normalize_url(cat["url"])
            start_page = cat["start_page"]
            end_page = cat["end_page"]

            print(f"\n=== Парсим категорию {idx}/{len(CATEGORY_CONFIG)}: {cat_url} ===")

            cat_links_before = len(all_product_links)

            for page in range(start_page, end_page + 1):
                print(f"Страница {page}: сбор ссылок…")

                attempt = 0
                page_links = set()

                while attempt < MAX_RETRIES_PER_PAGE:
                    attempt += 1
                    try:
                        page_links = get_product_links(cat_url, page)
                        if page_links:
                            break
                    except Exception as e:
                        print(f"  Попытка {attempt}/{MAX_RETRIES_PER_PAGE} упала: {e}")

                    sleep_s = (BACKOFF_BASE_SEC ** attempt) + random.uniform(*JITTER_SEC_RANGE)
                    time.sleep(sleep_s)

                print(f"  найдено: {len(page_links)}")
                all_product_links |= set(page_links)
                time.sleep(random.uniform(*PAUSE_BETWEEN_PAGES))

            cat_added = len(all_product_links) - cat_links_before
            print(f"Добавлено из категории: {cat_added}")
            time.sleep(random.uniform(*PAUSE_BETWEEN_CATS))

        links_to_process = list(all_product_links)
        random.shuffle(links_to_process)

        print(f"\nВсего уникальных товарных ссылок: {len(links_to_process)}")

        # --- 2) Парсим офферы ---
        for i, url in enumerate(links_to_process, 1):
            print(f"\nОбрабатываем {i}/{len(links_to_process)}: {url}")

            try:
                article, product_name, offers = parse_product_offers(url)

                print(f"Артикул: {article}")
                print(f"Товар: {product_name}")

                if not offers:
                    print("  ❗ офферы не найдены")
                    continue

                for idx2, (shop, price_val) in enumerate(offers, start=1):
                    price_str = f"{price_val:,.2f}".replace(",", " ").replace(".", ",")
                    print(f"Магазин{idx2}: {shop}")
                    print(f"Цена{idx2}: {price_str}")

                    rows_for_csv.append([article, product_name, url, shop, price_str])

            except Exception as e:
                print("  ❌ ошибка:", e)

            time.sleep(PAUSE_BETWEEN_PRODUCTS_BASE + (i % 3))

        # --- 3) Сохранение ---
        if rows_for_csv:
            with open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Артикул", "Товар", "Ссылка", "Магазин", "Цена"])
                w.writerows(rows_for_csv)

            print(f"\n✅ Готово. Сохранено: {OUTPUT_CSV} (строк: {len(rows_for_csv)})")
        else:
            print("\n⚠️ Нечего сохранять")

    finally:
        try:
            driver.quit()
        except Exception:
            pass

    return rows_for_csv


def run():
    return main()
