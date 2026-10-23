

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('circuits_profiling', '0015_alter_circuitticket_downtime_end_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='corporatecircuit',
            name='remarks',
            field=models.TextField(blank=True, help_text='Additional notes or remarks about this circuit.', null=True),
        ),
        migrations.AddField(
            model_name='transportcircuit',
            name='remarks',
            field=models.TextField(blank=True, help_text='Additional notes or remarks about this circuit.', null=True),
        ),
    ]
