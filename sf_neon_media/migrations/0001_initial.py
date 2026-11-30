from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name='StoredMedia',
            fields=[
                ('name', models.CharField(max_length=500, primary_key=True, serialize=False)),
                ('payload', models.BinaryField(editable=False)),
                ('content_type', models.CharField(default='image/jpeg', max_length=70)),
                ('size_bytes', models.PositiveIntegerField()),
                ('sha256', models.CharField(max_length=64)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name': 'Imagen persistente del catálogo',
                'verbose_name_plural': 'Imágenes persistentes del catálogo',
            },
        ),
    ]
