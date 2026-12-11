from __future__ import annotations


def geographic_geometry_comparison(left_ewkt, right_ewkt, tolerance_degrees=1e-12):
    """Compare WGS84 geometry without rewriting its stored coordinates."""
    from shapely import from_wkt, normalize
    if not 0<=tolerance_degrees<=1e-10:
        raise ValueError('A bounded degree tolerance is required')
    if left_ewkt is None or right_ewkt is None:
        return dict(exact=left_ewkt==right_ewkt,within_tolerance=left_ewkt==right_ewkt,maximum_distance_degrees=None)
    left_srid,left_wkt=left_ewkt.split(';',1)
    right_srid,right_wkt=right_ewkt.split(';',1)
    if left_srid!='SRID=4326' or right_srid!='SRID=4326':
        raise ValueError('Degree tolerance is only applicable to SRID=4326')
    left,right=normalize(from_wkt(left_wkt)),normalize(from_wkt(right_wkt))
    exact=left.equals_exact(right,0)
    accepted=left.geom_type==right.geom_type and left.is_valid and right.is_valid and left.equals_exact(right,tolerance_degrees)
    return dict(exact=exact,within_tolerance=accepted,maximum_distance_degrees=left.hausdorff_distance(right))
