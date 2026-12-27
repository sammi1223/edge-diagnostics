#include <Arduino.h>
#include <Wire.h>
#include <esp_system.h>
#include "packet.hpp"

#ifdef EDGE_BLE
#include <BLEDevice.h>
#include <BLE2902.h>
#include <atomic>
static BLECharacteristic* readings;
static std::atomic<bool> restart(false);
class Events : public BLEServerCallbacks {
    void onDisconnect(BLEServer*) override { restart.store(true); }
};
#else
#include <WiFi.h>
#include <WiFiUdp.h>
#if __has_include("wifi_local.h")
#include "wifi_local.h"
#else
#define EDGE_SSID ""
#define EDGE_PASSWORD ""
#define EDGE_GATEWAY "192.0.2.10"
#endif
static WiFiUDP udp;
#endif

namespace {
constexpr uint8_t address = 0x44;
constexpr uint16_t node = 7;
uint32_t boot_id, sequence = 0, last = 0, interval = 0;
edge::Retry retry;

edge::Sample measure() {
    Wire.beginTransmission(address);
    Wire.write(0x24);
    Wire.write(0x00);
    if (Wire.endTransmission() != 0) return {edge::Status::bus_error, 0, 0};
    delay(16);  // High repeatability, no clock stretching.
    uint8_t raw[6];
    size_t n = Wire.requestFrom(address, sizeof(raw), true);
    if (n != sizeof(raw)) return {edge::Status::bus_error, 0, 0};
    for (auto& byte : raw) byte = Wire.read();
    return edge::decode(raw, n);
}
}  // namespace

void setup() {
    Serial.begin(115200);
    Wire.begin(21, 22, 100000);
#ifdef EDGE_BLE
    BLEDevice::init("Edge-07");
    auto* server = BLEDevice::createServer();
    server->setCallbacks(new Events());
    auto* service = server->createService("d4460001-82fb-41ce-885e-6ccaf1947582");
    readings = service->createCharacteristic("d4460002-82fb-41ce-885e-6ccaf1947582",
        BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_NOTIFY);
    readings->addDescriptor(new BLE2902());
    service->start();
    BLEDevice::getAdvertising()->addServiceUUID(service->getUUID());
    BLEDevice::startAdvertising();
#else
    if (EDGE_SSID[0]) {
        WiFi.mode(WIFI_STA);
        WiFi.setAutoReconnect(true);
        WiFi.begin(EDGE_SSID, EDGE_PASSWORD);
    } else Serial.println("No Wi-Fi config. Serial only.");
#endif
    boot_id = esp_random();
    delay(20);
}

void loop() {
#ifdef EDGE_BLE
    if (restart.exchange(false)) BLEDevice::startAdvertising();
#endif
    uint32_t now = millis();
    if (uint32_t(now - last) < interval) {
        delay(5);
        return;
    }
    last = now;
    auto sample = measure();
    interval = retry.update(sample.status);
    uint8_t frame[edge::packet_size];
    edge::encode(frame, node, boot_id, sequence++, sample, retry.failures());
    for (auto b : frame) Serial.printf("%02x", unsigned(b));
    Serial.println();
#ifdef EDGE_BLE
    readings->setValue(frame, sizeof(frame));
    readings->notify();
#else
    if (WiFi.status() == WL_CONNECTED && udp.beginPacket(EDGE_GATEWAY, 9707)) {
        udp.write(frame, sizeof(frame));
        if (!udp.endPacket()) Serial.println("UDP send failed");
    }
#endif
}
