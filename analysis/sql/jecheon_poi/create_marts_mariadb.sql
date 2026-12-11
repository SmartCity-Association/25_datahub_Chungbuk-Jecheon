-- MariaDB 11.8 신규 테이블 생성. 기존 테이블 자동 삭제·변경 없음.

CREATE TABLE `tn_poi_crcd_use_ppltn_chrc_stats` (
  `poi_nm` VARCHAR(100) NOT NULL COMMENT '제천시 분석 대상 관심지점명',
  `poi_clsf_nm` VARCHAR(20) NOT NULL COMMENT '관심지점 분류명. 관광지 또는 상권',
  `crtr_ym` CHAR(6) NOT NULL COMMENT '기준 연월. YYYYMM',
  `wkdy_wknd_se_nm` VARCHAR(20) NOT NULL COMMENT '평일 또는 주말 구분명',
  `dmnsn_se_cd` VARCHAR(4) NOT NULL COMMENT 'gndr: 성별, age: 연령별. 원본 소문자 코드 보존',
  `dmnsn_vl` VARCHAR(20) NOT NULL COMMENT 'gndr이면 M 또는 F. age이면 10대~60대 또는 70세 이상. 두 컬럼으로 분리하지 않음',
  `crcd_use_amt` DECIMAL(15,0) NOT NULL COMMENT '신용카드 사용 금액. 단위 원',
  `crcd_use_nocs` DECIMAL(10,0) NOT NULL COMMENT '신용카드 사용 건수. 단위 건',
  PRIMARY KEY (`poi_nm`,`poi_clsf_nm`,`crtr_ym`,`wkdy_wknd_se_nm`,`dmnsn_se_cd`,`dmnsn_vl`),
  KEY `ix_lookup` (`crtr_ym`, `dmnsn_se_cd`),
  CHECK (`poi_clsf_nm` IN ('관광지', '상권')),
  CHECK (`crtr_ym` REGEXP '^[0-9]{4}(0[1-9]|1[0-2])$'),
  CHECK (`wkdy_wknd_se_nm` IN ('평일', '주말')),
  CHECK (`dmnsn_se_cd` IN ('gndr', 'age')),
  CHECK (`crcd_use_amt` >= 0),
  CHECK (`crcd_use_nocs` >= 0),
  CHECK ((`dmnsn_se_cd` = 'gndr' AND `dmnsn_vl` IN ('M', 'F')) OR (`dmnsn_se_cd` = 'age' AND `dmnsn_vl` IN ('10대', '20대', '30대', '40대', '50대', '60대', '70세 이상')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='관심지점 신용카드 사용 인구특성 통계';

CREATE TABLE `tn_poi_ksic_crcd_use_stats` (
  `poi_nm` VARCHAR(100) NOT NULL COMMENT '제천시 분석 대상 관심지점명',
  `poi_clsf_nm` VARCHAR(20) NOT NULL COMMENT '관심지점 분류명. 관광지 또는 상권',
  `rsdnt_vstr_se_cd` VARCHAR(3) NOT NULL COMMENT 'RES: 고객 시군구코드가 43150인 거주자. VIS: 그 외 방문자',
  `ksic_sclsf_nm` VARCHAR(100) NOT NULL COMMENT '한국표준산업분류 소분류명. 코드의 업종명 보정 결과를 그대로 보존',
  `crcd_use_amt` DECIMAL(15,0) NOT NULL COMMENT '신용카드 사용 금액. 단위 원',
  `crcd_use_amt_rt` DECIMAL(5,1) NOT NULL COMMENT '해당 POI 전체 카드 금액 대비 업종 및 거주자방문자 구분별 금액 비율. 단위 %',
  PRIMARY KEY (`poi_nm`,`poi_clsf_nm`,`rsdnt_vstr_se_cd`,`ksic_sclsf_nm`),
  KEY `ix_lookup` (`rsdnt_vstr_se_cd`, `ksic_sclsf_nm`),
  CHECK (`poi_clsf_nm` IN ('관광지', '상권')),
  CHECK (`rsdnt_vstr_se_cd` IN ('RES', 'VIS')),
  CHECK (`crcd_use_amt` >= 0),
  CHECK (`crcd_use_amt_rt` BETWEEN 0 AND 100)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='관심지점 한국표준산업분류 신용카드 사용 통계';

CREATE TABLE `tn_poi_ym_dlylvng_ppltn_crcd_use_stats` (
  `poi_nm` VARCHAR(100) NOT NULL COMMENT '제천시 분석 대상 관심지점명',
  `poi_clsf_nm` VARCHAR(20) NOT NULL COMMENT '관심지점 분류명. 관광지 또는 상권',
  `crtr_ym` CHAR(6) NOT NULL COMMENT '기준 연월. YYYYMM',
  `wkdy_wknd_se_nm` VARCHAR(20) NOT NULL COMMENT '평일 또는 주말 구분명',
  `dlylvng_ppltn_cnt` DECIMAL(22,12) NOT NULL COMMENT '월별 평일주말 그룹의 원천 생활인구 수치 합계. 분석 코드의 sum 유지. 단위 명',
  `rsdnt_crcd_use_amt` DECIMAL(15,0) NOT NULL COMMENT '고객 시군구코드 43150인 거주자의 월별 평일주말 카드 사용 금액. 단위 원',
  `vstr_crcd_use_amt` DECIMAL(15,0) NOT NULL COMMENT '고객 시군구코드가 43150이 아닌 방문자의 월별 평일주말 카드 사용 금액. 단위 원',
  PRIMARY KEY (`poi_nm`,`poi_clsf_nm`,`crtr_ym`,`wkdy_wknd_se_nm`),
  KEY `ix_lookup` (`crtr_ym`, `wkdy_wknd_se_nm`),
  CHECK (`poi_clsf_nm` IN ('관광지', '상권')),
  CHECK (`crtr_ym` REGEXP '^[0-9]{4}(0[1-9]|1[0-2])$'),
  CHECK (`wkdy_wknd_se_nm` IN ('평일', '주말')),
  CHECK (`dlylvng_ppltn_cnt` >= 0),
  CHECK (`rsdnt_crcd_use_amt` >= 0),
  CHECK (`vstr_crcd_use_amt` >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='관심지점 연월 생활인구 신용카드 사용 통계';

CREATE TABLE `tn_poi_tmzon_dlylvng_ppltn_stats` (
  `poi_nm` VARCHAR(100) NOT NULL COMMENT '제천시 분석 대상 관심지점명',
  `poi_clsf_nm` VARCHAR(20) NOT NULL COMMENT '관심지점 분류명. 관광지 또는 상권',
  `tmzon_cd` VARCHAR(2) NOT NULL COMMENT '원천 시간대 코드. 00~23시, 두 자리 문자열 유지',
  `wkdy_wknd_se_nm` VARCHAR(20) NOT NULL COMMENT '평일 또는 주말 구분명',
  `avg_dlylvng_ppltn_cnt` DECIMAL(10,3) NOT NULL COMMENT '분석 기간의 시간대 및 평일주말별 원천 생활인구 수치 평균. 원본 소수 1자리 유지. 단위 명',
  PRIMARY KEY (`poi_nm`,`poi_clsf_nm`,`tmzon_cd`,`wkdy_wknd_se_nm`),
  KEY `ix_lookup` (`tmzon_cd`, `wkdy_wknd_se_nm`),
  CHECK (`poi_clsf_nm` IN ('관광지', '상권')),
  CHECK (`tmzon_cd` REGEXP '^(0[0-9]|1[0-9]|2[0-3])$'),
  CHECK (`wkdy_wknd_se_nm` IN ('평일', '주말')),
  CHECK (`avg_dlylvng_ppltn_cnt` >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='관심지점 시간대 생활인구 통계';

CREATE TABLE `tn_poi_vtlty_type_anls_rslt` (
  `poi_nm` VARCHAR(100) NOT NULL COMMENT '제천시 분석 대상 관심지점명',
  `poi_clsf_nm` VARCHAR(20) NOT NULL COMMENT '관심지점 분류명. 관광지 또는 상권',
  `dlylvng_ppltn_wknd_rt` DECIMAL(5,1) NOT NULL COMMENT '해당 POI 전체 생활인구 수치 중 주말 비율. 단위 %',
  `vstr_crcd_use_amt_wknd_rt` DECIMAL(5,1) NOT NULL COMMENT '방문자 카드 금액 중 주말 비율. 방문자 자료가 없으면 전체 카드 금액 기준으로 대체하는 분석 코드 유지. 단위 %',
  `vtlty_type_nm` VARCHAR(40) NOT NULL COMMENT '주말 생활인구 및 카드 금액 비율을 기준선 28.6%와 비교한 활력유형',
  `crcd_use_sls_amt` DECIMAL(15,2) NOT NULL COMMENT '해당 POI 분석 기간 전체 카드 매출. 단위 억원. 원으로 환산하지 않음',
  PRIMARY KEY (`poi_nm`,`poi_clsf_nm`),
  KEY `ix_lookup` (`vtlty_type_nm`),
  CHECK (`poi_clsf_nm` IN ('관광지', '상권')),
  CHECK (`dlylvng_ppltn_wknd_rt` BETWEEN 0 AND 100),
  CHECK (`vstr_crcd_use_amt_wknd_rt` BETWEEN 0 AND 100),
  CHECK (`vtlty_type_nm` IN ('관광소비 견인형', '체류형 잠재활력형', '목적성 외지소비형', '근린정주 생활형')),
  CHECK (`crcd_use_sls_amt` >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='관심지점 활력유형 분석 결과';

CREATE TABLE `tn_poi_day_cctv_vhcl_stats` (
  `poi_nm` VARCHAR(100) NOT NULL COMMENT '제천시 분석 대상 관심지점명',
  `poi_clsf_nm` VARCHAR(20) NOT NULL COMMENT '관심지점 분류명. 관광지 또는 상권',
  `cctv_nm` VARCHAR(100) NOT NULL COMMENT 'CCTV 관측지점명. 원천 관측지점명 그대로 유지',
  `crtr_ymd` CHAR(8) NOT NULL COMMENT 'CCTV 차량 집계 기준 일자. YYYYMMDD',
  `wkdy_wknd_se_nm` VARCHAR(20) NOT NULL COMMENT '평일 또는 주말 구분명',
  `vhcl_cntom` DECIMAL(10,0) NOT NULL COMMENT '해당 관측지점의 일 통과 차량 대수. 단위 대. 원천 vst_vhcl_cnt 집계값',
  PRIMARY KEY (`poi_nm`,`cctv_nm`,`crtr_ymd`),
  KEY `ix_lookup` (`crtr_ymd`, `poi_nm`),
  CHECK (`poi_clsf_nm` IN ('관광지', '상권')),
  CHECK (`wkdy_wknd_se_nm` IN ('평일', '주말')),
  CHECK (`crtr_ymd` REGEXP '^[0-9]{4}(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])$'),
  CHECK (`vhcl_cntom` >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='관심지점 일별 CCTV 차량 통계';
