from datetime import date, time

from django.db import migrations


TEAMS = [
    ("Technical Head", 10),
    ("Technical Team", 20),
    ("After-Sales", 30),
    ("Project Based Team", 40),
    ("TSR Team", 50),
]

MEMBERS = [
    ("DJAY", "Technical Head", 10),
    ("JOHN", "Technical Team", 10),
    ("HEROD", "Technical Team", 20),
    ("CARL", "Technical Team", 30),
    ("JONES", "Technical Team", 40),
    ("JOSEF", "Technical Team", 50),
    ("DENVER", "After-Sales", 10),
    ("TIRSO", "Project Based Team", 10),
    ("KYLE", "TSR Team", 10),
    ("RONALD", "TSR Team", 20),
]

SHIFTS = [
    ("07-16", "7am-4pm", "work", time(7), time(16), "#ffd7b2", "#a24700", 10),
    ("08-17", "8am-5pm", "work", time(8), time(17), "#4b5563", "#ffffff", 20),
    ("09-18", "9am-6pm", "work", time(9), time(18), "#c7eaf3", "#286070", 30),
    ("10-19", "10am-7pm", "work", time(10), time(19), "#f0d1df", "#a43162", 40),
    ("13-22", "1pm-10pm", "work", time(13), time(22), "#65378f", "#ffffff", 50),
    ("22-07", "10pm-7am", "work", time(22), time(7), "#2751a3", "#ffffff", 60),
    ("RDOT", "RDOT", "work", None, None, "#c986a7", "#ffffff", 70),
    ("REMOTE", "REMOTE", "remote", None, None, "#f2b84b", "#4a3100", 80),
    ("REST", "REST DAY", "rest", None, None, "#008c48", "#ffffff", 90),
    ("UL", "UL", "leave", None, None, "#6aaed6", "#ffffff", 100),
    ("VL-SL", "VL/SL", "leave", None, None, "#fff200", "#3f3a00", 110),
    ("SL", "SL", "leave", None, None, "#ffe69a", "#5d4700", 120),
    ("ABSENT", "ABSENT", "absent", None, None, "#e11d2e", "#ffffff", 130),
]

OCTOBER_SCHEDULE = {
    "DJAY": ["08-17", "08-17", "REST", "REST", "08-17", "08-17", "08-17", "08-17", "08-17", "REST"],
    "JOHN": ["08-17", "REST", "REST", "08-17", "08-17", "08-17", "08-17", "08-17", "REST", "REST"],
    "HEROD": ["07-16", "07-16", "07-16", "REST", "REST", "07-16", "07-16", "07-16", "07-16", "07-16"],
    "CARL": ["22-07", "22-07", "22-07", "22-07", "22-07", "REST", "REST", "22-07", "22-07", "22-07"],
    "JONES": ["REST", "REST", "13-22", "13-22", "13-22", "13-22", "13-22", "REST", "REST", "13-22"],
    "JOSEF": ["13-22", "13-22", "13-22", "REST", "REST", "13-22", "13-22", "13-22", "13-22", "13-22"],
    "DENVER": ["REST", "09-18", "09-18", "09-18", "09-18", "09-18", "REST", "REST", "09-18", "09-18"],
    "TIRSO": ["08-17", "08-17", "REST", "REST", "08-17", "13-22", "13-22", "13-22", "13-22", "REST"],
    "KYLE": ["08-17", "08-17", "08-17", "REST", "REST", "08-17", "08-17", "08-17", "08-17", "08-17"],
    "RONALD": ["SL", "SL", "SL", "SL", "SL", "SL", "SL", "SL", "SL", "SL"],
}


def seed_schedule(apps, schema_editor):
    Team = apps.get_model("technical_schedule", "Team")
    StaffMember = apps.get_model("technical_schedule", "StaffMember")
    ShiftType = apps.get_model("technical_schedule", "ShiftType")
    ShiftAssignment = apps.get_model("technical_schedule", "ShiftAssignment")

    teams = {}
    for name, order in TEAMS:
        teams[name], _ = Team.objects.get_or_create(
            name=name,
            defaults={"display_order": order},
        )

    members = {}
    for name, team_name, order in MEMBERS:
        members[name], _ = StaffMember.objects.get_or_create(
            name=name,
            team=teams[team_name],
            defaults={"display_order": order},
        )

    shifts = {}
    for code, label, category, start, end, background, text, order in SHIFTS:
        shifts[code], _ = ShiftType.objects.get_or_create(
            code=code,
            defaults={
                "label": label,
                "category": category,
                "start_time": start,
                "end_time": end,
                "background_color": background,
                "text_color": text,
                "display_order": order,
            },
        )

    for member_name, shift_codes in OCTOBER_SCHEDULE.items():
        for day_number, shift_code in enumerate(shift_codes, start=1):
            ShiftAssignment.objects.get_or_create(
                staff_member=members[member_name],
                date=date(2026, 10, day_number),
                defaults={"shift_type": shifts[shift_code]},
            )


def unseed_schedule(apps, schema_editor):
    ShiftAssignment = apps.get_model("technical_schedule", "ShiftAssignment")
    StaffMember = apps.get_model("technical_schedule", "StaffMember")
    ShiftType = apps.get_model("technical_schedule", "ShiftType")
    Team = apps.get_model("technical_schedule", "Team")

    ShiftAssignment.objects.filter(date__range=(date(2026, 10, 1), date(2026, 10, 10))).delete()
    StaffMember.objects.filter(name__in=[item[0] for item in MEMBERS]).delete()
    ShiftType.objects.filter(code__in=[item[0] for item in SHIFTS]).delete()
    Team.objects.filter(name__in=[item[0] for item in TEAMS]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("technical_schedule", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_schedule, unseed_schedule),
    ]
