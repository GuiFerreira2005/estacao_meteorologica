import time
import ustruct

class BMP280:
    def __init__(self, i2c, addr=0x76):
        self.i2c = i2c
        self.addr = addr

        # Valida Chip ID (0x58 = BMP280)
        chip_id = self.i2c.readfrom_mem(self.addr, 0xD0, 1)[0]
        if chip_id != 0x58:
            raise RuntimeError("Sensor BMP280 nao encontrado (ID: {})".format(hex(chip_id)))

        # Leitura dos 24 bytes de calibracao de fabrica (0x88 a 0x9F)
        # H = unsigned short (sempre positivo) | h = signed short (pode ser negativo)
        calib = self.i2c.readfrom_mem(self.addr, 0x88, 24)
        (
            self.dig_T1, self.dig_T2, self.dig_T3,
            self.dig_P1, self.dig_P2, self.dig_P3,
            self.dig_P4, self.dig_P5, self.dig_P6,
            self.dig_P7, self.dig_P8, self.dig_P9
        ) = ustruct.unpack("<HhhHhhhhhhhh", calib)

        # Configura modo Normal, oversampling x4 (pressao) e x1 (temperatura), filtro IIR
        self.i2c.writeto_mem(self.addr, 0xF4, b'\x2F')
        self.i2c.writeto_mem(self.addr, 0xF5, b'\x10')
        time.sleep_ms(50)
    
        self._t_fine = 0
        self._temperatura = 0.0
        self._pressao = 0.0

    def _ler_bruto(self):
        # Le 6 bytes seguidos a partir de 0xF7 (Pressao: F7..F9 | Temperatura: FA..FC)
        dados = self.i2c.readfrom_mem(self.addr, 0xF7, 6)
        adc_p = (dados[0] << 12) | (dados[1] << 4) | (dados[2] >> 4)
        adc_t = (dados[3] << 12) | (dados[4] << 4) | (dados[5] >> 4)
        return adc_t, adc_p

    def ler_dados(self):
        adc_t, adc_p = self._ler_bruto()

        # 1. Compensacao de Temperatura (obrigatoria antes da pressao)
        var1 = (adc_t / 16384.0 - self.dig_T1 / 1024.0) * self.dig_T2
        var2 = ((adc_t / 131072.0 - self.dig_T1 / 8192.0) ** 2) * self.dig_T3
        self._t_fine = int(var1 + var2)
        self._temperatura = (var1 + var2) / 5120.0

        # 2. Compensacao de Pressao (Formula oficial Bosch em ponto flutuante)
        var1 = (self._t_fine / 2.0) - 64000.0
        var2 = var1 * var1 * self.dig_P6 / 32768.0
        var2 = var2 + var1 * self.dig_P5 * 2.0
        var2 = (var2 / 4.0) + (self.dig_P4 * 65536.0)
        var1 = (self.dig_P3 * var1 * var1 / 524288.0 + self.dig_P2 * var1) / 524288.0
        var1 = (1.0 + var1 / 32768.0) * self.dig_P1

        if var1 == 0:
            self._pressao = 0.0
        else:
            p = 1048576.0 - adc_p
            p = (p - (var2 / 4096.0)) * 6250.0 / var1
            var1 = self.dig_P9 * p * p / 2147483648.0
            var2 = p * self.dig_P8 / 32768.0
            p = p + (var1 + var2 + self.dig_P7) / 16.0
            # Converte de Pascal (Pa) para hectopascal (hPa)
            self._pressao = round(p / 100.0, 2)

        return self._temperatura, self._pressao

    @property
    def temperatura(self):
        self.ler_dados()
        return self._temperatura

    @property
    def temperature(self):
        return self.temperatura

    @property
    def pressao(self):
        self.ler_dados()
        return self._pressao

    @property
    def pressure(self):
        return self.pressao