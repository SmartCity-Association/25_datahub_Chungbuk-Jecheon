package egovframework.smartcity.datamart;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.ResultSetMetaData;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import javax.sql.DataSource;
import org.apache.commons.dbcp2.BasicDataSource;
import org.springframework.beans.factory.DisposableBean;
import org.springframework.stereotype.Service;
import egovframework.smartcity.config.DatamartSettings;

/** Read-only, bounded queries against the independently configured data mart. */
@Service
public class DatamartService implements DisposableBean {
    static final String ST_DONG = "tn_dong_stlmt_env_anls_rslt";
    static final String ST_SIGUN = "tn_sigun_stlmt_env_anls_rslt";
    static final String ST_INFRA = "tn_stlmt_env_infra_prst";
    static final String ST_FACILITY = "tn_stlmt_env_fclt_pstn_info";
    static final String CO_REGION = "tn_dong_cmrcldstrct_vtlty_anls_rslt";
    static final String CO_INDUSTRY = "tn_dong_ksic_potntl_dmd_anls_rslt";
    static final String CO_DIST = "tn_dong_cmrcldstrct_vtlty_dstb_stats";
    static final String CO_ORIGIN = "tn_llm_dong_crcd_use_origin_stats";
    static final String CO_STORE_STATS = "tn_dong_ksic_stor_stats";
    static final String CO_FACILITY = "tn_cmrcldstrct_anls_fclt_pstn_info";
    static final String PO_SUMMARY = "tn_ctpv_ppltn_extsh_risk_smry_stats";
    static final String PO_SIGUN = "tn_sigun_ppltn_extsh_risk_anls_rslt";
    static final String PO_DONG = "tn_emd_ppltn_extsh_risk_anls_rslt";
    static final String PO_SIGUN_CLUSTER = "tn_sigun_ppltn_extsh_risk_clstr_anls_rslt";
    static final String PO_DONG_CLUSTER = "tn_emd_ppltn_extsh_risk_clstr_anls_rslt";
    static final String PO_STATS = "tn_sigun_emd_ppltn_extsh_risk_stats";
    static final String PO_FACTORS = "tn_sigun_ppltn_extsh_risk_lead_rnk1_fctr_dstb";
    private final DataSource source;
    final PortalRegion region;
    private final Object landSnapshotLock = new Object();
    private String landSnapshotVersion;
    private Map<String, Object> landSnapshot;

    public DatamartService() { this(configuredSource(System.getenv()), PortalRegion.CHUNGBUK); }
    DatamartService(DataSource source, PortalRegion region) { this.source = source; this.region = region; }

    static BasicDataSource configuredSource(Map<String, String> env) {
        return DatamartSettings.dataSource(env);
    }

    @Override public void destroy() throws Exception {
        if (source instanceof BasicDataSource) ((BasicDataSource) source).close();
    }

    interface Work { Map<String, Object> run(Connection connection) throws SQLException; }
    private Map<String, Object> read(Work work) {
        if (source == null) throw new DatamartException(503, "DATAMART_NOT_CONFIGURED", "데이터마트 연결이 설정되지 않았습니다.");
        try (Connection c = source.getConnection()) {
            c.setReadOnly(true);
            c.setTransactionIsolation(Connection.TRANSACTION_REPEATABLE_READ);
            c.setAutoCommit(false);
            try {
                Map<String, Object> result = work.run(c); c.commit(); return result;
            } catch (SQLException | RuntimeException failure) {
                c.rollback(); throw failure;
            }
        } catch (SQLException unavailable) {
            if ("42P01".equals(unavailable.getSQLState())) {
                throw new DatamartException(404, "DATAMART_NO_DATA", "조회에 필요한 분석 결과 테이블이 아직 준비되지 않았습니다.");
            }
            throw new DatamartException(503, "DATAMART_UNAVAILABLE", "데이터마트를 조회할 수 없습니다. 잠시 후 다시 시도해 주세요.");
        }
    }

    static List<Map<String, Object>> rows(Connection c, String sql, int maximum, Object... args) throws SQLException {
        try (PreparedStatement p = c.prepareStatement(sql)) {
            p.setQueryTimeout(10); p.setMaxRows(maximum + 1);
            for (int i = 0; i < args.length; i++) p.setObject(i + 1, args[i]);
            try (ResultSet rs = p.executeQuery()) {
                ResultSetMetaData md = rs.getMetaData();
                List<Integer> columns = new ArrayList<>();
                for (int j = 1; j <= md.getColumnCount(); j++) {
                    // Spatial indexes are an internal DB feature. Existing API
                    // consumers use lat/lot and GeoJSON, not JDBC geometry objects.
                    String type = md.getColumnTypeName(j);
                    if (!"geometry".equalsIgnoreCase(type) && !"geography".equalsIgnoreCase(type)) columns.add(j);
                }
                List<Map<String, Object>> result = new ArrayList<>();
                while (rs.next()) {
                    if (result.size() == maximum) throw new DatamartException(503, "DATAMART_RESULT_TOO_LARGE", "조회 범위를 줄여 주세요.");
                    Map<String, Object> row = new LinkedHashMap<>();
                    for (int j : columns) row.put(md.getColumnLabel(j).toLowerCase(Locale.ROOT), rs.getObject(j));
                    result.add(row);
                }
                return result;
            }
        }
    }

    static String databaseSource(Connection c) throws SQLException {
        return "PostgreSQL".equalsIgnoreCase(c.getMetaData().getDatabaseProductName()) ? "postgresql" : "mariadb";
    }

    private String period(Connection c, String table, String requested) throws SQLException {
        String col = table.contains("ppltn_extsh") ? "crt_ym" : "crtr_ym";
        if (requested != null) return requested;
        Object latest = rows(c, "SELECT MAX(" + col + ") AS period FROM " + region.from(table), 1).get(0).get("period");
        if (latest == null) throw missing();
        return latest.toString();
    }

    private Map<String, Object> response(Connection c, String service, String period, String... tables) throws SQLException {
        Map<String, Object> meta = new LinkedHashMap<>();
        meta.put("source", databaseSource(c)); meta.put("period", period); meta.put("service", service);
        meta.put("periodKind", "commerce".equals(service) ? "card_observation_month" : "generation_month");
        meta.put("periodDescription", "commerce".equals(service)
            ? "카드매출 최신 관측월입니다. 누적 매출 기간은 crcd_tot_mcnt, 시설 기준은 원천 자료를 확인하세요."
            : "마트 생성월이며 모든 입력자료의 관측월이 동일하다는 뜻은 아닙니다.");
        Map<String, Object> tablePeriods = new LinkedHashMap<>();
        for (String table : tables) tablePeriods.put(table, period(c, table, null));
        meta.put("tablePeriods", tablePeriods);
        addImportMetadata(c, meta, tables);
        Map<String, Object> result = new LinkedHashMap<>(); result.put("meta", meta); return result;
    }

    // Import dates describe portal reflection, not source collection or observation dates.
    static void addImportMetadata(Connection c, Map<String, Object> meta, String... tables) throws SQLException {
        Map<String, Object> tableImportedAt = new LinkedHashMap<>();
        for (String table : tables) tableImportedAt.put(table, null);
        String latest = null;
        java.sql.Timestamp latestTimestamp = null;
        boolean manifest = Boolean.TRUE.equals(rows(c, "SELECT to_regclass('dm_import_manifest') IS NOT NULL AS present", 1).get(0).get("present"));
        if (tables.length > 0 && manifest) {
            String placeholders = String.join(",", Collections.nCopies(tables.length, "?"));
            try (PreparedStatement p = c.prepareStatement("SELECT table_name,imported_at,dataset_sha256 FROM dm_import_manifest WHERE table_name IN (" + placeholders + ")")) {
                p.setQueryTimeout(10); p.setMaxRows(tables.length);
                for (int i = 0; i < tables.length; i++) p.setString(i + 1, tables[i]);
                try (ResultSet rs = p.executeQuery()) {
                    while (rs.next()) {
                        String table = rs.getString("table_name"), importedAt = ImportTimestamp.display(c, rs, "imported_at");
                        tableImportedAt.put(table, importedAt);
                        if (tables[0].equals(table)) meta.put("datasetSha256", rs.getString("dataset_sha256"));
                        java.sql.Timestamp timestamp = ImportTimestamp.read(c, rs, "imported_at");
                        if (timestamp != null && (latestTimestamp == null || timestamp.after(latestTimestamp))) {
                            latestTimestamp = timestamp; latest = importedAt;
                        }
                    }
                }
            }
        }
        meta.put("importedAt", latest);
        meta.put("tableImportedAt", tableImportedAt);
    }

    private List<Map<String, Object>> select(Connection c, String table, String period, int maximum, String order) throws SQLException {
        String col = table.contains("ppltn_extsh") ? "crt_ym" : "crtr_ym";
        return rows(c, "SELECT * FROM " + region.from(table) + " WHERE " + col + "=? ORDER BY " + order, maximum, period);
    }

    public Map<String, Object> landStatistics() {
        // One immutable-in-use snapshot is shared by concurrent JSON responses.
        // Acquire the lock before opening a transaction so waiting readers see
        // the current import, and only one request materializes a new dataset.
        synchronized (landSnapshotLock) {
            return read(c -> {
                String version = LandStatisticsReader.version(c);
                if (!version.equals(landSnapshotVersion)) {
                    Map<String, Object> loaded = LandStatisticsReader.read(c, region);
                    landSnapshot = loaded;
                    landSnapshotVersion = version;
                }
                return landSnapshot;
            });
        }
    }

    public Map<String, Object> settlement(String requested) {
        return read(c -> {
            String p = period(c, ST_DONG, requested);
            Map<String, Object> out = response(c, "settlement", p, ST_DONG, ST_SIGUN, ST_INFRA);
            out.put("dongs", required(select(c, ST_DONG, p, 5000, "scnr_id,ctpv_rnk,mois_dong_cd")));
            out.put("siguns", required(select(c, ST_SIGUN, p, 500, "scnr_id,ctpv_rnk,sigun_cd")));
            out.put("infrastructure", required(select(c, ST_INFRA, p, 1000, "anls_unit_se_cd,rgn_cd")));
            return out;
        });
    }

    public Map<String, Object> commerce(String requested) {
        return read(c -> {
            String p = period(c, CO_REGION, requested);
            Map<String, Object> out = response(c, "commerce", p, CO_REGION, CO_INDUSTRY);
            out.put("regions", required(select(c, CO_REGION, p, 1000, "mois_dong_cd")));
            out.put("industries", required(select(c, CO_INDUSTRY, p, 10000, "mois_dong_cd,ksic_sclsf_cd")));
            return out;
        });
    }

    public Map<String, Object> tourism(String targetName) {
        return read(c -> TourismReader.read(c, region, targetName));
    }

    public Map<String, Object> distributions(String requested, String dong, String sigun, boolean aggregate) {
        return read(c -> {
            String p = period(c, CO_DIST, requested);
            if (rows(c, "SELECT MAX(crtr_ym) AS period FROM " + region.from(CO_DIST) + " WHERE crtr_ym=?", 1, p).get(0).get("period") == null) throw missing();
            String commonPeriod = period(c, ST_FACILITY, null);
            List<Object> args = new ArrayList<>(Collections.singletonList(p));
            String where = " WHERE crtr_ym=? AND dstb_type_cd<>'card_origin' AND NOT (dstb_type_cd='fac_cnt' AND dstb_artcl_cd IN ('bus','rail','terminal','parking','sports'))";
            if (dong != null) { where += " AND mois_dong_cd=?"; args.add(dong); }
            if (sigun != null) { where += " AND sigun_cd=?"; args.add(sigun); }
            String sql = aggregate
                ? "SELECT crtr_ym,dstb_type_cd,dstb_artcl_cd,MIN(artcl_nm) AS artcl_nm,MIN(indct_seq) AS indct_seq,SUM(dstb_nvl) AS dstb_nvl FROM " + region.from(CO_DIST) + where + " GROUP BY crtr_ym,dstb_type_cd,dstb_artcl_cd ORDER BY dstb_type_cd,indct_seq,dstb_artcl_cd"
                : "SELECT * FROM " + region.from(CO_DIST) + where + " ORDER BY mois_dong_cd,dstb_type_cd,indct_seq,dstb_artcl_cd";
            List<Map<String, Object>> result = rows(c, sql, aggregate ? 5000 : 50000, args.toArray());
            result.addAll(CommerceStatisticsReader.cardOrigins(c, region, p, dong, sigun, aggregate));
            result.addAll(SharedFacilityStatisticsReader.read(c, region, p, commonPeriod, dong, sigun, aggregate));
            Map<String, Object> out = response(c, "commerce", p, CO_DIST, CO_ORIGIN, ST_FACILITY);
            meta(out).put("aggregate", aggregate); meta(out).put("aggregation", aggregate ? "sum_by_distribution_type_and_item" : "none");
            meta(out).put("cardOriginSource", CO_ORIGIN);
            meta(out).put("cardOriginRegionCodeMapping", Collections.singletonMap("45", "52"));
            meta(out).put("commonFacilitySource", ST_FACILITY);
            meta(out).put("commonFacilityPeriod", commonPeriod);
            @SuppressWarnings("unchecked") Map<String, Object> periods = (Map<String, Object>) meta(out).get("tablePeriods");
            periods.put(CO_DIST, p); periods.put(CO_ORIGIN, p); periods.put(ST_FACILITY, commonPeriod);
            out.put("rows", required(result));
            return out;
        });
    }

    public Map<String, Object> industryStats(String requested, String ksic, String dong, String sigun) {
        return read(c -> {
            String p = period(c, CO_STORE_STATS, requested);
            Map<String, Object> out = response(c, "commerce", p, CO_STORE_STATS);
            meta(out).put("ksic", ksic);
            meta(out).put("aggregate", true);
            meta(out).put("aggregation", "sum_by_statistics_type_and_item");
            meta(out).put("unit", "개");
            // An industry without a supplied statistics row is a normal empty result.
            out.put("rows", CommerceStatisticsReader.industryStats(c, region, p, ksic, dong, sigun));
            return out;
        });
    }

    public Map<String, Object> facilities(String service, String requested, String sigun) {
        return read(c -> {
            if ("commerce".equals(service)) {
                String p = period(c, CO_FACILITY, requested);
                if (rows(c, "SELECT MAX(crtr_ym) AS period FROM " + region.from(CO_FACILITY) + " WHERE crtr_ym=?", 1, p).get(0).get("period") == null) throw missing();
                String commonPeriod = period(c, ST_FACILITY, null);
                Map<String, Object> out = response(c, service, p, CO_FACILITY, ST_FACILITY);
                meta(out).put("periodKind", "mixed_facility_periods");
                meta(out).put("periodDescription", "시설별 원천 기준월은 각 행의 crtr_ym과 tablePeriods에 보존됩니다.");
                meta(out).put("commonFacilitySource", ST_FACILITY);
                meta(out).put("commonFacilityPeriod", commonPeriod);
                @SuppressWarnings("unchecked") Map<String, Object> periods = (Map<String, Object>) meta(out).get("tablePeriods");
                periods.put(CO_FACILITY, p);
                periods.put(ST_FACILITY, commonPeriod);
                out.put("rows", required(SharedFacilitiesReader.commerce(c, region, p, commonPeriod, sigun)));
                return out;
            }
            boolean settlement = "settlement".equals(service);
            String table = settlement ? ST_FACILITY : CO_FACILITY;
            String p = period(c, table, requested);
            String sql = "SELECT f.* FROM " + region.from(table, "f") + " WHERE f.crtr_ym=?";
            List<Object> args = new ArrayList<>(Collections.singletonList(p));
            if (sigun != null) {
                sql += settlement ? " AND EXISTS (SELECT 1 FROM " + ST_DONG + " d WHERE d.crtr_ym=f.crtr_ym AND d.mois_dong_cd=f.mois_dong_cd AND d.sigun_cd=?)" : " AND f.sigun_cd=?";
                args.add(sigun);
            }
            sql += " ORDER BY " + (settlement ? "f.fclt_pstn_sn" : "f.fclt_id");
            Map<String, Object> out = response(c, service, p, table);
            out.put("rows", required(rows(c, sql, 20000, args.toArray()))); return out;
        });
    }

    public Map<String, Object> population(String requestedYear) {
        return read(c -> {
            String p = period(c, PO_SUMMARY, null);
            List<Map<String, Object>> yearRows = rows(c, "SELECT DISTINCT crtr_yr FROM " + region.from(PO_SUMMARY) + " WHERE crt_ym=? ORDER BY crtr_yr", 100, p);
            List<String> years = new ArrayList<>(); for (Map<String, Object> row : yearRows) years.add(row.get("crtr_yr").toString());
            if (years.isEmpty()) throw missing();
            String year = requestedYear == null ? years.get(years.size() - 1) : requestedYear;
            if (!years.contains(year)) throw missing();
            String[] tables = {PO_SUMMARY, PO_SIGUN, PO_DONG, PO_SIGUN_CLUSTER, PO_DONG_CLUSTER, PO_STATS, PO_FACTORS};
            String[] keys = {"summary", "siguns", "dongs", "sigunClusters", "dongClusters", "sigunStats", "factorDistribution"};
            String[] order = {"ctpv_nm", "sigun_nm", "sigun_nm,emd_nm", "sigun_nm", "sigun_nm,emd_nm", "sigun_nm", "risk_lead_rnk1_fctr_nm"};
            Map<String, Object> out = response(c, "population", p, tables);
            meta(out).put("year", Integer.valueOf(year)); out.put("availableYears", years);
            for (int i = 0; i < tables.length; i++) out.put(keys[i], required(rows(c, "SELECT * FROM " + region.from(tables[i]) + " WHERE crt_ym=? AND crtr_yr=? ORDER BY " + order[i], 1000, p, year)));
            out.put("reportPopulation", PopulationWelfareReader.reportPopulation(c, region, year));
            return out;
        });
    }

    public Map<String, Object> populationHistory(String sigun, String dong) {
        return read(c -> {
            String table = sigun == null ? PO_SUMMARY : dong == null ? PO_SIGUN : PO_DONG;
            String p = period(c, PO_SUMMARY, null);
            String where = " WHERE crt_ym=?";
            List<Object> args = new ArrayList<>(Collections.singletonList(p));
            if (sigun != null) { where += " AND sigun_nm=?"; args.add(sigun); }
            if (dong != null) { where += " AND emd_nm=?"; args.add(dong); }
            Map<String, Object> out = response(c, "population", p, table);
            out.put("rows", required(rows(c, "SELECT * FROM " + region.from(table) + where + " ORDER BY crtr_yr", 100, args.toArray())));
            out.put("provinceRows", rows(c, "SELECT * FROM " + region.from(PO_SUMMARY) + " WHERE crt_ym=? ORDER BY crtr_yr", 100, p));
            out.put("sigunStatsRows", sigun == null ? Collections.emptyList()
                : rows(c, "SELECT * FROM " + region.from(PO_STATS) + " WHERE crt_ym=? AND sigun_nm=? ORDER BY crtr_yr", 100, p, sigun));
            return out;
        });
    }

    public Map<String, Object> welfareMap(String year) {
        return read(c -> PopulationWelfareReader.map(c, region, year));
    }

    public Map<String, Object> welfareDetail(String year, String dong) {
        return read(c -> PopulationWelfareReader.detail(c, region, year, dong));
    }

    public Map<String, Object> welfareGrid(String year, double west, double south, double east, double north, String after) {
        return read(c -> PopulationWelfareReader.grid(c, region, year, west, south, east, north, after));
    }

    @SuppressWarnings("unchecked") private static Map<String, Object> meta(Map<String, Object> out) { return (Map<String, Object>) out.get("meta"); }
    private static <T> List<T> required(List<T> values) { if (values.isEmpty()) throw missing(); return values; }
    private static DatamartException missing() { return new DatamartException(404, "DATAMART_NO_DATA", "해당 조건의 제공 데이터가 없습니다."); }
}
