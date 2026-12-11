from django import forms
from .models import Review, Comment


class ReviewForm(forms.ModelForm):
    rating = forms.ChoiceField(
        choices=[(i, f'{i} \u2605') for i in range(1, 6)],
        widget=forms.RadioSelect,
        initial='1',
    )

    class Meta:
        model = Review
        fields = ['rating', 'circles', 'body']
        widgets = {
            'circles': forms.CheckboxSelectMultiple,
            'body': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 6,
                'placeholder': 'Write your review...',
            }),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Only let the user tag circles they've joined. When editing, keep circles the
        # review is already tagged to selectable even if they later left them.
        from circles.models import Circle
        if user and user.is_authenticated:
            qs = Circle.objects.filter(memberships__user=user)
            if self.instance and self.instance.pk:
                qs = qs | Circle.objects.filter(review=self.instance)
            self.fields['circles'].queryset = qs.distinct().order_by('name')
        else:
            self.fields['circles'].queryset = Circle.objects.none()
        self.fields['circles'].required = False


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ['body']
        widgets = {
            'body': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Write a comment...',
            }),
        }
