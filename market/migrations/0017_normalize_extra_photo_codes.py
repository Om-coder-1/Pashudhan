from django.db import migrations


def normalize(apps, schema_editor):
    # These angles were explicitly designated optional by the previous workflow.
    # Unassigned legacy photos are intentionally untouched.
    apps.get_model("market", "ListingImage").objects.filter(angle__in=["EXTRA1", "EXTRA2"]).update(angle="EXTRA")


class Migration(migrations.Migration):
    dependencies = [("market", "0016_listingdraft_one_new_category_draft_and_more")]
    operations = [migrations.RunPython(normalize, migrations.RunPython.noop)]
