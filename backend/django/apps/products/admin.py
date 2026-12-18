from django.contrib import admin
from .models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "stock_quantity", "in_stock", "price", "is_featured")
    search_fields = ("name",)
