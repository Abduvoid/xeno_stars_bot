from django.db import migrations

# One-time initial values from the product spec. After this migration they are ordinary editable rows;
# code never falls back to them. Existing rows are never overwritten. The 1-month Premium price is deliberately absent.
SEED = {
    "stars_unit_price": 190, "stars_min_qty": 50, "stars_max_qty": 10_000,
    "min_deposit": 10_000, "max_deposit": 50_000_000,
    "premium_3m_price": 154_875, "premium_6m_price": 215_000, "premium_12m_price": 375_000,
}


def seed(apps, schema_editor):
    Setting = apps.get_model("dashboard", "SystemSetting")
    for k, v in SEED.items():
        Setting.objects.get_or_create(key=k, defaults={"value": str(v)})


class Migration(migrations.Migration):
    dependencies = [("dashboard", "0002_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
