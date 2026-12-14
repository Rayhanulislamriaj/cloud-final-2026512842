# SenseCloud — Cloud Computing Final Project

## Scenario S15: Lecture Room 7-B

### Student Information

| Field | Details |
|---|---|
| Student Name | ISLAM MD RAYHANUL |
| Student ID | 2026512842 |
| Course | Cloud Computing |
| Major | Global IT Engineering |
| Scenario | S15 |
| Customer / Location | Lecture Room 7-B |
| Device ID | `s15-2026512842` |
| Telemetry Interval | 30 seconds |
| Azure Region | Korea Central |

---

## 1. Project Overview

SenseCloud is an IoT-based environmental monitoring project for Lecture Room 7-B. It collects temperature and relative-humidity readings from an ESP32-S3 and DHT22 sensor simulated in Wokwi. The telemetry is published over MQTT, forwarded to Azure IoT Hub through a Python bridge, archived in Azure Blob Storage, and used by Azure Event Grid and Logic Apps for email notifications.

A local Flask application and Electron desktop interface provide telemetry monitoring, historical records, alert information, and database backup management.

Two telemetry ingestion methods are included:

1. A Python telemetry sender using the Azure IoT Device SDK.
2. An ESP32-S3 and DHT22 Wokwi simulation publishing to an MQTT broker, with a Python bridge forwarding the messages to Azure IoT Hub.

This README distinguishes implemented and tested components from assignment requirements that remain pending or unverified.

## 2. Architecture

### 2.1 Wokwi-to-Azure telemetry and archive

```mermaid
flowchart TD
    A["ESP32-S3 + DHT22 (Wokwi)"] --> B["Wokwi-GUEST Wi-Fi"]
    B --> C["HiveMQ MQTT Broker"]
    C --> D["Python MQTT-to-Azure Bridge"]
    D --> E["Azure IoT Hub"]
    E --> F["Azure Blob Storage"]
    F --> G["AVRO telemetry archive"]
```

### 2.2 Event-driven email notifications

```mermaid
flowchart TD
    A["Azure IoT Hub"] --> B["Event Grid System Topic"]
    B --> C["Logic App: s15-lecture-room-alert"]
    C --> D["Email notification"]
```

The repository also documents separate Logic Apps for HTTP-triggered email testing and alert-state management.

### 2.3 Local dashboard

```mermaid
flowchart TD
    A["Azure IoT Hub Event Hub-compatible endpoint"] --> B["Flask application"]
    B --> C["SQLite database"]
    C --> D["Electron desktop dashboard"]
```

### 2.4 Additional telemetry sender

```mermaid
flowchart TD
    A["Python telemetry sender"] --> B["Azure IoT Device SDK"]
    B --> C["Azure IoT Hub"]
```

### 2.5 Implementation status

| Component | Status |
|---|---|
| ESP32-S3 and DHT22 Wokwi simulation | Implemented and tested |
| HiveMQ MQTT connection | Tested |
| Python MQTT-to-Azure bridge | Implemented and tested |
| Azure IoT Hub telemetry ingestion | Verified |
| Azure Blob Storage AVRO archive | Verified |
| Event Grid subscription | Configured |
| Logic App email workflow | Tested |
| High-temperature / high-humidity email test | Email receipt reported and documented |
| Silent-device email notification | Verified |
| Local Flask dashboard | Implemented |
| Electron dashboard | Implemented |
| SQLite telemetry history | Implemented |
| Database backup, restore and audit features | Implemented |
| Azure Functions processing | Pending |
| Azure Cosmos DB storage | Pending |
| Azure SignalR live updates | Pending |
| Assignment-specific HTTP API compliance | Not verified |
| Approved extension option | Not completed / not verified |

**Scope note:** The local Flask/Electron dashboard is implemented, but it is not the same as the assignment's required Azure Functions + Cosmos DB + HTTP API + SignalR pipeline. Those Azure components are not claimed as completed.

## 3. Azure Resource Inventory

**Resource group:** `rayhan-iothub-2026`  
**Reported region:** Korea Central

| Resource name | Resource type | Purpose | Tier / plan | Region | Required tags |
|---|---|---|---|---|---|
| `rayhan-iothub-2026` | Azure IoT Hub | Receives device telemetry | Verify in Azure Portal | Korea Central (reported) | Verify in Azure Portal |
| `rayhans15alerts2026` | Storage account | Stores telemetry archives | Verify in Azure Portal | Verify in Azure Portal | Verify in Azure Portal |
| `s15-telemetry-archive` | Blob container | Stores AVRO telemetry files | Inherits storage account | Inherits storage account | Inherits storage account |
| `s15-alert-state` | Blob container | Stores alert state | Inherits storage account | Inherits storage account | Inherits storage account |
| `s15-iothub-topic` | Event Grid system topic | Receives IoT Hub events | N/A | Verify in Azure Portal | Verify in Azure Portal |
| `s15-lecture-room-alert` | Logic App | Event-driven email alerts | Verify in Azure Portal | Verify in Azure Portal | Verify in Azure Portal |
| `s15-email-demo` | Logic App | HTTP-triggered email test | Verify in Azure Portal | Verify in Azure Portal | Verify in Azure Portal |
| `s15-alert-state-manager` | Logic App | Alert-state management | Verify in Azure Portal | Verify in Azure Portal | Verify in Azure Portal |

Additional API connections include Azure Blob Storage and Gmail.

> **Before final submission:** Confirm each resource's actual tier/plan, region, and tags in Azure Portal. The assignment requires `course = cloud-final` and `scenario = S15` on every project resource. Values not confirmed from the available project record are deliberately marked for verification rather than guessed.

## 4. Telemetry Configuration

| Property | Value |
|---|---|
| Device ID | `s15-2026512842` |
| Scenario property | `S15` |
| Temperature unit | Celsius (°C) |
| Humidity unit | Percentage (%) |
| Sending interval | 30 seconds |
| MQTT broker | `broker.hivemq.com` |
| MQTT topic | `s15/2026512842/telemetry` |
| Azure IoT protocol used by bridge | Azure IoT Device SDK |

The Wokwi ESP32-S3 publishes JSON telemetry through MQTT. The Python bridge subscribes to the MQTT topic, validates incoming sensor readings, calculates the Discomfort Index and status, and forwards telemetry to Azure IoT Hub using the Azure IoT Device SDK.

A separate Python telemetry sender also uses `IoTHubDeviceClient` to connect to Azure IoT Hub.

The Flask application uses `EventHubConsumerClient` to receive telemetry from the IoT Hub-compatible endpoint.

## 5. Scenario Metric: Discomfort Index

The project calculates the Discomfort Index (DI) using:

\[
DI = 0.81 \times T + 0.01 \times RH \times (0.99 \times T - 14.3) + 46.3
\]

Where:

- `T` = temperature in degrees Celsius.
- `RH` = relative humidity in percent.

The calculated value is rounded to two decimal places before status classification.

### Status classification

| Discomfort Index | Status |
|---|---|
| Below 70 | `PLEASANT` |
| 70 to below 75 | `MILD` |
| 75 to below 80 | `STUFFY` |
| 80 or above | `UNBEARABLE` |

### Recorded test results

| Temperature | Humidity | Discomfort Index | Status |
|---:|---:|---:|---|
| 24°C | 55% | 70.94 | MILD |
| 30°C | 75% | 82.15 | UNBEARABLE |
| 30.1°C | 76% | 82.46 | UNBEARABLE |

The recorded test vectors were checked against the Python calculation. The 30.1°C and 76% test was also forwarded through the MQTT bridge to Azure IoT Hub.

## 6. Local Dashboard Features

The local Flask and Electron application includes:

- Live telemetry monitoring.
- Temperature and humidity readings.
- Discomfort Index and status calculation.
- Historical telemetry records.
- History filtering.
- CSV export.
- Alert history.
- Sensor control API.
- Application health endpoint.
- Database backup and restore.
- Backup audit information.
- Local email notifications.

The local dashboard stores historical telemetry in SQLite. Azure SignalR integration has not been completed or verified.

## 7. Alert Configuration

### 7.1 Local Flask alert

The documented local Flask alert condition is:

- Temperature greater than 28°C.
- Humidity greater than 70%.

The application sends an email when the combined alert condition changes from false to true.

### 7.2 Azure Logic App alert

The project includes an Event Grid-triggered Logic App named `s15-lecture-room-alert` and separate Logic Apps used for HTTP-triggered email testing and alert-state management.

A high-condition test was recorded with:

- Temperature: 30.1°C.
- Humidity: 76%.
- Discomfort Index: 82.46.
- Status: `UNBEARABLE`.

An alert email was received and Logic App execution evidence was saved.

**Important verification item:** The README records different threshold descriptions in earlier project notes. Confirm the deployed Event Grid Logic App condition and email subject against the original S15 scenario card before relying on them as exact assignment compliance. Do not treat the local Flask threshold as proof of the Azure Logic App threshold.

### 7.3 Silent-device alert

A silent-device notification was received and verified. The observed monitoring window was 10 minutes.

## 8. Problems and Solutions

### Problem 1: SSL certificate verification

The Python telemetry sender initially encountered an SSL certificate verification error.

**Solution:** Configured the Python `certifi` certificate bundle using `SSL_CERT_FILE` and `REQUESTS_CA_BUNDLE`.

### Problem 2: GitHub HTTPS push failure

GitHub push initially failed with HTTP 400 errors.

**Solution:** Created an SSH key, added the public key to GitHub, and changed the Git remote to SSH. The project was then pushed successfully.

### Problem 3: Missing telemetry archive

Raw telemetry archival required a separate IoT Hub routing endpoint.

**Solution:** Created the `s15-telemetry-archive` Blob container, configured the storage endpoint, and enabled the telemetry route. An AVRO archive file was observed in the container after telemetry was sent.

### Problem 4: MQTT broker connection failure

The Wokwi MQTT connection initially failed with the first broker configuration.

**Solution:** Changed the MQTT broker to `broker.hivemq.com` and verified that the ESP32-S3 connected and published telemetry successfully.

### Problem 5: MQTT-to-Azure integration

The Wokwi device published telemetry to HiveMQ, but Azure IoT Hub required a separate integration step.

**Solution:** Implemented `wokwi_azure_bridge.py` to subscribe to MQTT messages and forward validated telemetry to Azure IoT Hub.

## 9. Repository Structure

```text
cloud-final-2026512842/
├── firmware/
│   ├── .gitignore
│   ├── azure-root-ca.pem
│   ├── diagram.json
│   ├── libraries.txt
│   ├── secrets.h.example
│   └── sketch/
│       └── sketch.ino
├── functions/
├── dashboard/
├── logicapp/
├── docs/
│   └── evidence/
├── assets/
├── templates/
├── app.py
├── send_telemetry.py
├── wokwi_azure_bridge.py
├── daily_backup.py
├── setup_database.py
├── main.js
├── package.json
├── package-lock.json
├── requirements.txt
├── .gitignore
└── README.md
```

The `firmware` folder contains the ESP32-S3 source code, Wokwi circuit configuration, library list, public root CA certificate, and safe secrets template.

Actual credentials are kept outside the public repository. The repository should not contain private keys, connection strings, passwords, or tokens.

## 10. Demo Videos

The following links were provided for the project demonstration:

1. **Google Drive demo:** [Watch the SenseCloud S15 demo](https://drive.google.com/file/d/1SFFuj9ay8wUC1pgwGsAmvy7VhBNYHXGR/view?usp=drive_link)
2. **YouTube demo:** [Watch the SenseCloud S15 demo](https://youtu.be/FRv1HYqGhIY)

The assignment requests a demonstration video of no more than five minutes showing the telemetry pipeline from Wokwi to the dashboard and an alert email arriving. Confirm that at least one link is accessible to the instructor and that the video meets the time limit.

## 11. Evidence

[Wokwi Project](https://wokwi.com/projects/483131415572653057)

### GitHub Repository

[SenseCloud S15 GitHub Repository](https://github.com/Rayhanulislamriaj/cloud-final-2026512842)

Latest firmware and bridge commit: `61db758`

---

## 12. Remaining Requirements

The following items still need implementation or verification:

- [ ] Implement and verify Azure Functions processing.
- [ ] Implement and verify Cosmos DB storage.

Additional evidence is still required for the remaining assignment requirements.

## 13. Evidence

`docs/evidence/`

The repository record lists 13 evidence screenshots:

1. `01-wokwi-simulation.png`
2. `02-mqtt-telemetry.png`
3. `03-python-azure-bridge.png`
4. `04-azure-iothub-message-metrics.png`
5. `05-blob-avro-archive.png`
6. `06-logic-app-run-history.png`
7. `07-logic-app-email-action.png`
8. `08-received-email-alert.png`
9. `09-dashboard-waiting.png`
10. `10-sqlite-telemetry-history.png`
11. `11-silent-device-alert-email.png`
12. `12-github-repository.png`
13. `13-github-commit-history.png`

The assignment brief additionally asks for evidence of a Cosmos DB document, Function execution, the dashboard status colour and required widget, the extension working, and remaining Azure credit. Those items should only be marked complete if the corresponding evidence actually exists.

**Security:** Blur every key, connection string, password, token, and other secret in screenshots and videos.

## 12. GitHub Repository and Wokwi Project

- **GitHub repository:** [cloud-final-2026512842](https://github.com/Rayhanulislamriaj/cloud-final-2026512842)
- **Wokwi project:** [ESP32-S3 Wokwi simulation](https://wokwi.com/projects/483131415572653057)
- **Branch:** `main`
- **Latest commit recorded during the last local inspection:** `eaa4179` — `Update S15 Logic Apps evidence`
- **Working tree:** Clean and synchronized at the last recorded inspection.

The previously documented firmware and bridge commit `61db758` is retained as historical component information.

The assignment brief states that the last commit before the deadline is the one graded. Check the course LMS for the repository URL submission and applicable submission status.

## 13. Outstanding Assignment Requirements

The following assignment requirements were not completed or not verified in the available project record:

- [ ] Azure `processTelemetry` Function processing and execution evidence.
- [ ] Azure Cosmos DB storage and document verification.
- [ ] HTTP-triggered Azure Function API and CORS verification.
- [ ] Azure SignalR live-update integration.
- [ ] Assignment-specific dashboard widget verification.
- [ ] Exact S15 Azure alert condition and email subject verification.
- [ ] One approved extension option implemented, documented, and demonstrated.
- [ ] Remaining required screenshots, including Function, Cosmos DB, extension, and Cost Management evidence.
- [ ] Azure resource tags verified for every project resource.
- [ ] Azure resource tiers/plans and remaining credit verified.
- [ ] Final Logic App workflow definition exported and reviewed.
- [ ] Original scenario card compliance checked.

The repository record lists 13 evidence screenshots, but the presence of those files does not establish that every required rubric item is complete.

## 14. Security and Development Environment

- Actual device credentials are excluded from the public repository.
- `secrets.h` is ignored by Git.
- `secrets.h.example` contains placeholders only.
- Azure connection strings are loaded from local environment configuration.
- Public repository files must not contain private keys, tokens, or passwords.

During the final local inspection, `az --version` reported that Python 3.14 was not found. Azure CLI verification was therefore not completed in that session. No Azure resources were modified during that troubleshooting session.

## 15. Conclusion

SenseCloud Scenario S15 demonstrates Wokwi sensor simulation, MQTT communication, Python-based telemetry forwarding, Azure IoT Hub ingestion, Blob Storage archival, Logic App email notifications, silent-device email notification, and local Flask/Electron dashboard monitoring.

The project also includes a Python implementation of the S15 Discomfort Index calculation and recorded test results.

Azure Functions, Cosmos DB, SignalR, the assignment-specific HTTP API, the approved extension, and several evidence and configuration checks remain pending or unverified. This README reports those limitations explicitly and does not present unfinished components as completed.
