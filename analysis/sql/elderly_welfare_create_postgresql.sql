-- 고령인구 복지취약지역 분석 결과 4종 테이블 생성
-- db_insert/eldrly_wlfar_analysis_result_schema.json에서 생성. 기존 테이블 DROP/ALTER 없음.
BEGIN;

CREATE TABLE public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt (
    crtr_ym CHAR(6) NOT NULL,
    mois_dong_cd VARCHAR(10) NOT NULL,
    sigun_cd VARCHAR(5) NOT NULL,
    sigun_nm VARCHAR(40) NOT NULL,
    emd_nm VARCHAR(40) NOT NULL,
    eldrly_ppltn_rt NUMERIC(5,2) NOT NULL,
    eldrly_ppltn_cnt NUMERIC(12,1) NOT NULL,
    eldrly_ppltn_icdc_rt NUMERIC(7,2) NOT NULL,
    eldrly_ppltn1kper_snwlfclt_cnt NUMERIC(10,3) NOT NULL,
    ppltn1kper_hsptl_clin_cnt NUMERIC(10,3) NOT NULL,
    busstop_dnsty NUMERIC(7,2) NOT NULL,
    eldrly_ppltn_cnctr_scr NUMERIC(7,2) NOT NULL,
    wlfar_mdlcr_acs_scr NUMERIC(7,2) NOT NULL,
    mvmn_acs_scr NUMERIC(7,2) NOT NULL,
    wlfar_vlnrb_idx NUMERIC(5,2) NOT NULL,
    ctpv_rnk NUMERIC(10,0) NOT NULL,
    wlfar_vlnrb_grd_nm VARCHAR(40) NOT NULL,
    vlnrb_fctr_cn VARCHAR(200),
    wlfar_vlnrb_idx_hotspot_stndrz_scr NUMERIC(10,3) NOT NULL,
    wlfar_vlnrb_idx_hotspot_sgnfprb NUMERIC(5,4) NOT NULL,
    wlfar_vlnrb_idx_hotspot_jgmt_nm VARCHAR(40) NOT NULL,
    eldrly_ppltn_rt_hotspot_stndrz_scr NUMERIC(10,3) NOT NULL,
    eldrly_ppltn_rt_hotspot_sgnfprb NUMERIC(5,4) NOT NULL,
    eldrly_ppltn_rt_hotspot_jgmt_nm VARCHAR(40) NOT NULL,
    crsp_se_nm VARCHAR(40) NOT NULL,
    CONSTRAINT pk_emd_eldrly_wlfar_vlnrb_anls_rslt PRIMARY KEY (crtr_ym, mois_dong_cd),
    CHECK (crtr_ym ~ '^[0-9]{4}(0[1-9]|1[0-2])$'),
    CHECK (mois_dong_cd ~ '^43[0-9]{8}$'),
    CHECK (sigun_cd ~ '^43[0-9]{3}$'),
    CHECK (eldrly_ppltn_rt <> 'NaN'::numeric AND eldrly_ppltn_rt >= 0 AND eldrly_ppltn_rt <= 100),
    CHECK (eldrly_ppltn_cnt <> 'NaN'::numeric AND eldrly_ppltn_cnt >= 0),
    CHECK (eldrly_ppltn_icdc_rt <> 'NaN'::numeric),
    CHECK (eldrly_ppltn1kper_snwlfclt_cnt <> 'NaN'::numeric AND eldrly_ppltn1kper_snwlfclt_cnt >= 0),
    CHECK (ppltn1kper_hsptl_clin_cnt <> 'NaN'::numeric AND ppltn1kper_hsptl_clin_cnt >= 0),
    CHECK (busstop_dnsty <> 'NaN'::numeric AND busstop_dnsty >= 0),
    CHECK (eldrly_ppltn_cnctr_scr <> 'NaN'::numeric AND eldrly_ppltn_cnctr_scr >= 0 AND eldrly_ppltn_cnctr_scr <= 100),
    CHECK (wlfar_mdlcr_acs_scr <> 'NaN'::numeric AND wlfar_mdlcr_acs_scr >= 0 AND wlfar_mdlcr_acs_scr <= 100),
    CHECK (mvmn_acs_scr <> 'NaN'::numeric AND mvmn_acs_scr >= 0 AND mvmn_acs_scr <= 100),
    CHECK (wlfar_vlnrb_idx <> 'NaN'::numeric AND wlfar_vlnrb_idx >= 0 AND wlfar_vlnrb_idx <= 100),
    CHECK (ctpv_rnk <> 'NaN'::numeric AND ctpv_rnk >= 1),
    CHECK (wlfar_vlnrb_grd_nm IN ('1등급', '2등급', '3등급', '4등급', '5등급')),
    CHECK (wlfar_vlnrb_idx_hotspot_stndrz_scr <> 'NaN'::numeric),
    CHECK (wlfar_vlnrb_idx_hotspot_sgnfprb <> 'NaN'::numeric AND wlfar_vlnrb_idx_hotspot_sgnfprb >= 0 AND wlfar_vlnrb_idx_hotspot_sgnfprb <= 1),
    CHECK (wlfar_vlnrb_idx_hotspot_jgmt_nm IN ('핫스팟 99%', '핫스팟 95%', '핫스팟 90%', '유의하지 않음', '콜드스팟 90%', '콜드스팟 95%', '콜드스팟 99%')),
    CHECK (eldrly_ppltn_rt_hotspot_stndrz_scr <> 'NaN'::numeric),
    CHECK (eldrly_ppltn_rt_hotspot_sgnfprb <> 'NaN'::numeric AND eldrly_ppltn_rt_hotspot_sgnfprb >= 0 AND eldrly_ppltn_rt_hotspot_sgnfprb <= 1),
    CHECK (eldrly_ppltn_rt_hotspot_jgmt_nm IN ('핫스팟 99%', '핫스팟 95%', '핫스팟 90%', '유의하지 않음', '콜드스팟 90%', '콜드스팟 95%', '콜드스팟 99%')),
    CHECK (crsp_se_nm IN ('최우선 대응', '우선 대응', '관찰'))
);
COMMENT ON TABLE public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt IS '읍면동고령복지취약분석결과';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.crtr_ym IS '기준연월';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.mois_dong_cd IS '행정안전부행정동코드';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.sigun_cd IS '시군코드';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.sigun_nm IS '시군명';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.emd_nm IS '읍면동명';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.eldrly_ppltn_rt IS '고령인구비율';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.eldrly_ppltn_cnt IS '고령인구수';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.eldrly_ppltn_icdc_rt IS '고령인구증감비율';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.eldrly_ppltn1kper_snwlfclt_cnt IS '고령인구천명당노인복지시설수';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.ppltn1kper_hsptl_clin_cnt IS '인구천명당병원의원수';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.busstop_dnsty IS '버스정류장밀도';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.eldrly_ppltn_cnctr_scr IS '고령인구밀집점수';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.wlfar_mdlcr_acs_scr IS '복지의료접근점수';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.mvmn_acs_scr IS '이동접근점수';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.wlfar_vlnrb_idx IS '복지취약지수';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.ctpv_rnk IS '시도순위';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.wlfar_vlnrb_grd_nm IS '복지취약등급명';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.vlnrb_fctr_cn IS '취약요인내용';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.wlfar_vlnrb_idx_hotspot_stndrz_scr IS '복지취약지수핫스팟표준화점수';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.wlfar_vlnrb_idx_hotspot_sgnfprb IS '복지취약지수핫스팟유의확률';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.wlfar_vlnrb_idx_hotspot_jgmt_nm IS '복지취약지수핫스팟판정명';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.eldrly_ppltn_rt_hotspot_stndrz_scr IS '고령인구비율핫스팟표준화점수';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.eldrly_ppltn_rt_hotspot_sgnfprb IS '고령인구비율핫스팟유의확률';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.eldrly_ppltn_rt_hotspot_jgmt_nm IS '고령인구비율핫스팟판정명';
COMMENT ON COLUMN public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt.crsp_se_nm IS '대응구분명';
CREATE INDEX ix_emd_eldrly_wlfar_vlnrb_anls_rslt_01 ON public.tn_emd_eldrly_wlfar_vlnrb_anls_rslt (crtr_ym, sigun_cd);

CREATE TABLE public.tn_eldrly_dlylvng_ppltn_stats (
    crtr_yr CHAR(4) NOT NULL,
    cmpr_yr CHAR(4) NOT NULL,
    anls_unit_se_cd VARCHAR(20) NOT NULL,
    rgn_cd VARCHAR(10) NOT NULL,
    rgn_nm VARCHAR(200) NOT NULL,
    sigun_cd VARCHAR(5),
    sigun_nm VARCHAR(40),
    cmpr_yr_avg_dlylvng_ppltn_cnt NUMERIC(12,1) NOT NULL,
    crtr_yr_avg_dlylvng_ppltn_cnt NUMERIC(12,1) NOT NULL,
    cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt NUMERIC(12,1) NOT NULL,
    crtr_yr_eldrly_avg_dlylvng_ppltn_cnt NUMERIC(12,1) NOT NULL,
    eldrly_avg_dlylvng_ppltn_icdc_cnt NUMERIC(12,1) NOT NULL,
    eldrly_avg_dlylvng_ppltn_icdc_rt NUMERIC(7,2) NOT NULL,
    cmpr_yr_eldrly_dlylvng_ppltn_rt NUMERIC(5,2) NOT NULL,
    crtr_yr_eldrly_dlylvng_ppltn_rt NUMERIC(5,2) NOT NULL,
    eldrly_dlylvng_ppltn_rt_icdc_nvl NUMERIC(7,2) NOT NULL,
    ctpv_rnk NUMERIC(10,0),
    sigun_rnk NUMERIC(10,0),
    CONSTRAINT pk_eldrly_dlylvng_ppltn_stats PRIMARY KEY (crtr_yr, anls_unit_se_cd, rgn_cd),
    CHECK (crtr_yr ~ '^[0-9]{4}$'),
    CHECK (cmpr_yr ~ '^[0-9]{4}$'),
    CHECK (anls_unit_se_cd IN ('DONG', 'SGG', 'CTPV')),
    CHECK (sigun_cd ~ '^43[0-9]{3}$'),
    CHECK (cmpr_yr_avg_dlylvng_ppltn_cnt <> 'NaN'::numeric AND cmpr_yr_avg_dlylvng_ppltn_cnt >= 0),
    CHECK (crtr_yr_avg_dlylvng_ppltn_cnt <> 'NaN'::numeric AND crtr_yr_avg_dlylvng_ppltn_cnt >= 0),
    CHECK (cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt <> 'NaN'::numeric AND cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt >= 0),
    CHECK (crtr_yr_eldrly_avg_dlylvng_ppltn_cnt <> 'NaN'::numeric AND crtr_yr_eldrly_avg_dlylvng_ppltn_cnt >= 0),
    CHECK (eldrly_avg_dlylvng_ppltn_icdc_cnt <> 'NaN'::numeric),
    CHECK (eldrly_avg_dlylvng_ppltn_icdc_rt <> 'NaN'::numeric),
    CHECK (cmpr_yr_eldrly_dlylvng_ppltn_rt <> 'NaN'::numeric AND cmpr_yr_eldrly_dlylvng_ppltn_rt >= 0 AND cmpr_yr_eldrly_dlylvng_ppltn_rt <= 100),
    CHECK (crtr_yr_eldrly_dlylvng_ppltn_rt <> 'NaN'::numeric AND crtr_yr_eldrly_dlylvng_ppltn_rt >= 0 AND crtr_yr_eldrly_dlylvng_ppltn_rt <= 100),
    CHECK (eldrly_dlylvng_ppltn_rt_icdc_nvl <> 'NaN'::numeric),
    CHECK (ctpv_rnk <> 'NaN'::numeric AND ctpv_rnk >= 1),
    CHECK (sigun_rnk <> 'NaN'::numeric AND sigun_rnk >= 1),
    CHECK (cmpr_yr < crtr_yr),
    CHECK ((anls_unit_se_cd = 'DONG' AND rgn_cd ~ '^43[0-9]{8}$' AND sigun_cd IS NOT NULL AND sigun_rnk IS NOT NULL) OR (anls_unit_se_cd = 'SGG' AND rgn_cd = sigun_cd AND sigun_rnk IS NULL) OR (anls_unit_se_cd = 'CTPV' AND rgn_cd = '43' AND sigun_cd IS NULL AND ctpv_rnk IS NULL AND sigun_rnk IS NULL))
);
COMMENT ON TABLE public.tn_eldrly_dlylvng_ppltn_stats IS '고령생활인구통계';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.crtr_yr IS '기준연도';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.cmpr_yr IS '비교연도';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.anls_unit_se_cd IS '분석단위구분코드';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.rgn_cd IS '지역코드';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.rgn_nm IS '지역명';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.sigun_cd IS '시군코드';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.sigun_nm IS '시군명';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.cmpr_yr_avg_dlylvng_ppltn_cnt IS '비교연도평균생활인구수';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.crtr_yr_avg_dlylvng_ppltn_cnt IS '기준연도평균생활인구수';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt IS '비교연도고령평균생활인구수';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.crtr_yr_eldrly_avg_dlylvng_ppltn_cnt IS '기준연도고령평균생활인구수';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.eldrly_avg_dlylvng_ppltn_icdc_cnt IS '고령평균생활인구증감수';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.eldrly_avg_dlylvng_ppltn_icdc_rt IS '고령평균생활인구증감비율';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.cmpr_yr_eldrly_dlylvng_ppltn_rt IS '비교연도고령생활인구비율';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.crtr_yr_eldrly_dlylvng_ppltn_rt IS '기준연도고령생활인구비율';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.eldrly_dlylvng_ppltn_rt_icdc_nvl IS '고령생활인구비율증감수치';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.ctpv_rnk IS '시도순위';
COMMENT ON COLUMN public.tn_eldrly_dlylvng_ppltn_stats.sigun_rnk IS '시군순위';
CREATE INDEX ix_eldrly_dlylvng_ppltn_stats_01 ON public.tn_eldrly_dlylvng_ppltn_stats (crtr_yr, sigun_cd);

CREATE TABLE public.tn_eldrly_ppltn_rt_stats (
    crtr_yr CHAR(4) NOT NULL,
    anls_unit_se_cd VARCHAR(20) NOT NULL,
    rgn_cd VARCHAR(10) NOT NULL,
    rgn_nm VARCHAR(200) NOT NULL,
    eldrly_ppltn_rt NUMERIC(5,2) NOT NULL,
    CONSTRAINT pk_eldrly_ppltn_rt_stats PRIMARY KEY (crtr_yr, anls_unit_se_cd, rgn_cd),
    CHECK (crtr_yr ~ '^[0-9]{4}$'),
    CHECK (anls_unit_se_cd IN ('DONG', 'SGG', 'CTPV')),
    CHECK (eldrly_ppltn_rt <> 'NaN'::numeric AND eldrly_ppltn_rt >= 0 AND eldrly_ppltn_rt <= 100),
    CHECK ((anls_unit_se_cd = 'SGG' AND rgn_cd ~ '^43[0-9]{3}$') OR (anls_unit_se_cd = 'CTPV' AND rgn_cd = '43'))
);
COMMENT ON TABLE public.tn_eldrly_ppltn_rt_stats IS '고령인구비율통계';
COMMENT ON COLUMN public.tn_eldrly_ppltn_rt_stats.crtr_yr IS '기준연도';
COMMENT ON COLUMN public.tn_eldrly_ppltn_rt_stats.anls_unit_se_cd IS '분석단위구분코드';
COMMENT ON COLUMN public.tn_eldrly_ppltn_rt_stats.rgn_cd IS '지역코드';
COMMENT ON COLUMN public.tn_eldrly_ppltn_rt_stats.rgn_nm IS '지역명';
COMMENT ON COLUMN public.tn_eldrly_ppltn_rt_stats.eldrly_ppltn_rt IS '고령인구비율';

CREATE TABLE public.tn_grid_eldrly_dlylvng_ppltn_stats (
    crtr_yr CHAR(4) NOT NULL,
    cmpr_yr CHAR(4) NOT NULL,
    grid_xcrd NUMERIC(10,0) NOT NULL,
    grid_ycrd NUMERIC(10,0) NOT NULL,
    mois_dong_cd VARCHAR(10) NOT NULL,
    sigun_cd VARCHAR(5) NOT NULL,
    cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt NUMERIC(12,1) NOT NULL,
    crtr_yr_eldrly_avg_dlylvng_ppltn_cnt NUMERIC(12,1) NOT NULL,
    eldrly_avg_dlylvng_ppltn_icdc_cnt NUMERIC(12,1) NOT NULL,
    CONSTRAINT pk_grid_eldrly_dlylvng_ppltn_stats PRIMARY KEY (crtr_yr, grid_xcrd, grid_ycrd),
    CHECK (crtr_yr ~ '^[0-9]{4}$'),
    CHECK (cmpr_yr ~ '^[0-9]{4}$'),
    CHECK (grid_xcrd <> 'NaN'::numeric),
    CHECK (grid_ycrd <> 'NaN'::numeric),
    CHECK (mois_dong_cd ~ '^43[0-9]{8}$'),
    CHECK (sigun_cd ~ '^43[0-9]{3}$'),
    CHECK (cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt <> 'NaN'::numeric AND cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt >= 0),
    CHECK (crtr_yr_eldrly_avg_dlylvng_ppltn_cnt <> 'NaN'::numeric AND crtr_yr_eldrly_avg_dlylvng_ppltn_cnt >= 0),
    CHECK (eldrly_avg_dlylvng_ppltn_icdc_cnt <> 'NaN'::numeric),
    CHECK (cmpr_yr < crtr_yr),
    CHECK (mod(grid_xcrd, 50) = 25 AND mod(grid_ycrd, 50) = 25)
);
COMMENT ON TABLE public.tn_grid_eldrly_dlylvng_ppltn_stats IS '격자고령생활인구통계';
COMMENT ON COLUMN public.tn_grid_eldrly_dlylvng_ppltn_stats.crtr_yr IS '기준연도';
COMMENT ON COLUMN public.tn_grid_eldrly_dlylvng_ppltn_stats.cmpr_yr IS '비교연도';
COMMENT ON COLUMN public.tn_grid_eldrly_dlylvng_ppltn_stats.grid_xcrd IS '격자X좌표';
COMMENT ON COLUMN public.tn_grid_eldrly_dlylvng_ppltn_stats.grid_ycrd IS '격자Y좌표';
COMMENT ON COLUMN public.tn_grid_eldrly_dlylvng_ppltn_stats.mois_dong_cd IS '행정안전부행정동코드';
COMMENT ON COLUMN public.tn_grid_eldrly_dlylvng_ppltn_stats.sigun_cd IS '시군코드';
COMMENT ON COLUMN public.tn_grid_eldrly_dlylvng_ppltn_stats.cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt IS '비교연도고령평균생활인구수';
COMMENT ON COLUMN public.tn_grid_eldrly_dlylvng_ppltn_stats.crtr_yr_eldrly_avg_dlylvng_ppltn_cnt IS '기준연도고령평균생활인구수';
COMMENT ON COLUMN public.tn_grid_eldrly_dlylvng_ppltn_stats.eldrly_avg_dlylvng_ppltn_icdc_cnt IS '고령평균생활인구증감수';
CREATE INDEX ix_grid_eldrly_dlylvng_ppltn_stats_01 ON public.tn_grid_eldrly_dlylvng_ppltn_stats (crtr_yr, mois_dong_cd);
CREATE INDEX ix_grid_eldrly_dlylvng_ppltn_stats_02 ON public.tn_grid_eldrly_dlylvng_ppltn_stats (crtr_yr, sigun_cd);
COMMIT;
