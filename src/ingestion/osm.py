"""
OSM Road Network Collection

Author:
Data African

Description:
Download road network data from OpenStreetMap
for the Mombasa -> Kampala corridor.

"""

from pathlib import Path

import osmnx as ox

from src.validation.osm_validation import validate_osm


PLACE = "Nairobi, Kenya"


def fetch_osm():
    """
    Fetch road network from OpenStreetMap
    and validate it.
    """

    graph = ox.graph_from_place(
        PLACE,
        network_type="drive"
    )

    validate_osm(graph)

    return graph


def save_osm(graph):
    """
    Save raw OSM network as GraphML.
    """

    path = Path("data/raw/osm.graphml")

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    ox.save_graphml(
        graph,
        path
    )


def main():

    print("Fetching road network from OpenStreetMap...")

    graph = fetch_osm()

    print("Saving raw network...")

    save_osm(graph)

    print("✅ Raw OSM road network successfully collected and saved!")


if __name__ == "__main__":
    main()