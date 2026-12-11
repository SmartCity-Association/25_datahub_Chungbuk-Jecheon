from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
import re

REFERENCE_NAME = 'current_db_reproduction_regions_20261106.json'
REGION_FIELDS = frozenset(('adstr_dong_cd','ctpv_nm','sg_cd','sg_nm','sgg_nm','emd_nm','stdg_dong_cd'))
FACILITY_KEYS = {
    'tn_city_park_stat': ('mng_no','park_nm','road_nm_addr','lotno_addr'),
    'tn_trdit_market_stat': ('mrkt_nm','road_nm_addr','lotno_addr'),
    'tn_lcl_gov_large_store_stat': ('mng_no','bplc_nm','lotno_addr','road_nm_addr'),
}
AREA_FIELDS = ('ctpv_cd','ctpv_nm','sg_cd','sg_nm','sgg_cd','sgg_nm','adstr_dong_cd','adstr_dong_nm')


def text(value):
    return '' if value is None else str(value).strip()


def facility_key(table, row):
    return json.dumps([text(row.get(k)) for k in FACILITY_KEYS[table]],ensure_ascii=False,separators=(',',':'))


def province_key(value):
    return {'강원도':'강원','강원특별자치도':'강원','전라북도':'전북','전북특별자치도':'전북'}.get(text(value),text(value))


def name_key(value):
    return re.sub(r'[\s·ㆍ・.]|제(?=\d)', '',text(value))


def district_keys(province, city, district):
    if province=='세종특별자치시':
        return ('',)
    district=text(district)
    city=text(city)
    combined=district if not city or district.startswith(city) or city==district else city+' '+district
    return tuple(dict.fromkeys((name_key(combined),name_key(district.split()[-1] if district else city))))


class RegionBaseline:
    def __init__(self, reference_root, file_name=REFERENCE_NAME, *, label_overrides=()):
        path=Path(reference_root)/file_name
        if not path.is_file():
            raise FileNotFoundError(f'Required geographic baseline reference missing: {path}')
        data=json.loads(path.read_text(encoding='utf-8'))
        self.facilities=data['facilities']
        self.label_overrides=tuple(label_overrides)
        for rule in self.label_overrides:
            if not all(isinstance(rule.get(k),str) and rule[k].strip() for k in ('province','district','source_emd','baseline_emd')):
                raise ValueError('OD label override requires explicit area names')
            if not isinstance(rule.get('years'),list) or not all(isinstance(y,str) and re.fullmatch(r'\d{4}',y) for y in rule['years']):
                raise ValueError('OD label override requires explicit four-digit years')
        for table,entries in self.facilities.items():
            if table not in FACILITY_KEYS:
                raise ValueError('Unknown facility baseline table')
            for patch in entries.values():
                if set(patch)-REGION_FIELDS:
                    raise ValueError('Geographic baseline must not contain business measures')
        self.areas=defaultdict(list)
        for row in data['od_areas']:
            if set(row)-{'year',*AREA_FIELDS}:
                raise ValueError('OD geographic reference must not contain trip quantities')
            for district in district_keys(row['ctpv_nm'],row['sg_nm'],row['sgg_nm']):
                key=(row['year'],province_key(row['ctpv_nm']),district,name_key(row['adstr_dong_nm']))
                values=tuple(row[n] for n in AREA_FIELDS)
                if values not in self.areas[key]:
                    self.areas[key].append(values)
        self.counts=Counter()
        self.unresolved=[]

    def facility(self, table, row):
        if table not in FACILITY_KEYS:
            return row
        patch=self.facilities.get(table,{}).get(facility_key(table,row))
        if patch is None:
            return row
        self.counts['facility_hits']+=1
        result=dict(row)
        result.update({k:v for k,v in patch.items() if k in result})
        return result

    def od_area(self, zone_no, province, district, emd, *, admin_code=None, reference_ymd=None):
        year=text(reference_ymd)[:4]
        lookup_emd=emd
        for rule in self.label_overrides:
            if (year in rule['years'] and province_key(province)==province_key(rule['province'])
                and name_key(district)==name_key(rule['district']) and name_key(emd)==name_key(rule['source_emd'])):
                lookup_emd=rule['baseline_emd']
                self.counts['od_approved_label_override_hits']+=1
                break
        candidates=[]
        for key_district in district_keys(province,'',district):
            key=(year,province_key(province),key_district,name_key(lookup_emd))
            for area in self.areas.get(key,[]):
                if area not in candidates:
                    candidates.append(area)
        if len(candidates)>1 and admin_code:
            raw=re.sub(r'\.0+$','',text(admin_code))
            raw=raw+'00' if len(raw)==8 else raw
            exact=[r for r in candidates if r[6]==raw]
            if len(exact)==1:
                candidates=exact
        if len(candidates)==1:
            self.counts['od_area_hits']+=1
            return candidates[0]
        self.counts['od_area_unresolved']+=1
        if len(self.unresolved)<50:
            self.unresolved.append(dict(year=year,zone=zone_no,province=province,district=district,emd=emd,source_admin_code=admin_code,candidate_count=len(candidates)))
        return None

    def od_hierarchy(self, province, district, reference_ymd):
        candidates=set()
        for key_district in district_keys(province,'',district):
            for key,areas in self.areas.items():
                if key[:3]==(text(reference_ymd)[:4],province_key(province),key_district):
                    candidates.update(area[:6] for area in areas)
        if len(candidates)==1:
            self.counts['od_hierarchy_only_hits']+=1
            return next(iter(candidates))
        return None
