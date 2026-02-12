# Generated migration: remove unused mainapp models

from django.conf import settings
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('mainapp', '0001_initial'),
    ]

    operations = [
        migrations.DeleteModel(name='Answer'),
        migrations.DeleteModel(name='Question'),
        migrations.DeleteModel(name='Test'),
        migrations.DeleteModel(name='Book'),
        migrations.DeleteModel(name='UserProfile'),
    ]
