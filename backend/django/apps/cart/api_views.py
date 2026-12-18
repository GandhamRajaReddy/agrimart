from django.db import transaction
from django.contrib.auth import get_user_model
from rest_framework.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.products.models import Product
from .models import Cart, CartItem
from .serializers import (
    AddCartItemSerializer,
    CartSerializer,
    UpdateCartItemSerializer,
)


@transaction.atomic
def get_user_cart(request):
    if request.user.is_authenticated:
        if transaction.get_connection().in_atomic_block:
            get_user_model().objects.select_for_update().get(pk=request.user.pk)
        cart, _ = Cart.objects.get_or_create(user=request.user)
        return cart

    if not request.session.session_key:
        request.session.create()
    cart, _ = Cart.objects.get_or_create(
        session_key=request.session.session_key,
    )
    return cart


class CartView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response(CartSerializer(get_user_cart(request)).data)


class CartItemView(APIView):
    permission_classes = [permissions.AllowAny]

    @transaction.atomic
    def post(self, request):
        serializer = AddCartItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cart = Cart.objects.select_for_update().get(pk=get_user_cart(request).pk)
        product = get_object_or_404(
            Product.objects.select_for_update(),
            id=serializer.validated_data["product_id"],
            in_stock=True,
        )
        quantity = serializer.validated_data["quantity"]

        if quantity > product.stock_quantity:
            raise ValidationError({"detail": "Insufficient stock."})
        item, created = CartItem.objects.get_or_create(
            cart=cart,
            product=product,
            defaults={"quantity": quantity},
        )
        if not created:
            if item.quantity + quantity > product.stock_quantity:
                raise ValidationError({"detail": "Insufficient stock."})
            item.quantity += quantity
            item.save(update_fields=["quantity", "updated_at"])

        return Response(
            CartSerializer(cart).data,
            status=status.HTTP_201_CREATED,
        )


class CartItemDetailView(APIView):
    permission_classes = [permissions.AllowAny]

    @transaction.atomic
    def patch(self, request, pk):
        serializer = UpdateCartItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cart = Cart.objects.select_for_update().get(pk=get_user_cart(request).pk)
        item = get_object_or_404(CartItem, cart=cart, id=pk)
        item.quantity = serializer.validated_data["quantity"]
        if not item.product.in_stock or item.quantity > item.product.stock_quantity:
            raise ValidationError({"detail": "Insufficient stock."})
        item.save(update_fields=["quantity", "updated_at"])
        return Response(CartSerializer(cart).data)

    @transaction.atomic
    def delete(self, request, pk):
        cart = Cart.objects.select_for_update().get(pk=get_user_cart(request).pk)
        CartItem.objects.filter(cart=cart, id=pk).delete()
        return Response(CartSerializer(cart).data)


class ClearCartView(APIView):
    permission_classes = [permissions.AllowAny]

    @transaction.atomic
    def delete(self, request):
        cart = Cart.objects.select_for_update().get(pk=get_user_cart(request).pk)
        cart.items.all().delete()
        return Response(CartSerializer(cart).data)
