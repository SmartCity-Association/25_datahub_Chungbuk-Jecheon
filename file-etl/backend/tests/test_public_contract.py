from pathlib import Path
from types import SimpleNamespace


def test_source_schema_and_routes():
    from app.db import Base
    from app.main import app

    paths = app.openapi()["paths"]
    assert "get" in paths["/ngsi-ld/v1/entities"]
    assert "get" in paths["/ngsi-ld/v1/entities/{entity_id}"]
    assert "post" in paths["/api/crawl-sources"]
    tables = set(Base.metadata.tables)
    assert {name for name in tables if not name.startswith("public.")} == {
        "datasrc.datasets", "datasrc.records"
    }
    assert "public.api_key" in tables
    assert all(fk.column is not None for table in Base.metadata.sorted_tables for fk in table.foreign_keys)


def test_sample_to_ngsi_entities():
    from app.etl import normalize_row
    from app.ngsi import entity
    from app.parsers import iter_records

    sample = Path(__file__).resolve().parents[3] / "samples" / "stations.csv"
    mapping = [
        {"source": "station_name", "target": "station_name", "data_type": "string"},
        {"source": "capacity", "target": "capacity", "data_type": "integer"},
    ]
    options = {"source_crs": "EPSG:4326", "longitude_column": "longitude", "latitude_column": "latitude"}
    dataset = SimpleNamespace(id="sample", entity_type="Station")
    capacities = []
    for index, source in enumerate(iter_records(sample, sample.name), 1):
        properties, geometry, _ = normalize_row(source, mapping, options)
        record = SimpleNamespace(entity_id=f"urn:ngsi-ld:Station:sample:{index}", properties=properties, geometry_json=geometry)
        result = entity(record, dataset, None, False, "application/json", None)
        capacities.append(result["capacity"]["value"])
        assert result["type"] == "Station"
        assert result["location"]["type"] == "GeoProperty"
        assert result["sourceDataset"]["object"] == "urn:ngsi-ld:Dataset:sample"
    assert capacities == [12, 8]
