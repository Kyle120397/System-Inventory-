

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('circuits_profiling', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='circuitprofile',
            name='local',
            field=models.CharField(blank=True, choices=[('PADECO', 'PADECO'), ('LUDECO', 'LUDECO'), ('WeaveTech', 'WeaveTech'), ('L & S', 'L & S'), ('Terraserv Inc', 'Terraserv Inc'), ('SBC', 'SBC')], help_text='Select the local provider', max_length=100, null=True),
        ),
    ]
