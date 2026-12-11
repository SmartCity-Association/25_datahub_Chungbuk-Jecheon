package egovframework.smartcity.datamart;

import static egovframework.smartcity.datamart.DatamartService.*;

/** Chungbuk scope for Ministry of the Interior administrative codes and province-level reports. */
enum PortalRegion {
    CHUNGBUK;

    final String code = "43";
    final String provinceName = "충청북도";

    String from(String table) {
        return from(table, "scoped");
    }

    String from(String table, String alias) {
        String filter = switch (table) {
            case ST_SIGUN -> codeFilter("r.sigun_cd");
            case ST_INFRA -> codeFilter("r.rgn_cd");
            case ST_DONG, ST_FACILITY, CO_REGION, CO_INDUSTRY, CO_DIST, CO_ORIGIN, CO_STORE_STATS,
                 CO_FACILITY, PopulationWelfareReader.INDEX, PopulationWelfareReader.GRID -> codeFilter("r.mois_dong_cd");
            case PO_SUMMARY, PO_SIGUN, PO_DONG -> "r.ctpv_nm='" + provinceName + "'";
            case PO_SIGUN_CLUSTER, PO_DONG_CLUSTER, PO_STATS, PO_FACTORS -> populationScope(table);
            default -> throw new IllegalArgumentException("Unsupported regional table: " + table);
        };
        return "(SELECT r.* FROM " + table + " r WHERE " + filter + ") " + alias;
    }

    String codeFilter(String column) {
        return "CAST(" + column + " AS text) LIKE '" + code + "%'";
    }

    private String populationScope(String table) {
        // Older result tables omit the province. Infer it only when their period/year
        // (and district for district-level rows) belongs to exactly one source province.
        String lookup = table.equals(PO_FACTORS) ? PO_SUMMARY : PO_SIGUN;
        String identity = "p.crt_ym=r.crt_ym AND p.crtr_yr=r.crtr_yr"
            + (table.equals(PO_FACTORS) ? "" : " AND p.sigun_nm=r.sigun_nm");
        return "COALESCE(to_jsonb(r)->>'ctpv_nm', (SELECT CASE WHEN COUNT(DISTINCT p.ctpv_nm)=1 THEN MIN(p.ctpv_nm) END FROM "
            + lookup + " p WHERE " + identity + "))='" + provinceName + "'";
    }

    String tourismFilter() {
        // Jecheon was the original single-city delivery and carried no dong column.
        String dong = "to_jsonb(t)->>'mois_dong_cd'";
        return "(" + dong + " IS NULL OR " + codeFilter(dong) + ")";
    }
}
