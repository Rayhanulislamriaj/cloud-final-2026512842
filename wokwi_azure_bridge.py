import os
import json
from pathlib import Path
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from azure.iot.device import IoTHubDeviceClient, Message

DEVICE_ID = "s15-2026512842"
SCENARIO = "S15"

MQTT_SERVER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_TOPIC = "s15/2026512842/telemetry"


def load_environment():
    env_file = Path.home() / ".azure-iot-dashboard.env"

    if not env_file.exists():
        raise FileNotFoundError("Azure configuration file not found.")

    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        os.environ[key.strip()] = value.strip().strip("'\"")


def calculate_discomfort_index(temperature, humidity):
    result = (
        0.81 * temperature
        + 0.01 * humidity * (0.99 * temperature - 14.3)
        + 46.3
    )
    return round(result, 2)


def get_status(index):
    if index < 70:
        return "PLEASANT"
    if index < 75:
        return "MILD"
    if index < 80:
        return "STUFFY"
    return "UNBEARABLE"


def main():
    load_environment()

    connection_string = os.getenv(
        "IOTHUB_DEVICE_CONNECTION_STRING", ""
    ).strip()

    if not connection_string:
        raise RuntimeError("Azure device connection string not found.")

    azure_client = IoTHubDeviceClient.create_from_connection_string(
        connection_string
    )

    print("Connecting to Azure IoT Hub...")
    azure_client.connect()
    print("AZURE IOT HUB CONNECTED!")

    def on_connect(client, userdata, flags, rc):
        if rc == 0:
            print("MQTT CONNECTED!")
            client.subscribe(MQTT_TOPIC)
            print("Subscribed to:", MQTT_TOPIC)
        else:
            print("MQTT connection failed. Code:", rc)

    def on_message(client, userdata, msg):
        try:
            data = json.loads(msg.payload.decode("utf-8"))

            if data.get("deviceId") != DEVICE_ID:
                print("Ignored message from another device.")
                return

            temperature = float(data["temperature"])
            humidity = float(data["humidity"])

            if not 0 <= temperature <= 50:
                print("Rejected invalid temperature.")
                return

            if not 0 <= humidity <= 100:
                print("Rejected invalid humidity.")
                return

            index = calculate_discomfort_index(temperature, humidity)

            telemetry = {
                "deviceId": DEVICE_ID,
                "scenario": SCENARIO,
                "temperature": temperature,
                "humidity": humidity,
                "discomfortIndex": index,
                "status": get_status(index),
                "timestamp": datetime.now(timezone.utc).isoformat()
            }

            message = Message(json.dumps(telemetry))
            message.content_type = "application/json"
            message.content_encoding = "utf-8"

            azure_client.send_message(message)

            print("AZURE TELEMETRY SENT:")
            print(json.dumps(telemetry))

        except Exception as error:
            print("MESSAGE PROCESSING ERROR:", str(error))

    mqtt_client = mqtt.Client(client_id="S15-MacBook-Azure-Bridge")
    mqtt_client.on_connect = on_connect
    mqtt_client.on_message = on_message

    try:
        print("Connecting to MQTT broker...")
        mqtt_client.connect(MQTT_SERVER, MQTT_PORT, 60)
        print("S15 MQTT TO AZURE BRIDGE RUNNING.")
        print("Press Ctrl+C to stop.")
        mqtt_client.loop_forever()

    except KeyboardInterrupt:
        print("\nBridge stopped by user.")

    finally:
        mqtt_client.disconnect()
        azure_client.shutdown()
        print("Connections closed.")


if __name__ == "__main__":
    main()
