from django.contrib import admin
from .models import Question, Topic

class TopicAdmin(admin.ModelAdmin):
    list_display = ('name', 'parent')
    list_filter = ('parent',)

class QuestionAdmin(admin.ModelAdmin):
    list_display = ('text', 'topic', 'correct_answer')
    list_filter = ('topic',)
    search_fields = ('text', 'explanation')

admin.site.register(Topic, TopicAdmin)
admin.site.register(Question, QuestionAdmin)