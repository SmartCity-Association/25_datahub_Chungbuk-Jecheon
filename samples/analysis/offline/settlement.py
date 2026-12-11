"""Synthetic prepared infrastructure and facility points."""

from random import Random

import pandas as pd


FACILITIES = {
    'bus': 'm_bus', 'term': 'm_term', 'rail': 'm_rail', 'sch': 'm_sch', 'child': 'm_child',
    'knd': 'm_knd', 'hosp': 'm_hosp', 'clin': 'm_clin', 'senior': 'm_senior', 'park': 'pk_cnt',
    'spts': 'm_spts', 'fit': 'm_fit', 'swim': 'm_swim', 'dojo': 'm_dojo',
}


def generate(out, area):
    rng = Random(313)
    base, points = [], []
    for i, key in enumerate(area):
        pop = rng.randint(4000, 14000)
        total_land = rng.randint(3000000, 14000000)
        agri_ratio = rng.uniform(0.1, 0.8)
        row = dict(key, pop_res_cnt=pop, pop_nat_avg=rng.randint(4000, 20000),
                   pop_age_0_6=round(pop * rng.uniform(0.04, 0.12)),
                   pop_age_20_39=round(pop * rng.uniform(0.15, 0.30)),
                   pop_age_15_64=round(pop * rng.uniform(0.50, 0.69)),
                   pop_age_65p=round(pop * rng.uniform(0.15, 0.25)),
                   card_spend_avg=rng.randint(50000000, 400000000),
                   bzent_cnt=10000 + 710 * (i // 4), whol_prctr_cnt=20000 + 2600 * (i // 4),
                   sum_hhld=rng.randint(500, 2800), weighted_avg_bldg_age=rng.uniform(5, 30),
                   total_land_area=total_land, agri_land_area=total_land * agri_ratio,
                   agri_land_ratio=agri_ratio * 100, m_prk=rng.randint(20, 350),
                   pk_ar=rng.randint(3000, 70000))
        for fac, col in FACILITIES.items():
            row[col] = rng.randint(1, 4)
            for n in range(row[col]):
                points.append(dict(key, cat=fac, name=f'Demo {fac} {i:02}-{n}',
                                   bus_sttn_id=f'{i+1:04}{n:02}' if fac == 'bus' else None,
                                   lat=35.0 + i / 1000 + n / 10000,
                                   lot=128.0 + i / 1000 + n / 10000))
        base.append(row)
    cache = out / 'cache'
    cache.mkdir()
    pd.DataFrame(base).to_parquet(cache / 'df_krihs_input.parquet', index=False)
    pd.DataFrame(points).to_parquet(cache / 'df_infra_points.parquet', index=False)
