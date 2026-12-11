package egovframework.smartcity.datamart;

import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Calendar;
import java.util.Locale;
import java.util.TimeZone;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** PostgreSQL stores migrated import timestamps in UTC; the portal displays Korea time. */
final class ImportTimestamp {
    private static final ZoneId DISPLAY_ZONE = ZoneId.of("Asia/Seoul");
    private static final DateTimeFormatter SECONDS = DateTimeFormatter.ofPattern("uuuu-MM-dd HH:mm:ss", Locale.ROOT);
    private static final Pattern FRACTION = Pattern.compile("\\.[0-9]{1,9}$");

    private ImportTimestamp() { }

    static Timestamp read(Connection c, ResultSet row, String column) throws SQLException {
        return "postgresql".equals(DatamartService.databaseSource(c))
            ? row.getTimestamp(column, Calendar.getInstance(TimeZone.getTimeZone("UTC")))
            : row.getTimestamp(column);
    }

    static String display(Connection c, ResultSet row, String column) throws SQLException {
        String original = row.getString(column);
        if (original == null || !"postgresql".equals(DatamartService.databaseSource(c))) return original;
        Timestamp timestamp = read(c, row, column);
        if (timestamp == null) return null;
        Matcher fraction = FRACTION.matcher(original);
        // Keep the driver's fractional digits exactly, including trailing zeros.
        return SECONDS.format(timestamp.toInstant().atZone(DISPLAY_ZONE)) + (fraction.find() ? fraction.group() : "");
    }
}
