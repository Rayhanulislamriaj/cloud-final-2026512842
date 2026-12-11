import os
import json
import time
import argparse
from datetime import datetime, timezone
from pathlib import Path

from azure.iot.device import IoTHubDeviceClient, Message

DEVICE_ID = "s15-2026512842"
SCENARIO = "S15"
INTERVAL_SECONDS = 30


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
    parser = argparse.ArgumentParser(description="S15 Azure IoT test sender")
    parser.add_argument("--temperature", type=float, default=24.0)
    parser.add_argument("--humidity", type=float, default=55.0)
    args = parser.parse_args()

    if not 0 <= args.temperature <= 50:
        raise ValueError("Temperature must be between 0 and 50 °C.")

    if not 0 <= args.humidity <= 100:
        raise ValueError("Humidity must be between 0 and 100 %.")

    load_environment()

    connection_string = os.getenv(
        "IOTHUB_DEVICE_CONNECTION_STRING", ""
    ).strip()

    if not connection_string:
        raise RuntimeError("Device connection string not found.")

    client = IoTHubDeviceClient.create_from_connection_string(
        connection_string
    )

    index = calculate_discomfort_index(
        args.temperature, args.humidity
    )

    try:
        client.connect()
        print(f"Connected to Azure IoT Hub. Device: {DEVICE_ID}")
        print("Sending S15 telemetry every 30 seconds. Press Ctrl+C to stop.")

        while True:
            telemetry = {
                "deviceId": DEVICE_ID,
                "scenario": SCENARIO,
                "temperature": args.temperature,
                "humidity": args.humidity,
                "discomfortIndex": index,
                "status": get_status(index),
                "timestamp": datetime.now(timezone.utc).isoformat()
            }

            message = Message(json.dumps(telemetry))
            message.content_type = "application/json"
            message.content_encoding = "utf-8"

            client.send_message(message)

            print("Telemetry sent:", json.dumps(telemetry))
            time.sleep(INTERVAL_SECONDS)

    except KeyboardInterrupt:
        print("\nSender stopped by user.")

    finally:
        client.shutdown()
        print("Azure connection closed.")


if __name__ == "__main__":
    main()
