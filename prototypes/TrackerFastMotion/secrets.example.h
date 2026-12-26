#pragma once
constexpr char WIFI_NAME[] = "";
constexpr char WIFI_PASSWORD[] = "";
static_assert(sizeof(WIFI_PASSWORD) >= 9 && sizeof(WIFI_PASSWORD) <= 64, "Set an AP password of 8 to 63 characters.");
