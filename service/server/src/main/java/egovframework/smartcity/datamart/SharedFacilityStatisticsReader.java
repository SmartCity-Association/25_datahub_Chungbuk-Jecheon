package egovframework.smartcity.datamart;

import java.math.BigDecimal;
import java.sql.Connection;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Counts the same valid, region-linked common facilities shown by commerce maps. */
final class SharedFacilityStatisticsReader {
    private static final List<String> TYPES = Arrays.asList("bus", "rail", "terminal", "parking", "sports");
    private static final String[] LABELS = {"버스정류장", "철도역", "터미널", "주차장", "체육시설"};
    private static final int[] ORDER = {7, 8, 9, 10, 12};

    private SharedFacilityStatisticsReader() { }

    static List<Map<String, Object>> read(Connection c, PortalRegion region, String commercePeriod, String commonPeriod,
            String dong, String sigun, boolean aggregate) throws SQLException {
        Map<String, String> regions = new LinkedHashMap<>();
        List<Map<String, Object>> regionRows = DatamartService.rows(c,
            "SELECT mois_dong_cd,sigun_cd FROM " + region.from(DatamartService.CO_REGION) + " WHERE crtr_ym=? ORDER BY mois_dong_cd", 1000, commercePeriod);
        if (regionRows.isEmpty()) throw new DatamartException(503, "COMMON_FACILITY_REGIONS_UNAVAILABLE", "시설 집계의 지역 자료를 불러올 수 없습니다.");
        for (Map<String, Object> row : regionRows) {
            String code = String.valueOf(row.get("mois_dong_cd"));
            String city = String.valueOf(row.get("sigun_cd"));
            if ((dong == null || dong.equals(code)) && (sigun == null || sigun.equals(city))) regions.put(code, city);
        }
        List<Map<String, Object>> common = DatamartService.rows(c,
            "SELECT f.* FROM " + region.from(DatamartService.ST_FACILITY, "f")
                + " WHERE f.crtr_ym=? AND f.fclt_type_cd IN ('bus','rail','term','prk','spts','fit','swim','dojo') ORDER BY f.fclt_pstn_sn",
            20000, commonPeriod);
        if (common.isEmpty()) throw new DatamartException(503, "COMMON_FACILITIES_UNAVAILABLE", "공통 시설 자료를 불러올 수 없습니다.");
        Map<String, long[]> counts = new LinkedHashMap<>();
        for (String code : regions.keySet()) counts.put(code, new long[TYPES.size()]);
        for (Map<String, Object> facility : common) {
            String code = String.valueOf(facility.get("mois_dong_cd"));
            if (!counts.containsKey(code) || !SharedFacilitiesReader.valid(facility)) continue;
            String type = String.valueOf(facility.get("fclt_type_cd"));
            type = "prk".equals(type) ? "parking" : "term".equals(type) ? "terminal"
                : Arrays.asList("spts", "fit", "swim", "dojo").contains(type) ? "sports" : type;
            counts.get(code)[TYPES.indexOf(type)]++;
        }
        List<Map<String, Object>> result = new ArrayList<>();
        if (aggregate && !counts.isEmpty()) {
            long[] total = new long[TYPES.size()];
            for (long[] values : counts.values()) for (int i = 0; i < total.length; i++) total[i] += values[i];
            append(result, commonPeriod, null, null, total);
        } else {
            for (Map.Entry<String, long[]> entry : counts.entrySet()) append(result, commonPeriod, entry.getKey(), regions.get(entry.getKey()), entry.getValue());
        }
        return result;
    }

    private static void append(List<Map<String, Object>> result, String period, String dong, String sigun, long[] values) {
        for (int i = 0; i < TYPES.size(); i++) {
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("crtr_ym", period);
            if (dong != null) { row.put("mois_dong_cd", dong); row.put("sigun_cd", sigun); }
            row.put("dstb_type_cd", "fac_cnt"); row.put("dstb_artcl_cd", TYPES.get(i));
            row.put("artcl_nm", LABELS[i]); row.put("indct_seq", ORDER[i]); row.put("dstb_nvl", BigDecimal.valueOf(values[i]));
            row.put("source_table", DatamartService.ST_FACILITY);
            result.add(row);
        }
    }
}
