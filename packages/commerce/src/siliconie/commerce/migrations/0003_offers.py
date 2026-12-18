"""Carts and order lines hold any offer (its type and id), not only inventory variants; a line may be fulfilled as
a subscription."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("siliconie_commerce", "0002_refund_online"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="cartline", name="commerce_cart_once"),
        migrations.RenameField(model_name="cartline", old_name="variant_id", new_name="offer_id"),
        migrations.AddField(model_name="cartline", name="offer_type",
                            field=models.CharField(default="inventory.variant", max_length=80)),
        migrations.AddConstraint(model_name="cartline", constraint=models.UniqueConstraint(
            fields=["person", "offer_type", "offer_id"], name="commerce_cart_once")),
        migrations.RenameField(model_name="orderline", old_name="variant_id", new_name="offer_id"),
        migrations.AddField(model_name="orderline", name="offer_type",
                            field=models.CharField(default="inventory.variant", max_length=80)),
        migrations.AlterField(model_name="orderline", name="fulfilment", field=models.CharField(max_length=16)),
    ]
