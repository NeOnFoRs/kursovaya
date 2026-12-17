from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session
from database import get_db
from models import Category, Product, User, Order
from schemas import OrderCreate, ProductCreate, UserRegister
from auth import hash_password, verify_password, create_session, delete_session, get_current_user, COOKIE_NAME
from options import OPTIONS, WEIGHT_MULT, DISCOUNT_FROM, DISCOUNT_PERCENT, FREE_DELIVERY_FROM, DELIVERY_COST, calc_totals
import services
import re

router = APIRouter()
templates = Jinja2Templates(directory="templates")
templates.env.filters["money"] = lambda x: f"{x:,}".replace(",", " ") + " ₸"
STATUSES = ["Новый", "Готовится", "Выдан", "Отменён"]


def render(request, name, user, db, **context):
    cart_count = 0
    if user:
        items, *_ = services.get_cart(db, user)
        cart_count = sum(i.quantity for i in items)
    context.update(request=request, user=user, cart_count=cart_count)
    return templates.TemplateResponse(request, name, context)


def go(url):
    return RedirectResponse(url, status_code=303)


def need_login(request):
    return go("/login?next=" + request.url.path)


@router.get("/")
def index(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    hits = db.query(Product).filter(Product.is_hit, Product.is_active).all()
    return render(request, "index.html", user, db, categories=db.query(Category).all(), hits=hits,
                  discount_from=DISCOUNT_FROM, discount_percent=DISCOUNT_PERCENT, free_from=FREE_DELIVERY_FROM)


@router.get("/catalog")
def catalog(request: Request, cat: str | None = None, q: str = "", db: Session = Depends(get_db),
            user: User = Depends(get_current_user)):
    query = db.query(Product).filter(Product.is_active)
    current = db.query(Category).filter_by(slug=cat).first() if cat else None
    if current:
        query = query.filter(Product.category_id == current.id)
    products = query.all()
    if q:
        products = [p for p in products if q.strip().lower() in p.name.lower()]
    return render(request, "catalog.html", user, db, products=products, categories=db.query(Category).all(),
                  current=current, q=q)


@router.get("/product/{product_id}")
def product_page(request: Request, product_id: int, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise HTTPException(status_code=404, detail="Товар не найден")
    return render(request, "product.html", user, db, product=product,
                  groups=OPTIONS.get(product.category.slug, []), weight_mult=WEIGHT_MULT)


@router.post("/cart/add")
async def cart_add(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    form = await request.form()
    product_id = int(form.get("product_id", 0))
    if user is None:
        return go(f"/login?next=/product/{product_id}")
    product = db.get(Product, product_id)
    if product is None:
        return go("/catalog")
    chosen = {}
    for group in OPTIONS.get(product.category.slug, []):
        if group["type"] == "radio":
            value = form.get(group["key"], "0")
            chosen[group["key"]] = int(value) if value.isdigit() else 0
        else:
            chosen[group["key"]] = [int(v) for v in form.getlist(group["key"]) if v.isdigit()]
    quantity = form.get("quantity", "1")
    quantity = max(1, min(50, int(quantity))) if quantity.isdigit() else 1
    services.add_to_cart(db, user, product_id, chosen, quantity)
    return go("/cart")


@router.get("/cart")
def cart_page(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user is None:
        return need_login(request)
    items, subtotal, discount, total = services.get_cart(db, user)
    _, delivery_cost, _ = calc_totals(subtotal, True)
    return render(request, "cart.html", user, db, items=items, subtotal=subtotal, discount=discount, total=total,
                  delivery_cost=delivery_cost, discount_from=DISCOUNT_FROM, discount_percent=DISCOUNT_PERCENT,
                  error=request.query_params.get("error", ""))


@router.post("/cart/update")
def cart_update(item_id: int = Form(...), delta: int = Form(...), db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    if user:
        services.change_quantity(db, user, item_id, delta)
    return go("/cart")


@router.post("/checkout")
def checkout(customer_name: str = Form(""), phone: str = Form(""), delivery: str = Form("0"),
             address: str = Form(""), comment: str = Form(""), db: Session = Depends(get_db),
             user: User = Depends(get_current_user)):
    if user is None:
        return go("/login")
    try:
        data = OrderCreate(customer_name=customer_name, phone=phone, delivery=delivery == "1",
                           address=address, comment=comment)
        order = services.create_order(db, user, data)
    except ValidationError:
        return go("/cart?error=Проверьте имя и телефон")
    except HTTPException as e:
        return go(f"/cart?error={e.detail}")
    return go(f"/order/{order.id}")


@router.get("/order/{order_id}")
def order_done(request: Request, order_id: int, db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    order = db.get(Order, order_id)
    if user is None or order is None or (order.user_id != user.id and not user.is_admin):
        return go("/")
    return render(request, "order_done.html", user, db, order=order)


@router.get("/login")
def login_page(request: Request, next: str = "/", db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    return render(request, "login.html", user, db, next=next, error="", mode="login")


@router.post("/login")
def login(request: Request, email: str = Form(...), password: str = Form(...), next: str = Form("/"),
          db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=email.strip().lower()).first()
    if user is None or not verify_password(password, user.password_hash):
        return render(request, "login.html", None, db, next=next, error="Неверный email или пароль", mode="login")
    response = go(next if next.startswith("/") else "/")
    response.set_cookie(COOKIE_NAME, create_session(db, user), httponly=True, samesite="lax")
    return response


@router.get("/register")
def register_page(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return render(request, "login.html", user, db, next="/", error="", mode="register")


@router.post("/register")
def register(request: Request, name: str = Form(...), email: str = Form(...), password: str = Form(...),
             db: Session = Depends(get_db)):
    try:
        data = UserRegister(name=name, email=email.strip().lower(), password=password)
    except ValidationError:
        return render(request, "login.html", None, db, next="/", mode="register",
                      error="Имя от 2 символов, корректный email и пароль от 6 символов")
    if db.query(User).filter_by(email=data.email).first():
        return render(request, "login.html", None, db, next="/", mode="register", error="Такой email уже есть")
    user = User(email=data.email, name=data.name, password_hash=hash_password(data.password))
    db.add(user)
    db.commit()
    response = go("/")
    response.set_cookie(COOKIE_NAME, create_session(db, user), httponly=True, samesite="lax")
    return response


@router.get("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        delete_session(db, token)
    response = go("/")
    response.delete_cookie(COOKIE_NAME)
    return response


@router.get("/account")
def account(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user is None:
        return need_login(request)
    orders = db.query(Order).filter_by(user_id=user.id).order_by(Order.id.desc()).all()
    return render(request, "account.html", user, db, orders=orders)


def admin_only(user):
    return user is not None and user.is_admin


@router.get("/admin")
def admin_products(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not admin_only(user):
        return need_login(request)
    products = db.query(Product).order_by(Product.category_id, Product.id).all()
    return render(request, "admin_products.html", user, db, products=products,
                  categories=db.query(Category).order_by(Category.id).all())


@router.post("/admin/product/{product_id}/price")
def admin_price(product_id: int, price: str = Form(""), db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    if admin_only(user):
        product = db.get(Product, product_id)
        try:
            value = int(price.strip())
        except ValueError:
            value = 0
        if product and value > 0:
            product.price = value
            db.commit()
    return go("/admin")


@router.post("/admin/prices")
def admin_prices(percent: str = Form(""), category_id: int = Form(0), db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    if admin_only(user):
        try:
            value = float(percent.replace(",", ".").strip())
        except ValueError:
            value = 0
        if value and value > -100:
            query = db.query(Product)
            if category_id:
                query = query.filter(Product.category_id == category_id)
            for product in query.all():
                product.price = max(1, round(product.price * (100 + value) / 100))
            db.commit()
    return go("/admin")


@router.get("/admin/product/{product_id}")
def admin_edit(request: Request, product_id: int, db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    if not admin_only(user):
        return need_login(request)
    product = db.get(Product, product_id) if product_id else None
    return render(request, "admin_edit.html", user, db, product=product, categories=db.query(Category).all(), error="")


@router.post("/admin/product/{product_id}")
def admin_save(request: Request, product_id: int, name: str = Form(""), category_id: int = Form(...),
               price: str = Form(""), description: str = Form(""), image: str = Form(""),
               is_hit: str = Form(""), is_active: str = Form(""), db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    if not admin_only(user):
        return need_login(request)
    try:
        data = ProductCreate(name=name, category_id=category_id, price=int(price.strip() or 0), description=description,
                             image=image, is_hit=bool(is_hit), is_active=bool(is_active))
    except (ValidationError, ValueError):
        product = db.get(Product, product_id) if product_id else None
        return render(request, "admin_edit.html", user, db, product=product, categories=db.query(Category).all(),
                      error="Название от 2 символов, цена больше нуля")
    product = db.get(Product, product_id) if product_id else None
    if product is None:
        product = Product()
        db.add(product)
    for key, value in data.model_dump().items():
        setattr(product, key, value)
    db.commit()
    return go("/admin")


@router.post("/admin/product/{product_id}/delete")
def admin_delete(product_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if admin_only(user):
        product = db.get(Product, product_id)
        if product:
            product.is_active = False
            db.commit()
    return go("/admin")


@router.get("/admin/orders")
def admin_orders(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not admin_only(user):
        return need_login(request)
    orders = db.query(Order).order_by(Order.id.desc()).all()
    return render(request, "admin_orders.html", user, db, orders=orders, statuses=STATUSES)


@router.post("/admin/orders/{order_id}")
def admin_order_status(order_id: int, status: str = Form(...), back: str = Form("/admin/orders"),
                       db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if admin_only(user) and status in STATUSES:
        order = db.get(Order, order_id)
        if order:
            order.status = status
            db.commit()
    return go(back if back.startswith("/") and not back.startswith("//") else "/admin/orders")


@router.get("/orders/{order_id}")
def order_details(request: Request, order_id: int, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    if user is None:
        return need_login(request)
    order = db.get(Order, order_id)
    if order is None or (order.user_id != user.id and not user.is_admin):
        raise HTTPException(status_code=404, detail="Заказ не найден")
    return render(request, "order.html", user, db, order=order, statuses=STATUSES)


def categories_page(request, user, db, error=""):
    cats = db.query(Category).order_by(Category.id).all()
    counts = {c.id: len(c.products) for c in cats}
    return render(request, "admin_categories.html", user, db, cats=cats, counts=counts, error=error)


@router.get("/admin/categories")
def admin_categories(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not admin_only(user):
        return need_login(request)
    return categories_page(request, user, db)


@router.post("/admin/category/{category_id}")
def admin_category_save(request: Request, category_id: int, name: str = Form(""), slug: str = Form(""),
                        icon: str = Form(""), description: str = Form(""), db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    if not admin_only(user):
        return need_login(request)
    name, slug = name.strip(), slug.strip().lower()
    if len(name) < 2 or not re.fullmatch(r"[a-z0-9_-]{2,30}", slug):
        return categories_page(request, user, db, "Название от 2 символов, slug 2-30 символов: латиница, цифры, - и _")
    if db.query(Category).filter(Category.slug == slug, Category.id != category_id).first():
        return categories_page(request, user, db, "Категория с таким slug уже есть")
    category = db.get(Category, category_id) if category_id else None
    if category is None:
        category = Category()
        db.add(category)
    category.name, category.slug = name[:100], slug
    category.icon, category.description = icon.strip()[:10], description.strip()[:255]
    db.commit()
    return go("/admin/categories")


@router.post("/admin/category/{category_id}/delete")
def admin_category_delete(request: Request, category_id: int, db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    if not admin_only(user):
        return need_login(request)
    category = db.get(Category, category_id)
    if category:
        if category.products:
            return categories_page(request, user, db, "В категории есть товары, сначала перенесите их")
        db.delete(category)
        db.commit()
    return go("/admin/categories")


def users_page(request, user, db, error=""):
    users = db.query(User).order_by(User.is_admin.desc(), User.id).all()
    return render(request, "admin_users.html", user, db, users=users, error=error)


@router.get("/admin/users")
def admin_users(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not admin_only(user):
        return need_login(request)
    return users_page(request, user, db)


@router.post("/admin/users/add")
def admin_user_add(request: Request, name: str = Form(""), email: str = Form(""), password: str = Form(""),
                   db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not admin_only(user):
        return need_login(request)
    email, name = email.strip().lower(), name.strip()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        existing.is_admin = True
        db.commit()
        return go("/admin/users")
    if len(name) < 2 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(password) < 6:
        return users_page(request, user, db, "Для нового пользователя: имя от 2 символов, корректный email, пароль от 6 символов")
    db.add(User(email=email, name=name[:100], password_hash=hash_password(password), is_admin=True))
    db.commit()
    return go("/admin/users")


@router.post("/admin/users/{user_id}/toggle")
def admin_user_toggle(request: Request, user_id: int, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    if not admin_only(user):
        return need_login(request)
    target = db.get(User, user_id)
    if target is None or target.id == user.id:
        return users_page(request, user, db, "Нельзя снять права админа с себя")
    target.is_admin = not target.is_admin
    db.commit()
    return go("/admin/users")
