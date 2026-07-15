"""
Одноразовый скрипт: собирает широкий список коллекций Media Cloud
(национальные — для охвата разных стран/языков, плюс несколько
тематических/партийных, если найдутся по ключевым словам).

Запуск:
    poetry run python scripts/collect_mediacloud_collections.py

Нужен MEDIACLOUD_API_KEY в .env (уже подключен через app.config.settings).
Результат печатается в консоль и сохраняется в mediacloud_collections.json —
оттуда просто скопируешь нужные ID в MEDIACLOUD_COLLECTION_IDS.
"""

import json
import os
import sys

import mediacloud.api

from app.config.settings import settings

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

COUNTRIES = [
    "United States",
    "United Kingdom",
    "India",
    "Russia",
    "Germany",
    "France",
    "Spain",
    "Italy",
    "Brazil",
    "Mexico",
    "Argentina",
    "China",
    "Japan",
    "South Korea",
    "Ukraine",
    "Poland",
    "Turkey",
    "Egypt",
    "Saudi Arabia",
    "Israel",
    "Iran",
    "Nigeria",
    "South Africa",
    "Kenya",
    "Indonesia",
    "Pakistan",
    "Bangladesh",
    "Vietnam",
    "Thailand",
    "Philippines",
    "Australia",
    "Canada",
    "Netherlands",
    "Sweden",
    "Norway",
    "Finland",
    "Greece",
    "Portugal",
    "Romania",
    "Czech",
    "Hungary",
    "Kazakhstan",
    "Georgia",
    "Armenia",
    "Belarus",
]

TOPICS = [
    "Climate",
    "Technology",
    "Elections",
    "Health",
    "Digital Media",
    "Fact Checking",
    "State & Local",
]


def main():
    if not settings.MEDIACLOUD_API_KEY:
        print("MEDIACLOUD_API_KEY не задан в .env — нечем авторизоваться.")
        return

    directory = mediacloud.api.DirectoryApi(settings.MEDIACLOUD_API_KEY)
    found = {}

    print("=== Национальные коллекции ===")
    for country in COUNTRIES:
        try:
            response = directory.collection_list(name=country)
            results = response.get("results", [])
            national = [r for r in results if "national" in r.get("name", "").lower()]
            for r in national:
                found[r["id"]] = r["name"]
                print(f"  {r['id']:>10}  {r['name']}")
            if not national:
                print(f"  -- не найдено для '{country}' (проверь написание/поищи вручную)")
        except Exception as e:
            print(f"  !! ошибка для '{country}': {e}")

    print("\n=== Тематические коллекции (по ключевым словам) ===")
    for topic in TOPICS:
        try:
            response = directory.collection_list(name=topic)
            results = response.get("results", [])
            for r in results[:10]:
                found[r["id"]] = r["name"]
                print(f"  {r['id']:>10}  {r['name']}")
        except Exception as e:
            print(f"  !! ошибка для '{topic}': {e}")

    with open("mediacloud_collections.json", "w", encoding="utf-8") as f:
        json.dump(found, f, ensure_ascii=False, indent=2)

    print(f"\nВсего найдено {len(found)} уникальных коллекций.")
    print("Сохранено в mediacloud_collections.json")
    print("\nПример строки для .env (вставь нужные ID через запятую):")
    print("MEDIACLOUD_COLLECTION_IDS=" + ",".join(str(k) for k in list(found.keys())[:15]))


if __name__ == "__main__":
    main()
