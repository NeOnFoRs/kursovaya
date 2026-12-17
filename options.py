SIZE = {"key": "size", "title": "Объём", "type": "radio", "items": [("250 мл", 0), ("350 мл", 150), ("450 мл", 300)]}
SUGAR = {"key": "sugar", "title": "Сахар", "type": "radio", "items": [("Без сахара", 0), ("1 ложка", 0), ("2 ложки", 0), ("Тростниковый", 50)]}
SYRUP = {"key": "syrup", "title": "Сироп", "type": "radio", "items": [("Без сиропа", 0), ("Ваниль", 150), ("Карамель", 150), ("Лесной орех", 150), ("Кокос", 150)]}

OPTIONS = {
    "tea": [SIZE, SUGAR, SYRUP,
            {"key": "extra", "title": "Добавки", "type": "check",
             "items": [("Лимон", 50), ("Мёд", 120), ("Имбирь", 80), ("Свежая мята", 60), ("Молоко", 80)]}],
    "coffee": [SIZE, SUGAR, SYRUP,
               {"key": "milk", "title": "Молоко", "type": "radio",
                "items": [("Обычное молоко", 0), ("Без молока", 0), ("Овсяное", 200), ("Миндальное", 250), ("Кокосовое", 250)]},
               {"key": "extra", "title": "Вкусности", "type": "check",
                "items": [("Доп. шот эспрессо", 200), ("Взбитые сливки", 180), ("Маршмеллоу", 120), ("Корица", 30), ("Шоколадная крошка", 100)]}],
    "sweets": [{"key": "extra", "title": "Дополнительно", "type": "check",
                "items": [("Шарик мороженого", 350), ("Свежие ягоды", 250), ("Шоколадный соус", 120), ("Свечка", 100), ("Подарочная упаковка", 300)]}],
    "packs": [{"key": "weight", "title": "Вес", "type": "radio", "items": [("100 г", 0), ("250 г", 0), ("500 г", 0)]},
              {"key": "extra", "title": "Дополнительно", "type": "check",
               "items": [("Помол", 0), ("Подарочная банка", 500)]}],
    "gifts": [{"key": "extra", "title": "Дополнительно", "type": "check",
               "items": [("Открытка с подписью", 300), ("Доставка ко времени", 700)]}],
}

WEIGHT_MULT = [1, 2.3, 4.2]

DELIVERY_COST = 700
FREE_DELIVERY_FROM = 10000
DISCOUNT_FROM = 7000
DISCOUNT_PERCENT = 10


def calc_price(base_price, category_slug, chosen):
    add = 0
    mult = 1
    labels = []
    for group in OPTIONS.get(category_slug, []):
        value = chosen.get(group["key"])
        if group["type"] == "radio":
            index = value if isinstance(value, int) and 0 <= value < len(group["items"]) else 0
            label, price = group["items"][index]
            if group["key"] == "weight":
                mult = WEIGHT_MULT[index]
            add += price
            if index > 0 or group["key"] in ("size", "weight", "milk"):
                labels.append(label)
        else:
            indexes = value if isinstance(value, list) else []
            for index in sorted(set(indexes)):
                if isinstance(index, int) and 0 <= index < len(group["items"]):
                    label, price = group["items"][index]
                    add += price
                    labels.append(label)
    return round(base_price * mult) + add, labels


def calc_totals(subtotal, delivery):
    discount = round(subtotal * DISCOUNT_PERCENT / 100) if subtotal >= DISCOUNT_FROM else 0
    delivery_cost = 0
    if delivery and subtotal - discount < FREE_DELIVERY_FROM:
        delivery_cost = DELIVERY_COST
    return discount, delivery_cost, subtotal - discount + delivery_cost
