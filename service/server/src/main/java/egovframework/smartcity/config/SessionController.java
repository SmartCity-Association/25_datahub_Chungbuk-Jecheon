package egovframework.smartcity.config;

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.core.env.Environment;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.security.web.csrf.CsrfToken;
import org.springframework.security.oauth2.client.OAuth2AuthorizedClient;
import org.springframework.security.oauth2.client.authentication.OAuth2AuthenticationToken;
import org.springframework.security.oauth2.client.web.OAuth2AuthorizedClientRepository;
import org.springframework.security.oauth2.core.oidc.user.OidcUser;
import org.springframework.web.bind.annotation.*;

@RestController
public class SessionController {
    private final Environment env;
    private final OAuth2AuthorizedClientRepository clients;
    public SessionController(Environment env, OAuth2AuthorizedClientRepository clients) {
        this.env = env; this.clients = clients;
    }

    @GetMapping("/api/auth/login")
    ResponseEntity<?> login() {
        if (env.getProperty("PORTAL_OIDC_ISSUER", "").isBlank())
            return ResponseEntity.status(503).cacheControl(CacheControl.noStore()).body(Map.of("code","AUTH_NOT_CONFIGURED","message","관리자 인증을 설정해 주세요."));
        return ResponseEntity.status(302).location(URI.create("/api/auth/authorize/portal")).cacheControl(CacheControl.noStore()).build();
    }

    @GetMapping("/api/session")
    ResponseEntity<?> session(OAuth2AuthenticationToken login, CsrfToken csrf, HttpServletRequest request) throws java.security.NoSuchAlgorithmException {
        if (login == null || !(login.getPrincipal() instanceof OidcUser user)
                || !user.getIdToken().getExpiresAt().isAfter(Instant.now())) return ResponseEntity.status(401).cacheControl(CacheControl.noStore()).build();
        String sessionId = request.getSession().getId();
        String sessionRef = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(sessionId.getBytes(StandardCharsets.UTF_8)));
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(Map.of(
                "permissions",PortalSecurity.permissions(user), "sessionRef",sessionRef, "csrfToken",csrf.getToken()));
    }

    @PostMapping("/internal/assistant-session")
    ResponseEntity<?> identity(@RequestHeader(name="X-CB-Internal-Key", defaultValue="") String suppliedKey,
                               OAuth2AuthenticationToken login, HttpServletRequest request) {
        String expected = env.getProperty("PORTAL_INTERNAL_KEY", "");
        if (expected.length() < 32 || !MessageDigest.isEqual(expected.getBytes(StandardCharsets.UTF_8), suppliedKey.getBytes(StandardCharsets.UTF_8)))
            return ResponseEntity.status(403).cacheControl(CacheControl.noStore()).build();
        if (login == null || !(login.getPrincipal() instanceof OidcUser user) || request.getSession(false) == null)
            return ResponseEntity.status(401).cacheControl(CacheControl.noStore()).build();
        List<String> permissions = PortalSecurity.permissions(user);
        if (!permissions.contains("admin.access")) return ResponseEntity.status(403).cacheControl(CacheControl.noStore()).build();
        OAuth2AuthorizedClient client = clients.loadAuthorizedClient(login.getAuthorizedClientRegistrationId(), login, request);
        if (client == null || client.getAccessToken().getExpiresAt() == null) return ResponseEntity.status(401).cacheControl(CacheControl.noStore()).build();
        long expiresAt = Math.min(user.getIdToken().getExpiresAt().toEpochMilli(), client.getAccessToken().getExpiresAt().toEpochMilli());
        if (expiresAt <= System.currentTimeMillis()) return ResponseEntity.status(401).cacheControl(CacheControl.noStore()).build();
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(Map.of(
            "sessionId",request.getSession(false).getId(), "userId",user.getSubject(), "permissions",permissions,
            "accessToken",client.getAccessToken().getTokenValue(), "expiresAt",expiresAt));
    }
}
