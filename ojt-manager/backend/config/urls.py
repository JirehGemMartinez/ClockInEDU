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
from django.views.generic import TemplateView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/', include('app.urls')),

    # Frontend HTML templates
    path('', TemplateView.as_view(template_name='login.html'), name='home'),
    path('login/', TemplateView.as_view(template_name='login.html'), name='login'),
    path('student/dashboard/', TemplateView.as_view(template_name='student_dashboard.html'), name='student_dashboard'),
    path('mentor/dashboard/', TemplateView.as_view(template_name='mentor_dashboard.html'), name='mentor_dashboard'),
    path('adviser/dashboard/', TemplateView.as_view(template_name='adviser_dashboard.html'), name='adviser_dashboard'),
    path('admin-panel/dashboard/', TemplateView.as_view(template_name='admin_dashboard.html'), name='admin_dashboard'),
]
