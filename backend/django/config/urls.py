"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path

from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
)


urlpatterns = [
    # --------------------------------------------------------
    # Django Admin
    # --------------------------------------------------------
    path("admin/", admin.site.urls),

    # --------------------------------------------------------
    # API v1
    # --------------------------------------------------------
    path(
        "api/v1/",
        include("api.v1.urls"),
    ),

    # --------------------------------------------------------
    # OpenAPI schema
    # --------------------------------------------------------
    path(
        "api/schema/",
        SpectacularAPIView.as_view(),
        name="schema",
    ),

    # --------------------------------------------------------
    # Swagger UI
    # --------------------------------------------------------
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(
            url_name="schema",
        ),
        name="swagger-ui",
    ),
]
# Serve browser history routes only in the combined web image.
from django.conf import settings
from django.http import FileResponse
from django.urls import re_path
from django.views.decorators.http import require_safe

_index = settings.BASE_DIR / "web" / "index.html"
if _index.is_file():
    @require_safe
    def frontend(request):
        return FileResponse(_index.open("rb"), content_type="text/html")

    urlpatterns.append(re_path(r"^(?!(?:api|admin|static|media|assets)(?:/|$)).*$", frontend))
