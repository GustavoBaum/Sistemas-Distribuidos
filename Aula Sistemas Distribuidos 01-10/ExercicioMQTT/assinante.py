import paho.mqtt.client as mqtt
import json

BROKER = "broker.hivemq.com"
PORT = 1883
TOPIC = "/SMART_CPS"

# Callback quando conectar ao broker
def on_connect(client, userdata, flags, reason_code, properties=None):
    if reason_code == 0:
        print("Conectado com sucesso ao broker MQTT!")
        client.subscribe(TOPIC, qos=2)
        print(f"Inscrito no tópico: {TOPIC}")
        print("Aguardando mensagens do publicador...")
    else:
        print(f"Erro na conexão. Código: {reason_code}")

# Callback quando uma mensagem for recebida
def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())
        print("\nMensagem recebida:")
        print(f"Temperatura: {payload.get('Temp')} °C")
        print(f"Umidade: {payload.get('Umid')}%")
        print(f"Pressão: {payload.get('Pressao')} hPa")
        print(f"RPM: {payload.get('Rpm')}")
        print("-" * 40)
    except Exception as e:
        print(f"Erro ao processar mensagem: {e}")

# Instancia o cliente
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

client.on_connect = on_connect
client.on_message = on_message

print("Conectando ao broker...")
client.connect(BROKER, PORT, 60)

# Mantém o programa rodando para escutar as mensagens
try:
    client.loop_forever()
except KeyboardInterrupt:
    print("\nExecução encerrada pelo usuário.")