import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("uretim", "0087_onaylamadan_kaydet")]

    operations = [
        migrations.AddField(
            model_name="musteriistegi",
            name="siparis",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+",
                                    to="uretim.siparis", verbose_name="çevrildiği sipariş"),
        ),
    ]
