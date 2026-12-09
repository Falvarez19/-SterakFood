from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('pedidos', '0038_checkout_online')]

    operations = [
        migrations.AddField(
            model_name='cortehistorialventas',
            name='mostrador',
            field=models.SlugField(blank=True, db_default='', default='', max_length=50),
        ),
    ]
