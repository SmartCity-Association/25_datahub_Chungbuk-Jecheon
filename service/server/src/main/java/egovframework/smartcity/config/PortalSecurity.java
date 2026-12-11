package egovframework.smartcity.config;

import java.net.URI;
import java.util.Arrays;
import java.util.List;
import java.util.Set;
import java.util.stream.Collectors;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.env.Environment;
import org.springframework.security.authorization.AuthorizationDecision;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.oauth2.client.registration.ClientRegistration;
import org.springframework.security.oauth2.client.registration.ClientRegistrations;
import org.springframework.security.oauth2.client.registration.InMemoryClientRegistrationRepository;
import org.springframework.security.oauth2.client.web.HttpSessionOAuth2AuthorizedClientRepository;
import org.springframework.security.oauth2.client.web.OAuth2AuthorizedClientRepository;
import org.springframework.security.oauth2.core.oidc.user.OidcUser;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.util.matcher.AntPathRequestMatcher;

@Configuration
public class PortalSecurity {
    private static final Set<String> KNOWN = Set.of("admin.access", "dashboard.population.read");

    static List<String> permissions(Object principal) {
        if (!(principal instanceof OidcUser user) || !user.getIdToken().getExpiresAt().isAfter(java.time.Instant.now())) return List.of();
        Object claim = user.getIdToken().getClaims().get("permissions");
        if (!(claim instanceof List<?> list)) return List.of();
        return KNOWN.stream().filter(list::contains).sorted().toList();
    }

    @Bean OAuth2AuthorizedClientRepository authorizedClients() {
        return new HttpSessionOAuth2AuthorizedClientRepository();
    }

    @Bean SecurityFilterChain security(HttpSecurity http, Environment env, OAuth2AuthorizedClientRepository clients) throws Exception {
        String issuer = env.getProperty("PORTAL_OIDC_ISSUER", "").trim();
        String id = env.getProperty("PORTAL_OIDC_CLIENT_ID", "").trim();
        String secret = env.getProperty("PORTAL_OIDC_CLIENT_SECRET", "");
        if (!issuer.isEmpty() || !id.isEmpty() || !secret.isEmpty()) {
            String origin = env.getRequiredProperty("PORTAL_PUBLIC_URL").trim();
            URI address = URI.create(origin);
            if (!List.of("http","https").contains(address.getScheme()) || address.getHost() == null
                    || address.getUserInfo() != null || address.getQuery() != null || address.getFragment() != null
                    || !address.getPath().isEmpty()) throw new IllegalStateException("PORTAL_PUBLIC_URL must be an HTTP(S) origin without a trailing slash");
            if (issuer.isEmpty() || id.isEmpty() || secret.isBlank()
                    || env.getProperty("PORTAL_INTERNAL_KEY", "").length() < 32) {
                throw new IllegalStateException("Configure the OIDC issuer, client credentials and a shared PORTAL_INTERNAL_KEY of at least 32 characters");
            }
            Set<String> scopes = Arrays.stream(env.getProperty("PORTAL_OIDC_SCOPES", "openid").trim().split("[ ,]+"))
                    .filter(value -> !value.isBlank()).collect(Collectors.toSet());
            scopes.add("openid");
            ClientRegistration registration = ClientRegistrations.fromIssuerLocation(issuer).registrationId("portal")
                    .clientId(id).clientSecret(secret).scope(scopes)
                    .redirectUri(origin + "/api/auth/callback").build();
            var registrations = new InMemoryClientRegistrationRepository(registration);
            http.oauth2Login(login -> login.clientRegistrationRepository(registrations).authorizedClientRepository(clients)
                    .loginPage("/api/auth/login")
                    .authorizationEndpoint(a -> a.baseUri("/api/auth/authorize"))
                    .redirectionEndpoint(r -> r.baseUri("/api/auth/callback"))
                    .defaultSuccessUrl("/visual/population", true)
                    .failureHandler((req,res,ex) -> res.sendError(401)));
        }
        http.authorizeHttpRequests(a -> a
                .requestMatchers("/api/datamart/population.json", "/api/datamart/population/**")
                    .access((auth, context) -> new AuthorizationDecision(permissions(auth.get().getPrincipal()).containsAll(KNOWN)))
                .requestMatchers("/api/datamart/**", "/api/auth/**", "/api/session", "/internal/assistant-session", "/error").permitAll()
                .anyRequest().denyAll())
            .requestCache(c -> c.disable())
            .csrf(c -> c.ignoringRequestMatchers(new AntPathRequestMatcher("/internal/assistant-session", "POST")))
            .logout(l -> l.logoutUrl("/api/auth/logout").deleteCookies("PORTAL_SESSION")
                    .logoutSuccessHandler((req,res,auth) -> res.setStatus(204)))
            .exceptionHandling(h -> h.authenticationEntryPoint((req,res,error) -> res.sendError(401))
                    .accessDeniedHandler((req,res,error) -> res.sendError(403)));
        return http.build();
    }
}
