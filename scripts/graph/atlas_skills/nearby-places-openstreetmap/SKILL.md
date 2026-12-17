---
name: nearby-places-openstreetmap
description: Find what is near a place with OpenStreetMap - statues, restaurants, charging stations, routes, neighbourhood scores. Use when someone asks what is around an address or landmark.
allowed-tools:
  - osm-mcp-server/geocode_address
  - osm-mcp-server/find_nearby_places
  - osm-mcp-server/get_route_directions
  - osm-mcp-server/analyze_neighborhood
  - osm-mcp-server/find_ev_charging_stations
  - osm-mcp-server/reverse_geocode
---
# Nearby places with OpenStreetMap

## Steps
1. Geocode the address or landmark.
2. Find nearby places by category within the radius asked for, or charging stations.
3. Get route directions or analyse the neighbourhood when asked.

## Answer with
The places with distances, and the centre point used.
