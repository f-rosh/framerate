from django.db import migrations, models


def copy_circle_to_circles(apps, schema_editor):
    """Every review that was tagged to one circle keeps that tag in the new many-to-many field."""
    Review = apps.get_model('reviews', 'Review')
    for review in Review.objects.exclude(circle__isnull=True):
        review.circles.add(review.circle_id)


def copy_back(apps, schema_editor):
    Review = apps.get_model('reviews', 'Review')
    for review in Review.objects.all():
        first = review.circles.first()
        if first:
            review.circle_id = first.pk
            review.save(update_fields=['circle'])


class Migration(migrations.Migration):

    dependencies = [
        ('circles', '0004_theme_topic_type'),
        ('reviews', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='review',
            name='circles',
            field=models.ManyToManyField(blank=True, to='circles.circle'),
        ),
        migrations.RunPython(copy_circle_to_circles, copy_back),
        migrations.RemoveField(model_name='review', name='circle'),
    ]
