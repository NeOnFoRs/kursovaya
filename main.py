from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
import uvicorn
from database import Base, engine, SessionLocal
from routers import api, pages
from seed import seed

Base.metadata.create_all(bind=engine)
with SessionLocal() as db:
    seed(db)

DESCRIPTION = """
REST API интернет-магазина "Чайная лавка": чай, кофе, сладости, развесной чай и подарочные наборы.

## Авторизация
Сессионная, через cookie `session` (HttpOnly). Cookie выдаётся при `POST /api/auth/register` и `POST /api/auth/login`
и дальше отправляется браузером автоматически. В Swagger UI достаточно один раз выполнить логин.

Уровни доступа:
* **Гость** - каталог и категории
* **Покупатель** - корзина, оформление заказа, свои заказы
* **Администратор** - товары и статусы заказов (тестовый аккаунт `admin@shop.kz` / `admin123`)

## Цены
Все суммы в тенге, целые числа.
* Скидка 10% при сумме корзины от 7 000 ₸
* Доставка 700 ₸, бесплатно от 10 000 ₸

## Ошибки
Формат: `{"detail": "текст ошибки"}`. Ошибки валидации (422) - стандартный формат FastAPI.
"""

TAGS = [
    {"name": "Каталог", "description": "Категории и товары. Доступно без авторизации."},
    {"name": "Товары (админ)", "description": "Создание, изменение и скрытие товаров. Только администратор."},
    {"name": "Авторизация", "description": "Регистрация, вход и текущий пользователь."},
    {"name": "Корзина", "description": "Корзина текущего пользователя. Цена позиции считается с учётом опций."},
    {"name": "Заказы", "description": "Оформление заказа из корзины, история заказов, смена статуса."},
]

app = FastAPI(
    title="Чайная лавка API",
    version="1.0.0",
    description=DESCRIPTION,
    openapi_tags=TAGS,
    contact={"name": "Чайная лавка", "email": "info@tea-shop.kz"},
)
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(api.router)
app.include_router(pages.router, include_in_schema=False)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
