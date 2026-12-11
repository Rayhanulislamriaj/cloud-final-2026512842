# Cloud Computing Final Project – SenseCloud

## S15: Lecture Room 7-B

### Student Information

| Field | Details |
|---|---|
| Student Name | ISLAM MD RAYHANUL |
| Student ID | 2026512842 |
| Course | Cloud Computing |
| Major | Global IT Engineering |
| Scenario | S15 |
| Location | Lecture Room 7-B |
| Device ID | `s15-2026512842` |
| Sending Interval | 30 seconds |
| Azure Region | Korea Central |

## 1. Project Overview

SenseCloud is an IoT-based environmental monitoring project for Lecture 
Room 7-B.

The project collects temperature and humidity readings from an IoT device, 
sends telemetry to Azure IoT Hub, archives raw telemetry in Azure Blob 
Storage, and processes events through Azure Event Grid and Logic Apps.

A local Flask and Electron dashboard provides telemetry monitoring, 
historical records, alert information, and database backup management.

## 2. Architecture

### Implemented and verified components

```text
IoT Device / Python Telemetry Sender
                 |
                 v
          Azure IoT Hub
            /       \
           /         \
          v           v
   Blob Storage    Event Grid
   (AVRO Archive)      |
                       v
                 Logic App
                       |
                       v
                  Email Alert

Azure IoT Hub Event Hub-compatible endpoint
                 |
                 v
          Flask Application
                 |
          SQLite Database
                 |
                 v
          Electron Dashboard
```

**Note:** The Wokwi firmware, Azure Functions, Cosmos DB and Azure SignalR 
integration are not yet verified as completed components.

## 3. Azure Resource Inventory

Resource Group: `rayhan-iothub-2026`

Region: Korea Central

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

Resource tags and pricing tiers should be verified in Azure Portal before 
final submission.

## 4. Telemetry Configuration

| Property | Value |
|---|---|
| Device ID | `s15-2026512842` |
| Scenario | `S15` |
| Temperature | Celsius |
| Humidity | Percentage |
| Sending Interval | 30 seconds |
| Telemetry Protocol | Azure IoT Device SDK |

The Python sender uses `IoTHubDeviceClient` to connect to Azure IoT Hub.

The Flask application uses `EventHubConsumerClient` to receive telemetry 
from the IoT Hub-compatible endpoint.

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

### Test Results

| Temperature | Humidity | Discomfort Index | Status |
|---:|---:|---:|---|
| 24°C | 55% | 70.94 | MILD |
| 30°C | 75% | 82.15 | UNBEARABLE |

These test vectors were verified against the Python calculation.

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

## 7. Alert Configuration

### Local Flask Alert

The current local alert condition is:

- Temperature greater than 28°C
- Humidity greater than 70%

The application sends an email when the alert condition changes from false 
to true.

### Azure Logic App Alert

The current Event Grid Logic App condition is:

- Temperature greater than or equal to 30°C
- Humidity greater than 70%

The Logic App has been tested with normal and high-temperature telemetry. 
Its email action was reported as successful in Run History.

**Pending verification:** Confirm the exact recipient and subject format 
against the S15 assignment card. The local Flask threshold and Azure Logic 
App threshold currently differ.

### Silent Device Alert

A silent-device notification has been received and verified. The observed 
monitoring window was 10 minutes.

## 8. Problems and Solutions

### Problem 1: SSL Certificate Verification

The Python telemetry sender initially encountered an SSL certificate 
verification error.

**Solution:** Configured the Python certifi certificate bundle using 
`SSL_CERT_FILE` and `REQUESTS_CA_BUNDLE`.

### Problem 2: GitHub HTTPS Push Failure

GitHub push initially failed with HTTP 400 errors.

**Solution:** Created an SSH key, added the public key to GitHub, and 
changed the Git remote to SSH. The project was then successfully pushed.

### Problem 3: Missing Telemetry Archive

Raw telemetry archival required a separate IoT Hub routing endpoint.

**Solution:** Created the `s15-telemetry-archive` Blob container, 
configured the storage endpoint and enabled the telemetry route. An AVRO 
archive file was observed in the container after sending telemetry.

## 9. Repository Structure

```text
cloud-final-2026512842/
│
├── firmware/
│
├── functions/
│
├── dashboard/
│
├── logicapp/
│
├── docs/
│   └── evidence/
│
├── assets/
├── templates/
│
├── app.py
├── send_telemetry.py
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

The root-level Flask and Electron files are the current application 
source. The dedicated assignment folders are being prepared for the 
remaining deliverables.

## 10. Remaining Requirements

The following items must be completed or verified before final submission:

- [ ] Add Wokwi ESP32-S3 and DHT22 firmware source.
- [ ] Add Wokwi project link and circuit diagram.
- [ ] Verify the IoT Hub device identity and connection.
- [ ] Export the Event Grid Logic App workflow definition.
- [ ] Implement and verify Azure Functions processing.
- [ ] Implement and verify Cosmos DB storage.
- [ ] Verify the HTTP API and SignalR live update requirements.
- [ ] Confirm the exact S15 alert condition and email subject.
- [ ] Complete one approved extension from the assignment.
- [ ] Collect all required screenshots in `docs/evidence/`.
- [ ] Add the demo video link.
- [ ] Verify Azure resource tags and remaining credit.
- [ ] Review the repository for exposed secrets.

## 11. Evidence

Screenshots and supporting files will be stored in:

`docs/evidence/`

Evidence should include:

1. Wokwi serial monitor
2. IoT Hub telemetry metrics
3. Blob Storage archive
4. Cosmos DB document
5. Azure Function execution
6. Dashboard live readings
7. Logic App alert email
8. Silent-device alert email
9. Extension demonstration
10. Azure cost and remaining credit

Sensitive information such as connection strings, keys and tokens must be 
hidden.

## 12. GitHub Repository

Repository:

https://github.com/Rayhanulislamriaj/cloud-final-2026512842

This README documents the current implementation and the remaining 
assignment work. Items marked as pending should not be considered 
completed until supporting evidence is available.

