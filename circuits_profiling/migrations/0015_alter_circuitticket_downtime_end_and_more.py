

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('circuits_profiling', '0014_circuitticket_circuitticketattachment'),
    ]

    operations = [
        migrations.RunSQL(
            sql=(
                "ALTER TABLE circuits_profiling_circuitticket "
                "ALTER COLUMN downtime_start TYPE timestamp with time zone "
                "USING (CURRENT_DATE + downtime_start), "
                "ALTER COLUMN downtime_end TYPE timestamp with time zone "
                "USING (CURRENT_DATE + downtime_end);"
            ),
            reverse_sql=(
                "ALTER TABLE circuits_profiling_circuitticket "
                "ALTER COLUMN downtime_start TYPE time without time zone "
                "USING downtime_start::time without time zone, "
                "ALTER COLUMN downtime_end TYPE time without time zone "
                "USING downtime_end::time without time zone;"
            ),
            state_operations=[
                migrations.AlterField(
                    model_name='circuitticket',
                    name='downtime_end',
                    field=models.DateTimeField(blank=True, null=True),
                ),
                migrations.AlterField(
                    model_name='circuitticket',
                    name='downtime_start',
                    field=models.DateTimeField(blank=True, null=True),
                ),
            ],
        ),
    ]
