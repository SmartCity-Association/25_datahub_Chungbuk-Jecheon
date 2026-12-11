"""Synthetic annual population index and model feature tables."""

from random import Random

import pandas as pd


DRIVERS = {
    'youth_pop_rt': (0.04, 0.20), 'young_pop_rt': (0.10, 0.30),
    'middle_pop_rt': (0.32, 0.59), 'elderly_pop_rt': (0.09, 0.37),
    'nat_pop_inc_rt': (-2.5, 1.8), 'soc_pop_inc_rt': (-2.5, 3.0),
    'one_psn_hh_rt': (0.15, 0.48), 'rgst_frgnr_rt': (0.01, 0.20),
    'biz_dens': (3.0, 80.0), 'emp_rt': (0.25, 0.72), 'has_apt': (0, 1),
    'deal_amt_per_sqm': (50.0, 500.0), 'public_transit_rt': (0.02, 0.45),
    'childcare_kndrgtn_per_1k_under_6': (1.0, 50.0), 'emh_school_per_1k_7_to_18': (1.0, 15.0),
    'medical_facility_per_1k': (0.1, 9.0), 'snr_wlfr_fclt_per_1k_elderly': (0.3, 18.0),
    'park_ar_per_capita': (1.0, 100.0), 'sports_facility_per_1k': (0.2, 8.0),
    'extinction_risk_idx': (0.2, 1.4),
}


def generate(out, area):
    rng = Random(417)
    directory = out / 'intermediate'
    directory.mkdir()

    def draw(bounds, vitality):
        lo, hi = bounds
        return lo + (hi - lo) * (0.14 + 0.70 * vitality + rng.random() * 0.14)

    def index(v):
        return {
            'pop_cagr': draw((-4, 4), v), 'child_pop_rt': draw((0.06, 0.23), v),
            'elderly_pop_rt': draw((0.09, 0.40), 1-v), 'crd_brth_rt': draw((1.0, 12.0), v),
            'youth_nt_mvmn_rt': draw((-0.10, 0.12), v), 'pop_density': draw((50, 18000), v),
            'fsc_indep_rt': draw((6, 85), v), 'daytime_pop_cnt': draw((10000, 700000), v),
        }

    national = []
    for i in range(160):
        row = index(rng.random())
        people = round(draw((10000, 700000), rng.random()))
        national.append(dict(sigun_cd=f'{70000+i:05}', ctpv_nm=f'DemoProvince-{i%8}',
                             sigun_nm=f'DemoCity-{i:03}', total_pop=people,
                             child_cnt=round(people * row['child_pop_rt']),
                             elderly_cnt=round(people * row['elderly_pop_rt']),
                             ldcgar=round(1e6 * people / row['pop_density']),
                             inflow_pop=round(people * rng.uniform(0.03, 0.13)),
                             outflow_pop=round(people * rng.uniform(0.03, 0.13)), **row))
    pd.DataFrame(national).to_parquet(directory / 'kr_pdi_weight_dataset.parquet', index=False)
    city_keys = {r['sgg_cd']: r for r in area}
    for level, locations in (('emd', area), ('sg', list(city_keys.values())),
                             ('total', [area[0]])):
        indicators, drivers = [], []
        for year in range(2020, 2026):
            for i, r in enumerate(locations):
                key = dict(ctpv_nm=r['ctpv_nm'], sigun_nm=r['sgg_nm'], crtr_yr=year)
                if level == 'emd':
                    key['emd_nm'] = r['emd_nm']
                vitality = ((i * 17 + (year-2020) * 6) % 101) / 100
                row = index(vitality)
                people = round(draw((2000, 19000) if level == 'emd' else (15000, 570000), rng.random()))
                indicators.append(dict(key, ppltn_cnt=people, child_pop=round(people * row['child_pop_rt']),
                                       elderly_pop=round(people * row['elderly_pop_rt']),
                                       brth_reg_cnt=round(people * row['crd_brth_rt'] / 1000),
                                       inflow_pop=round(people * rng.uniform(0.03, 0.13)),
                                       outflow_pop=round(people * rng.uniform(0.03, 0.13)), **row))
                features = {name: draw(bounds, rng.random()) for name, bounds in DRIVERS.items()}
                features['young_pop_rt'] = draw(DRIVERS['young_pop_rt'], vitality)
                features['elderly_pop_rt'] = draw(DRIVERS['elderly_pop_rt'], 1-vitality)
                features['has_apt'] = int((i + year) % 5 != 0)
                elderly = round(people * features['elderly_pop_rt'])
                under_six = round(people * rng.uniform(0.03, 0.1))
                school_age = round(people * rng.uniform(0.07, 0.16))
                households = round(people * rng.uniform(0.36, 0.60))
                trips = round(people * rng.uniform(0.8, 2.5))
                births = round(people * row['crd_brth_rt'] / 1000)
                features.update(
                    total_pop=people, youth_pop=round(people * features['youth_pop_rt']),
                    young_pop=round(people * features['young_pop_rt']),
                    middle_pop=round(people * features['middle_pop_rt']), elderly_pop=elderly,
                    brth_reg_cnt=births, dth_ersr_cnt=max(0, births - round(people * features['nat_pop_inc_rt'] / 100)),
                    whol_hh_cnt=households, one_psn_hh_cnt=round(households * features['one_psn_hh_rt']),
                    reg_frgnr_cnt=round(people * features['rgst_frgnr_rt']),
                    total_passenger_trvl_qty=trips, public_transit_trvl_qty=round(trips * features['public_transit_rt']),
                    pop_under_6_cnt=under_six, pop_age_7_to_18_cnt=school_age,
                    childcare_kndrgtn_total_cnt=round(under_six * features['childcare_kndrgtn_per_1k_under_6'] / 1000),
                    emh_school_cnt=round(school_age * features['emh_school_per_1k_7_to_18'] / 1000),
                    medical_facility_total_cnt=round(people * features['medical_facility_per_1k'] / 1000),
                    snr_wlfr_fclt_cnt=round(elderly * features['snr_wlfr_fclt_per_1k_elderly'] / 1000),
                    total_park_ar=round(people * features['park_ar_per_capita']),
                    sports_facility_cnt=round(people * features['sports_facility_per_1k'] / 1000),
                    female_20_39_pop=round(elderly * features['extinction_risk_idx']))
                drivers.append(dict(key, **features))
        if level != 'total':
            pd.DataFrame(indicators).to_parquet(directory / f'cb_year_{level}_pdi_data_nafill.parquet', index=False)
        pd.DataFrame(drivers).to_parquet(
            directory / f'cb_year_{level}_extinction_risk_key_drivers_data_nafill.parquet', index=False)
