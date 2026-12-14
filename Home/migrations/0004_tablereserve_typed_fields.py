import datetime

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def convert(apps, schema_editor):
    """Copy the old free-text fields into typed ones; rows that can't be parsed are dropped."""
    TableReserve = apps.get_model('Home', 'TableReserve')
    User = apps.get_model('auth', 'User')
    for row in TableReserve.objects.all():
        try:
            row.date_new = datetime.date.fromisoformat(row.date)
            row.time_new = datetime.time.fromisoformat(row.time)
            row.member_new = int(row.member)
        except (TypeError, ValueError):
            row.delete()
            continue
        row.user = User.objects.filter(username=row.username).first()
        row.save()


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('Home', '0003_contact'),
    ]

    operations = [
        migrations.AddField(
            model_name='tablereserve',
            name='user',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(model_name='tablereserve', name='date_new', field=models.DateField(null=True)),
        migrations.AddField(model_name='tablereserve', name='time_new', field=models.TimeField(null=True)),
        migrations.AddField(model_name='tablereserve', name='member_new', field=models.PositiveSmallIntegerField(null=True)),
        migrations.RunPython(convert, migrations.RunPython.noop),
        migrations.RemoveField(model_name='tablereserve', name='username'),
        migrations.RemoveField(model_name='tablereserve', name='date'),
        migrations.RemoveField(model_name='tablereserve', name='time'),
        migrations.RemoveField(model_name='tablereserve', name='member'),
        migrations.RenameField(model_name='tablereserve', old_name='date_new', new_name='date'),
        migrations.RenameField(model_name='tablereserve', old_name='time_new', new_name='time'),
        migrations.RenameField(model_name='tablereserve', old_name='member_new', new_name='member'),
        migrations.AlterField(model_name='tablereserve', name='date', field=models.DateField()),
        migrations.AlterField(model_name='tablereserve', name='time', field=models.TimeField()),
        migrations.AlterField(model_name='tablereserve', name='member', field=models.PositiveSmallIntegerField(verbose_name='party size')),
        migrations.AddField(
            model_name='tablereserve',
            name='created_at',
            field=models.DateTimeField(auto_now_add=True, null=True),
        ),
        migrations.AlterModelOptions(name='tablereserve', options={'ordering': ['-date', '-time']}),
    ]
