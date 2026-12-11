package egovframework.smartcity.datamart;

import static egovframework.smartcity.datamart.DatamartService.*;
import static org.junit.jupiter.api.Assertions.*;
import java.sql.Connection;

import java.sql.Statement;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.apache.commons.dbcp2.BasicDataSource;

/** PostgreSQL/PostGIS integration tests. Fixtures use connection-local temporary tables. */
@EnabledIfEnvironmentVariable(named = "PORTAL_TEST_JDBC_URL", matches = ".+")
class RegionalDatamartTest {
    private Connection db;
    private BasicDataSource source;

    @BeforeEach void connect() throws Exception {
        source = new BasicDataSource();
        source.setUrl(System.getenv("PORTAL_TEST_JDBC_URL"));
        source.setUsername(System.getenv("PGUSER"));
        source.setPassword(System.getenv("PGPASSWORD"));
        source.setMaxTotal(1);
        db = source.getConnection();
        execute("SET search_path = pg_temp, pg_catalog");
    }

    @AfterEach void disconnect() throws Exception { db.close(); source.close(); }

    private void execute(String... commands) throws Exception {
        try (Statement statement = db.createStatement()) {
            for (String command : commands) statement.execute(command);
        }
    }

    private DatamartService service() throws Exception {
        db.close();
        return new DatamartService(source, PortalRegion.CHUNGBUK);
    }

    @SuppressWarnings("unchecked")
    private static List<Map<String, Object>> list(Map<String, Object> response, String key) {
        return (List<Map<String, Object>>) response.get(key);
    }

    @Test void settlementUsesLocalMonthAndProvinceInfrastructure() throws Exception {
        execute("CREATE TEMP TABLE " + ST_DONG + " (crtr_ym text, scnr_id text, ctpv_rnk int, mois_dong_cd text)",
            "CREATE TEMP TABLE " + ST_SIGUN + " (crtr_ym text, scnr_id text, ctpv_rnk int, sigun_cd text)",
            "CREATE TEMP TABLE " + ST_INFRA + " (crtr_ym text, anls_unit_se_cd text, rgn_cd text)",
            "INSERT INTO " + ST_DONG + " VALUES ('202511','1',1,'3011051000'),('202601','1',1,'4311051000')",
            "INSERT INTO " + ST_SIGUN + " VALUES ('202511','1',1,'30110'),('202601','1',1,'43110')",
            "INSERT INTO " + ST_INFRA + " VALUES ('202511','CTPV','30'),('202601','CTPV','43')");
        var chungbuk = service().settlement(null);
        assertEquals("4311051000",list(chungbuk,"dongs").get(0).get("mois_dong_cd"));
        assertEquals("43",list(chungbuk,"infrastructure").get(0).get("rgn_cd"));
        assertEquals("202601",list(chungbuk,"dongs").get(0).get("crtr_ym"));
        assertThrows(DatamartException.class, () -> service().settlement("202511"));
    }

    @Test void landGridsFollowParentsAndCountsReflectVisibleObservations() throws Exception {
        execute("CREATE TEMP TABLE dm_land_metadata (singleton int,dataset_sha256 text,metadata_json text,imported_at timestamp)",
            "CREATE TEMP TABLE dm_land_area (unit_code text, area_id text,name text,parent_id text,geometry_json text,area_json text)",
            "CREATE TEMP TABLE dm_land_observation (metric_id text,unit_code text,area_id text,period text,value numeric,status text,source_id text)",
            "INSERT INTO dm_land_metadata VALUES (1,'abc','{\"schemaVersion\":1,\"mode\":\"live\",\"status\":\"ready\"}',now())",
            "INSERT INTO dm_land_area VALUES ('C','30','대전',null,null,'{}'),('S','30110','중구','30',null,'{}'),"
            + "('G1','GRID-A','격자','30110',null,'{}'),('C','43','충북',null,null,'{}'),('S','43110','청주','43',null,'{}'),('G1','GRID-B','격자','43110',null,'{}')",
            "INSERT INTO dm_land_observation VALUES ('map-001','G1','GRID-A','2024',1,'ok','u'),('map-001','G1','GRID-B','2025',2,'ok','c')");
        var result = service().landStatistics();
        assertEquals(3, list(result,"areas").size());
        assertEquals(List.of("2025"), result.get("periods"));
        assertEquals("GRID-B", list(result,"observations").get(0).get("areaId"));
        assertEquals(1, ((Map<?,?>) result.get("counts")).get("observations"));
    }

    @Test void aggregateSalesFilterStoreRegionButKeepCustomerOrigin() throws Exception {
        execute("CREATE TEMP TABLE " + CO_ORIGIN + " (crtr_ym text, mois_dong_cd text, sigun_cd text,cstmr_rgn_unit_cd text,cstmr_rgn_cd text,cstmr_rgn_nm text,indct_seq int,crcd_use_amt numeric)",
            "INSERT INTO " + CO_ORIGIN + " VALUES ('202512','3011051000','30110','CTPV','43','충청북도',1,80),('202512','4311051000','43110','CTPV','11','서울특별시',1,900)");
        var rows = CommerceStatisticsReader.cardOrigins(db,PortalRegion.CHUNGBUK,"202512",null,null,true);
        assertEquals(1, rows.size());
        assertEquals(900, ((Number) rows.get(0).get("dstb_nvl")).intValue());
        assertEquals("11",rows.get(0).get("dstb_artcl_cd"));
    }

    @Test void untaggedMixedProvinceAggregatesAreExcluded() throws Exception {
        execute("CREATE TEMP TABLE " + PO_SUMMARY + " (crt_ym text, crtr_yr text,ctpv_nm text)",
            "CREATE TEMP TABLE " + PO_FACTORS + " (crt_ym text,crtr_yr text,ctpv_nm text,n int)",
            "CREATE TEMP TABLE " + PO_SIGUN + " (crt_ym text,crtr_yr text,ctpv_nm text,sigun_nm text)",
            "CREATE TEMP TABLE " + PO_STATS + " (crt_ym text,crtr_yr text,sigun_nm text,n int)",
            "INSERT INTO " + PO_SUMMARY + " VALUES ('202610','2025','대전광역시'),('202610','2025','충청북도')",
            "INSERT INTO " + PO_FACTORS + " VALUES ('202610','2025',null,0),('202610','2025','충청북도',2)",
            "INSERT INTO " + PO_SIGUN + " VALUES ('202610','2025','충청북도','중구'),('202610','2025','부산광역시','중구'),('202610','2025','충청북도','제천시')",
            "INSERT INTO " + PO_STATS + " VALUES ('202610','2025','중구',0),('202610','2025','제천시',1)");
        assertEquals(List.of(Map.of("n",2)), rows(db,"SELECT n FROM "+PortalRegion.CHUNGBUK.from(PO_FACTORS),10));
        assertEquals(List.of(Map.of("n",1)), rows(db,"SELECT n FROM "+PortalRegion.CHUNGBUK.from(PO_STATS),10));
    }

    @Test void tourismFiltersForeignDistrictsAndIncludesOlderJecheonRows() throws Exception {
        String[] tables = {TourismReader.MONTHLY, TourismReader.HOURLY, TourismReader.DEMOGRAPHICS,
            TourismReader.INDUSTRIES, TourismReader.SUMMARY, TourismReader.CCTV};
        String[] columns = {"crtr_ym text,wkdy_wknd_se_nm text,dlylvng_ppltn_cnt numeric,rsdnt_crcd_use_amt numeric,vstr_crcd_use_amt numeric",
            "tmzon_cd text,wkdy_wknd_se_nm text,avg_dlylvng_ppltn_cnt numeric",
            "crtr_ym text,wkdy_wknd_se_nm text,dmnsn_se_cd text,dmnsn_vl text,crcd_use_amt numeric,crcd_use_nocs int",
            "rsdnt_vstr_se_cd text,ksic_sclsf_nm text,crcd_use_amt numeric,crcd_use_amt_rt numeric",
            "dlylvng_ppltn_wknd_rt numeric,vstr_crcd_use_amt_wknd_rt numeric,vtlty_type_nm text,crcd_use_sls_amt numeric",
            "cctv_nm text,crtr_ymd text,wkdy_wknd_se_nm text,vhcl_cntom int"};
        for (int i=0;i<tables.length;i++)
            execute("CREATE TEMP TABLE " + tables[i] + " (poi_nm text,poi_clsf_nm text,mois_dong_cd text," + columns[i] + ")");
        execute("INSERT INTO " + TourismReader.SUMMARY + " (poi_nm,poi_clsf_nm,mois_dong_cd) VALUES "
            + "('시장','상권','3011051000'),('시장','상권','3014051000'),('시장','상권','4315051000'),('제천명소','관광지',null)");
        assertEquals(1, list(service().tourism("시장"),"summary").size());
        assertEquals(1,list(service().tourism("제천명소"),"summary").size());
    }

    @Test void welfareMapDetailAndGridFilterProvinceBeforeCalculatingComparisons() throws Exception {
        execute("CREATE TEMP TABLE "+PopulationWelfareReader.INDEX+" (crtr_ym text,ctpv_rnk int,mois_dong_cd text,sigun_cd text,emd_nm text,eldrly_ppltn_cnt numeric)",
            "INSERT INTO "+PopulationWelfareReader.INDEX+" VALUES ('202512',1,'3011051000','30110','중앙동',120),('202512',1,'4311051000','43110','중앙동',999)",
            "CREATE TEMP TABLE "+PopulationWelfareReader.LIVING+" (crtr_yr text,cmpr_yr text,anls_unit_se_cd text,rgn_cd text)",
            "INSERT INTO "+PopulationWelfareReader.LIVING+" VALUES ('2025','2024','CTPV','30'),('2025','2024','CTPV','43')",
            "CREATE TEMP TABLE "+PopulationWelfareReader.GRID+" (crtr_yr text,cmpr_yr text,mois_dong_cd text,grid_xcrd int,grid_ycrd int,cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt numeric,crtr_yr_eldrly_avg_dlylvng_ppltn_cnt numeric)",
            "INSERT INTO "+PopulationWelfareReader.GRID+" VALUES ('2025','2024','3011051000',1120000,1730000,1,2),('2025','2024','4311051000',995000,1830000,20,40)");
        var service = service();
        assertEquals(1,list(service.welfareMap("2025"),"rows").size());
        var detail = service.welfareDetail("2025","4311051000");
        assertEquals(List.of("43"), list(detail,"living").stream().map(row -> row.get("rgn_cd")).toList());
        var grid = service.welfareGrid("2025",124,32,132,40,null);
        var points = (List<?>) grid.get("rows");
        assertEquals(1,points.size());
        assertEquals("4311051000",((List<?>) points.get(0)).get(2));
    }
}
