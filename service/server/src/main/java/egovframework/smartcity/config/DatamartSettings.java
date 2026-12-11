package egovframework.smartcity.config;

import java.net.URI;
import java.util.List;
import java.util.Map;
import org.apache.commons.dbcp2.BasicDataSource;

public final class DatamartSettings {
    private DatamartSettings() { }

    public static BasicDataSource dataSource(Map<String, String> environment) {
        String url = environment.get("DATAMART_JDBC_URL");
        String username = environment.get("DATAMART_USERNAME");
        String password = environment.get("DATAMART_PASSWORD");
        if (blank(url) || blank(username) || blank(password)) return null;
        if (!url.startsWith("jdbc:postgresql://")) throw new IllegalArgumentException("PostgreSQL JDBC URL required");
        URI address = URI.create(url.substring(5));
        if (address.getHost() == null || address.getUserInfo() != null || address.getFragment() != null
                || address.getPath() == null || !address.getPath().matches("/[A-Za-z0-9_-]+")) {
            throw new IllegalArgumentException("PostgreSQL URL requires a host and database name");
        }
        BasicDataSource source = new BasicDataSource();
        source.setDriverClassName("org.postgresql.Driver");
        source.setUrl(url);
        source.setUsername(username);
        source.setPassword(password);
        source.setDefaultReadOnly(true);
        source.setMaxTotal(3);
        source.setMaxIdle(2);
        source.setMaxWaitMillis(5000);
        source.setDefaultQueryTimeout(10);
        source.setValidationQuery("SELECT 1");
        source.setValidationQueryTimeout(5);
        source.setTestOnBorrow(true);
        source.setConnectionProperties("connectTimeout=5;socketTimeout=45;ApplicationName=portal-datamart");
        source.setConnectionInitSqls(List.of("SET search_path TO datamart"));
        return source;
    }

    private static boolean blank(String value) { return value == null || value.isBlank(); }
}
