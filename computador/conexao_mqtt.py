import sqlite3
import json
import os
import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

# Caminho absoluto garantindo que aponte para computador/db_estacao.db
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "db_estacao.db")

ID_ESTACAO_PADRAO = 1
BROKER_MQTT = "broker.hivemq.com"
PORTA_MQTT = 1883
TOPICO_LEITURA = "unip/estacao_meteorologica/dados"


def dados_validos(temp, umid, press):
    """Filtro de lógica matemática (CT03): rejeita leituras fisicamente absurdas."""
    if temp is not None and not (-20.0 <= temp <= 60.0):
        return False
    if umid is not None and not (0.0 <= umid <= 100.0):
        return False
    if press is not None and not (850.0 <= press <= 1100.0):
        return False
    return True


def on_connect(client, userdata, flags, reason_code, properties=None):
    if hasattr(reason_code, "is_failure") and reason_code.is_failure:
        print(f"[MQTT] Falha na conexão: {reason_code}")
    elif reason_code == 0 or (hasattr(reason_code, "value") and reason_code.value == 0):
        print("[MQTT] Conectado com sucesso ao Broker HiveMQ!")
        client.subscribe(TOPICO_LEITURA)
        print(f"[MQTT] Inscrito no tópico: {TOPICO_LEITURA}")
    else:
        print(f"[MQTT] Falha na conexão: código {reason_code}")


def on_message(client, userdata, msg):
    try:
        dados_json = msg.payload.decode("utf-8")
        payload = json.loads(dados_json)

        dht_temp = payload.get("dht22", {}).get("temperatura_c")
        dht_umid = payload.get("dht22", {}).get("umidade_pct")
        bmp_press = payload.get("bmp180", {}).get("pressao_hpa")
        ldr_lum = payload.get("ldr", {}).get("luminosidade_raw")
        mq_gas = payload.get("mq", {}).get("gas_raw")

        # Validação de inconsistências / outliers (CT03)
        if not dados_validos(dht_temp, dht_umid, bmp_press):
            print(f"[MQTT] ⚠️ Leitura descartada (fora da faixa física): T={dht_temp}, U={dht_umid}, P={bmp_press}")
            return

        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys = ON;")

        query = """
        INSERT INTO leitura (
            id_estacao, temperatura, umidade, pressao, 
            qualidade_ar, luminosidade
        ) VALUES (?, ?, ?, ?, ?, ?)
        """
        cursor.execute(query, (
            ID_ESTACAO_PADRAO, dht_temp, dht_umid, bmp_press, mq_gas, ldr_lum
        ))

        conn.commit()
        conn.close()
        print(f"[MQTT] ✅ Leitura gravada: T={dht_temp}°C | U={dht_umid}% | P={bmp_press}hPa")

    except json.JSONDecodeError:
        print("[MQTT] Erro: Payload corrompido ou JSON inválido.")
    except Exception as e:
        print(f"[MQTT] Erro no fluxo de dados: {e}")


def iniciar_mqtt():
    """Inicia o cliente MQTT em thread não-bloqueante para rodar junto com o Flask."""
    mqttc = mqtt.Client(CallbackAPIVersion.VERSION2)
    mqttc.on_connect = on_connect
    mqttc.on_message = on_message

    print("[MQTT] Iniciando ouvinte em segundo plano...")
    mqttc.connect_async(BROKER_MQTT, PORTA_MQTT, 60)
    mqttc.loop_start()
    return mqttc


if __name__ == "__main__":
    # Permite ainda testar o script isoladamente no terminal, se desejar
    cliente = iniciar_mqtt()
    try:
        while True:
            pass
    except KeyboardInterrupt:
        cliente.loop_stop()