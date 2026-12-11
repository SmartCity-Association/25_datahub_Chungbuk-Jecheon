package egovframework.smartcity.datamart;

import java.sql.Connection;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.SortedSet;
import java.util.TreeSet;

/** POI tables have different time grains and must not share a month filter. */
final class TourismReader {
    static final String MONTHLY = "tn_poi_ym_dlylvng_ppltn_crcd_use_stats";
    static final String HOURLY = "tn_poi_tmzon_dlylvng_ppltn_stats";
    static final String DEMOGRAPHICS = "tn_poi_crcd_use_ppltn_chrc_stats";
    static final String INDUSTRIES = "tn_poi_ksic_crcd_use_stats";
    static final String SUMMARY = "tn_poi_vtlty_type_anls_rslt";
    static final String CCTV = "tn_poi_day_cctv_vhcl_stats";
    private static final String[] TABLES = { MONTHLY, HOURLY, DEMOGRAPHICS, INDUSTRIES, SUMMARY, CCTV };
    private static final String[] KEYS = { "monthly", "hourly", "demographics", "industries", "summary", "cctvDaily" };
    private static final String[] COLUMNS = {
        "poi_nm,poi_clsf_nm,crtr_ym,wkdy_wknd_se_nm,dlylvng_ppltn_cnt,rsdnt_crcd_use_amt,vstr_crcd_use_amt",
        "poi_nm,poi_clsf_nm,tmzon_cd,wkdy_wknd_se_nm,avg_dlylvng_ppltn_cnt",
        "poi_nm,poi_clsf_nm,crtr_ym,wkdy_wknd_se_nm,dmnsn_se_cd,dmnsn_vl,crcd_use_amt,crcd_use_nocs",
        "poi_nm,poi_clsf_nm,rsdnt_vstr_se_cd,ksic_sclsf_nm,crcd_use_amt,crcd_use_amt_rt",
        "poi_nm,poi_clsf_nm,dlylvng_ppltn_wknd_rt,vstr_crcd_use_amt_wknd_rt,vtlty_type_nm,crcd_use_sls_amt",
        "poi_nm,poi_clsf_nm,cctv_nm,crtr_ymd,wkdy_wknd_se_nm,vhcl_cntom",
    };
    private static final String[] ORDER = {
        "poi_nm,poi_clsf_nm,crtr_ym,wkdy_wknd_se_nm",
        "poi_nm,poi_clsf_nm,tmzon_cd,wkdy_wknd_se_nm",
        "poi_nm,poi_clsf_nm,crtr_ym,wkdy_wknd_se_nm,dmnsn_se_cd,dmnsn_vl",
        "poi_nm,poi_clsf_nm,rsdnt_vstr_se_cd,ksic_sclsf_nm",
        "poi_nm,poi_clsf_nm",
        "poi_nm,poi_clsf_nm,crtr_ymd,cctv_nm",
    };
    private static final int[] LIMITS = { 10000, 10000, 100000, 50000, 1000, 100000 };

    private TourismReader() { }

    static Map<String, Object> read(Connection c, PortalRegion region, String targetName) throws SQLException {
        Map<String, Object> out = new LinkedHashMap<>();
        Map<String, Object> meta = new LinkedHashMap<>();
        Map<String, Object> tablePeriods = new LinkedHashMap<>();
        SortedSet<String> allPeriods = new TreeSet<>();
        SortedSet<String> cctvPeriods = new TreeSet<>();
        out.put("meta", meta);
        for (int i = 0; i < TABLES.length; i++) {
            String sql = "SELECT " + COLUMNS[i] + " FROM " + TABLES[i] + " t WHERE " + region.tourismFilter()
                + (targetName == null ? "" : " AND poi_nm=?") + " ORDER BY " + ORDER[i];
            List<Map<String, Object>> values = query(c, sql, LIMITS[i], targetName == null ? new Object[0] : new Object[] { targetName });
            if (i == 4 && values.isEmpty()) {
                throw new DatamartException(404, "DATAMART_NO_DATA", "해당 조건의 제공 데이터가 없습니다.");
            }
            out.put(KEYS[i], values);
            if (i == 0 || i == 2) {
                SortedSet<String> periods = new TreeSet<>();
                for (Map<String, Object> row : values) periods.add(row.get("crtr_ym").toString());
                tablePeriods.put(TABLES[i], new ArrayList<>(periods));
                allPeriods.addAll(periods);
            } else if (CCTV.equals(TABLES[i])) {
                SortedSet<String> dates = new TreeSet<>();
                for (Map<String, Object> row : values) {
                    String date = row.get("crtr_ymd").toString();
                    dates.add(date);
                    cctvPeriods.add(date.substring(0, 6));
                }
                tablePeriods.put(TABLES[i], new ArrayList<>(dates));
            } else tablePeriods.put(TABLES[i], null);
        }
        out.put("periods", new ArrayList<>(allPeriods));
        out.put("cctvPeriods", new ArrayList<>(cctvPeriods));
        meta.put("source", DatamartService.databaseSource(c));
        meta.put("service", "commerce");
        meta.put("dataset", "jecheon_tourism");
        meta.put("targetName", targetName);
        meta.put("period", null);
        meta.put("periodKind", "mixed_observation_periods");
        meta.put("periodDescription", "월별·인구특성은 기준연월, CCTV는 기준일자를 사용합니다. CCTV 관측기간은 생활인구·카드매출과 별도입니다. 시간대·업종·유형은 원천에 개별 기준연월이 없는 분석기간 집계입니다.");
        meta.put("tablePeriods", tablePeriods);
        meta.put("units", units());
        Map<String, Object> descriptions = new LinkedHashMap<>();
        descriptions.put("monthly.dlylvng_ppltn_cnt", "월별 평일·주말 그룹의 원천 생활인구 수치 합계이며 순방문자 수나 일평균이 아닙니다.");
        descriptions.put("hourly.avg_dlylvng_ppltn_cnt", "분석기간의 시간대·평일주말별 생활인구 평균입니다.");
        descriptions.put("demographics.dmnsn_se_cd", "성별(gndr)과 연령별(age)은 별도 분포입니다. 두 분포를 합산하지 않습니다.");
        descriptions.put("summary.crcd_use_sls_amt", "분석기간 전체 카드 매출이며 원천 단위 억원을 유지합니다.");
        descriptions.put("summary.vstr_crcd_use_amt_wknd_rt", "방문자 카드 금액 중 주말 비율입니다. 방문자 자료가 없으면 전체 카드 금액 기준으로 대체한 원천 분석값입니다.");
        descriptions.put("cctvDaily.vhcl_cntom", "CCTV 관측지점별 일 통과 차량 대수입니다. 여러 관측지점 합계는 고유 방문차량 수가 아니며, 관측값이 없는 날짜와 대상지는 0으로 채우지 않습니다.");
        meta.put("measureDescriptions", descriptions);
        DatamartService.addImportMetadata(c, meta, TABLES);
        return out;
    }

    private static Map<String, Object> units() {
        Map<String, Object> units = new LinkedHashMap<>();
        for (String field : new String[] { "monthly.rsdnt_crcd_use_amt", "monthly.vstr_crcd_use_amt", "demographics.crcd_use_amt", "industries.crcd_use_amt" }) units.put(field, "원");
        units.put("monthly.dlylvng_ppltn_cnt", "명");
        units.put("hourly.avg_dlylvng_ppltn_cnt", "명");
        units.put("demographics.crcd_use_nocs", "건");
        units.put("summary.crcd_use_sls_amt", "억원");
        for (String field : new String[] { "industries.crcd_use_amt_rt", "summary.dlylvng_ppltn_wknd_rt", "summary.vstr_crcd_use_amt_wknd_rt" }) units.put(field, "%");
        units.put("cctvDaily.vhcl_cntom", "대");
        return units;
    }

    private static List<Map<String, Object>> query(Connection c, String sql, int maximum, Object... args) throws SQLException {
        List<Map<String, Object>> result = DatamartService.rows(c, sql, maximum, args);
        // Preserve the named snake_case contract across JDBC drivers that fold
        // unquoted column labels to uppercase. Decimal and null values are untouched.
        for (int i = 0; i < result.size(); i++) {
            Map<String, Object> row = new LinkedHashMap<>();
            for (Map.Entry<String, Object> entry : result.get(i).entrySet()) row.put(entry.getKey().toLowerCase(Locale.ROOT), entry.getValue());
            result.set(i, row);
        }
        return result;
    }
}
