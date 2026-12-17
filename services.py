from fastapi import HTTPException
from models import CartItem, Order, OrderItem, Product
from options import calc_price, calc_totals


def add_to_cart(db, user, product_id, chosen, quantity):
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise HTTPException(status_code=404, detail="Товар не найден")
    unit_price, labels = calc_price(product.price, product.category.slug, chosen)
    options_text = ", ".join(labels)
    item = db.query(CartItem).filter_by(user_id=user.id, product_id=product.id, options=options_text).first()
    if item:
        item.quantity = min(item.quantity + quantity, 50)
    else:
        item = CartItem(user_id=user.id, product_id=product.id, options=options_text,
                        unit_price=unit_price, quantity=quantity)
        db.add(item)
    db.commit()
    return item


def get_cart(db, user):
    items = db.query(CartItem).filter_by(user_id=user.id).order_by(CartItem.id).all()
    subtotal = sum(i.unit_price * i.quantity for i in items)
    discount, _, total = calc_totals(subtotal, False)
    return items, subtotal, discount, total


def change_quantity(db, user, item_id, delta):
    item = db.get(CartItem, item_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Позиция не найдена")
    item.quantity += delta
    if delta == 0 or item.quantity <= 0:
        db.delete(item)
    db.commit()


def create_order(db, user, data):
    items, subtotal, _, _ = get_cart(db, user)
    if not items:
        raise HTTPException(status_code=400, detail="Корзина пуста")
    if data.delivery and not data.address.strip():
        raise HTTPException(status_code=400, detail="Укажите адрес доставки")
    discount, delivery_cost, total = calc_totals(subtotal, data.delivery)
    order = Order(user_id=user.id, customer_name=data.customer_name, phone=data.phone,
                  delivery=data.delivery, address=data.address, comment=data.comment,
                  subtotal=subtotal, discount=discount, delivery_cost=delivery_cost, total=total)
    for i in items:
        order.items.append(OrderItem(product_id=i.product_id, product_name=i.product.name, options=i.options,
                                     unit_price=i.unit_price, quantity=i.quantity))
        db.delete(i)
    db.add(order)
    db.commit()
    return order
