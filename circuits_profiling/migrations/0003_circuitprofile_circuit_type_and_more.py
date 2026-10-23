

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('circuits_profiling', '0002_circuitprofile_local'),
    ]

    operations = [
        migrations.AddField(
            model_name='circuitprofile',
            name='circuit_type',
            field=models.CharField(choices=[('corporate', 'Corporate Circuit'), ('transport', 'Transport Circuit')], default='corporate', max_length=20),
        ),
        migrations.AlterField(
            model_name='circuitprofile',
            name='local',
            field=models.CharField(blank=True, choices=[('PADECO', 'PADECO'), ('LUDECO', 'LUDECO'), ('WeaveTech', 'WeaveTech'), ('L & S', 'L & S'), ('Terraserv Inc', 'Terraserv Inc'), ('SBC', 'SBC')], max_length=100, null=True),
        ),
    ]
