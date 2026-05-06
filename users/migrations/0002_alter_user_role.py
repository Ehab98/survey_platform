from django.db import migrations, models


def migrate_roles_forward(apps, schema_editor):
    User = apps.get_model('users', 'User')
    User.objects.filter(role='creator').update(role='analyst')
    User.objects.filter(role='respondent').update(role='viewer')


def migrate_roles_backward(apps, schema_editor):
    User = apps.get_model('users', 'User')
    User.objects.filter(role='analyst').update(role='creator')
    User.objects.filter(role='viewer').update(role='respondent')


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(migrate_roles_forward, migrate_roles_backward),
        migrations.AlterField(
            model_name='user',
            name='role',
            field=models.CharField(
                choices=[('admin', 'Admin'), ('analyst', 'Analyst'), ('viewer', 'Viewer')],
                default='viewer',
                max_length=20,
            ),
        ),
    ]
