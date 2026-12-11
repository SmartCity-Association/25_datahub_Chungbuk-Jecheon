package egovframework.smartcity.datamart;

import static org.junit.jupiter.api.Assertions.*;
import java.util.Map;
import org.junit.jupiter.api.Test;

class RegionalQueryTest {
    @Test void regionSpecificQueryValidationRunsBeforeOpeningTheDatabase() {
        var controller = new DatamartController(new DatamartService(null, PortalRegion.CHUNGBUK));
        assertEquals(400, assertThrows(DatamartException.class, () ->
            controller.facilities(Map.of("service", "settlement", "sigun", "11110"))).getStatus());
        assertEquals(400, assertThrows(DatamartException.class, () ->
            controller.welfareDetail(Map.of("year", "2025", "dong", "1111051000"))).getStatus());
        assertEquals("DATAMART_NOT_CONFIGURED", assertThrows(DatamartException.class, () ->
            controller.welfareDetail(Map.of("year", "2025", "dong", "4311151000"))).getCode());
    }
}
