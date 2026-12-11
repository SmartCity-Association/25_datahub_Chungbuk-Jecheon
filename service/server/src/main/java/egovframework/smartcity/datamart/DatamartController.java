package egovframework.smartcity.datamart;

import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.Map;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/datamart")
public class DatamartController {
    private final DatamartService service;
    public DatamartController(DatamartService service) { this.service = service; }

    @GetMapping("/land-statistics.json") public ResponseEntity<?> landStatistics(@RequestParam Map<String, String> q) {
        allow(q); return ok(service.landStatistics());
    }

    @GetMapping("/settlement.json") public ResponseEntity<?> settlement(@RequestParam Map<String, String> q) {
        allow(q, "period"); return ok(service.settlement(period(q)));
    }
    @GetMapping("/commerce.json") public ResponseEntity<?> commerce(@RequestParam Map<String, String> q) {
        allow(q, "period"); return ok(service.commerce(period(q)));
    }
    @GetMapping("/commerce/tourism.json") public ResponseEntity<?> tourism(@RequestParam Map<String, String> q) {
        allow(q, "targetName");
        String target = q.get("targetName");
        if (target != null && (target.trim().isEmpty() || target.length() > 100
                || target.chars().anyMatch(Character::isISOControl))) throw invalid();
        return ok(service.tourism(target));
    }
    @GetMapping("/commerce/distributions.json") public ResponseEntity<?> distributions(@RequestParam Map<String, String> q) {
        allow(q, "period", "dong", "sigun", "aggregate");
        String dong = pattern(q, "dong", service.region.code + "[0-9]{8}"), sigun = pattern(q, "sigun", service.region.code + "[0-9]{3}");
        String aggregate = pattern(q, "aggregate", "true|false");
        if (dong != null && sigun != null || dong == null && sigun == null && !"true".equals(aggregate)) throw invalid();
        return ok(service.distributions(period(q), dong, sigun, "true".equals(aggregate)));
    }
    @GetMapping("/commerce/industry-stats.json") public ResponseEntity<?> industryStats(@RequestParam Map<String, String> q) {
        allow(q, "period", "ksic", "dong", "sigun");
        String ksic = pattern(q, "ksic", "[0-9]{3}");
        String dong = pattern(q, "dong", service.region.code + "[0-9]{8}"), sigun = pattern(q, "sigun", service.region.code + "[0-9]{3}");
        if (ksic == null || dong != null && sigun != null) throw invalid();
        return ok(service.industryStats(period(q), ksic, dong, sigun));
    }
    @GetMapping("/facilities.json") public ResponseEntity<?> facilities(@RequestParam Map<String, String> q) {
        allow(q, "service", "period", "sigun");
        String type = pattern(q, "service", "settlement|commerce"); if (type == null) throw invalid();
        return ok(service.facilities(type, period(q), pattern(q, "sigun", service.region.code + "[0-9]{3}")));
    }
    @GetMapping("/population.json") public ResponseEntity<?> population(@RequestParam Map<String, String> q) {
        allow(q, "year"); return ok(service.population(pattern(q, "year", "[1-9][0-9]{3}")));
    }
    @GetMapping("/population/history.json") public ResponseEntity<?> history(@RequestParam Map<String, String> q) {
        allow(q, "sigunName", "dongName");
        String sigun = pattern(q, "sigunName", "[가-힣0-9.· ]{1,40}"), dong = pattern(q, "dongName", "[가-힣0-9.· ]{1,40}");
        if (sigun == null && dong != null) throw invalid();
        return ok(service.populationHistory(sigun, dong));
    }
    @GetMapping("/population/welfare-map.json") public ResponseEntity<?> welfareMap(@RequestParam Map<String, String> q) {
        allow(q, "year");
        return ok(service.welfareMap(required(q, "year", "2025")));
    }

    @GetMapping("/population/welfare-detail.json") public ResponseEntity<?> welfareDetail(@RequestParam Map<String, String> q) {
        allow(q, "year", "dong");
        return ok(service.welfareDetail(required(q, "year", "2024|2025"), required(q, "dong", service.region.code + "[0-9]{8}")));
    }

    @GetMapping("/population/welfare-grid.json") public ResponseEntity<?> welfareGrid(@RequestParam Map<String, String> q) {
        allow(q, "year", "west", "south", "east", "north", "after");
        String year = required(q, "year", "2024|2025");
        double west = coordinate(q, "west", 180), south = coordinate(q, "south", 90);
        double east = coordinate(q, "east", 180), north = coordinate(q, "north", 90);
        if (west >= east || south >= north) throw invalid();
        String after = pattern(q, "after", "[0-9]{1,8},[0-9]{1,8}");
        return ok(service.welfareGrid(year, west, south, east, north, after));
    }

    private static String required(Map<String, String> q, String key, String regex) {
        String value = pattern(q, key, regex);
        if (value == null) throw invalid();
        return value;
    }

    private static double coordinate(Map<String, String> q, String key, int limit) {
        double value = Double.parseDouble(required(q, key, "-?[0-9]{1,3}(\\.[0-9]{1,16})?"));
        if (Math.abs(value) > limit) throw invalid();
        return value;
    }
    private static ResponseEntity<?> ok(Object body) { return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(body); }
    @ExceptionHandler(DatamartException.class) public ResponseEntity<?> error(DatamartException e) {
        Map<String, Object> body = new LinkedHashMap<>(); body.put("code", e.getCode()); body.put("message", e.getMessage());
        return ResponseEntity.status(e.getStatus()).cacheControl(CacheControl.noStore()).body(body);
    }
    private static void allow(Map<String, String> q, String... keys) { if (!Arrays.asList(keys).containsAll(q.keySet())) throw invalid(); }
    private static String period(Map<String, String> q) { return pattern(q, "period", "[1-9][0-9]{3}(0[1-9]|1[0-2])"); }
    private static String pattern(Map<String, String> q, String key, String regex) {
        String value = q.get(key); if (value != null && !value.matches(regex)) throw invalid(); return value;
    }
    private static DatamartException invalid() { return new DatamartException(400, "INVALID_DATAMART_QUERY", "조회 조건을 확인해 주세요."); }
}
