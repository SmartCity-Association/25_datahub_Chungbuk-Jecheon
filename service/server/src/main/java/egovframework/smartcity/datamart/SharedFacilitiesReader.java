package egovframework.smartcity.datamart;

import java.sql.Connection;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** The two dashboards use the same supplied transport and sports facility list. */
final class SharedFacilitiesReader {
    private static final List<String> SHARED_TYPES = Arrays.asList("bus", "rail", "terminal", "parking", "sports");
    private static final String SIGUN = "CASE WHEN SUBSTRING(f.mois_dong_cd,1,5) IN ('43111','43112','43113','43114') THEN '43110' ELSE SUBSTRING(f.mois_dong_cd,1,5) END";

    private SharedFacilitiesReader() {}

    static List<Map<String, Object>> commerce(Connection c, PortalRegion region, String commercePeriod, String commonPeriod, String sigun) throws SQLException {
        List<Object> args = new ArrayList<>(Collections.singletonList(commercePeriod));
        String sql = "SELECT f.* FROM " + region.from(DatamartService.CO_FACILITY, "f") + " WHERE f.crtr_ym=?";
        if (sigun != null) { sql += " AND f.sigun_cd=?"; args.add(sigun); }
        List<Map<String, Object>> result = new ArrayList<>();
        for (Map<String, Object> row : DatamartService.rows(c, sql + " ORDER BY f.fclt_id", 20000, args.toArray())) {
            if (!SHARED_TYPES.contains(row.get("fclt_type_cd"))) result.add(row);
        }

        args = new ArrayList<>(Collections.singletonList(commonPeriod));
        sql = "SELECT f.*, " + SIGUN + " AS sigun_cd FROM " + region.from(DatamartService.ST_FACILITY, "f")
            + " WHERE f.crtr_ym=? AND f.fclt_type_cd IN ('bus','rail','term','prk','spts','fit','swim','dojo')";
        if (sigun != null) { sql += " AND " + SIGUN + "=?"; args.add(sigun); }
        for (Map<String, Object> source : DatamartService.rows(c, sql + " ORDER BY f.fclt_pstn_sn", 20000, args.toArray())) {
            String code = String.valueOf(source.get("fclt_type_cd"));
            String type = "prk".equals(code) ? "parking" : "term".equals(code) ? "terminal"
                : Arrays.asList("spts", "fit", "swim", "dojo").contains(code) ? "sports" : code;
            Map<String, Object> row = new LinkedHashMap<>(source);
            row.put("fclt_id", "shared:" + commonPeriod + ":" + source.get("fclt_pstn_sn"));
            row.put("source_table", DatamartService.ST_FACILITY);
            row.put("source_fclt_type_cd", code);
            row.put("fclt_type_cd", type);
            row.put("fclt_knd_nm", source.get("fclt_type_nm"));
            row.put("fclt_type_nm", "sports".equals(type) ? "체육시설" : source.get("fclt_type_nm"));
            row.put("fclt_group_nm", "sports".equals(type) ? "문화·체육" : "교통");
            row.put("coord_vld_yn", valid(source) ? "Y" : "N");
            result.add(row);
        }
        if (result.size() > 20000) throw new DatamartException(503, "DATAMART_RESULT_TOO_LARGE", "조회 범위를 줄여 주세요.");
        return result;
    }

    static boolean valid(Map<String, Object> row) {
        Object lat = row.get("lat"), lng = row.get("lot"), dong = row.get("mois_dong_cd");
        if (!(lat instanceof Number) || !(lng instanceof Number) || dong == null || !dong.toString().matches("\\d{10}")) return false;
        double y = ((Number) lat).doubleValue(), x = ((Number) lng).doubleValue();
        return Double.isFinite(y) && Double.isFinite(x) && y >= -90 && y <= 90 && x >= -180 && x <= 180 && y != 0 && x != 0;
    }
}
