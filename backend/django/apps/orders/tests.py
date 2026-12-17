from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.db import connection, connections
from rest_framework.test import APIClient, APITestCase, APITransactionTestCase

from apps.cart.models import Cart, CartItem
from apps.categories.models import Category
from apps.products.models import Product
from .models import Order, OrderItem


def quote(cart):
    return {
        "shipping_address": {"street": "Synthetic test address"},
        "lines": [
            {"id": str(i.id), "price": str(i.product.price), "quantity": i.quantity}
            for i in cart.items.select_related("product")
        ],
    }


class CheckoutTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create(email="buyer@example.invalid", role="BUYER")
        self.client.force_authenticate(user=self.user)
        category = Category.objects.create(name="Test crop", slug="test-crop")
        self.cart = Cart.objects.create(user=self.user)
        for name in ("Tomato", "Pea"):
            product = Product.objects.create(name=name, category=category, price="25.25", stock_quantity=1)
            CartItem.objects.create(cart=self.cart, product=product, quantity=1)
        self.data = quote(self.cart)

    def checkout(self):
        return self.client.post("/api/v1/orders/", self.data, format="json", secure=True)

    def rejected(self):
        self.assertEqual(self.checkout().status_code, 400)
        self.assertEqual(self.cart.items.count(), 2)
        self.assertFalse(Order.objects.exists())
        self.assertFalse(OrderItem.objects.exists())
        self.assertEqual(Product.objects.filter(stock_quantity=1).count(), 2)

    def test_withdrawn_line(self):
        Product.objects.filter(name="Pea").update(in_stock=False)
        self.rejected()

    def test_stale_quote(self):
        Product.objects.filter(name="Pea").update(price="30.00")
        self.rejected()

    def test_tampered_quantity_and_duplicate(self):
        self.data["lines"][0]["quantity"] = -1
        self.rejected()
        self.data = quote(self.cart)
        self.data["lines"].append(self.data["lines"][0])
        self.rejected()

    def test_cross_buyer_and_anonymous(self):
        item = self.cart.items.first()
        self.client.force_authenticate(user=get_user_model().objects.create(email="other@example.invalid"))
        self.assertEqual(self.client.patch(f"/api/v1/cart/items/{item.pk}/", {"quantity": 2}, secure=True).status_code, 404)
        self.rejected()
        self.client.force_authenticate(user=None)
        self.assertIn(self.checkout().status_code, (401, 403))

    def test_no_online_payment(self):
        self.data["payment_method"] = "ONLINE"
        self.rejected()

    def test_order_once_and_cancel_once(self):
        self.assertEqual(self.checkout().status_code, 201)
        self.assertEqual(self.checkout().status_code, 400)
        order = Order.objects.get()
        self.assertEqual(str(order.total), "100.50")
        self.assertEqual(OrderItem.objects.count(), 2)
        self.assertEqual(Product.objects.filter(stock_quantity=0).count(), 2)
        self.assertFalse(self.cart.items.exists())
        url = f"/api/v1/orders/{order.pk}/cancel/"
        self.assertEqual(self.client.post(url, secure=True).status_code, 200)
        self.assertEqual(self.client.post(url, secure=True).status_code, 400)
        self.assertEqual(Product.objects.filter(stock_quantity=1).count(), 2)


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locking")
class LastItemTests(APITransactionTestCase):
    def test_two_buyers_one_item(self):
        product = Product.objects.create(name="Pea", price="25.00", stock_quantity=1,
                                         category=Category.objects.create(name="Crop", slug="crop"))
        buyers = []
        for number in range(2):
            user = get_user_model().objects.create(email=f"buyer{number}@example.invalid", role="BUYER")
            cart = Cart.objects.create(user=user)
            CartItem.objects.create(cart=cart, product=product)
            buyers.append((user, quote(cart)))
        gate = Barrier(2, timeout=10)

        def buy(pair):
            try:
                client = APIClient()
                client.force_authenticate(user=pair[0])
                gate.wait()
                return client.post("/api/v1/orders/", pair[1], format="json", secure=True).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(buy, buyers)), [201, 400])
        product.refresh_from_db()
        self.assertEqual(product.stock_quantity, 0)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(CartItem.objects.count(), 1)
        self.assertNotEqual(CartItem.objects.get().cart.user_id, Order.objects.get().user_id)
