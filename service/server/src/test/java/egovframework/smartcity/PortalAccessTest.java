package egovframework.smartcity;

import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.oidcLogin;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;
import java.time.Instant;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.RequestPostProcessor;

@SpringBootTest
@AutoConfigureMockMvc
class PortalAccessTest {
    @Autowired MockMvc mvc;

    private static RequestPostProcessor permissions(String... permissions) {
        return oidcLogin().idToken(t -> t.expiresAt(Instant.now().plusSeconds(120)).claim("permissions", List.of(permissions)));
    }

    @Test void populationRequiresLoginOnBothRoutes() throws Exception {
        mvc.perform(get("/api/datamart/population.json")).andExpect(status().isUnauthorized());
        mvc.perform(get("/api/datamart/population/history.json")).andExpect(status().isUnauthorized());
        mvc.perform(get("/api/session")).andExpect(status().isUnauthorized());
    }

    @Test void missingPermissionBlocksAccess() throws Exception {
        mvc.perform(get("/api/datamart/population.json").with(permissions("admin.access")))
                .andExpect(status().isForbidden());
        mvc.perform(get("/api/datamart/population/history.json").with(permissions("dashboard.population.read")))
                .andExpect(status().isForbidden());
    }

    @Test void authorizedRequestReachesQueryValidation() throws Exception {
        var authorized = permissions("admin.access","dashboard.population.read");
        mvc.perform(get("/api/datamart/population.json?year=invalid").with(authorized))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.code").value("INVALID_DATAMART_QUERY"));
        mvc.perform(get("/api/session").with(authorized)).andExpect(status().isOk())
                .andExpect(jsonPath("$.permissions[0]").value("admin.access"))
                .andExpect(jsonPath("$.sessionRef").isString()).andExpect(jsonPath("$.csrfToken").isString()).andExpect(jsonPath("$.accessToken").doesNotExist());
    }

    @Test void publicDashboardsAcceptAnonymousRequests() throws Exception {
        for (String page : List.of("settlement","commerce","land-statistics"))
            mvc.perform(get("/api/datamart/" + page + ".json?unknown=true")).andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.code").value("INVALID_DATAMART_QUERY"));
    }

    @Test void reportAccessUsesTheSameSessionAndChecksCsrf() throws Exception {
        for (String service : List.of("settlement", "commerce", "population")) {
            String path = "/api/auth/report-access/" + service;
            mvc.perform(get(path)).andExpect(status().isUnauthorized());
            mvc.perform(post(path).with(permissions())).andExpect(status().isForbidden());
            mvc.perform(post(path).with(csrf()).with(permissions("admin.access", "dashboard.population.read")))
                    .andExpect(status().isOk()).andExpect(jsonPath("$.name").isString());
            mvc.perform(get(path).with(permissions()))
                    .andExpect("population".equals(service) ? status().isForbidden() : status().isOk());
        }
    }

    @Test void secretIsRequiredForInternalIdentity() throws Exception {
        mvc.perform(post("/internal/assistant-session").with(permissions("admin.access","dashboard.population.read")))
                .andExpect(status().isForbidden());
    }
}
