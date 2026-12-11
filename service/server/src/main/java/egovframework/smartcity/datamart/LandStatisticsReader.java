package egovframework.smartcity.datamart;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Set;
import java.util.TreeSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Source values are read verbatim; aggregation belongs to the original source. */
final class LandStatisticsReader {
    private static final ObjectMapper JSON = new ObjectMapper();
    private static final TypeReference<Map<String, Object>> OBJECT = new TypeReference<Map<String, Object>>() { };
    private static final int MAX_AREAS = 10000;
    private static final int MAX_OBSERVATIONS = 500000;

    private LandStatisticsReader() { }

    static String version(Connection c) throws SQLException {
        try (PreparedStatement p = c.prepareStatement("SELECT dataset_sha256,imported_at FROM dm_land_metadata WHERE singleton=1")) {
            configureQuery(c, p, 1);
            try (ResultSet rs = p.executeQuery()) {
                if (!rs.next()) throw new DatamartException(404, "DATAMART_NO_DATA", "국토 통계 자료가 아직 적재되지 않았습니다.");
                return rs.getString("dataset_sha256") + "|" + ImportTimestamp.display(c, rs, "imported_at");
            }
        }
    }

    static Map<String, Object> read(Connection c, PortalRegion region) throws SQLException {
        Map<String, Object> out;
        try (PreparedStatement p = c.prepareStatement("SELECT dataset_sha256,metadata_json,imported_at FROM dm_land_metadata WHERE singleton=1")) {
            configureQuery(c, p, 1);
            try (ResultSet rs = p.executeQuery()) {
                if (!rs.next()) throw new DatamartException(404, "DATAMART_NO_DATA", "국토 통계 자료가 아직 적재되지 않았습니다.");
                out = object(rs.getString("metadata_json"));
                if (!Integer.valueOf(1).equals(out.get("schemaVersion")) || !"live".equals(out.get("mode")) || !"ready".equals(out.get("status")))
                    throw invalid("LAND_STATISTICS_INVALID", "국토 통계 자료를 확인할 수 없습니다.");
                Map<String, Object> meta = new LinkedHashMap<>();
                meta.put("source", DatamartService.databaseSource(c));
                meta.put("service", "land-statistics");
                meta.put("datasetSha256", rs.getString("dataset_sha256"));
                meta.put("importedAt", ImportTimestamp.display(c, rs, "imported_at"));
                out.put("meta", meta);
            }
        }
        // National grid IDs are not MOIS codes. Scope observations through their
        // administrative parent chain rather than comparing the grid ID prefix.
        String selected = "WITH RECURSIVE selected(unit_code,area_id) AS ("
            + "SELECT unit_code,area_id FROM dm_land_area WHERE unit_code='C' AND area_id=? "
            + "UNION SELECT a.unit_code,a.area_id FROM dm_land_area a JOIN selected p ON a.parent_id=p.area_id "
            + "WHERE (p.unit_code='C' AND a.unit_code='S') OR (p.unit_code='S' AND a.unit_code IN ('E','H')) "
            + "OR (p.unit_code IN ('C','S','E','H') AND a.unit_code IN ('G1','G5'))) ";
        List<Map<String, Object>> areas = new ArrayList<>();
        try (PreparedStatement p = c.prepareStatement(selected + "SELECT unit_code,area_id,name,parent_id,geometry_json,area_json FROM dm_land_area JOIN selected USING(unit_code,area_id) ORDER BY unit_code,area_id")) {
            p.setString(1, region.code);
            configureQuery(c, p, MAX_AREAS);
            try (ResultSet rs = p.executeQuery()) {
                while (rs.next()) {
                    bounded(areas.size(), MAX_AREAS);
                    Map<String, Object> area = object(rs.getString("area_json"));
                    area.put("unitCode", rs.getString("unit_code")); area.put("id", rs.getString("area_id"));
                    area.put("name", rs.getString("name")); area.put("parentId", rs.getString("parent_id"));
                    String geometry = rs.getString("geometry_json");
                    if (geometry != null) area.put("geometry", object(geometry));
                    areas.add(area);
                }
            }
        }
        List<Map<String, Object>> observations = new ArrayList<>();
        Map<String, String> identifiers = new HashMap<>();
        try (PreparedStatement p = c.prepareStatement(selected + "SELECT metric_id,unit_code,area_id,period,value,status,source_id FROM dm_land_observation JOIN selected USING(unit_code,area_id) ORDER BY metric_id,unit_code,area_id,period")) {
            p.setString(1, region.code);
            configureQuery(c, p, MAX_OBSERVATIONS);
            try (ResultSet rs = p.executeQuery()) {
                while (rs.next()) {
                    bounded(observations.size(), MAX_OBSERVATIONS);
                    // Detailed audit columns stay in the mart; sending them in every
                    // row would duplicate source metadata hundreds of thousands of times.
                    Map<String, Object> row = new LinkedHashMap<>(12);
                    row.put("metricId", canonical(identifiers, rs.getString("metric_id"))); row.put("unitCode", canonical(identifiers, rs.getString("unit_code")));
                    row.put("areaId", canonical(identifiers, rs.getString("area_id"))); row.put("period", canonical(identifiers, rs.getString("period")));
                    String status = canonical(identifiers, rs.getString("status"));
                    if (!"ok".equals(status) && !"missing".equals(status) && !"suppressed".equals(status))
                        throw invalid("LAND_STATISTICS_INVALID", "국토 통계 자료를 확인할 수 없습니다.");
                    row.put("status", status);
                    java.math.BigDecimal value = "ok".equals(status) ? rs.getBigDecimal("value") : null;
                    if ("ok".equals(status) && value == null) throw invalid("LAND_STATISTICS_INVALID", "국토 통계 자료를 확인할 수 없습니다.");
                    row.put("value", value);
                    String sourceId = canonical(identifiers, rs.getString("source_id"));
                    if (sourceId != null) row.put("sourceId", sourceId);
                    observations.add(row);
                }
            }
        }
        if (areas.isEmpty() || observations.isEmpty()) throw new DatamartException(404, "DATAMART_NO_DATA", "국토 통계 자료가 아직 적재되지 않았습니다.");
        scopeMetadata(out, areas, observations);
        out.put("areas", areas); out.put("observations", observations);
        return out;
    }

    private static void scopeMetadata(Map<String, Object> out, List<Map<String, Object>> areas, List<Map<String, Object>> observations) {
        Set<String> metrics = new HashSet<>(), bases = new HashSet<>(), sources = new HashSet<>(), periods = new TreeSet<>();
        Map<String, Long> byUnit = new LinkedHashMap<>(), byStatus = new LinkedHashMap<>();
        for (Map<String, Object> row : observations) {
            String metric = (String) row.get("metricId");
            metrics.add(metric);
            periods.add((String) row.get("period"));
            sources.add((String) row.get("sourceId"));
            byUnit.merge((String) row.get("unitCode"), 1L, Long::sum);
            byStatus.merge((String) row.get("status"), 1L, Long::sum);
        }
        for (String metric : metrics) {
            int separator = metric.indexOf('#');
            bases.add(separator < 0 ? metric : metric.substring(0, separator));
        }
        Map<String, Object> counts = new LinkedHashMap<>();
        counts.put("areas", areas.size());
        counts.put("sigungu", areas.stream().filter(a -> "S".equals(a.get("unitCode"))).count());
        counts.put("observations", observations.size());
        counts.put("metrics", metrics.size());
        counts.put("baseMetrics", bases.size());
        counts.put("statistics", bases.stream().filter(id -> id.startsWith("map-")).count());
        counts.put("indicators", bases.stream().filter(id -> id.startsWith("indicator-")).count());
        counts.put("byUnit", byUnit);
        counts.put("byStatus", byStatus);
        out.put("counts", counts);
        out.put("periods", new ArrayList<>(periods));
        if (out.get("sourceFiles") instanceof List<?> files)
            files.removeIf(item -> item instanceof Map<?, ?> file && !sources.contains(file.get("id")));
        if (out.get("metricItems") instanceof List<?> items)
            items.removeIf(item -> item instanceof Map<?, ?> entry && !metrics.contains(entry.get("metricId") + "#" + entry.get("id")));
    }

    private static String canonical(Map<String, String> pool, String value) {
        if (value == null) return null;
        String existing = pool.get(value);
        if (existing != null) return existing;
        pool.put(value, value); return value;
    }

    private static void configureQuery(Connection c, PreparedStatement p, int maximum) throws SQLException {
        p.setQueryTimeout(30); p.setMaxRows(maximum + 1);
        // Both drivers stream within DatamartService's read-only transaction.
        if (c.getMetaData().getDriverName().contains("MySQL")) p.setFetchSize(Integer.MIN_VALUE);
        else if ("postgresql".equals(DatamartService.databaseSource(c))) p.setFetchSize(1000);
    }
    private static Map<String, Object> object(String value) {
        try {
            Map<String, Object> result = JSON.readValue(value, OBJECT);
            if (result == null) throw new IOException("Object is required");
            return result;
        } catch (IOException | IllegalArgumentException invalid) {
            throw invalid("LAND_STATISTICS_INVALID", "국토 통계 자료를 확인할 수 없습니다.");
        }
    }
    private static void bounded(int count, int maximum) {
        if (count >= maximum) throw invalid("DATAMART_RESULT_TOO_LARGE", "조회 범위를 줄여 주세요.");
    }
    private static DatamartException invalid(String code, String message) { return new DatamartException(503, code, message); }
}
