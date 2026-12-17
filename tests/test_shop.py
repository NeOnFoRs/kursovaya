import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DATABASE_URL"] = "sqlite:///./test_shop.db"
if os.path.exists("test_shop.db"):
    os.remove("test_shop.db")

from fastapi.testclient import TestClient
from main import app
from options import calc_price, calc_totals

client = TestClient(app)


def login_admin():
    admin = TestClient(app)
    r = admin.post("/api/auth/login", json={"email": "admin@shop.kz", "password": "admin123"})
    assert r.status_code == 200
    return admin


def test_price_coffee_with_options():
    price, labels = calc_price(850, "coffee", {"size": 2, "syrup": 2, "milk": 2, "extra": [1, 2]})
    assert price == 850 + 300 + 150 + 200 + 180 + 120
    assert "Карамель" in labels


def test_price_weight():
    price, _ = calc_price(3200, "packs", {"weight": 1})
    assert price == 7360


def test_price_bad_index():
    price, _ = calc_price(690, "tea", {"size": 99, "extra": [100, -1]})
    assert price == 690


def test_totals():
    assert calc_totals(5000, True) == (0, 700, 5700)
    assert calc_totals(8000, False) == (800, 0, 7200)
    assert calc_totals(12000, True) == (1200, 0, 10800)


def test_catalog_api():
    r = client.get("/api/products?category=tea")
    assert r.status_code == 200
    assert len(r.json()) == 5


def test_pages_open():
    for url in ["/", "/catalog", "/catalog?cat=coffee", "/product/1", "/login", "/register"]:
        assert client.get(url).status_code == 200


def test_search_cyrillic():
    r = client.get("/catalog", params={"q": "лат"})
    assert "Латте" in r.text


def test_cart_requires_login():
    r = TestClient(app).get("/api/cart")
    assert r.status_code == 401


def test_register_cart_order():
    user = TestClient(app)
    r = user.post("/api/auth/register", json={"email": "test@mail.kz", "name": "Тест", "password": "123456"})
    assert r.status_code == 201
    r = user.post("/api/cart", json={"product_id": 8, "quantity": 2, "options": {"size": 1, "extra": [3]}})
    assert r.status_code == 201
    assert r.json()["subtotal"] == (850 + 150 + 30) * 2
    r = user.post("/api/orders", json={"customer_name": "Тест", "phone": "87000000000", "delivery": True,
                                       "address": "ул. Абая, 1"})
    assert r.status_code == 201
    assert r.json()["total"] == 2060 + 700
    assert user.get("/api/cart").json()["items"] == []


def test_order_empty_cart():
    user = TestClient(app)
    user.post("/api/auth/register", json={"email": "empty@mail.kz", "name": "Пустой", "password": "123456"})
    r = user.post("/api/orders", json={"customer_name": "Пустой", "phone": "87000000000"})
    assert r.status_code == 400


def test_register_validation():
    r = client.post("/api/auth/register", json={"email": "bad", "name": "A", "password": "1"})
    assert r.status_code == 422


def test_wrong_password():
    r = client.post("/api/auth/login", json={"email": "admin@shop.kz", "password": "wrong"})
    assert r.status_code == 401


def test_admin_crud():
    admin = login_admin()
    r = admin.post("/api/products", json={"category_id": 3, "name": "Тирамису", "price": 1300})
    assert r.status_code == 201
    pid = r.json()["id"]
    r = admin.patch(f"/api/products/{pid}", json={"price": 1400})
    assert r.json()["price"] == 1400
    assert admin.delete(f"/api/products/{pid}").status_code == 204
    names = [p["name"] for p in client.get("/api/products").json()]
    assert "Тирамису" not in names


def test_admin_form_bad_price():
    admin = TestClient(app)
    admin.post("/login", data={"email": "admin@shop.kz", "password": "admin123"})
    r = admin.post("/admin/product/0", data={"name": "Тест", "category_id": "1", "price": "abc"})
    assert r.status_code == 200 and "цена больше нуля" in r.text


def test_user_cannot_create_product():
    user = TestClient(app)
    user.post("/api/auth/register", json={"email": "u2@mail.kz", "name": "Юзер", "password": "123456"})
    r = user.post("/api/products", json={"category_id": 1, "name": "Взлом", "price": 1})
    assert r.status_code == 403
