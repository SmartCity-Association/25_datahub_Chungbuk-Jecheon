package egovframework.smartcity.datamart;

import java.sql.Connection;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;

/** Bounded, read-only projections of supplied commerce statistics. */
final class CommerceStatisticsReader {
    private CommerceStatisticsReader() { }

    static List<Map<String, Object>> cardOrigins(Connection c, PortalRegion region, String period, String dong, String sigun, boolean aggregate) throws SQLException {
        List<Object> args = new ArrayList<>(Collections.singletonList(period));
        String where = scope(" WHERE crtr_ym=?", args, dong, sigun);
        // Both source codes already name Jeonbuk. Consolidate the historical code
        // in this response only, keeping the supplied amounts and other codes intact.
        String code = "CASE WHEN cstmr_rgn_unit_cd='CTPV' AND cstmr_rgn_cd='45' THEN '52' ELSE cstmr_rgn_cd END";
        String dimensions = aggregate ? "" : "mois_dong_cd,sigun_cd,";
        String sql = "SELECT crtr_ym," + dimensions + "'card_origin' AS dstb_type_cd," + code
            + " AS dstb_artcl_cd,MIN(cstmr_rgn_nm) AS artcl_nm,MIN(indct_seq) AS indct_seq,"
            + "SUM(crcd_use_amt) AS dstb_nvl,cstmr_rgn_unit_cd FROM " + region.from(DatamartService.CO_ORIGIN) + where
            + " GROUP BY crtr_ym," + dimensions + "cstmr_rgn_unit_cd," + code
            + " ORDER BY " + dimensions + "indct_seq,dstb_artcl_cd";
        return DatamartService.rows(c, sql, aggregate ? 100 : 5000, args.toArray());
    }

    static List<Map<String, Object>> industryStats(Connection c, PortalRegion region, String period, String ksic, String dong, String sigun) throws SQLException {
        List<Object> args = new ArrayList<>(); args.add(period); args.add(ksic);
        String where = scope(" WHERE crtr_ym=? AND ksic_sclsf_cd=?", args, dong, sigun);
        String sql = "SELECT crtr_ym,stats_type_cd,stats_artcl_cd,MIN(artcl_nm) AS artcl_nm,"
            + "MIN(indct_seq) AS indct_seq,SUM(stor_cnt) AS stor_cnt FROM " + region.from(DatamartService.CO_STORE_STATS) + where
            + " GROUP BY crtr_ym,stats_type_cd,stats_artcl_cd ORDER BY stats_type_cd,indct_seq,stats_artcl_cd";
        return DatamartService.rows(c, sql, 1000, args.toArray());
    }

    private static String scope(String where, List<Object> args, String dong, String sigun) {
        if (dong != null) { where += " AND mois_dong_cd=?"; args.add(dong); }
        if (sigun != null) { where += " AND sigun_cd=?"; args.add(sigun); }
        return where;
    }
}
