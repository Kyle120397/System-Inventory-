

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('circuits_profiling', '0009_alter_corporatecircuit_powermeter_rx_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='corporatecircuit',
            name='bandwidth',
            field=models.CharField(blank=True, max_length=100, null=True),
        ),
        migrations.AddField(
            model_name='transportcircuit',
            name='bandwidth',
            field=models.CharField(blank=True, max_length=100, null=True),
        ),
    ]
