import networkx as nx

def validate_osm(graph):
    """
    Validate OpenStreeptMap graph.
    """
    if not isinstance(graph, nx.MultiDiGraph):
        raise TypeError("OSM graph must be a network MultiDiGraph.")

    if len(graph.nodes) == 0:
        raise ValueError("OSM graph contains no nodes.")

    if len(graph.edges) == 0:
        raise ValueError("OSM graph contains no edges.")

    print("OSM validation passed.")

    return True