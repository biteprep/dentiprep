from django.db import models
from django.conf import settings

class Topic(models.Model):
    name = models.CharField(max_length=100)
    # Recursive parent (allows Topic > Subtopic > Subtopic)
    parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='children')
    
    class Meta:
        verbose_name_plural = "Topics"

    def __str__(self):
        # Displays the full path: "Anatomy > Head > Skull"
        full_path = [self.name]
        k = self.parent
        while k is not None:
            full_path.append(k.name)
            k = k.parent
        return ' > '.join(full_path[::-1])

class Question(models.Model):
    # SET_NULL means if you delete a Topic, the question stays but becomes "Uncategorized"
    # related_name='questions' is vital for the dashboard counts to work
    topic = models.ForeignKey(Topic, on_delete=models.SET_NULL, null=True, blank=True, related_name='questions')
    
    ANSWER_CHOICES = [('A', 'Option A'), ('B', 'Option B'), ('C', 'Option C'), ('D', 'Option D')]

    text = models.TextField(verbose_name="Question Text")
    option_a = models.CharField(max_length=200, verbose_name="Option A")
    option_b = models.CharField(max_length=200, verbose_name="Option B")
    option_c = models.CharField(max_length=200, verbose_name="Option C")
    option_d = models.CharField(max_length=200, verbose_name="Option D")
    correct_answer = models.CharField(max_length=1, choices=ANSWER_CHOICES)
    explanation = models.TextField(blank=True, verbose_name="Explanation")

    def __str__(self):
        return self.text

class UserAttempt(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    # CASCADE here is CRITICAL. It means if you delete a Question, 
    # the history of that question is also deleted automatically.
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='attempts')
    selected_option = models.CharField(max_length=1)
    is_correct = models.BooleanField()
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user} - {self.question} - {self.is_correct}"