

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('circuits_profiling', '0007_rename_registration_date_corporatecircuit_activation_date_and_more'),
    ]

    operations = [
        migrations.RenameField(
            model_name='corporatecircuit',
            old_name='powermeter',
            new_name='powermeter_tx',
        ),
        migrations.RenameField(
            model_name='transportcircuit',
            old_name='powermeter',
            new_name='powermeter_tx',
        ),
        migrations.AddField(
            model_name='corporatecircuit',
            name='powermeter_rx',
            field=models.CharField(blank=True, help_text='e.g., -21dBm', max_length=50, null=True),
        ),
        migrations.AddField(
            model_name='transportcircuit',
            name='powermeter_rx',
            field=models.CharField(blank=True, help_text='e.g., -21dBm', max_length=50, null=True),
        ),
    ]
