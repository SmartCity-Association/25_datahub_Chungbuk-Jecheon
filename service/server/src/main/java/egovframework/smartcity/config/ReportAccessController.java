package egovframework.smartcity.config;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.security.oauth2.client.authentication.OAuth2AuthenticationToken;
import org.springframework.security.oauth2.core.oidc.user.OidcUser;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class ReportAccessController {
    private static final Set<String> SERVICES = Set.of("settlement", "commerce", "population");

    @RequestMapping(path = "/api/auth/report-access/{service}", method = {RequestMethod.GET, RequestMethod.POST})
    ResponseEntity<?> check(@PathVariable String service, OAuth2AuthenticationToken login) {
        if (!SERVICES.contains(service)) return status(404);
        if (login == null || !(login.getPrincipal() instanceof OidcUser user)
                || user.getIdToken().getExpiresAt() == null
                || !user.getIdToken().getExpiresAt().isAfter(Instant.now())) return status(401);
        if ("population".equals(service) && !PortalSecurity.permissions(user)
                .containsAll(List.of("admin.access", "dashboard.population.read"))) return status(403);
        String name = user.getFullName();
        if (name == null || name.isBlank()) name = user.getPreferredUsername();
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(Map.of("name", name == null ? "" : name));
    }

    private static ResponseEntity<Void> status(int status) {
        return ResponseEntity.status(status).cacheControl(CacheControl.noStore()).build();
    }
}
