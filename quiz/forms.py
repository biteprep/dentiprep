from django import forms
from .models import Question, Topic

class QuestionForm(forms.ModelForm):
    # Field to create a topic on the fly (e.g. "Anatomy > Head")
    new_topic_path = forms.CharField(
        required=False, 
        label="Or Create New Topic Path",
        widget=forms.TextInput(attrs={
            'class': 'form-control', 
            'placeholder': 'e.g. Anatomy > Head > Skull'
        })
    )

    class Meta:
        model = Question
        fields = ['topic', 'text', 'option_a', 'option_b', 'option_c', 'option_d', 'correct_answer', 'explanation']
        
        widgets = {
            'text': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Enter the clinical scenario...'}),
            'option_a': forms.TextInput(attrs={'class': 'form-control'}),
            'option_b': forms.TextInput(attrs={'class': 'form-control'}),
            'option_c': forms.TextInput(attrs={'class': 'form-control'}),
            'option_d': forms.TextInput(attrs={'class': 'form-control'}),
            'explanation': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Explanation...'}),
            'topic': forms.Select(attrs={'class': 'form-select'}), 
            'correct_answer': forms.Select(attrs={'class': 'form-select'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        topic = cleaned_data.get('topic')
        new_path = cleaned_data.get('new_topic_path')

        # Validation: Ensure at least one method of topic selection is used
        if not topic and not new_path:
            raise forms.ValidationError("Please either select an existing Topic OR type a new Topic Path.")
        return cleaned_data