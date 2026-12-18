from django.db import migrations

# Initial cost of a 1-month Premium for the profit report (the sale price stays premium_1m_price).
# An ordinary editable row afterwards; an existing row is never overwritten.


def seed(apps, schema_editor):
    Setting = apps.get_model("dashboard", "SystemSetting")
    Setting.objects.get_or_create(key="premium_1m_cost", defaults={"value": "36000"})


class Migration(migrations.Migration):
    dependencies = [("dashboard", "0003_seed_settings")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
