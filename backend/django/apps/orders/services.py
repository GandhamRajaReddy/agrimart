import uuid
from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from .models import Order, OrderItem


class OrderService:
    @staticmethod
    @transaction.atomic
    def create_order_from_cart(user, cart, shipping_address_data, lines, payment_method="COD"):
        """
        Atomically converts a active Cart into a permanent Order snapshot and clears the Cart.
        """
        # Lock this checkout and its product rows in a consistent order.
        cart = type(cart).objects.select_for_update().get(pk=cart.pk)
        items = list(cart.items.select_related("product").select_for_update().order_by("product_id"))
        if not items:
            raise ValidationError({"detail": "Cannot place order with an empty cart."})

        quoted = {line["id"]: (line["quantity"], line["price"]) for line in lines}
        current = {item.pk: (item.quantity, item.product.price) for item in items}
        if len(quoted) != len(lines) or quoted != current:
            raise ValidationError({"detail": "Cart or prices changed. Refresh before checkout."})
        if any(not item.product.in_stock or not 0 < item.quantity <= item.product.stock_quantity for item in items):
            raise ValidationError({"detail": "Check item availability and quantities before ordering."})

        # Calculate totals server-side
        subtotal = sum(item.line_total for item in items)
        delivery_fee = Decimal("50.00") if 0 < subtotal < 1000 else Decimal("0.00")
        tax = Decimal("0.00")
        discount = Decimal("0.00")
        total = subtotal + delivery_fee - discount

        if total > Decimal("99999999.99"):
            raise ValidationError({"detail": "Order exceeds the supported amount."})

        # Generate unique order number (e.g., AGR-2026-X8Y9Z2)
        year = timezone.now().strftime("%Y")
        random_suffix = uuid.uuid4().hex[:16].upper()
        order_number = f"AGR-{year}-{random_suffix}"

        # Create Order record
        order = Order.objects.create(
            order_number=order_number,
            inventory_debited=True,
            user=user if user and user.is_authenticated else None,
            status=Order.Status.CONFIRMED,
            payment_status=Order.PaymentStatus.PENDING,
            payment_method=payment_method,
            subtotal=subtotal,
            delivery_fee=delivery_fee,
            tax=tax,
            discount=discount,
            total=total,
            shipping_address=shipping_address_data,
        )

        # Create OrderItem snapshots
        order_items = []
        for cart_item in items:
            product = cart_item.product
            product.stock_quantity -= cart_item.quantity
            product.save(update_fields=["stock_quantity"])
            order_items.append(
                OrderItem(
                    order=order,
                    product=product,
                    product_name=product.name,
                    unit_price=product.price,
                    quantity=cart_item.quantity,
                    line_total=cart_item.line_total,
                )
            )
        OrderItem.objects.bulk_create(order_items)

        # Clear cart items after order creation
        cart.items.filter(pk__in=[item.pk for item in items]).delete()

        return order
