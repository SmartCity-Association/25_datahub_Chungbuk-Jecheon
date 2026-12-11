package egovframework.smartcity.datamart;

import static egovframework.smartcity.datamart.DatamartService.rows;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.sql.Connection;
import java.sql.DatabaseMetaData;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

final class PopulationWelfareReader {
    static final String INDEX = "tn_emd_eldrly_wlfar_vlnrb_anls_rslt";
    static final String LIVING = "tn_eldrly_dlylvng_ppltn_stats";
    static final String REGISTERED = "tn_eldrly_ppltn_rt_stats";
    static final String GRID = "tn_grid_eldrly_dlylvng_ppltn_stats";
    private static final String AGE_GROUPS = "tn_llm_dong_reg_ppltn_age_stats";
    private static final String FACILITY_COUNTS = "tn_llm_dong_fclt_cnt_stats";
    private static final BigDecimal HALF_HUNDREDTH = new BigDecimal("0.005");
    private static final String PERIOD = "202512";
    private static final int GRID_PAGE = 20000;
    private static final String CURRENT = "crtr_yr_eldrly_avg_dlylvng_ppltn_cnt";
    private static final String PREVIOUS = "cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt";
    private static final String PAIR = "crtr_yr='2025' AND cmpr_yr='2024'";
    private static final List<String> INDICATORS = Arrays.asList("eldrly_ppltn_rt", "eldrly_ppltn_cnt",
        "eldrly_ppltn_icdc_rt", "eldrly_ppltn1kper_snwlfclt_cnt", "ppltn1kper_hsptl_clin_cnt", "busstop_dnsty");

    private PopulationWelfareReader() { }

    private static Map<String, Object> result(Connection c, String year) throws SQLException {
        Map<String, Object> meta = new LinkedHashMap<>();
        meta.put("source", DatamartService.databaseSource(c));
        meta.put("year", Integer.parseInt(year));
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("meta", meta);
        return result;
    }

    private static DatamartException unavailable() {
        return new DatamartException(404, "DATAMART_DATA_NOT_FOUND", "해당 조건의 제공 데이터가 없습니다.");
    }

    private static List<Map<String, Object>> indexRows(Connection c, PortalRegion region) throws SQLException {
        return rows(c, "SELECT * FROM " + region.from(INDEX) + " WHERE crtr_ym=? ORDER BY ctpv_rnk,mois_dong_cd", 1000, PERIOD);
    }

    static Map<String, Object> map(Connection c, PortalRegion region, String year) throws SQLException {
        Map<String, Object> result = result(c, year);
        List<Map<String, Object>> index = indexRows(c, region);
        if (index.isEmpty()) throw unavailable();
        result.put("rows", index);
        return result;
    }

    static List<Map<String, Object>> reportPopulation(Connection c, PortalRegion region, String year) throws SQLException {
        if (!hasTable(c, AGE_GROUPS) || !hasTable(c, INDEX)) return Collections.emptyList();
        String period = year + "12";
        String sql = "SELECT w.crtr_ym,w.mois_dong_cd,w.sigun_nm,w.emd_nm,w.eldrly_ppltn_cnt,"
            + "a.total_population,a.women_20_39 FROM " + region.from(INDEX, "w") + " LEFT JOIN ("
            + "SELECT mois_dong_cd,SUM(ppltn_cnt) AS total_population,"
            + "SUM(CASE WHEN dstb_type_cd='pop_age_f' AND dstb_artcl_cd IN ('20대','30대') THEN ppltn_cnt ELSE 0 END) AS women_20_39 "
            + "FROM " + AGE_GROUPS + " WHERE crtr_ym=? AND dstb_type_cd IN ('pop_age_f','pop_age_m') "
            + "AND dstb_artcl_cd IN ('10대 미만','10대','20대','30대','40대','50대','60대','70세 이상') "
            + "GROUP BY mois_dong_cd HAVING COUNT(*)=16 AND COUNT(ppltn_cnt)=16 AND MIN(ppltn_cnt)>=0 "
            + "AND COUNT(DISTINCT CASE WHEN dstb_type_cd='pop_age_f' THEN dstb_artcl_cd END)=8 "
            + "AND COUNT(DISTINCT CASE WHEN dstb_type_cd='pop_age_m' THEN dstb_artcl_cd END)=8"
            + ") a ON a.mois_dong_cd=w.mois_dong_cd WHERE w.crtr_ym=? ORDER BY w.mois_dong_cd";
        return rows(c, sql, 1000, period, period);
    }

    // A site may receive the four independently delivered result tables in stages.
    private static boolean hasTable(Connection c, String table) throws SQLException {
        if ("postgresql".equals(DatamartService.databaseSource(c))) {
            return Boolean.TRUE.equals(rows(c, "SELECT COALESCE(has_table_privilege(to_regclass(?),'SELECT'),false) AS present",
                1, table).get(0).get("present"));
        }
        DatabaseMetaData meta = c.getMetaData();
        try (ResultSet tables = meta.getTables(c.getCatalog(), null, table, new String[] {"TABLE","VIEW"})) {
            while (tables.next()) if (table.equalsIgnoreCase(tables.getString("TABLE_NAME"))) return true;
        }
        return false;
    }

    static Map<String, Object> detail(Connection c, PortalRegion region, String year, String dong) throws SQLException {
        Map<String, Object> result = result(c, year);
        boolean showIndex = "2025".equals(year);
        List<Map<String, Object>> all = showIndex && hasTable(c, INDEX) ? indexRows(c, region) : Collections.emptyList();
        Map<String, Object> index = all.stream().filter(row -> dong.equals(row.get("mois_dong_cd"))).findFirst().orElse(null);
        String sigun = dong.startsWith("4311") ? "43110" : dong.substring(0, 5);
        if (index != null) sigun = index.get("sigun_cd").toString();
        String localAndParents = "((anls_unit_se_cd='DONG' AND rgn_cd=?) OR (anls_unit_se_cd='SGG' AND rgn_cd=?)"
            + " OR (anls_unit_se_cd='CTPV' AND rgn_cd=?))";
        List<Map<String, Object>> living = hasTable(c, LIVING) ? rows(c, "SELECT * FROM " + LIVING
            + " WHERE " + PAIR + " AND " + localAndParents + " ORDER BY anls_unit_se_cd", 3, dong, sigun, region.code) : Collections.emptyList();
        List<Map<String, Object>> registered = new ArrayList<>();
        if (showIndex && hasTable(c, REGISTERED)) {
            registered.addAll(rows(c, "SELECT * FROM " + REGISTERED + " WHERE crtr_yr BETWEEN '2017' AND '2025' AND "
                + localAndParents + " ORDER BY crtr_yr,anls_unit_se_cd", 27, dong, sigun, region.code));
        }
        Map<String, Object> basics = new LinkedHashMap<>();
        if (index != null) {
            addBasics(c, dong, index, basics);
            if (registered.stream().noneMatch(row -> "2025".equals(row.get("crtr_yr")) && dong.equals(row.get("rgn_cd")))) {
                Map<String, Object> point = new LinkedHashMap<>();
                point.put("crtr_yr", "2025");
                point.put("anls_unit_se_cd", "DONG");
                point.put("rgn_cd", dong);
                point.put("rgn_nm", index.get("emd_nm"));
                point.put("eldrly_ppltn_rt", index.get("eldrly_ppltn_rt"));
                registered.add(point);
            }
        }
        if (index == null && living.isEmpty() && registered.isEmpty()) throw unavailable();
        boolean hasLocalResult = index != null || living.stream().anyMatch(row -> dong.equals(row.get("rgn_cd")))
            || registered.stream().anyMatch(row -> dong.equals(row.get("rgn_cd")));
        if (!hasLocalResult) {
            // Keep available province/city history when only the registered series has been delivered.
            // A province-wide row alone does not establish that the requested district exists.
            if (!hasTable(c, DatamartService.ST_DONG) || rows(c, "SELECT 1 FROM " + DatamartService.ST_DONG
                    + " WHERE mois_dong_cd=? LIMIT 1", 1, dong).isEmpty()) throw unavailable();
        }
        result.put("welfare", index);
        result.put("registered", registered);
        result.put("living", living);
        result.put("basics", basics);
        addComparisons(result, all, index, index == null ? 0 : comparisonAreaCount(c, region, year));
        return result;
    }

    private static void addBasics(Connection c, String dong, Map<String,Object> index, Map<String,Object> basics) throws SQLException {
        BigDecimal elderly = (BigDecimal) index.get("eldrly_ppltn_cnt");
        basics.put("elderly2025", elderly);
        putIfKnown(basics, "elderly2020", previousCount(elderly, (BigDecimal) index.get("eldrly_ppltn_icdc_rt")));
        putIfKnown(basics, "welfareFacilities", facilityCount(elderly, (BigDecimal) index.get("eldrly_ppltn1kper_snwlfclt_cnt")));
        if (hasTable(c, AGE_GROUPS)) {
            // December 2025 register: eight disjoint age bands for each sex.
            List<Map<String,Object>> totals = rows(c, "SELECT SUM(ppltn_cnt) AS pop FROM " + AGE_GROUPS
                + " WHERE crtr_ym=? AND mois_dong_cd=? AND dstb_type_cd IN ('pop_age_f','pop_age_m')"
                + " GROUP BY mois_dong_cd HAVING COUNT(ppltn_cnt)=16 AND COUNT(DISTINCT dstb_artcl_cd)=8", 1, PERIOD, dong);
            if (!totals.isEmpty()) {
                BigDecimal pop = new BigDecimal(totals.get(0).get("pop").toString());
                basics.put("totalPopulation", pop);
                putIfKnown(basics, "hospitals", facilityCount(pop, (BigDecimal) index.get("ppltn1kper_hsptl_clin_cnt")));
            }
        }
        if (hasTable(c, FACILITY_COUNTS)) {
            List<Map<String,Object>> stops = rows(c, "SELECT fclt_cnt FROM " + FACILITY_COUNTS
                + " WHERE crtr_ym=? AND mois_dong_cd=? AND dstb_type_cd='fac_cnt' AND dstb_artcl_cd='bus'", 1, PERIOD, dong);
            if (!stops.isEmpty()) putIfKnown(basics, "busStops", stops.get(0).get("fclt_cnt"));
        }
    }

    private static void putIfKnown(Map<String,Object> target, String key, Object value) {
        if (value != null) target.put(key, value);
    }

    // Both rounding endpoints are included; only a uniquely determined count can be published.
    static BigDecimal facilityCount(BigDecimal population, BigDecimal perThousand) {
        if (population == null || population.signum() <= 0 || perThousand == null || perThousand.signum() < 0) return null;
        BigDecimal low = perThousand.subtract(HALF_HUNDREDTH).max(BigDecimal.ZERO)
            .multiply(population).movePointLeft(3).setScale(0, RoundingMode.CEILING);
        BigDecimal high = perThousand.add(HALF_HUNDREDTH)
            .multiply(population).movePointLeft(3).setScale(0, RoundingMode.FLOOR);
        return low.compareTo(high) == 0 ? low : null;
    }

    static BigDecimal previousCount(BigDecimal current, BigDecimal changePercent) {
        if (current == null || current.signum() <= 0 || changePercent == null) return null;
        BigDecimal ratio = BigDecimal.valueOf(100).add(changePercent);
        if (ratio.compareTo(HALF_HUNDREDTH) <= 0) return null;
        BigDecimal numerator = current.movePointRight(2);
        BigDecimal low = numerator.divide(ratio.add(HALF_HUNDREDTH), 0, RoundingMode.CEILING);
        BigDecimal high = numerator.divide(ratio.subtract(HALF_HUNDREDTH), 0, RoundingMode.FLOOR);
        return low.compareTo(high) == 0 ? low : null;
    }

    private static int comparisonAreaCount(Connection c, PortalRegion region, String year) throws SQLException {
        if (hasTable(c, DatamartService.PO_SUMMARY)) {
            List<Map<String, Object>> counts = rows(c, "SELECT emd_cnt FROM " + region.from(DatamartService.PO_SUMMARY)
                + " WHERE crtr_yr=? ORDER BY crt_ym DESC LIMIT 1", 1, year);
            if (!counts.isEmpty() && counts.get(0).get("emd_cnt") instanceof Number count) return count.intValue();
        }
        // The original 2025 Chungbuk welfare delivery covered 153 administrative towns.
        return "2025".equals(year) ? 153 : 0;
    }

    private static void addComparisons(Map<String, Object> result, List<Map<String, Object>> all, Map<String, Object> index,
                                       int comparisonAreaCount) {
        Map<String, Double> medians = new LinkedHashMap<>(), normalized = new LinkedHashMap<>();
        result.put("medians", medians);
        result.put("normalized", normalized);
        if (index == null) return;
        // The mobility domain is a single indicator. The approved domain score already accounts for outliers.
        Number mobility = (Number) index.get("mvmn_acs_scr");
        if (mobility != null) normalized.put("busstop_dnsty", mobility.doubleValue());
        if (comparisonAreaCount <= 0 || all.size() != comparisonAreaCount) return;
        for (String field : INDICATORS) {
            List<Double> values = new ArrayList<>();
            for (Map<String, Object> row : all) {
                Number value = (Number) row.get(field);
                if (value != null && Double.isFinite(value.doubleValue())) values.add(value.doubleValue());
            }
            if (values.size() != all.size()) continue;
            Collections.sort(values);
            int middle = values.size() / 2;
            medians.put(field, (values.get((values.size() - 1) / 2) + values.get(middle)) / 2);
            // The hospital indicator's outlier-adjusted normalization is not part of the published result schema.
            if ("ppltn1kper_hsptl_clin_cnt".equals(field) || "busstop_dnsty".equals(field)) continue;
            double min = values.get(0), max = values.get(values.size() - 1);
            if (max == min) continue;
            double value = ((Number) index.get(field)).doubleValue();
            double scaled = 100 * (value - min) / (max - min);
            normalized.put(field, "eldrly_ppltn1kper_snwlfclt_cnt".equals(field) ? 100 - scaled : scaled);
        }
    }

    static Map<String, Object> grid(Connection c, PortalRegion region, String year, double west, double south, double east, double north,
            String after) throws SQLException {
        Map<String, Object> result = result(c, year);
        List<List<Object>> points = new ArrayList<>();
        result.put("rows", points);
        result.put("next", null);
        if (!"postgresql".equals(DatamartService.databaseSource(c))) {
            throw new DatamartException(503, "DATAMART_GRID_UNAVAILABLE", "격자 데이터마트를 조회할 수 없습니다.");
        }
        if (after == null && rows(c, "SELECT 1 FROM " + region.from(GRID) + " WHERE " + PAIR + " LIMIT 1", 1).isEmpty()) throw unavailable();
        // EPSG:5179 applies in Korea. Clipping the search envelope also permits world-view bounds.
        west = Math.max(124, west); south = Math.max(32, south);
        east = Math.min(132, east); north = Math.min(40, north);
        if (west >= east || south >= north) return result;
        String value = "2024".equals(year) ? PREVIOUS : CURRENT;
        String cursor = after == null ? "" : " AND (grid_xcrd,grid_ycrd)>(?,?)";
        String sql = "WITH bounds AS (SELECT public.ST_Transform(public.ST_Segmentize(public.ST_MakeEnvelope(?,?,?,?,4326),0.05),5179) AS box),"
            + " page AS (SELECT grid_xcrd,grid_ycrd,mois_dong_cd," + PREVIOUS + "," + CURRENT + " FROM " + region.from(GRID)
            + ",bounds WHERE " + PAIR + " AND " + value + ">=0.05"
            + " AND grid_xcrd BETWEEN public.ST_XMin(box)-1 AND public.ST_XMax(box)+1"
            + " AND grid_ycrd BETWEEN public.ST_YMin(box)-1 AND public.ST_YMax(box)+1" + cursor
            + " ORDER BY grid_xcrd,grid_ycrd LIMIT " + (GRID_PAGE + 1) + "),"
            + " projected AS (SELECT *,public.ST_Transform(public.ST_SetSRID(public.ST_MakePoint(grid_xcrd,grid_ycrd),5179),4326) AS pt FROM page)"
            + " SELECT grid_xcrd,grid_ycrd,public.ST_X(pt),public.ST_Y(pt),mois_dong_cd," + PREVIOUS + "," + CURRENT
            + " FROM projected ORDER BY grid_xcrd,grid_ycrd";
        try (PreparedStatement statement = c.prepareStatement(sql)) {
            statement.setQueryTimeout(15);
            statement.setDouble(1, west); statement.setDouble(2, south);
            statement.setDouble(3, east); statement.setDouble(4, north);
            if (after != null) {
                String[] xy = after.split(",");
                statement.setInt(5, Integer.parseInt(xy[0])); statement.setInt(6, Integer.parseInt(xy[1]));
            }
            try (ResultSet rs = statement.executeQuery()) {
                int count = 0, lastX = 0, lastY = 0;
                while (rs.next()) {
                    if (count++ == GRID_PAGE) {
                        result.put("next", lastX + "," + lastY);
                        break;
                    }
                    lastX = rs.getInt(1); lastY = rs.getInt(2);
                    double lng = rs.getDouble(3), lat = rs.getDouble(4);
                    if (lng >= west && lng <= east && lat >= south && lat <= north) {
                        points.add(Arrays.asList(lng, lat, rs.getString(5), rs.getBigDecimal(6), rs.getBigDecimal(7)));
                    }
                }
            }
        }
        return result;
    }
}
