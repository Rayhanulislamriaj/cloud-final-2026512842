#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <DHTesp.h>
#include <time.h>
#include <psa/crypto.h>
#include <mbedtls/base64.h>

#include "secrets.h"

#define DHT_PIN 4
#define SEND_INTERVAL_MS 30000UL

DHTesp dht;
WiFiClientSecure secureClient;
PubSubClient mqtt(secureClient);

unsigned long lastSend = 0;

String urlEncode(const String &input) {
  String output;
  const char hex[] = "0123456789ABCDEF";

  for (size_t i = 0; i < input.length(); i++) {
    uint8_t c = (uint8_t)input[i];

    if ((c >= 'a' && c <= 'z') ||
        (c >= 'A' && c <= 'Z') ||
        (c >= '0' && c <= '9') ||
        c == '-' || c == '_' || c == '.' || c == '~') {
      output += (char)c;
    } else {
      output += '%';
      output += hex[c >> 4];
      output += hex[c & 0x0F];
    }
  }
  return output;
}

bool createSasToken(String &token) {
  if (String(DEVICE_KEY).startsWith("PASTE_")) {
    Serial.println("ERROR: Set DEVICE_KEY in secrets.h");
    return false;
  }

  unsigned char decodedKey[128];
  size_t decodedLength = 0;

  int result = mbedtls_base64_decode(
    decodedKey, sizeof(decodedKey), &decodedLength,
    (const unsigned char *)DEVICE_KEY, strlen(DEVICE_KEY)
  );

  if (result != 0) {
    Serial.println("ERROR: Invalid Base64 device key");
    return false;
  }

  String resourceUri = String(IOT_HUB_HOST) +
                       "/devices/" + String(DEVICE_ID);
  resourceUri.toLowerCase();

  const unsigned long expiry = (unsigned long)time(nullptr) + 3600;
  String encodedResource = urlEncode(resourceUri);
  String stringToSign = encodedResource + "\n" + String(expiry);

  unsigned char signature[32];
  size_t signatureLength = 0;

  psa_status_t psaResult = psa_crypto_init();

  if (psaResult != PSA_SUCCESS) {
    Serial.printf("ERROR: PSA initialization failed: %ld\\n",
                  (long)psaResult);
    return false;
  }

  psa_key_attributes_t keyAttributes = PSA_KEY_ATTRIBUTES_INIT;

  psa_set_key_type(&keyAttributes, PSA_KEY_TYPE_HMAC);
  psa_set_key_bits(&keyAttributes, decodedLength * 8);
  psa_set_key_usage_flags(&keyAttributes, PSA_KEY_USAGE_SIGN_MESSAGE);
  psa_set_key_algorithm(
    &keyAttributes, PSA_ALG_HMAC(PSA_ALG_SHA_256)
  );
  psa_set_key_lifetime(&keyAttributes, PSA_KEY_LIFETIME_VOLATILE);

  mbedtls_svc_key_id_t hmacKey = 0;

  psaResult = psa_import_key(
    &keyAttributes,
    decodedKey,
    decodedLength,
    &hmacKey
  );

  psa_reset_key_attributes(&keyAttributes);

  if (psaResult != PSA_SUCCESS) {
    Serial.printf("ERROR: PSA key import failed: %ld\\n",
                  (long)psaResult);
    return false;
  }

  psaResult = psa_mac_compute(
    hmacKey,
    PSA_ALG_HMAC(PSA_ALG_SHA_256),
    (const uint8_t *)stringToSign.c_str(),
    stringToSign.length(),
    signature,
    sizeof(signature),
    &signatureLength
  );

  psa_status_t destroyResult = psa_destroy_key(hmacKey);

  if (psaResult != PSA_SUCCESS) {
    Serial.printf("ERROR: SHA256 HMAC calculation failed: %ld\\n",
                  (long)psaResult);
    return false;
  }

  if (destroyResult != PSA_SUCCESS) {
    Serial.printf("WARNING: PSA key cleanup failed: %ld\\n",
                  (long)destroyResult);
  }

  if (signatureLength != sizeof(signature)) {
    Serial.println("ERROR: Unexpected HMAC signature length");
    return false;
  }

  unsigned char encodedSignature[128];
  size_t encodedLength = 0;

  result = mbedtls_base64_encode(
    encodedSignature, sizeof(encodedSignature), &encodedLength,
    signature, sizeof(signature)
  );

  if (result != 0) {
    Serial.println("ERROR: Could not encode SAS signature");
    return false;
  }

  if (encodedLength >= sizeof(encodedSignature)) {
    Serial.println("ERROR: Signature buffer overflow");
    return false;
  }

  encodedSignature[encodedLength] = '\0';
  String signatureBase64 = String((char *)encodedSignature);
  String encodedSignatureText = urlEncode(signatureBase64);

  token = "SharedAccessSignature sr=" + encodedResource +
          "&sig=" + encodedSignatureText +
          "&se=" + String(expiry);

  return true;
}

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  Serial.print("Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println("\nWiFi connected");
  Serial.println(WiFi.localIP());
}

void connectMQTT() {
  while (!mqtt.connected()) {
    String sasToken;

    if (!createSasToken(sasToken)) {
      delay(5000);
      continue;
    }

    String username = String(IOT_HUB_HOST) + "/" +
                      String(DEVICE_ID) +
                      "/?api-version=2021-04-12";

    Serial.println("Connecting to Azure IoT Hub MQTT...");

    if (mqtt.connect(
          DEVICE_ID,
          username.c_str(),
          sasToken.c_str()
        )) {
      Serial.println("Azure IoT Hub MQTT connected");
    } else {
      Serial.print("MQTT connection failed, state=");
      Serial.println(mqtt.state());
      delay(5000);
    }
  }
}

void sendTelemetry() {
  TempAndHumidity reading = dht.getTempAndHumidity();

  if (isnan(reading.temperature) || isnan(reading.humidity)) {
    Serial.println("DHT22 read failed");
    return;
  }

  StaticJsonDocument<256> doc;
  doc["deviceId"] = DEVICE_ID;
  doc["scenario"] = "S15";
  doc["course"] = "cloud-final";
  doc["temperature"] = reading.temperature;
  doc["humidity"] = reading.humidity;

  char payload[256];
  size_t length = serializeJson(doc, payload, sizeof(payload));

  String topic = "devices/" + String(DEVICE_ID) +
                 "/messages/events/$.ct=application%2Fjson&$.ce=utf-8";

  if (mqtt.publish(topic.c_str(), payload, length)) {
    Serial.print("Telemetry sent: ");
    Serial.println(payload);
  } else {
    Serial.println("Telemetry publish failed");
  }
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  Serial.println("\nSenseCloud S15 - ESP32-S3");

  dht.setup(DHT_PIN, DHTesp::DHT22);

  secureClient.setCACert(AZURE_ROOT_CA);
  mqtt.setServer(IOT_HUB_HOST, 8883);
  mqtt.setBufferSize(512);

  connectWiFi();

  // Synchronize clock for TLS and SAS token expiry.
  configTime(0, 0, "pool.ntp.org", "time.google.com");

  Serial.print("Synchronizing time");
  time_t now = time(nullptr);
  while (now < 1700000000) {
    delay(500);
    Serial.print(".");
    now = time(nullptr);
  }
  Serial.println("\nClock synchronized");

  connectMQTT();
  sendTelemetry();
  lastSend = millis();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
  }

  if (!mqtt.connected()) {
    connectMQTT();
  }

  mqtt.loop();

  if (millis() - lastSend >= SEND_INTERVAL_MS) {
    lastSend = millis();
    sendTelemetry();
  }
}
