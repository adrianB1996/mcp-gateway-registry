---
name: sun-moon-and-weather-on-date
description: Get sunrise, sunset, moon phase or past weather for a city on a date. Use when someone asks what the sky or the weather was like somewhere on a day.
allowed-tools:
  - weather-data/weather_astronomy
  - weather-data/weather_history
  - weather-data/weather_search
  - weather/find_weather_stations
---
# Sun, moon and weather on a date

## Steps
1. Resolve the city; search for the location if the name is ambiguous.
2. For sun and moon times use the astronomy lookup for that date; for temperatures use the weather history.
3. Give local times.

## Answer with
The value, the place and the date.
