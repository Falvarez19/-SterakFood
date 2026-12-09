from django.db import migrations, models


def numerar_foodtruck(apps, schema_editor):
    Mostrador = apps.get_model('pedidos', 'PuntoVenta')
    Pedido = apps.get_model('pedidos', 'Pedido')
    db = schema_editor.connection.alias
    puesto = Mostrador.objects.using(db).filter(slug='foodtruck').first()
    if puesto is None:
        return
    pedidos = Pedido.objects.using(db).filter(punto_venta=puesto).order_by('pk')
    lote = []
    ultimo = 0
    for ultimo, pedido in enumerate(pedidos.iterator(chunk_size=500), 1):
        pedido.numero_mostrador = ultimo
        lote.append(pedido)
        if len(lote) == 500:
            Pedido.objects.using(db).bulk_update(lote, ['numero_mostrador'])
            lote.clear()
    if lote:
        Pedido.objects.using(db).bulk_update(lote, ['numero_mostrador'])
    Mostrador.objects.using(db).filter(pk=puesto.pk).update(ultimo_numero_pedido=ultimo)


class Migration(migrations.Migration):
    dependencies = [('pedidos', '0033_corte_sincronizado')]

    operations = [
        migrations.AddField('puntoventa', 'ultimo_numero_pedido', models.PositiveBigIntegerField(default=0)),
        migrations.AddField('pedido', 'numero_mostrador', models.PositiveBigIntegerField(blank=True, null=True)),
        migrations.RunPython(numerar_foodtruck, migrations.RunPython.noop),
        migrations.AddConstraint('pedido', models.UniqueConstraint(
            fields=['punto_venta', 'numero_mostrador'], name='pedido_numero_por_mostrador'
        )),
    ]
