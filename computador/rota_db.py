import sqlite3
import os
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from conexao_mqtt import iniciar_mqtt

app = Flask(__name__)
CORS(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "db_estacao.db")
PASTA_SITE = os.path.abspath(os.path.join(BASE_DIR, "..", "site"))


def inicializar_banco():
    """Garante que as tabelas 3FN e a estação padrão existam (essencial para o Render)."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON;")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS estacao (
            id_estacao INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_estacao TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL
        );
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS leitura (
            id_leitura INTEGER PRIMARY KEY AUTOINCREMENT,
            id_estacao INTEGER NOT NULL,
            data_hora DATETIME DEFAULT CURRENT_TIMESTAMP,
            temperatura REAL,
            umidade REAL,
            pressao REAL,
            qualidade_ar INTEGER,
            luminosidade INTEGER,
            pluviometria REAL,
            FOREIGN KEY (id_estacao) REFERENCES estacao (id_estacao) ON DELETE CASCADE
        );
    """)

    cursor.execute("SELECT COUNT(*) FROM estacao;")
    if cursor.fetchone()[0] == 0:
        cursor.execute("""
            INSERT INTO estacao (nome_estacao, latitude, longitude)
            VALUES (?, ?, ?)
        """, ("Estação Meteorológica Central ESP32", -23.515905, -46.689696))
        print("✅ Estação padrão (3FN) cadastrada no banco!")

    conn.commit()
    conn.close()


def consultar_banco(query, params=(), um_registro=False):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(query, params)
    linhas = cursor.fetchall()
    conn.close()

    if um_registro:
        return dict(linhas[0]) if linhas else {}
    return [dict(linha) for linha in linhas]


# ==========================================
# INICIALIZAÇÃO AUTOMÁTICA (BANCO + MQTT)
# ==========================================
inicializar_banco()

# Evita duplicar a thread MQTT caso rode localmente com debug=True
if os.environ.get("WERKZEUG_RUN_MAIN") == "true" or os.environ.get("RENDER"):
    iniciar_mqtt()
elif __name__ != "__main__":
    # Quando iniciado via Gunicorn no Render
    iniciar_mqtt()


# ==========================================
# ROTAS DO FRONTEND (ENTREGA DE ARQUIVOS)
# ==========================================
@app.route("/")
def index():
    return send_from_directory(PASTA_SITE, "index.html")


@app.route("/<path:filename>")
def serve_static(filename):
    return send_from_directory(PASTA_SITE, filename)


# ==========================================
# ROTAS DA API DE DADOS (BACKEND)
# ==========================================
@app.route("/api/atual", methods=["GET"])
def api_atual():
    sql = """
        SELECT 
            l.temperatura AS temp_dht, 
            l.umidade AS umidade, 
            l.pressao AS pressao, 
            l.qualidade_ar AS gas, 
            l.luminosidade AS luz, 
            e.latitude AS latitude, 
            e.longitude AS longitude, 
            datetime(l.data_hora, '-3 hours') AS timestamp 
        FROM leitura l 
        JOIN estacao e ON l.id_estacao = e.id_estacao 
        ORDER BY l.id_leitura DESC 
        LIMIT 1
    """
    return jsonify(consultar_banco(sql, um_registro=True))


@app.route("/api/historico", methods=["GET"])
def api_historico():
    sql = """
        SELECT 
            l.temperatura AS temp_dht, 
            l.umidade AS umidade, 
            l.pressao AS pressao, 
            l.qualidade_ar AS gas, 
            l.luminosidade AS luz, 
            datetime(l.data_hora, '-3 hours') AS timestamp 
        FROM leitura l 
        ORDER BY l.id_leitura DESC 
        LIMIT 60
    """
    dados = consultar_banco(sql)
    dados.reverse()
    return jsonify(dados)


if __name__ == "__main__":
    porta = int(os.environ.get("PORT", 8000))
    print(f"🚀 Servidor unificado iniciado na porta {porta}")
    app.run(host="0.0.0.0", port=porta, debug=True)