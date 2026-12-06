# 指数—行业—概念—个股数据底座设计

版本：v1.0；日期：2026-12-02；仓库：ashare-market-scanner

## 1. 目标与边界
建立独立于个股日线采集程序的市场上下文数据层，为两条交易路径提供 point-in-time（当时可得）指数、行业、概念及成分股信息。
本阶段建立规范和数据契约，不修改四板块个股日线采集逻辑，不改变日更时间，不补采今天数据，也不把未经验证的板块特征加入 V3 参数搜索。

## 2. 分类体系决策
采用三层分类来源：
1. 东方财富行业/概念板块：交易情绪和市场主题层。以板块代码（BKxxxx）为主键，名称只作展示字段。行业、概念分开存储；同一股票允许属于多个概念。
2. 申万行业分类：作为主要的标准化行业分析体系，适合行业层级聚合和横向比较。必须记录分类版本及生效时间，不得把当前分类回填到历史日期。
3. 证监会 JR/T 0020—2024《上市公司行业统计分类与代码》：作为监管统计口径和交叉校验字段，不取代交易型行业/概念分类。
公司年报、半年报、临时公告和官网资料作为业务校准证据，不作为每日板块行情的替代品。公司业务事实需保留报告期、公告发布日期、来源链接和证据摘要。

## 3. 目录建议
data/market_context/
  indices/daily/YYYY-MM-DD.csv
  indices/universe.csv
  eastmoney_sectors/sector_master.csv
  eastmoney_sectors/daily/YYYY-MM-DD.csv
  eastmoney_sectors/members/YYYY-MM-DD.csv
  industry_taxonomy/sw/taxonomy_versions.csv
  industry_taxonomy/sw/stock_mapping.csv
  industry_taxonomy/csrc/taxonomy_versions.csv
  industry_taxonomy/csrc/stock_mapping.csv
  company_profiles/business_facts.csv
  features/daily/YYYY-MM-DD.csv
  audit/YYYY-MM-DD.json
所有文件按交易日分区，保留原始来源字段。原始层、标准化层、特征层分开；禁止只保存最终评分而丢弃原始字段。

## 4. 数据表契约
### 4.1 指数日线
主键：trade_date + index_code + source。
字段：trade_date,index_code,index_name,source,open,high,low,close,prev_close,volume,amount,change_pct,turnover_rate,published_at,collected_at,source_version。
优先指数：上证指数、深证成指、创业板指、科创50、沪深300、中证1000、国证2000。指数代码必须从来源元数据映射，不允许仅按名称猜代码。

### 4.2 东方财富板块主表
主键：source + sector_type + sector_code + valid_from。
字段：source,sector_type（industry/concept/regional）,sector_code,sector_name,parent_sector_code,parent_sector_name,valid_from,valid_to,first_seen_at,last_seen_at。
板块名称可能改名，板块代码才是关联键；如代码失效或重用，通过有效期和来源记录处理。

### 4.3 板块日行情
主键：trade_date + sector_code + source。
字段：trade_date,source,sector_type,sector_code,sector_name,open,high,low,close,prev_close,change_pct,volume,amount,turnover_rate,up_count,down_count,flat_count,limit_up_count,limit_down_count,leader_stock_code,leader_stock_name,leader_stock_change_pct,main_net_inflow,main_net_inflow_pct,super_large_net_inflow,large_net_inflow,medium_net_inflow,small_net_inflow,flow_methodology,source_timestamp,collected_at。
资金流字段允许为空。必须记录数据商及其计算口径；软件估算的主力净流入不得描述为交易所确认的机构真实资金流。

### 4.4 板块成分快照
主键：snapshot_date + sector_code + stock_code + source。当前阶段按周采集一次完整快照，文件名记录ISO年份和周次；09:26、14:40、15:30均复用最近一次成功完成的周快照，不在日内任务中抓取成分股。
字段：snapshot_date,source,sector_type,sector_code,sector_name,stock_code,stock_name,membership_status,source_timestamp,collected_at。
每周保存一次全量快照，文件按ISO年份/周次分区；仅在本周尚无完整快照时刷新。若本周刷新失败，继续读取最近一次完整快照，不发布部分数据。不能用今天的成分股名单回填历史日期。若无法获得历史成员档案，成员相关特征只能从开始留存快照之日之后启用。

### 4.5 标准行业映射
主键：taxonomy + taxonomy_version + stock_code + valid_from。
字段：taxonomy（sw/csrc）,taxonomy_version,stock_code,industry_l1_code,industry_l1_name,industry_l2_code,industry_l2_name,industry_l3_code,industry_l3_name,valid_from,valid_to,source,source_published_at,collected_at。
股票行业调整需新增有效期记录，不覆盖旧记录。

### 4.6 公司业务事实
主键：stock_code + fact_type + report_period + published_at + source。
字段：stock_code,company_name,fact_type,business_segment,product_or_service,revenue_amount,revenue_share_pct,report_period,published_at,source_type,source_url,evidence_summary,relevance_level,review_status,reviewed_at。
relevance_level：核心主营、重要业务、一般关联、仅概念关联、待核实。没有公开证据的关联必须标记待核实，不可凭新闻标题或概念标签推断。

### 4.7 日度特征表
主键：trade_date + stock_code + feature_version。
指数环境：指数1/5/10日收益、MA5/10/20位置、市场上涨比例、全市场中位涨幅。
行业环境：行业1/3/5日涨幅、行业上涨比例、中位涨幅、成交额变化、相对基准强度、涨停比例。
概念环境：概念1/3/5日涨幅、上涨比例、成交额变化、涨停数量、领涨股强度、持续性。
个股相对强度：个股收益减所属行业/概念收益；行业/概念排名；多概念归属分别记录。
元数据：feature_version,source_snapshot_ids,available_at,calculated_at。
同一股票有多个概念时，先保留多行关系或数组明细，再按策略明确聚合方法；不可简单重复计算候选事件或重复加权。

## 5. 关键计算定义
- breadth_up_pct = 上涨成分数 / 有效成分数 × 100。
- median_return_pct：当日成分股收益率中位数，降低极端权重股影响。
- amount_change_pct = 当日板块成交额 / 前一交易日板块成交额 - 1。
- relative_strength_5d = 板块5日收益率 - 基准指数5日收益率。
- stock_vs_sector_5d = 个股5日收益率 - 所属行业/概念5日收益率。
- limit_up_ratio = 涨停成分数 / 有效成分数。
成交额变化、成交量比和软件资金流入是不同指标，必须分别存储，不得互相替代。

## 6. Point-in-time 与防未来函数
每条记录尽可能保留 trade_date（行情所属交易日）、source_timestamp（来源端数据时间）、published_at（公告/分类信息公开时间）、collected_at（系统实际采集时间）、valid_from/valid_to（分类或成员关系有效期）、available_at（字段最早可供策略使用时间）。
日线收盘后才完整可得的板块日线、全日成交额和最终涨跌家数，只能用于收盘确认或下一交易日决策，不能伪装成14:45已知信息。历史回测按 available_at 截断。
缺失值保留 null 并生成审计记录；不补零、不用其他日期替代、不静默丢弃异常。

## 7. 数据源评估和使用顺序
### A. 东方财富
优先用于行业/概念板块代码、行情、板块成分和资金流字段。公开行情接口及 AKShare 封装可作为接入候选，但接口并非稳定的官方商业 API，可能限流、改字段或调整。必须先做小范围可用性、历史跨度、稳定性和字段口径验证。
当前成分接口通常返回当前成分；不能据此声称已获得完整历史成分。正式回测需要每日快照，或另行验证具备历史成员日期查询能力的数据源。
### B. 申万行业
用于稳定的行业分层分析。接入前核实数据授权、版本、历史调整记录和历史成分可用性。不要把无授权或只有当前快照的数据当作完整历史数据库。
### C. 证监会行业分类
采用 JR/T 0020—2024 作为监管统计分类参考。其分类依据与市场炒作概念不同，适合做交叉校验，不适合单独承担短线主题识别。
### D. 公司公开披露
优先级：定期报告/临时公告 > 公司官网正式产品资料 > 交易所披露 > 可靠媒体报道。公司业务资料低频更新，按公告发布日期增量维护，不需要每天爬取所有公司。

## 8. 指标进入交易模型的阶段
第一阶段只采集、审计、生成描述性特征，不参与V3选股和参数排序。
第二阶段做历史覆盖审计和 point-in-time 验证，尤其验证行业/概念成员历史快照是否存在。
第三阶段先做单变量分层和消融：在市场普涨、普跌、震荡、主线明确、板块轮动等环境分别比较两条交易路径。
第四阶段才把板块/指数特征纳入参数搜索，并采用时间切分、滚动样本外和多阶段市场验证。评分权重由样本外表现决定，不预设板块分数权重。

## 9. 验收标准
- 主键无重复；字段类型和单位固定。
- 交易日历完整，缺失日明确报告。
- 每个板块日行情均可追溯到来源和采集时间。
- 每个成分快照可证明对应日期，不能用当前名单代替历史名单。
- 分类版本、有效期、公告发布日期均可追溯。
- 原始字段、派生特征和算法版本分层保存。
- 指标缺失率、来源错误、延迟、重复、异常值均有审计报告。
- 在满足历史成员和信息可得时间要求前，相关特征不得进入历史回测。

## 10. 数据源决策更新（2026-12-06，北京时间）

本节为用户最新确认，覆盖本文件第2、3、7节中将东方财富作为交易型行业/概念主数据源的旧决定。市场环境采集正式切换至同花顺（10jqka）：行业/概念代码、名称和板块指数日线统一使用THS体系，数据目录为`market_context/ths_sectors/`。THS板块代码与东方财富BK代码不可直接互换；旧`eastmoney_sectors/`资产永久保留，不迁移、不覆盖。板块资金流不采集。当前成分股只保存带日期的快照，`historical_membership=false`，不得回填历史。THS指数接口未提供的换手率和来源时间戳保持null；涨跌幅及振幅由连续指数收盘数据计算。该数据源切换不改变四板块个股日线采集和1+4编排。
