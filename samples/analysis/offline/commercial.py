"""Deterministic synthetic cache for the commercial analysis."""

import json
from pathlib import Path
from random import Random

import geopandas as gpd
import pandas as pd
from pyproj import Transformer
from shapely.geometry import Point, box


INDUSTRIES = [
    ('G', '소매', '47', '소매업', '471', '종합 소매업'),
    ('G', '소매', '47', '소매업', '472', '식료품 소매업'),
    ('I', '음식', '56', '음식점 및 주점업', '561', '음식점업'),
    ('I', '음식', '56', '음식점 및 주점업', '562', '주점 및 비알코올 음료점업'),
    ('R', '여가', '91', '스포츠 및 오락 서비스업', '911', '스포츠 서비스업'),
    ('R', '여가', '91', '스포츠 및 오락 서비스업', '912', '유원지 및 기타 오락관련 서비스업'),
]
DAYS = '월화수목금토일'
AGES = ('20대', '30대', '40대', '50대', '60대', '70대')
PURPOSES = ('출근', '귀가', '관광', '기타')
MONTHS = ('202410', '202411', '202412', '202510', '202511', '202512')
FACILITIES = ('gdf_market', 'gdf_mall', 'gdf_univ', 'gdf_hospital', 'gdf_clinic',
              'gdf_pharmacy', 'gdf_sports', 'bus_stop_joined', 'rail_joined', 'terminal_joined',
              'parking_joined')
AGE_PROFILE = ((0, 1), (1, 2), (3, 4, 5), (), (), ())
HOUR_PROFILE = ((1, 19), (15,), (8,), (12,), (), ())
ONE_PERSON_SHARE = (0.52, 0.13, 0.27, 0.29, 0.31, 0.33)


def generate(out, area):
    rng = Random(432)
    cache = out / 'cache'
    living = out / 'living'
    for directory in (cache / 'card', cache / 'mvmn', living):
        directory.mkdir(parents=True)

    def write(name, rows):
        pd.DataFrame(rows).to_parquet(cache / (name + '.parquet'), index=False)

    def write_geo(name, rows):
        gpd.GeoDataFrame(rows, geometry='geometry', crs=5179).to_parquet(cache / (name + '.parquet'), index=False)

    grids, stores, pop, hh, foreigners = [], [], [], [], []
    facilities = {kind: [] for kind in FACILITIES}
    card, movements, people = ({ym: [] for ym in MONTHS} for _ in range(3))
    to_wgs = Transformer.from_crs(5179, 4326, always_xy=True)
    for i, region in enumerate(area):
        code = region['mois_dong_cd']
        profile = i % 6
        x0, y0 = 850000 + (i % 13) * 2300, 1720000 + (i // 13) * 2300
        size = 500 + (i % 7) * 40
        grid_indices = []
        for bx, by in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            x, y = x0 + bx * size / 2, y0 + by * size / 2
            grid_indices.append(len(grids))
            grids.append(dict(ADMDONG_CD=code, grid_id=f'DemoGrid-{len(grids):04d}',
                              dong_nm=region['emd_nm'], UTM_X=x, UTM_Y=y, grid_area_sqm=size ** 2,
                              geometry=box(x-size/2, y-size/2, x+size/2, y+size/2)))
        for j in range(rng.randint(48, 104)):
            l, ln, m, mn, sub, sn = rng.choice(INDUSTRIES)
            cell = grid_indices[j % len(grid_indices)] if i % 3 else rng.choice(grid_indices[:2])
            grid = grids[cell]
            opened = rng.random() < 0.13
            closed = not opened and rng.random() < 0.14
            kind = '일반음식점' if sub == '561' else '체력단련장업' if sub == '911' else sn
            if j == 0:
                kind = '공연장'
            stores.append(dict(ADMDONG_CD=code, index_right=cell, grid_id=grid['grid_id'],
                               bplc_nm=f'DemoStore-{i:03d}-{j:03d}', tpbiz_nm=kind,
                               lcpmt_ymd=f'{2025 if opened else rng.randint(2017, 2024)}{rng.randint(1, 12):02d}15',
                               clsbiz_ymd='20250915' if closed else None,
                               sals_stts_nm='폐업' if closed else '영업/정상',
                               ksic_l_cd=l, ksic_l_nm=ln, ksic_m_cd=m, ksic_m_nm=mn, ksic_s_cd=sub, ksic_s_nm=sn,
                               geometry=Point(grid['UTM_X'] + rng.randint(-180, 180),
                                              grid['UTM_Y'] + rng.randint(-180, 180))))
        for gender in ('M', 'F'):
            for a, age in enumerate(AGES):
                weight = 4 if a in AGE_PROFILE[profile] else 1
                pop.append(dict(mois_dong_cd=code, gndr=gender, age_group=age, crtr_ym='202512',
                                ppltn_cnt=rng.randint(155, 440) * weight))
        household_count = 1600 + i * 8
        hh.append(dict(mois_dong_cd=code, whol_hh_cnt=household_count,
                       one_psn_hh_cnt=round(household_count * (ONE_PERSON_SHARE[profile] + (i % 13) * 0.003))))
        foreigners.append(dict(mois_dong_cd=code, reg_frgnr_cnt=rng.randint(30, 380)))
        for offset, kind in enumerate(FACILITIES):
            if kind != 'bus_stop_joined' and (i + offset) % (2 + offset % 4):
                continue
            for j in range(rng.randint(1, 3)):
                x, y = x0 + rng.randint(-size, size), y0 + rng.randint(-size, size)
                lon, lat = to_wgs.transform(x, y)
                facilities[kind].append(dict(
                    ADMDONG_CD=code, bplc_nm=f'Demo-{kind}-{i:03d}-{j}', lot=lon, lat=lat,
                    hosp_type='종합병원', bzstat_se_nm='의원', tpbiz_nm='체력단련장업',
                    geometry=Point(x, y)))
        for ym in MONTHS:
            for d, day in enumerate(DAYS):
                header = dict(crtr_ym=ym, dow_nm=day)
                for h in (1, 8, 12, 15, 19):
                    for b, g in enumerate(('M', 'F')):
                        trend = 5 if h in HOUR_PROFILE[profile] else 1
                        people[ym].append(dict(stdr_ym=ym, wkday_nm=day, adstr_dong_cd=code[:8], tmzon_cd=h,
                                               gndr=g, age_group=AGES[(i + d + b) % len(AGES)],
                                               popltn_cnt=rng.randint(60, 650) * trend))
                for k, purpose in enumerate(PURPOSES):
                    other = area[(i + k + 1) % len(area)]
                    outside = (i + d + k) % 5 == 0 or (profile == 4 and purpose == '관광')
                    trend = 6 if (profile, k) in ((3, 0), (4, 2)) else 1
                    movements[ym].append(dict(
                        header, dptre_mois_dong_cd='11000900' if outside else other['mois_dong_cd'][:8],
                        arvl_mois_dong_cd=code[:8], dptre_ctpv_cd='11' if outside else '43',
                        mvmn_prps_nm=purpose, mvmn_ppltn_cnt=(rng.randint(5, 48) + (i % 21)) * trend))
                for k, (l, ln, m, mn, sub, sn) in enumerate(INDUSTRIES):
                    customer = area[(i + 22) % len(area)] if (i + d + k) % 6 == 0 else region
                    n = rng.randint(3, 25)
                    amount = n * rng.randint(3400, 18500) * (1 + ((i * 3 + k) % 13))
                    if (profile == 0 and l in ('I', 'R')) or (profile == 1 and l == 'G'):
                        amount *= 3
                    if (profile == 3 and d < 5) or (profile == 4 and d >= 5):
                        amount *= 2
                    category = '식품' if profile == 2 and sub == '472' else ln
                    card[ym].append(dict(
                        header, mois_dong_cd=code, ry_l_cd=l, ry_l_nm=category, ry_m_cd=m, ry_s_cd=sub,
                        ksic_lclsf_cd=l, ksic_lclsf_nm=ln, ksic_mclsf_cd=m, ksic_mclsf_nm=mn,
                        ksic_sclsf_cd=sub, ksic_sclsf_nm=sn, cust_sgg_cd=customer['sgg_cd'],
                        cust_sgg_nm=customer['sgg_nm'], cust_ctpv_cd='43', gndr=('M', 'F')[(k + d) % 2],
                        age_group=AGES[(k + d) % len(AGES)], utztn_amt=amount, utztn_nocs=n))

    write_geo('gdf_grid', grids)
    write_geo('store_joined', stores)
    write('df_pop', pop)
    write('df_hh', hh)
    write('df_frgnr', foreigners)
    write('df_dong_master', area)
    for kind, rows in facilities.items():
        write_geo(kind, rows)
    for ym in MONTHS:
        write(f'card/card_{ym}', card[ym])
        write(f'mvmn/mvmn_{ym}', movements[ym])
        pd.DataFrame(people[ym]).to_parquet(living / f'native_pop_{ym}.parquet', index=False)

    reference = json.loads(Path('/app/config/tscore_base.example.json').read_text(encoding='utf-8'))
    scales = [(850, 420), (260, 180), (145_000_000, 75_000_000), (2_500_000, 1_800_000),
              (14, 7), (85, 10), (35, 20), (25, 15), (0.82, 0.18), (0.48, 0.30)]
    for entry, (mean, std) in zip(reference.values(), scales, strict=True):
        entry.update(mean=mean, std=std, ref_date='2025-01-01')
    (out / 'tscore_base.json').write_text(json.dumps(reference, ensure_ascii=False, indent=2) + '\n',
                                         encoding='utf-8')
