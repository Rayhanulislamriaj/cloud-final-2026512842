# README
# Cloud Computing Final Project – SenseCloud
## Scenario S15: Lecture Room 7-B

## Student Information

| Field | Details |
|---|---|
| Student Name | ISLAM MD RAYHANUL |
| Student ID | 2026512842 |
| Course | Cloud Computing |
| Major | Global IT Engineering |
| Scenario | S15 |
| Location | Lecture Room 7-B |
| Device ID | s15-2026512842 |
| Sending Interval | 30 seconds |
| Azure Region | Korea Central |

---

## 1. Project Overview

SenseCloud is an IoT-based environmental monitoring project for Lecture Room 7-B.

The project collects temperature and humidity readings from an IoT device, sends telemetry to Azure IoT Hub, archives raw telemetry in Azure Blob Storage, and processes events through Azure Event Grid and Logic Apps.

A local Flask and Electron dashboard provides telemetry monitoring, historical records, alert information, and database backup management.

The project includes two telemetry ingestion methods:

1. A Python telemetry sender using the Azure IoT Device SDK.
2. An ESP32-S3 and DHT22 Wokwi simulation publishing through MQTT, with a Python bridge forwarding data to Azure IoT Hub.

---

## 2. Architecture

### A. Wokwi MQTT Telemetry Pipeline

ESP32-S3 + DHT22
↓
Wokwi-GUEST Wi-Fi
↓
HiveMQ MQTT Broker
↓
Python MQTT-to-Azure Bridge
↓
Azure IoT Hub
↓
Azure Blob Storage (AVRO Archive)

### B. Azure Event Processing and Email Alert

Azure IoT Hub
↓
Event Grid
↓
Logic App
↓
Email Alert

### C. Local Dashboard Pipeline

Azure IoT Hub Event Hub-compatible endpoint
↓
Flask Application
↓
SQLite Database
↓
Electron Dashboard

### D. Additional Telemetry Sender

Python Telemetry Sender
↓
Azure IoT Device SDK
↓
Azure IoT Hub

### Implementation Status

| Component | Status |
|---|---|
| ESP32-S3 and DHT22 Wokwi simulation | Implemented and tested |
| HiveMQ MQTT connection | Successfully tested |
| Python MQTT-to-Azure bridge | Implemented and tested |
| Azure IoT Hub telemetry ingestion | Verified |
| Azure Blob Storage AVRO archive | Verified |
| Event Grid subscription | Configured |
| Logic App email workflow | Tested |
| Local Flask dashboard | Implemented |
| Electron dashboard | Implemented |
| SQLite database | Implemented |
| Silent-device email alert | Verified |
| Azure Functions | Pending |
| Cosmos DB | Pending |
| Azure SignalR | Pending |

Note: Azure Functions, Cosmos DB, and Azure SignalR are not claimed as completed components.

---

## 3. Azure Resource Inventory

**Resource Group:** `rayhan-iothub-2026`
**Region:** Korea Central

| Resource | Name | Purpose |
|---|---|---|
| IoT Hub | `rayhan-iothub-2026` | Receives IoT telemetry |
| Storage Account | `rayhans15alerts2026` | Stores telemetry archives |
| Blob Container | `s15-telemetry-archive` | Stores AVRO telemetry files |
| Blob Container | `s15-alert-state` | Alert state storage |
| Event Grid System Topic | `s15-iothub-topic` | Receives IoT Hub events |
| Logic App | `s15-lecture-room-alert` | Event-driven email alerts |
| Logic App | `s15-email-demo` | HTTP-triggered email test |
| Logic App | `s15-alert-state-manager` | Alert state management |

Additional API connections include Azure Blob Storage and Gmail.

Resource tags, pricing tiers, and remaining Azure credit should be checked in Azure Portal before final submission.

---

## 4. Telemetry Configuration

| Property | Value |
|---|---|
| Device ID | `s15-2026512842` |
| Scenario | S15 |
| Temperature Unit | Celsius |
| Humidity Unit | Percentage |
| Sending Interval | 30 seconds |
| MQTT Broker | `broker.hivemq.com` |
| MQTT Topic | `s15/2026512842/telemetry` |
| Azure IoT Protocol | Azure IoT Device SDK |

The Wokwi ESP32-S3 publishes JSON telemetry through MQTT.

The Python bridge subscribes to the MQTT topic, validates incoming sensor readings, calculates the discomfort index, and forwards telemetry to Azure IoT Hub using the Azure IoT Device SDK.

A separate Python telemetry sender also uses `IoTHubDeviceClient` to connect to Azure IoT Hub.

The Flask application uses `EventHubConsumerClient` to receive telemetry from the IoT Hub-compatible endpoint.

---

## 5. Derived Metric

The project calculates the discomfort index using:

`DI = 0.81 × T + 0.01 × RH × (0.99 × T − 14.3) + 46.3`

Where:

- T = Temperature in Celsius
- RH = Relative Humidity in percentage

The calculated value is rounded to two decimal places.

### Status Classification

| Discomfort Index | Status |
|---|---|
| Below 70 | PLEASANT |
| 70 to below 75 | MILD |
| 75 to below 80 | STUFFY |
| 80 or above | UNBEARABLE |

### Verified Test Results

| Temperature | Humidity | Discomfort Index | Status |
|---:|---:|---:|---|
| 24°C | 55% | 70.94 | MILD |
| 30°C | 75% | 82.15 | UNBEARABLE |
| 30.1°C | 76% | 82.46 | UNBEARABLE |

The test vectors were verified against the Python calculation. The 30.1°C and 76% test was also forwarded through the MQTT bridge to Azure IoT Hub.

---

## 6. Dashboard Features

The local Flask and Electron application includes:

- Live telemetry monitoring
- Temperature and humidity readings
- Discomfort index and status calculation
- Historical telemetry records
- History filtering
- CSV export
- Alert history
- Sensor control API
- Application health endpoint
- Database backup and restore
- Backup audit information
- Local email notifications

---

## 7. Alert Configuration

### A. Local Flask Alert

The local Flask alert condition is:

- Temperature greater than 28°C
- Humidity greater than 70%

The application sends an email when the combined alert condition changes from false to true.

### B. Azure Logic App Alert

The documented Event Grid Logic App condition is:

- Temperature greater than or equal to 30°C
- Humidity greater than 70%

The Logic App has been tested with normal and high-temperature telemetry. Its email action was reported as successful in Run History.

A high-condition test produced:

- Temperature: 30.1°C
- Humidity: 76%
- Discomfort Index: 82.46
- Status: UNBEARABLE

An email alert was received.

The exact deployed condition, recipient, and subject format should be checked against the S15 assignment requirements before final submission.

### C. Silent Device Alert

A silent-device notification was received and verified.

The observed monitoring window was 10 minutes.

---

## 8. Problems and Solutions

### Problem 1: SSL Certificate Verification

The Python telemetry sender initially encountered an SSL certificate verification error.

**Solution:** Configured the Python certifi certificate bundle using `SSL_CERT_FILE` and `REQUESTS_CA_BUNDLE`.

### Problem 2: GitHub HTTPS Push Failure

GitHub push initially failed with HTTP 400 errors.

**Solution:** Created an SSH key, added the public key to GitHub, and changed the Git remote to SSH. The project was successfully pushed.

### Problem 3: Missing Telemetry Archive

Raw telemetry archival required a separate IoT Hub routing endpoint.

**Solution:** Created the `s15-telemetry-archive` Blob container, configured the storage endpoint, and enabled the telemetry route. An AVRO archive file was observed in the container after sending telemetry.

### Problem 4: MQTT Broker Connection Failure

The Wokwi MQTT connection initially failed with the first broker configuration.

**Solution:** Changed the MQTT broker to `broker.hivemq.com` and verified that the ESP32-S3 connected and published telemetry successfully.

### Problem 5: MQTT-to-Azure Integration

The Wokwi device published telemetry to HiveMQ, but Azure IoT Hub required a separate integration step.

**Solution:** Implemented `wokwi_azure_bridge.py` to subscribe to MQTT messages and forward validated telemetry to Azure IoT Hub.

---

## 9. Repository Structure

```text
cloud-final-2026512842/
│
├── firmware/
│   ├── .gitignore
│   ├── azure-root-ca.pem
│   ├── diagram.json
│   ├── libraries.txt
│   ├── secrets.h.example
│   └── sketch/
│       └── sketch.ino
│
├── functions/
├── dashboard/
├── logicapp/
├── docs/
│   └── evidence/
│
├── assets/
├── templates/
│
├── app.py
├── send_telemetry.py
├── wokwi_azure_bridge.py
├── daily_backup.py
├── setup_database.py
├── main.js
│
├── package.json
├── package-lock.json
├── requirements.txt
├── .gitignore
└── README.md
```

The firmware folder contains the ESP32-S3 source code, Wokwi circuit configuration, library list, public root CA certificate, and safe secrets template.

Actual credentials are kept outside the public repository.

---

## 10. Completed Requirements

The following tasks have been completed and verified:

- [x] ESP32-S3 and DHT22 Wokwi simulation
- [x] Wokwi circuit configuration
- [x] MQTT broker connection
- [x] MQTT telemetry publishing
- [x] Python MQTT-to-Azure bridge
- [x] Azure IoT Hub telemetry ingestion
- [x] Azure Blob Storage AVRO archival
- [x] Event Grid subscription configuration
- [x] Logic App email workflow test
- [x] High-temperature and high-humidity email alert test
- [x] Silent-device email alert test
- [x] Discomfort index calculation
- [x] Local Flask dashboard
- [x] Electron dashboard
- [x] SQLite database and backup features
- [x] GitHub repository setup
- [x] Firmware and bridge source uploaded to GitHub
- [x] GitHub working tree clean and synchronized

### Wokwi Project

https://wokwi.com/projects/483131415572653057

### GitHub Repository

https://github.com/Rayhanulislamriaj/cloud-final-2026512842

Latest firmware and bridge commit:

`61db758`

---

## 11. Remaining Requirements

The following items still need implementation or verification:

- [ ] Implement and verify Azure Functions processing.
- [ ] Implement and verify Cosmos DB storage.
- [ ] Verify the HTTP API and Azure SignalR live-update requirements.
- [ ] Confirm the exact S15 alert condition and email subject against the assignment card.
- [ ] Complete one approved extension from the assignment.
- [ ] Collect and verify the remaining required screenshots in `docs/evidence/`.
- [ ] Add the final demonstration video link.
- [ ] Verify Azure resource tags and remaining credit.
- [ ] Export and review the final Logic App workflow definition.
- [ ] Complete the final repository and assignment compliance review.

The current repository contains 13 evidence screenshots. Additional evidence is still required for the remaining assignment requirements.

## 12. Evidence

Screenshots and supporting files will be stored in:

`docs/evidence/`

Evidence should include:

- Wokwi circuit and Serial Monitor
- MQTT connection and publish output
- Python bridge showing Azure IoT Hub connection
- Azure IoT Hub telemetry evidence
- Blob Storage AVRO archive
- Event Grid subscription status
- Logic App workflow and successful Run History
- Received high-condition email alert
- Silent-device alert email
- Dashboard live readings
- Dashboard historical records
- Database backup and restore
- Azure Functions execution (after implementation)
- Cosmos DB document (after implementation)
- Extension demonstration
- Azure cost and remaining credit

Sensitive information such as connection strings, keys, passwords, and tokens must be hidden.

---

## 13. Security

- Actual device credentials are excluded from the public repository.
- `secrets.h` is ignored by Git.
- `secrets.h.example` contains placeholders only.
- Azure connection strings are loaded from local environment configuration.
- Public repository files must not contain private keys, tokens, or passwords.

---

## 14. Conclusion

The S15 SenseCloud project has successfully demonstrated IoT sensor data collection, MQTT communication, Python-based telemetry forwarding, Azure IoT Hub ingestion, Blob Storage archival, and email alert delivery.

The local Flask and Electron dashboard provides monitoring, historical data, and database management features.

Azure Functions, Cosmos DB, SignalR, and the remaining assignment-specific requirements are listed separately as pending work and are not claimed as completed.

The repository documents the current implementation and provides the source files needed to review the completed components.


---

## 15. Final Project Status — 14 December 2026

### Verified Project Components

The following components have been implemented and tested according to the project records and available evidence:

- ESP32-S3 and DHT22 Wokwi simulation
- HiveMQ MQTT communication
- Python MQTT-to-Azure bridge
- Azure IoT Hub telemetry ingestion
- Azure Blob Storage AVRO archival
- Event Grid subscription
- Logic Apps email notifications
- High-temperature and high-humidity alerts
- Silent-device email alerts
- Discomfort Index calculation
- Flask monitoring dashboard
- Electron desktop dashboard
- SQLite historical data storage
- Database backup, restore and audit features
- GitHub source code synchronization

### Remaining Requirements

The following requirements are NOT claimed as completed:

- Azure Functions processing and execution evidence
- Azure Cosmos DB storage and document verification
- Azure SignalR live-update integration
- Assignment-specific HTTP API compliance verification
- Approved assignment extension
- Remaining evidence screenshots
- Final demonstration video link
- Azure resource tags and remaining credit verification
- Final Logic App workflow export and review
- Original assignment card compliance review

### Repository Verification

- Repository: cloud-final-2026512842
- Main branch: main
- Latest repository commit verified: eaa4179
- Latest commit message: Update S15 Logic Apps evidence
- Git working tree: Clean at the last local inspection
- Local and remote branches: Synchronized at the last inspection

The previously documented firmware and bridge commit 61db758 is retained as historical component information.

### Development Environment Note

Azure CLI verification was not completed during the final local inspection.

The command `az --version` reported that Python 3.14 was not found.

No Azure resources were modified during this troubleshooting session.

### Final Project Statement

SenseCloud Scenario S15 demonstrates IoT telemetry collection, MQTT communication, cloud ingestion, telemetry archival, email alerting, and local dashboard monitoring.

Azure Functions, Cosmos DB, SignalR, and other outstanding assignment requirements remain pending implementation or verification.

This README documents the actual project status and does not claim unfinished components as completed.
