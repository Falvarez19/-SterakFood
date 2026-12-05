from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('desktop6c', '0002_terminales_6f12'),
                    migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name='OwnerOfflineIdentity', fields=[
            ('id', models.BigAutoField(primary_key=True, serialize=False)),
            ('installation', models.UUIDField()),
            ('device', models.UUIDField()),
            ('remote_owner_id', models.CharField(max_length=100)),
            ('username', models.CharField(max_length=150)),
            ('verifier', models.CharField(max_length=255, blank=True, default='', editable=False)),
            ('verified_at', models.DateTimeField(null=True, blank=True)),
            ('local_user', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,
                to=settings.AUTH_USER_MODEL)),
        ]),
    ]
