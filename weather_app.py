import os
import json
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv
import requests

# Загружаем переменные окружения из .env файла
load_dotenv()
API_KEY = os.getenv("API_KEY")

if not API_KEY:
    print("Ошибка: API_KEY не найден в файле .env")
    exit(1)

CACHE_FILE = "weather_cache.json"
MAX_CACHE_AGE_HOURS = 3
MAX_RETRIES = 3


def get_coordinates(city: str) -> tuple[float, float] | None:
    """Получает координаты города через Geocoding API."""
    url = f"https://api.openweathermap.org/geo/1.0/direct?q={city}&limit=1&lang=ru&appid={API_KEY}"
    
    for attempt in range(MAX_RETRIES):
        try:
            response = requests.get(url, timeout=10)
            
            if response.status_code == 401:
                print("Ошибка: Недействительный API-ключ. Проверьте .env файл.")
                return None
            
            if response.status_code == 429:
                wait_time = 2 ** attempt
                print(f"Превышен лимит запросов. Повтор через {wait_time}с...")
                time.sleep(wait_time)
                continue
                
            if response.status_code != 200:
                print(f"Ошибка геокодинга: статус {response.status_code}")
                return None
            
            data = response.json()
            
            if not data:
                print(f"Город '{city}' не найден.")
                return None
            
            lat = data[0]["lat"]
            lon = data[0]["lon"]
            return lat, lon
            
        except requests.exceptions.RequestException as e:
            wait_time = 2 ** attempt
            print(f"Сетевая ошибка (попытка {attempt + 1}/{MAX_RETRIES}): {e}")
            if attempt < MAX_RETRIES - 1:
                print(f"Повтор через {wait_time}с...")
                time.sleep(wait_time)
            else:
                print("Все попытки исчерпаны.")
                return None
    
    return None


def get_weather_by_coordinates(lat: float, lon: float) -> dict | None:
    """Получает погоду по координатам через Current Weather API."""
    url = f"https://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lon}&appid={API_KEY}&units=metric&lang=ru"
    
    for attempt in range(MAX_RETRIES):
        try:
            response = requests.get(url, timeout=10)
            
            if response.status_code == 401:
                print("Ошибка: Недействительный API-ключ. Проверьте .env файл.")
                return None
            
            if response.status_code == 429:
                wait_time = 2 ** attempt
                print(f"Превышен лимит запросов. Повтор через {wait_time}с...")
                time.sleep(wait_time)
                continue
                
            if response.status_code != 200:
                print(f"Ошибка получения погоды: статус {response.status_code}")
                return None
            
            return response.json()
            
        except requests.exceptions.RequestException as e:
            wait_time = 2 ** attempt
            print(f"Сетевая ошибка (попытка {attempt + 1}/{MAX_RETRIES}): {e}")
            if attempt < MAX_RETRIES - 1:
                print(f"Повтор через {wait_time}с...")
                time.sleep(wait_time)
            else:
                print("Все попытки исчерпаны.")
                return None
    
    return None


def save_to_cache(data: dict, city: str, lat: float, lon: float):
    """Сохраняет данные в кэш-файл с метаданными."""
    cache_data = {
        "city": city,
        "lat": lat,
        "lon": lon,
        "fetched_at": datetime.now().isoformat(),
        "weather": data
    }
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache_data, f, ensure_ascii=False, indent=4)


def load_from_cache() -> dict | None:
    """Загружает данные из кэш-файла, если он свежий (< 3 часов)."""
    if not os.path.exists(CACHE_FILE):
        return None
    
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            cache_data = json.load(f)
        
        fetched_at = datetime.fromisoformat(cache_data["fetched_at"])
        age = datetime.now() - fetched_at
        
        if age < timedelta(hours=MAX_CACHE_AGE_HOURS):
            return cache_data
        else:
            print("Кэш устарел (> 3 часов).")
            return None
            
    except (json.JSONDecodeError, KeyError, ValueError) as e:
        print(f"Ошибка чтения кэша: {e}")
        return None


def format_weather_output(weather: dict, city_name: str) -> str:
    """Форматирует вывод погоды в читаемый вид."""
    temp = weather["main"]["temp"]
    description = weather["weather"][0]["description"]
    return f"Погода в {city_name}: {temp}°C, {description}"


def get_weather_by_city(city: str) -> str | None:
    """Полный цикл: город → координаты → погода → кэш."""
    # Сначала пробуем загрузить из кэша
    cached = load_from_cache()
    if cached and cached["city"].lower() == city.lower():
        print("Используем данные из кэша.")
        return format_weather_output(cached["weather"], cached["city"])
    
    # Если кэша нет или город другой — запрашиваем с API
    coords = get_coordinates(city)
    if not coords:
        # Если API недоступен, предлагаем кэш даже для другого города
        if cached:
            use_cache = input("Не удалось получить данные с API. Использовать кэш? (y/n): ").strip().lower()
            if use_cache == "y":
                return format_weather_output(cached["weather"], cached["city"])
        return None
    
    lat, lon = coords
    weather = get_weather_by_coordinates(lat, lon)
    
    if not weather:
        # Если API недоступен, предлагаем кэш
        if cached:
            use_cache = input("Не удалось получить данные с API. Использовать кэш? (y/n): ").strip().lower()
            if use_cache == "y":
                return format_weather_output(cached["weather"], cached["city"])
        return None
    
    # Сохраняем успешный ответ в кэш
    save_to_cache(weather, city, lat, lon)
    return format_weather_output(weather, city)


def get_weather_by_coords_input() -> str | None:
    """Получает погоду по вручную введённым координатам."""
    try:
        lat = float(input("Введите широту: "))
        lon = float(input("Введите долготу: "))
    except ValueError:
        print("Ошибка: введите числовые значения координат.")
        return None
    
    weather = get_weather_by_coordinates(lat, lon)
    if not weather:
        cached = load_from_cache()
        if cached:
            use_cache = input("Не удалось получить данные с API. Использовать кэш? (y/n): ").strip().lower()
            if use_cache == "y":
                return format_weather_output(cached["weather"], cached["city"])
        return None
    
    return format_weather_output(weather, weather.get("name", f"{lat}, {lon}"))


def main_menu():
    """Главное меню программы."""
    print("=== Погодное приложение ===")
    
    while True:
        print("\nМеню:")
        print("1 — Поиск по городу")
        print("2 — Поиск по координатам")
        print("0 — Выход")
        
        choice = input("Выберите пункт: ").strip()
        
        if choice == "1":
            city = input("Введите название города: ").strip()
            if not city:
                print("Название города не может быть пустым.")
                continue
            result = get_weather_by_city(city)
            if result:
                print(result)
                
        elif choice == "2":
            result = get_weather_by_coords_input()
            if result:
                print(result)
                
        elif choice == "0":
            print("До свидания!")
            break
            
        else:
            print("Неверный выбор. Попробуйте снова.")


if __name__ == "__main__":
    main_menu()
