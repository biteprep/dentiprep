from django.urls import path
from . import views

urlpatterns = [
    # Student / Public
    path('', views.landing_page, name='landing'),
    path('dashboard/', views.dashboard, name='home'),
    path('analytics/', views.analytics_dashboard, name='analytics'), # <-- NEW
    path('quiz/take/', views.take_quiz, name='active_quiz'),
    path('quiz/finish/', views.finish_quiz, name='finish_quiz'),
    
    # Teacher / Management
    path('manage/', views.manage_questions, name='manage_questions'),
    path('manage/add/', views.add_question, name='add_question'),
    path('manage/import/', views.import_questions, name='import_questions'),
    path('manage/edit/<int:question_id>/', views.edit_question, name='edit_question'),
    path('manage/delete/<int:question_id>/', views.delete_question, name='delete_question'),
]