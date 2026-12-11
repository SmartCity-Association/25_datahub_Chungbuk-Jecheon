"""Generate a deterministic fixture for the welfare model; no external inputs."""

import argparse
import json
from pathlib import Path
from random import Random

import geopandas as gpd
import pandas as pd
from shapely.geometry import box


def generate(out, contract):
    rng = Random(271)
    regions = {}
    for row in json.loads(contract.read_text(encoding='utf-8'))['regional_hierarchy']:
        regions.setdefault(row['sigun_cd'], (row['sgg_prefix'], row['sigun_nm']))
    assert len(regions) == 11
    regions = list(regions.values())

    base, history, population, bus, geometry, living = [], [], [], [], [], []
    for i in range(153):
        prefix, city = regions[i // 14]
        code = f'{prefix}{900 + i % 14:03d}00'
        # The core needs this public place-name pair for a legacy code alias.
        dong = '\ub300\uc18c\uc74d' if prefix == '43770' and i % 14 == 0 else f'Demo-{i + 1:03d}'
        y, x = divmod(i, 17)
        px, py = 100025 + 50 * x, 200025 + 50 * y
        geometry.append(box(px - 25, py - 25, px + 25, py + 25))

        area = round(rng.uniform(0.5, 5.0), 3)
        excluded = round(rng.uniform(0.05, 0.35), 3)
        base.append(dict(adstr_dong_cd=code, sgg_nm=city, emd_nm=dong,
                         excl_land_pct=100 * excluded, living_area_km2=area * (1 - excluded)))

        cluster = x < 5 and y < 5
        total = rng.randint(2600, 9500)
        ratio = rng.uniform(0.12, 0.24) + 0.11 * cluster + 0.12 * (i % 31 == 0)
        older = round(total * ratio)
        history.append(dict(adstr_dong_cd=code, yr=2015, pop_tot=round(total * 1.12),
                            pop_65=round(older / rng.uniform(1.28, 1.60))))
        for year, residents, seniors in ((2020, round(total * 1.06), round(older / rng.uniform(1.06, 1.40))),
                                         (2025, total, older)):
            households = round(residents / 2.3)
            population.append(dict(sigun_nm=city, emd_nm=dong, crtr_yr=year, total_pop=residents,
                                   elderly_pop=seniors, whol_hh_cnt=households,
                                   one_psn_hh_cnt=round(households * rng.uniform(0.2, 0.5)),
                                   snr_wlfr_fclt_cnt=rng.randint(1, 9),
                                   medical_facility_total_cnt=rng.randint(2, 15)))
        bus.append(dict(mois_dong_cd=code, m_bus=rng.randint(3, 24)))

        for year, hours in ((2024, 8784), (2025, 8760)):
            avg_total = rng.randint(40, 140)
            avg_older = round(avg_total * rng.uniform(0.12, 0.45))
            living.append(dict(YEAR=year, X=px, Y=py, ADMI_CD=code[:8], HOURS=hours,
                               AVG_TOTAL=avg_total, AVG_65=avg_older,
                               SUM_TOTAL=avg_total * hours, SUM_65=avg_older * hours))

    seed = out / 'seed'
    seed.mkdir(parents=True)
    dongs = pd.DataFrame(base)
    dongs.to_parquet(seed / 'dong_base.parquet', index=False)
    pd.DataFrame(history).to_parquet(seed / 'pop_year.parquet', index=False)
    geo = gpd.GeoDataFrame(dongs[['adstr_dong_cd', 'sgg_nm']], geometry=geometry, crs='EPSG:5179')
    geo.to_parquet(seed / 'gdf_dong.parquet', index=False)
    geo[['sgg_nm', 'geometry']].dissolve('sgg_nm').reset_index().to_parquet(seed / 'gdf_sgg.parquet', index=False)
    meta = dict(analysis_year=2025, base_year=2020, trend_years=[2015, 2020, 2025],
                counts={}, source='synthetic_demo_only')
    (seed / 'meta.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
    pd.DataFrame(population).to_parquet(out / 'shared_population.parquet', index=False)
    pd.DataFrame(bus).to_parquet(out / 'shared_settlement.parquet', index=False)
    pd.DataFrame(living).to_parquet(out / 'annual_living.parquet', index=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New directory for generated inputs')
    parser.add_argument('--contract', type=Path, default=Path('/app/config/elderly_welfare_contract.json'))
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new directory; existing files are not overwritten.')
    generate(args.output, args.contract)
