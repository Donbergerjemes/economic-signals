"""Reference points used by the Mombasa–Kampala pilot corridor."""

CORRIDOR_WAYPOINTS = (
    {"name": "Mombasa", "latitude": -4.0435, "longitude": 39.6682},
    {"name": "Nairobi", "latitude": -1.2864, "longitude": 36.8172},
    {"name": "Kampala", "latitude": 0.3476, "longitude": 32.5825},
)

CORRIDOR_PORTS = (
    {
        "port_id": "port757",
        "locode": "KE MBA",
        "port_name": "Port of Mombasa",
        "country": "Kenya",
        "iso3": "KEN",
        "latitude": -4.048092,
        "longitude": 39.634467,
        "corridor": "Mombasa-Kampala",
    },
)

DEFAULT_PORT = CORRIDOR_PORTS[0]


