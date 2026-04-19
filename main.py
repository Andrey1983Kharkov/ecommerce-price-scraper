from scraper import run

if __name__ == "__main__":
    data = run()
    print(f"\n👉 Получено записей: {len(data)}")