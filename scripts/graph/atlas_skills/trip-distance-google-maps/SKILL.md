---
name: trip-distance-google-maps
description: Find places and the distance or travel time between them with Google Maps. Use when someone asks how far, how long to walk or drive, or where something is.
allowed-tools:
  - google-maps/maps_search_places
  - google-maps/maps_distance_matrix
  - google-maps/maps_directions
  - google-maps/maps_geocode
  - google-maps/maps_place_details
---
# Trip distance with Google Maps

## Steps
1. Search places, or geocode an address, for each stop.
2. Use the distance matrix or directions with the travel mode asked for.
3. Get place details for addresses and opening hours.

## Watch out for
- Set the travel mode; the default is driving.

## Answer with
Distance and time, with the mode and the addresses used.
