import uuid
from django.db import migrations, models
class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(name='Control', fields=[('id',models.BigAutoField(primary_key=True,serialize=False)),('enabled',models.BooleanField(default=False)),('installation',models.UUIDField(null=True))]),
        migrations.CreateModel(name='Binding', fields=[('id',models.BigAutoField(primary_key=True,serialize=False)),('kind',models.CharField(max_length=32)),('local_id',models.PositiveBigIntegerField()),('remote_id',models.PositiveBigIntegerField(null=True)),('initialized',models.BooleanField(default=False)),('base_local',models.JSONField(null=True)),('base_remote',models.JSONField(null=True)),('pending',models.JSONField(null=True)),('pending_blob',models.BinaryField(null=True)),('error',models.CharField(max_length=250,blank=True,default=''))],options={'constraints':[models.UniqueConstraint(fields=('kind','local_id'),name='r25cat_local_unique'),models.UniqueConstraint(fields=('kind','remote_id'),name='r25cat_remote_unique')]}),
        migrations.CreateModel(name='Receipt', fields=[('id',models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False,serialize=False)),('device',models.UUIDField()),('digest',models.CharField(max_length=64)),('result',models.JSONField()),('created',models.DateTimeField(auto_now_add=True))]),
    ]
