#pragma once
// Keep this header private after copying it to secrets.h.
constexpr bool JOIN_PHONE_HOTSPOT = true; // false starts the ESP32 access point
constexpr bool USE_ORIGINAL_PHONE_HOTSPOT = false; // true selects the second network
constexpr char HOME_WIFI_NAME[] = "";
constexpr char HOME_WIFI_PASSWORD[] = "";
constexpr char PHONE_HOTSPOT_NAME[] = "";
constexpr char PHONE_HOTSPOT_PASSWORD[] = "";
constexpr char AP_PASSWORD[] = "";   // 8 to 63 characters
constexpr char OTA_PASSWORD[] = "";  // at least 8 characters, distinct from Wi-Fi
