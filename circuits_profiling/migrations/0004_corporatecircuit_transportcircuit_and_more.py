

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('circuits_profiling', '0003_circuitprofile_circuit_type_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='CorporateCircuit',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('company_name', models.CharField(max_length=200)),
                ('circuit_id', models.CharField(max_length=100, unique=True)),
                ('local', models.CharField(blank=True, choices=[('PADECO', 'PADECO'), ('LUDECO', 'LUDECO'), ('WeaveTech', 'WeaveTech'), ('L & S', 'L & S'), ('Terraserv Inc', 'Terraserv Inc'), ('SBC', 'SBC')], max_length=100, null=True)),
                ('registration_date', models.DateField()),
                ('attachment', models.FileField(blank=True, null=True, upload_to='circuit_attachments/')),
                ('location_link', models.URLField(blank=True, help_text='Paste Google Maps link here', max_length=500, null=True)),
                ('circuit_length', models.CharField(blank=True, help_text='e.g., 10 km, 500 m', max_length=50, null=True)),
            ],
            options={
                'verbose_name': 'Corporate Circuit',
                'verbose_name_plural': 'Corporate Circuits',
            },
        ),
        migrations.CreateModel(
            name='TransportCircuit',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('company_name', models.CharField(max_length=200)),
                ('circuit_id', models.CharField(max_length=100, unique=True)),
                ('local', models.CharField(blank=True, choices=[('PADECO', 'PADECO'), ('LUDECO', 'LUDECO'), ('WeaveTech', 'WeaveTech'), ('L & S', 'L & S'), ('Terraserv Inc', 'Terraserv Inc'), ('SBC', 'SBC')], max_length=100, null=True)),
                ('registration_date', models.DateField()),
                ('attachment', models.FileField(blank=True, null=True, upload_to='circuit_attachments/')),
                ('location_link', models.URLField(blank=True, help_text='Paste Google Maps link here', max_length=500, null=True)),
                ('circuit_length', models.CharField(blank=True, help_text='e.g., 10 km, 500 m', max_length=50, null=True)),
            ],
            options={
                'verbose_name': 'Transport Circuit',
                'verbose_name_plural': 'Transport Circuits',
            },
        ),
        migrations.DeleteModel(
            name='CircuitProfile',
        ),
    ]
