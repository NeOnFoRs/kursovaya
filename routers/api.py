from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session
from database import get_db
from models import Category, Product, User, Order
from schemas import (CategoryOut, ProductCreate, ProductUpdate, ProductOut, UserRegister, UserLogin, UserOut,
                     CartAdd, CartOut, OrderCreate, OrderOut, OrderStatusUpdate, ErrorOut)
from auth import (hash_password, verify_password, create_session, get_current_user, require_user,
                  require_admin, COOKIE_NAME)
import services

router = APIRouter(prefix="/api")

ERRORS = {
    400: "Ошибка в данных запроса",
    401: "Требуется вход в аккаунт (нет cookie session)",
    403: "Недостаточно прав, нужен администратор",
    404: "Объект не найден",
}


def errors(*codes):
    return {code: {"model": ErrorOut, "description": ERRORS[code]} for code in codes}


@router.get("/categories", response_model=list[CategoryOut], tags=["Каталог"], summary="Список категорий")
def list_categories(db: Session = Depends(get_db)):
    """Все категории каталога: чай, кофе, сладости и т.д. `slug` используется для фильтра товаров."""
    return db.query(Category).all()


@router.get("/products", response_model=list[ProductOut], tags=["Каталог"], summary="Список товаров")
def list_products(category: str | None = Query(None, description="slug категории, например `tea` или `coffee`"),
                  db: Session = Depends(get_db)):
    """Товары, которые сейчас в продаже. Скрытые товары (`is_active=false`) не возвращаются."""
    query = db.query(Product).filter(Product.is_active)
    if category:
        query = query.join(Category).filter(Category.slug == category)
    return query.all()


@router.get("/products/{product_id}", response_model=ProductOut, tags=["Каталог"], summary="Товар по ID",
            responses=errors(404))
def get_product(product_id: int, db: Session = Depends(get_db)):
    """Карточка одного товара."""
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Товар не найден")
    return product


@router.post("/products", response_model=ProductOut, status_code=201, tags=["Товары (админ)"],
             summary="Создать товар", responses=errors(400, 401, 403))
def create_product(data: ProductCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Добавляет новый товар в каталог. `category_id` должен ссылаться на существующую категорию."""
    if db.get(Category, data.category_id) is None:
        raise HTTPException(status_code=400, detail="Нет такой категории")
    product = Product(**data.model_dump())
    db.add(product)
    db.commit()
    return product


@router.patch("/products/{product_id}", response_model=ProductOut, tags=["Товары (админ)"],
               summary="Изменить товар", responses=errors(401, 403, 404))
def update_product(product_id: int, data: ProductUpdate, db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)):
    """Частичное обновление: меняются только переданные поля. Например, только цена."""
    product = get_product(product_id, db)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(product, key, value)
    db.commit()
    return product


@router.delete("/products/{product_id}", status_code=204, tags=["Товары (админ)"],
                summary="Снять товар с продажи", responses=errors(401, 403, 404))
def delete_product(product_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Мягкое удаление: товар получает `is_active=false` и пропадает из каталога, старые заказы с ним сохраняются."""
    product = get_product(product_id, db)
    product.is_active = False
    db.commit()


@router.post("/auth/register", response_model=UserOut, status_code=201, tags=["Авторизация"],
             summary="Регистрация", responses=errors(400))
def register(data: UserRegister, response: Response, db: Session = Depends(get_db)):
    """Создаёт покупателя и сразу выполняет вход: в ответе ставится cookie `session`."""
    if db.query(User).filter_by(email=data.email.lower()).first():
        raise HTTPException(status_code=400, detail="Такой email уже зарегистрирован")
    user = User(email=data.email.lower(), name=data.name, password_hash=hash_password(data.password))
    db.add(user)
    db.commit()
    response.set_cookie(COOKIE_NAME, create_session(db, user), httponly=True, samesite="lax")
    return user


@router.post("/auth/login", response_model=UserOut, tags=["Авторизация"], summary="Вход",
             responses={401: {"model": ErrorOut, "description": "Неверный email или пароль"}})
def login(data: UserLogin, response: Response, db: Session = Depends(get_db)):
    """Проверяет email и пароль, ставит cookie `session`. После этого доступны корзина и заказы."""
    user = db.query(User).filter_by(email=data.email.lower()).first()
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Неверный email или пароль")
    response.set_cookie(COOKIE_NAME, create_session(db, user), httponly=True, samesite="lax")
    return user


@router.get("/auth/me", response_model=UserOut, tags=["Авторизация"], summary="Текущий пользователь",
            responses=errors(401))
def me(user: User = Depends(require_user)):
    """Данные пользователя по cookie `session`."""
    return user


@router.get("/cart", response_model=CartOut, tags=["Корзина"], summary="Получить корзину", responses=errors(401))
def read_cart(db: Session = Depends(get_db), user: User = Depends(require_user)):
    """Позиции корзины и суммы. Скидка 10% применяется от 7 000 ₸, доставка в `total` не входит."""
    items, subtotal, discount, total = services.get_cart(db, user)
    return {"items": items, "subtotal": subtotal, "discount": discount, "total": total}


@router.post("/cart", response_model=CartOut, status_code=201, tags=["Корзина"], summary="Добавить в корзину",
             responses=errors(401, 404))
def add_cart(data: CartAdd, db: Session = Depends(get_db), user: User = Depends(require_user)):
    """
    Добавляет товар с опциями. Цена за единицу считается на сервере: базовая цена + надбавки за опции
    (для развесного чая - множитель по весу). Одинаковый товар с одинаковыми опциями объединяется в одну позицию.
    Возвращает всю корзину.
    """
    services.add_to_cart(db, user, data.product_id, data.options, data.quantity)
    return read_cart(db, user)


@router.delete("/cart/{item_id}", response_model=CartOut, tags=["Корзина"], summary="Удалить позицию",
               responses=errors(401, 404))
def remove_cart(item_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    """Удаляет позицию из корзины по её `id` (не по ID товара). Возвращает обновлённую корзину."""
    services.change_quantity(db, user, item_id, 0)
    return read_cart(db, user)


@router.post("/orders", response_model=OrderOut, status_code=201, tags=["Заказы"], summary="Оформить заказ",
             responses=errors(400, 401))
def make_order(data: OrderCreate, db: Session = Depends(get_db), user: User = Depends(require_user)):
    """
    Создаёт заказ из текущей корзины и очищает её. Заказ получает статус "Новый".

    * 400 "Корзина пуста" - нечего заказывать
    * 400 "Укажите адрес доставки" - `delivery=true` без `address`

    Доставка 700 ₸, бесплатно от 10 000 ₸.
    """
    return services.create_order(db, user, data)


@router.get("/orders", response_model=list[OrderOut], tags=["Заказы"], summary="Список заказов",
            responses=errors(401))
def my_orders(db: Session = Depends(get_db), user: User = Depends(require_user)):
    """Покупатель видит только свои заказы, администратор - все. Новые сверху."""
    query = db.query(Order)
    if not user.is_admin:
        query = query.filter_by(user_id=user.id)
    return query.order_by(Order.id.desc()).all()


@router.patch("/orders/{order_id}", response_model=OrderOut, tags=["Заказы"], summary="Сменить статус заказа",
               responses=errors(401, 403, 404))
def set_status(order_id: int, data: OrderStatusUpdate, db: Session = Depends(get_db),
               admin: User = Depends(require_admin)):
    """Только администратор. Допустимые статусы: Новый, Готовится, Выдан, Отменён."""
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Заказ не найден")
    order.status = data.status
    db.commit()
    return order
