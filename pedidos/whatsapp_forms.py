import phonenumbers
from django import forms
from .comprobantes_digitales import ErrorComprobante, numero_whatsapp

NUMEROS = {'principal': 'Destinatario principal', 'administracion': 'Número de administración',
           'caja': 'Número de caja', 'emergencia': 'Número de emergencia'}
FORMATOS = {'texto': 'Texto de WhatsApp', 'pdf': 'PDF', 'png': 'PNG'}


class WhatsAppForm(forms.Form):
    contacto_carta = forms.ChoiceField(
        label='Botón de contacto en la carta',
        choices=(('desactivado', 'Desactivado'), ('whatsapp', 'WhatsApp'), ('llamada', 'Llamada directa')),
        required=False,
    )
    telefono_negocio = forms.CharField(
        label='Número público del negocio', max_length=32, required=False,
        widget=forms.TextInput(attrs={'type': 'tel', 'autocomplete': 'off', 'placeholder': '+54 9 11 2345 6789'}),
        help_text='Se usa en ambas cartas. Para un celular argentino, ingresá +54 9 seguido del código de área y el número.',
    )
    region = forms.CharField(label='País predeterminado (código de dos letras)', max_length=2, initial='AR')
    principal = forms.CharField(label=NUMEROS['principal'], max_length=32, required=False)
    administracion = forms.CharField(label=NUMEROS['administracion'], max_length=32, required=False)
    caja = forms.CharField(label=NUMEROS['caja'], max_length=32, required=False)
    emergencia = forms.CharField(label=NUMEROS['emergencia'], max_length=32, required=False)
    frecuentes = forms.CharField(label='Destinatarios frecuentes', max_length=3000, required=False,
                                  widget=forms.Textarea(attrs={'rows':4, 'placeholder':'Nombre | +54 ...'}),
                                  help_text='Escribí un destinatario por renglón. Separá el nombre del número con una barra vertical (|).')
    bienvenida = forms.CharField(label='Mensaje inicial', max_length=180, required=False)
    agradecimiento = forms.CharField(label='Agradecimiento', max_length=180, initial='¡Gracias por tu visita!', required=False)
    formato = forms.ChoiceField(label='Formato predeterminado', choices=FORMATOS.items())
    escudo = forms.ChoiceField(label='Logo del comprobante', choices=(('principal','Logo principal'),('claro','Logo alternativo')))

    def clean_region(self):
        region = self.cleaned_data['region'].upper()
        if region not in phonenumbers.SUPPORTED_REGIONS:
            raise forms.ValidationError('Ingresá un país válido, por ejemplo AR, UY o BR.')
        return region

    def clean(self):
        valores = super().clean()
        region = valores.get('region')
        if not region:
            return valores
        for campo in (*NUMEROS, 'telefono_negocio'):
            if valores.get(campo):
                try:
                    valores[campo] = '+' + numero_whatsapp(valores[campo], region)
                except ErrorComprobante as exc:
                    self.add_error(campo, str(exc))
        frecuentes = []
        try:
            for linea in (valores.get('frecuentes') or '').splitlines():
                if linea.strip():
                    nombre, separador, numero = linea.partition('|')
                    if not separador or not nombre.strip() or len(nombre.strip()) > 65 or len(frecuentes) >= 30:
                        raise ErrorComprobante('Ingresá hasta 30 destinatarios con el formato Nombre | +54 ...')
                    frecuentes.append({'nombre': nombre.strip(), 'numero': '+' + numero_whatsapp(numero, region)})
        except ErrorComprobante as exc:
            self.add_error('frecuentes', str(exc))
        else:
            valores['frecuentes'] = frecuentes
        return valores
