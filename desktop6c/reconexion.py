"""#sf-reconexion-automatica: espera acotada para los sincronizadores Desktop."""


class ReintentoConexion:
    def __init__(self):
        self.fallos = 0

    def intervalo(self, correcto, normal):
        if correcto:
            self.fallos = 0
            return normal
        self.fallos = min(self.fallos + 1, 3)
        return self.fallos * 5
