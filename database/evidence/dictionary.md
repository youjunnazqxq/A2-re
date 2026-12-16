# 申请级宽表 v1｜字段字典

主表释义据原始列说明；历史字段按本项目 SQL。金额不换汇，原表未指定币种。

|字段|角色 / 来源|含义与计算|单位|缺失与例外|
|---|---|---|---|---|
|SK_ID_CURR|application_train：关联键；不入模|ID of loan in our sample|原表编码或类别|必填且唯一|
|TARGET|application_train：结果标签；不入模|Target variable (1 - client with payment difficulties: he/she had late payment more than X days on at least one of the first Y installments of the loan in our sample, 0 - all other cases)|标记|必填，限 0/1|
|NAME_CONTRACT_TYPE|application_train：申请时主表字段|Identification if loan is cash or revolving|原表编码或类别|空字段 → NULL；其余保留原值|
|CODE_GENDER|application_train：申请时主表字段|Gender of the client|原表编码或类别|空字段 → NULL；其余保留原值|
|FLAG_OWN_CAR|application_train：申请时主表字段|Flag if the client owns a car|标记|空字段 → NULL；其余保留原值|
|FLAG_OWN_REALTY|application_train：申请时主表字段|Flag if client owns a house or flat|标记|空字段 → NULL；其余保留原值|
|CNT_CHILDREN|application_train：申请时主表字段|Number of children the client has|数量|空字段 → NULL；其余保留原值|
|AMT_INCOME_TOTAL|application_train：申请时主表字段|Income of the client|原数据金额单位|空字段 → NULL；其余保留原值|
|AMT_CREDIT|application_train：申请时主表字段|Credit amount of the loan|原数据金额单位|空字段 → NULL；其余保留原值|
|AMT_ANNUITY|application_train：申请时主表字段|Loan annuity|原数据金额单位|空字段 → NULL；其余保留原值|
|AMT_GOODS_PRICE|application_train：申请时主表字段|For consumer loans it is the price of the goods for which the loan is given|原数据金额单位|空字段 → NULL；其余保留原值|
|NAME_TYPE_SUITE|application_train：申请时主表字段|Who was accompanying client when he was applying for the loan|原表编码或类别|空字段 → NULL；其余保留原值|
|NAME_INCOME_TYPE|application_train：申请时主表字段|Clients income type (businessman, working, maternity leave,…)|原表编码或类别|空字段 → NULL；其余保留原值|
|NAME_EDUCATION_TYPE|application_train：申请时主表字段|Level of highest education the client achieved|原表编码或类别|空字段 → NULL；其余保留原值|
|NAME_FAMILY_STATUS|application_train：申请时主表字段|Family status of the client|原表编码或类别|空字段 → NULL；其余保留原值|
|NAME_HOUSING_TYPE|application_train：申请时主表字段|What is the housing situation of the client (renting, living with parents, ...)|原表编码或类别|空字段 → NULL；其余保留原值|
|REGION_POPULATION_RELATIVE|application_train：申请时主表字段|Normalized population of region where client lives (higher number means the client lives in more populated region)|原表标准化人口指标|空字段 → NULL；其余保留原值|
|DAYS_BIRTH|application_train：申请时主表字段|Client's age in days at the time of application|相对申请日的天数|空字段 → NULL；其余保留原值|
|DAYS_EMPLOYED|application_train：申请时主表字段|How many days before the application the person started current employment|相对申请日的天数|空值或 365243 → NULL|
|DAYS_REGISTRATION|application_train：申请时主表字段|How many days before the application did client change his registration|相对申请日的天数|空字段 → NULL；其余保留原值|
|DAYS_ID_PUBLISH|application_train：申请时主表字段|How many days before the application did client change the identity document with which he applied for the loan|相对申请日的天数|空字段 → NULL；其余保留原值|
|OWN_CAR_AGE|application_train：申请时主表字段|Age of client's car|年|空字段 → NULL；其余保留原值|
|FLAG_MOBIL|application_train：申请时主表字段|Did client provide mobile phone (1=YES, 0=NO)|标记|空字段 → NULL；其余保留原值|
|FLAG_EMP_PHONE|application_train：申请时主表字段|Did client provide work phone (1=YES, 0=NO)|标记|空字段 → NULL；其余保留原值|
|FLAG_WORK_PHONE|application_train：申请时主表字段|Did client provide home phone (1=YES, 0=NO)|标记|空字段 → NULL；其余保留原值|
|FLAG_CONT_MOBILE|application_train：申请时主表字段|Was mobile phone reachable (1=YES, 0=NO)|标记|空字段 → NULL；其余保留原值|
|FLAG_PHONE|application_train：申请时主表字段|Did client provide home phone (1=YES, 0=NO)|标记|空字段 → NULL；其余保留原值|
|FLAG_EMAIL|application_train：申请时主表字段|Did client provide email (1=YES, 0=NO)|标记|空字段 → NULL；其余保留原值|
|OCCUPATION_TYPE|application_train：申请时主表字段|What kind of occupation does the client have|原表编码或类别|空字段 → NULL；其余保留原值|
|CNT_FAM_MEMBERS|application_train：申请时主表字段|How many family members does client have|数量|空字段 → NULL；其余保留原值|
|REGION_RATING_CLIENT|application_train：申请时主表字段|Our rating of the region where client lives (1,2,3)|原表编码或类别|空字段 → NULL；其余保留原值|
|REGION_RATING_CLIENT_W_CITY|application_train：申请时主表字段|Our rating of the region where client lives with taking city into account (1,2,3)|原表编码或类别|空字段 → NULL；其余保留原值|
|WEEKDAY_APPR_PROCESS_START|application_train：申请时主表字段|On which day of the week did the client apply for the loan|原表编码或类别|空字段 → NULL；其余保留原值|
|HOUR_APPR_PROCESS_START|application_train：申请时主表字段|Approximately at what hour did the client apply for the loan|小时|空字段 → NULL；其余保留原值|
|REG_REGION_NOT_LIVE_REGION|application_train：申请时主表字段|Flag if client's permanent address does not match contact address (1=different, 0=same, at region level)|原表编码或类别|空字段 → NULL；其余保留原值|
|REG_REGION_NOT_WORK_REGION|application_train：申请时主表字段|Flag if client's permanent address does not match work address (1=different, 0=same, at region level)|原表编码或类别|空字段 → NULL；其余保留原值|
|LIVE_REGION_NOT_WORK_REGION|application_train：申请时主表字段|Flag if client's contact address does not match work address (1=different, 0=same, at region level)|原表编码或类别|空字段 → NULL；其余保留原值|
|REG_CITY_NOT_LIVE_CITY|application_train：申请时主表字段|Flag if client's permanent address does not match contact address (1=different, 0=same, at city level)|原表编码或类别|空字段 → NULL；其余保留原值|
|REG_CITY_NOT_WORK_CITY|application_train：申请时主表字段|Flag if client's permanent address does not match work address (1=different, 0=same, at city level)|原表编码或类别|空字段 → NULL；其余保留原值|
|LIVE_CITY_NOT_WORK_CITY|application_train：申请时主表字段|Flag if client's contact address does not match work address (1=different, 0=same, at city level)|原表编码或类别|空字段 → NULL；其余保留原值|
|ORGANIZATION_TYPE|application_train：申请时主表字段|Type of organization where client works|原表编码或类别|空字段 → NULL；其余保留原值|
|EXT_SOURCE_1|application_train：申请时主表字段|Normalized score from external data source|原表标准化值|空字段 → NULL；其余保留原值|
|EXT_SOURCE_2|application_train：申请时主表字段|Normalized score from external data source|原表标准化值|空字段 → NULL；其余保留原值|
|EXT_SOURCE_3|application_train：申请时主表字段|Normalized score from external data source|原表标准化值|空字段 → NULL；其余保留原值|
|APARTMENTS_AVG|application_train：申请时主表字段|居住建筑的公寓指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|BASEMENTAREA_AVG|application_train：申请时主表字段|居住建筑的地下室面积指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|YEARS_BEGINEXPLUATATION_AVG|application_train：申请时主表字段|居住建筑的建筑启用年份指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|YEARS_BUILD_AVG|application_train：申请时主表字段|居住建筑的建造年份指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|COMMONAREA_AVG|application_train：申请时主表字段|居住建筑的公共区域面积指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|ELEVATORS_AVG|application_train：申请时主表字段|居住建筑的电梯指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|ENTRANCES_AVG|application_train：申请时主表字段|居住建筑的入口指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|FLOORSMAX_AVG|application_train：申请时主表字段|居住建筑的最高楼层指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|FLOORSMIN_AVG|application_train：申请时主表字段|居住建筑的最低楼层指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|LANDAREA_AVG|application_train：申请时主表字段|居住建筑的土地面积指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|LIVINGAPARTMENTS_AVG|application_train：申请时主表字段|居住建筑的居住公寓指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|LIVINGAREA_AVG|application_train：申请时主表字段|居住建筑的居住面积指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|NONLIVINGAPARTMENTS_AVG|application_train：申请时主表字段|居住建筑的非居住单元指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|NONLIVINGAREA_AVG|application_train：申请时主表字段|居住建筑的非居住面积指标（均值）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|APARTMENTS_MODE|application_train：申请时主表字段|居住建筑的公寓指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|BASEMENTAREA_MODE|application_train：申请时主表字段|居住建筑的地下室面积指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|YEARS_BEGINEXPLUATATION_MODE|application_train：申请时主表字段|居住建筑的建筑启用年份指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|YEARS_BUILD_MODE|application_train：申请时主表字段|居住建筑的建造年份指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|COMMONAREA_MODE|application_train：申请时主表字段|居住建筑的公共区域面积指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|ELEVATORS_MODE|application_train：申请时主表字段|居住建筑的电梯指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|ENTRANCES_MODE|application_train：申请时主表字段|居住建筑的入口指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|FLOORSMAX_MODE|application_train：申请时主表字段|居住建筑的最高楼层指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|FLOORSMIN_MODE|application_train：申请时主表字段|居住建筑的最低楼层指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|LANDAREA_MODE|application_train：申请时主表字段|居住建筑的土地面积指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|LIVINGAPARTMENTS_MODE|application_train：申请时主表字段|居住建筑的居住公寓指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|LIVINGAREA_MODE|application_train：申请时主表字段|居住建筑的居住面积指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|NONLIVINGAPARTMENTS_MODE|application_train：申请时主表字段|居住建筑的非居住单元指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|NONLIVINGAREA_MODE|application_train：申请时主表字段|居住建筑的非居住面积指标（众数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|APARTMENTS_MEDI|application_train：申请时主表字段|居住建筑的公寓指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|BASEMENTAREA_MEDI|application_train：申请时主表字段|居住建筑的地下室面积指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|YEARS_BEGINEXPLUATATION_MEDI|application_train：申请时主表字段|居住建筑的建筑启用年份指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|YEARS_BUILD_MEDI|application_train：申请时主表字段|居住建筑的建造年份指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|COMMONAREA_MEDI|application_train：申请时主表字段|居住建筑的公共区域面积指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|ELEVATORS_MEDI|application_train：申请时主表字段|居住建筑的电梯指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|ENTRANCES_MEDI|application_train：申请时主表字段|居住建筑的入口指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|FLOORSMAX_MEDI|application_train：申请时主表字段|居住建筑的最高楼层指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|FLOORSMIN_MEDI|application_train：申请时主表字段|居住建筑的最低楼层指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|LANDAREA_MEDI|application_train：申请时主表字段|居住建筑的土地面积指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|LIVINGAPARTMENTS_MEDI|application_train：申请时主表字段|居住建筑的居住公寓指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|LIVINGAREA_MEDI|application_train：申请时主表字段|居住建筑的居住面积指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|NONLIVINGAPARTMENTS_MEDI|application_train：申请时主表字段|居住建筑的非居住单元指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|NONLIVINGAREA_MEDI|application_train：申请时主表字段|居住建筑的非居住面积指标（中位数）；使用赛题归一化值，不倒推原始量纲|原表标准化值|空字段 → NULL；其余保留原值|
|FONDKAPREMONT_MODE|application_train：申请时主表字段|Normalized information about building where the client lives, What is average (_AVG suffix), modus (_MODE suffix), median (_MEDI suffix) apartment size, common area, living area, age of building, number of elevators, number of entrances, state of the building, number of floor|原表编码或类别|空字段 → NULL；其余保留原值|
|HOUSETYPE_MODE|application_train：申请时主表字段|Normalized information about building where the client lives, What is average (_AVG suffix), modus (_MODE suffix), median (_MEDI suffix) apartment size, common area, living area, age of building, number of elevators, number of entrances, state of the building, number of floor|原表编码或类别|空字段 → NULL；其余保留原值|
|TOTALAREA_MODE|application_train：申请时主表字段|Normalized information about building where the client lives, What is average (_AVG suffix), modus (_MODE suffix), median (_MEDI suffix) apartment size, common area, living area, age of building, number of elevators, number of entrances, state of the building, number of floor|原表标准化值|空字段 → NULL；其余保留原值|
|WALLSMATERIAL_MODE|application_train：申请时主表字段|Normalized information about building where the client lives, What is average (_AVG suffix), modus (_MODE suffix), median (_MEDI suffix) apartment size, common area, living area, age of building, number of elevators, number of entrances, state of the building, number of floor|原表编码或类别|空字段 → NULL；其余保留原值|
|EMERGENCYSTATE_MODE|application_train：申请时主表字段|Normalized information about building where the client lives, What is average (_AVG suffix), modus (_MODE suffix), median (_MEDI suffix) apartment size, common area, living area, age of building, number of elevators, number of entrances, state of the building, number of floor|原表编码或类别|空字段 → NULL；其余保留原值|
|OBS_30_CNT_SOCIAL_CIRCLE|application_train：申请时主表字段|How many observation of client's social surroundings with observable 30 DPD (days past due) default|数量|空字段 → NULL；其余保留原值|
|DEF_30_CNT_SOCIAL_CIRCLE|application_train：申请时主表字段|How many observation of client's social surroundings defaulted on 30 DPD (days past due)|数量|空字段 → NULL；其余保留原值|
|OBS_60_CNT_SOCIAL_CIRCLE|application_train：申请时主表字段|How many observation of client's social surroundings with observable 60 DPD (days past due) default|数量|空字段 → NULL；其余保留原值|
|DEF_60_CNT_SOCIAL_CIRCLE|application_train：申请时主表字段|How many observation of client's social surroundings defaulted on 60 (days past due) DPD|数量|空字段 → NULL；其余保留原值|
|DAYS_LAST_PHONE_CHANGE|application_train：申请时主表字段|How many days before application did client change phone|相对申请日的天数|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_2|application_train：申请时主表字段|Did client provide document 2|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_3|application_train：申请时主表字段|Did client provide document 3|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_4|application_train：申请时主表字段|Did client provide document 4|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_5|application_train：申请时主表字段|Did client provide document 5|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_6|application_train：申请时主表字段|Did client provide document 6|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_7|application_train：申请时主表字段|Did client provide document 7|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_8|application_train：申请时主表字段|Did client provide document 8|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_9|application_train：申请时主表字段|Did client provide document 9|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_10|application_train：申请时主表字段|Did client provide document 10|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_11|application_train：申请时主表字段|Did client provide document 11|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_12|application_train：申请时主表字段|Did client provide document 12|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_13|application_train：申请时主表字段|Did client provide document 13|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_14|application_train：申请时主表字段|Did client provide document 14|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_15|application_train：申请时主表字段|Did client provide document 15|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_16|application_train：申请时主表字段|Did client provide document 16|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_17|application_train：申请时主表字段|Did client provide document 17|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_18|application_train：申请时主表字段|Did client provide document 18|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_19|application_train：申请时主表字段|Did client provide document 19|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_20|application_train：申请时主表字段|Did client provide document 20|标记|空字段 → NULL；其余保留原值|
|FLAG_DOCUMENT_21|application_train：申请时主表字段|Did client provide document 21|标记|空字段 → NULL；其余保留原值|
|AMT_REQ_CREDIT_BUREAU_HOUR|application_train：申请时主表字段|Number of enquiries to Credit Bureau about the client one hour before application|数量|空字段 → NULL；其余保留原值|
|AMT_REQ_CREDIT_BUREAU_DAY|application_train：申请时主表字段|Number of enquiries to Credit Bureau about the client one day before application (excluding one hour before application)|数量|空字段 → NULL；其余保留原值|
|AMT_REQ_CREDIT_BUREAU_WEEK|application_train：申请时主表字段|Number of enquiries to Credit Bureau about the client one week before application (excluding one day before application)|数量|空字段 → NULL；其余保留原值|
|AMT_REQ_CREDIT_BUREAU_MON|application_train：申请时主表字段|Number of enquiries to Credit Bureau about the client one month before application (excluding one week before application)|数量|空字段 → NULL；其余保留原值|
|AMT_REQ_CREDIT_BUREAU_QRT|application_train：申请时主表字段|Number of enquiries to Credit Bureau about the client 3 month before application (excluding one month before application)|数量|空字段 → NULL；其余保留原值|
|AMT_REQ_CREDIT_BUREAU_YEAR|application_train：申请时主表字段|Number of enquiries to Credit Bureau about the client one day year (excluding last 3 months before application)|数量|空字段 → NULL；其余保留原值|
|bureau_account_n|历史汇总|bureau：DAYS_CREDIT<0 的不同征信账户数（原表账户键唯一）|个|无可用观测：0|
|has_bureau|历史汇总|bureau_account_n>0 则为 1，否则为 0|标记|无可用观测：0|
|bureau_latest_days|历史汇总|bureau：最近一笔可见授信距申请的天数，MIN(-DAYS_CREDIT)|天|无可用观测：NULL|
|bureau_month_account_n|历史汇总|bureau_balance 经账户映射：至少有一个申请月之前的月记录的历史账户数|个|无可用观测：0|
|bureau_known_account_n|历史汇总|上述账户中至少一次状态在 0–5 或 C 的账户数；X 和缺失不是已知正常|个|无可用观测：0|
|bureau_bad_account_n|历史汇总|上述账户中至少一次状态为 1–5 的不同账户数；只计观测到的不良，不能反推其余都正常|个|无可用观测：0|
|prev_application_n|历史汇总|previous_application：DAYS_DECISION<0 的历史申请数（历史申请键唯一）|笔|无可用观测：0|
|prev_refused_n|历史汇总|上述申请中状态为 Refused 的笔数|笔|无可用观测：0|
|prev_decided_n|历史汇总|上述申请中 Approved 或 Refused 的笔数；取消、未使用等不计入|笔|无可用观测：0|
|prev_refused_share|历史汇总|prev_refused_n / prev_decided_n，按十进制保留 10 位小数|比例|无可用观测：NULL|
|pos_loan_n|历史汇总|POS_CASH_balance：MONTHS_BALANCE<0 的不同 SK_ID_PREV 数|笔|无可用观测：0|
|pos_max_dpd|历史汇总|上述 POS 记录中最大的已知 SK_DPD；0 表示实际观测到的最大值为零|天|无可用观测：NULL|
|card_account_n|历史汇总|credit_card_balance：MONTHS_BALANCE<0 的不同 SK_ID_PREV 数|个|无可用观测：0|
|card_latest_utilization|历史汇总|信用卡：每笔本次申请最近可见月，在余额已知且额度>0的账户中，余额合计/额度合计；不跨月回填、不截断|比例|无可用观测：NULL|
|inst_due_n|历史汇总|installments_payments：申请日前到期且贷款、计划版本、期次键齐全的不同应还期次数；仅限记录中可识别的应还计划|期|无可用观测：0|
|inst_evaluable_n|历史汇总|上述期次中应还日一致、应还金额一致且为正且无缺失、付款日期可判断且申请前付款金额已知的期数|期|无可用观测：0|
|inst_paid_full_n|历史汇总|上述可判断期次中，申请日前实付合计达到本期应还额的期数；应还额只取一次|期|无可用观测：0|
