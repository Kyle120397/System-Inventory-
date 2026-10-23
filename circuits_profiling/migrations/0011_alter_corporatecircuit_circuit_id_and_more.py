

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('circuits_profiling', '0010_corporatecircuit_bandwidth_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='corporatecircuit',
            name='circuit_id',
            field=models.CharField(max_length=100),
        ),
        migrations.AlterField(
            model_name='transportcircuit',
            name='circuit_id',
            field=models.CharField(max_length=100),
        ),
    ]
