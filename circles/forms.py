from django import forms
from django.utils.text import slugify
from .models import Circle
from .featured import GENRE_NAMES, GENRES


class CircleCreateForm(forms.ModelForm):
    class Meta:
        model = Circle
        fields = ['name', 'topic_type', 'topic_value', 'description',
                  'icon_url', 'banner_url']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Nolan Fanclub'}),
            'description': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 3,
                'placeholder': 'What is this circle about?',
            }),
            'topic_type': forms.Select(attrs={'class': 'form-select'}),
            'topic_value': forms.TextInput(attrs={
                'class': 'form-control', 'list': 'genre-options', 'autocomplete': 'off',
                'placeholder': 'e.g. Christopher Nolan',
            }),
            'icon_url': forms.URLInput(attrs={
                'class': 'form-control', 'placeholder': 'https://… (square image works best)'}),
            'banner_url': forms.URLInput(attrs={
                'class': 'form-control', 'placeholder': 'https://… (wide image works best)'}),
        }

    def clean_topic_value(self):
        value = ' '.join(self.cleaned_data['topic_value'].split())
        if self.cleaned_data.get('topic_type') == Circle.GENRE:
            # Genre circles must use a real genre so the featured movies work
            key = value.lower()
            if key not in GENRES:
                raise forms.ValidationError('Pick a genre from the list: ' + ', '.join(GENRE_NAMES) + '.')
            value = next((g for g in GENRE_NAMES if GENRES.get(g.lower()) == GENRES[key]), value)
        return value


    def save(self, commit=True):
        circle = super().save(commit=False)
        base = slugify(self.cleaned_data['name']) or 'circle'
        slug = base
        n = 1
        while Circle.objects.filter(slug=slug).exists():
            slug = f"{base}-{n}"
            n += 1
        circle.slug = slug
        if commit:
            circle.save()
        return circle


class CircleEditForm(CircleCreateForm):
    """Founder edits an existing circle. The slug (URL) never changes."""

    def save(self, commit=True):
        circle = super(CircleCreateForm, self).save(commit=False)
        if commit:
            circle.save()
        return circle
