from django.db import models

class StoredMedia(models.Model):
    """Fotos de productos: los datos binarios se mantienen en PostgreSQL."""
    name = models.CharField(max_length=500, primary_key=True)
    payload = models.BinaryField(editable=False)
    content_type = models.CharField(max_length=70, default='image/jpeg')
    size_bytes = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Imagen persistente del catálogo'
        verbose_name_plural = 'Imágenes persistentes del catálogo'
