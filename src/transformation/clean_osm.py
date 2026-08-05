"""
OSM Data Transformation

Author:
Data African

Description:
Transform the raw OpenStreetMap road network
into a clean dataset ready for storage and analysis.
"""

from pathlib import Path

import osmnx as ox


def load_osm():
    """
    Load the raw OSM graph from disk.
    """

    path = Path("data/raw/osm.graphml")

    graph = ox.load_graphml(path)

    return graph


def transform_osm(graph):
    """
    Convert the graph into GeoDataFrames.
    """

    nodes, edges = ox.graph_to_gdfs(graph)

    return nodes, edges

def clean_edges(edges):
    """
    Keep useful road attributes.
    """

    columns = [
        "highway",
        "name",
        "length",
        "maxspeed",
        "lanes",
        "oneway",
        "geometry",
    ]

    existing_columns = [
        col for col in columns
        if col in edges.columns
    ]

    edges = edges[existing_columns].copy()

    # Convert list values into strings
    for column in ["highway", "name", "maxspeed", "lanes"]:
        if column in edges.columns:
            edges[column] = edges[column].apply(
                lambda x: ", ".join(map(str, x))
                if isinstance(x, list)
                else x
            )

    return edges


def save_processed(edges):
    """
    Save the cleaned road network.
    """

    output = Path("data/processed")
    output.mkdir(parents=True, exist_ok=True)

    output_file = output / "osm_roads.parquet"

    edges.to_parquet(
        output_file,
        index=False,
    )


def main():

    print("Loading raw OSM graph...")

    graph = load_osm()

    print("Transforming graph...")

    nodes, edges = transform_osm(graph)

    print(f"Nodes loaded : {len(nodes)}")
    print(f"Edges loaded : {len(edges)}")

    print("Cleaning road network...")

    edges = clean_edges(edges)

    print("Saving processed dataset...")

    save_processed(edges)

    print("✅ OSM transformation completed successfully!")


if __name__ == "__main__":
    main()

