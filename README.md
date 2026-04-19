# 🛒 E-commerce Price Scraper (Hotline.ua)

## 📌 Overview

This project is a backend-oriented web scraper designed to collect product offers (shops and prices) from an e-commerce aggregator.

The scraper is configurable via Excel and includes basic anti-bot protection techniques.

---

## 💡 Use Case

This tool can be used for:

* 📈 Price monitoring
* 🧾 Competitor analysis
* 📊 Data collection for analytics
* 🛒 Building price comparison tools

---

## 🚀 Features

* 📊 Parse multiple categories from Excel config
* 🔁 Pagination support (custom range per category)
* 🛒 Extract real offers (shop + price)
* 🧠 Smart price parsing (handles different formats)
* 🛡 Anti-bot behavior:

  * random delays
  * retry logic
  * user-agent rotation
* 📁 Export results to CSV
* 🔧 Modular architecture (can be reused in API / bots)

---

## ⚙️ Tech Stack

* Python
* Selenium
* Pandas
* Regex parsing

---

## 📊 Excel Configuration

The scraper is controlled via an Excel file:

| url         | start_page | end_page | enabled |
| ----------- | ---------- | -------- | ------- |
| https://... | 1          | 2        | 1       |

* `enabled = 1` → include in parsing
* `enabled = 0` → skip

---

## 🧠 Architecture

```
Excel config
   ↓
Category pages
   ↓
Product links
   ↓
Product pages
   ↓
Offers extraction
   ↓
CSV output
```

---

## 🚀 How to Run

```bash
pip install -r requirements.txt
python main.py
```

---

## 📦 Output Example

| Article | Product     | URL | Shop    | Price |
| ------- | ----------- | --- | ------- | ----- |
| 5710771 | Generator X | ... | Rozetka | 12999 |
| 5710771 | Generator X | ... | EleLand | 12499 |
| 5710771 | Generator X | ... | Magazin | 11999 |

---

## 🧩 Project Structure

```
.
├── main.py
├── scraper.py
├── config.xlsx
├── requirements.txt
└── README.md
```

---

## ⚠️ Notes

* The scraper performs live requests, so execution may take time
* Designed for educational and analytical purposes
* Respect target website terms of service

---

## 📈 Future Improvements

* FastAPI integration (REST API)
* Database storage (PostgreSQL)
* Task scheduling (cron / background jobs)
* Telegram bot integration
* Proxy support for scaling

---

## 👨‍💻 Author

Developed as a practical backend project focused on real-world data extraction and automation.
