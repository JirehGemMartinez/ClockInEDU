from django.urls import path
from . import views

urlpatterns = [
    # /login
    path('login/', views.login_view, name='login'),
    # /logout
    path('logout/', views.logout_view, name='logout'),
    # /register
    path('register/', views.register, name='register'),

    # /student/dashboard
    path('student/dashboard/', views.student_dashboard, name='student_dashboard'),
    # /student/logs
    path('student/logs/', views.student_logs, name='student_logs'),
    # /student/reports
    path('student/reports/', views.student_reports, name='student_reports'),

    # /advisor/dashboard
    path('advisor/dashboard/', views.advisor_dashboard, name='advisor_dashboard'),
    # /advisor/logs
    path('advisor/logs/', views.advisor_logs, name='advisor_logs'),
    # /advisor/milestones
    path('advisor/milestones/', views.advisor_milestones, name='advisor_milestones'),
]