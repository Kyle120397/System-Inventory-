

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('circuits_profiling', '0008_rename_powermeter_corporatecircuit_powermeter_tx_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='corporatecircuit',
            name='powermeter_rx',
            field=models.CharField(blank=True, max_length=50, null=True),
        ),
        migrations.AlterField(
            model_name='corporatecircuit',
            name='powermeter_tx',
            field=models.CharField(blank=True, max_length=50, null=True),
        ),
        migrations.AlterField(
            model_name='transportcircuit',
            name='powermeter_rx',
            field=models.CharField(blank=True, max_length=50, null=True),
        ),
        migrations.AlterField(
            model_name='transportcircuit',
            name='powermeter_tx',
            field=models.CharField(blank=True, max_length=50, null=True),
        ),
    ]
