from datetime import datetime
from pydantic import BaseModel, Field, EmailStr, ConfigDict


class ErrorOut(BaseModel):
    detail: str = Field(description="Текст ошибки", examples=["Товар не найден"])


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int = Field(description="ID категории", examples=[1])
    slug: str = Field(description="Код категории для фильтра в URL", examples=["tea"])
    name: str = Field(description="Название", examples=["Чай"])
    description: str = Field(description="Короткое описание", examples=["Горячий чай на любой вкус"])
    icon: str = Field(description="Эмодзи-иконка", examples=["🍵"])


class ProductBase(BaseModel):
    category_id: int = Field(description="ID категории", examples=[1])
    name: str = Field(min_length=2, max_length=150, description="Название товара", examples=["Эспрессо"])
    description: str = Field("", description="Описание товара", examples=["Крепкий кофе из свежей обжарки"])
    price: int = Field(gt=0, le=1_000_000, description="Базовая цена, ₸", examples=[600])
    image: str = Field("", description="Путь к картинке", examples=["/static/img/1.jpg"])
    is_hit: bool = Field(False, description="Показывать в блоке \"Хиты\"")
    is_active: bool = Field(True, description="Товар в продаже (false - скрыт из каталога)")


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"price": 650, "is_hit": True}]})
    category_id: int | None = Field(None, description="ID категории")
    name: str | None = Field(default=None, min_length=2, max_length=150, description="Название товара")
    description: str | None = Field(None, description="Описание товара")
    price: int | None = Field(default=None, gt=0, le=1_000_000, description="Базовая цена, ₸")
    image: str | None = Field(None, description="Путь к картинке")
    is_hit: bool | None = Field(None, description="Хит продаж")
    is_active: bool | None = Field(None, description="В продаже")


class ProductOut(ProductBase):
    model_config = ConfigDict(from_attributes=True)
    id: int = Field(description="ID товара", examples=[5])


class UserRegister(BaseModel):
    email: EmailStr = Field(description="Email, используется как логин", examples=["user@mail.kz"])
    name: str = Field(min_length=2, max_length=100, description="Имя", examples=["Айгерим"])
    password: str = Field(min_length=6, max_length=100, description="Пароль, от 6 символов", examples=["secret123"])


class UserLogin(BaseModel):
    email: EmailStr = Field(description="Email", examples=["admin@shop.kz"])
    password: str = Field(description="Пароль", examples=["admin123"])


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int = Field(description="ID пользователя", examples=[1])
    email: str = Field(description="Email", examples=["admin@shop.kz"])
    name: str = Field(description="Имя", examples=["Администратор"])
    is_admin: bool = Field(description="Есть права администратора")


class CartAdd(BaseModel):
    product_id: int = Field(description="ID товара", examples=[5])
    quantity: int = Field(default=1, ge=1, le=50, description="Количество, от 1 до 50", examples=[2])
    options: dict[str, int | list[int]] = Field(
        {},
        description="Выбранные опции. Ключ - код группы опций (size, sugar, syrup, milk, weight, extra), "
                    "значение - индекс варианта, для extra - список индексов. Набор групп зависит от категории.",
        examples=[{"size": 1, "milk": 2, "extra": [0, 3]}],
    )


class CartItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int = Field(description="ID позиции в корзине", examples=[12])
    product_id: int = Field(description="ID товара", examples=[5])
    options: str = Field(description="Опции текстом", examples=["350 мл, Овсяное, Доп. шот эспрессо"])
    unit_price: int = Field(description="Цена за единицу с учётом опций, ₸", examples=[1150])
    quantity: int = Field(description="Количество", examples=[2])


class CartOut(BaseModel):
    items: list[CartItemOut] = Field(description="Позиции корзины")
    subtotal: int = Field(description="Сумма без скидки, ₸", examples=[2300])
    discount: int = Field(description="Скидка, ₸ (10% от 7 000 ₸)", examples=[0])
    total: int = Field(description="Итого без доставки, ₸", examples=[2300])


class OrderCreate(BaseModel):
    customer_name: str = Field(min_length=2, max_length=100, description="Имя получателя", examples=["Айгерим"])
    phone: str = Field(min_length=5, max_length=30, description="Телефон", examples=["+7 700 123 45 67"])
    delivery: bool = Field(False, description="true - доставка, false - самовывоз")
    address: str = Field("", description="Адрес доставки, обязателен при delivery=true", examples=["ул. Абая 10, кв. 5"])
    comment: str = Field("", description="Комментарий к заказу", examples=["Позвонить за 10 минут"])


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_name: str = Field(description="Название товара на момент заказа", examples=["Эспрессо"])
    options: str = Field(description="Опции текстом", examples=["250 мл, Обычное молоко"])
    unit_price: int = Field(description="Цена за единицу, ₸", examples=[750])
    quantity: int = Field(description="Количество", examples=[1])


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int = Field(description="Номер заказа", examples=[1])
    created_at: datetime = Field(description="Дата и время оформления")
    status: str = Field(description="Статус: Новый, Готовится, Выдан, Отменён", examples=["Новый"])
    customer_name: str = Field(description="Имя получателя")
    phone: str = Field(description="Телефон")
    delivery: bool = Field(description="Доставка или самовывоз")
    address: str = Field(description="Адрес доставки")
    comment: str = Field("", description="Комментарий к заказу")
    subtotal: int = Field(description="Сумма товаров, ₸", examples=[750])
    discount: int = Field(description="Скидка, ₸", examples=[0])
    delivery_cost: int = Field(description="Стоимость доставки, ₸", examples=[0])
    total: int = Field(description="Итого к оплате, ₸", examples=[750])
    items: list[OrderItemOut] = Field(description="Состав заказа")


class OrderStatusUpdate(BaseModel):
    status: str = Field(pattern="^(Новый|Готовится|Выдан|Отменён)$", description="Новый статус заказа",
                        examples=["Готовится"])
