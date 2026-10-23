

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('circuits_profiling', '0006_migrate_old_circuits'),
    ]

    operations = [
        migrations.RenameField(
            model_name='corporatecircuit',
            old_name='registration_date',
            new_name='activation_date',
        ),
        migrations.RenameField(
            model_name='transportcircuit',
            old_name='registration_date',
            new_name='activation_date',
        ),
        migrations.RemoveField(
            model_name='corporatecircuit',
            name='circuit_length',
        ),
        migrations.RemoveField(
            model_name='transportcircuit',
            name='circuit_length',
        ),
        migrations.AddField(
            model_name='corporatecircuit',
            name='powermeter',
            field=models.CharField(blank=True, help_text='e.g., 20dBm', max_length=50, null=True),
        ),
        migrations.AddField(
            model_name='transportcircuit',
            name='powermeter',
            field=models.CharField(blank=True, help_text='e.g., 20dBm', max_length=50, null=True),
        ),
    ]
