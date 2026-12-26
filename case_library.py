# -*- coding: utf-8 -*-
"""相似案例库（阶段 D，劳动合同先行，2026-12-26 agent 联网核实入库）。

红线：只用公开裁判文书与法院/人社官方典型案例，逐条打开来源页核实；
绝不编造案号、法院、赔偿金额——官方典型案例多为脱敏发布、不披露案号，
未披露的如实标「未披露」。查不到可靠裁判案例的风险点明示暂无（如 L-02
试用期工资仅有官方咨询答复，不冒充裁判案例入库）。
只摘要裁判要点，不整篇转载；当事人一律化名（来源本身已脱敏）。
个案结果不保证你的案件同样判决；旧案例标注年份与口径变化。
"""
import legal_library

CASES = [
    {"contract_type": "劳动合同", "risk_id": "L-01", "category": "期限与续约",
     "case_no": "未披露（官方以案释法案例）", "court": "审理法院未披露（一审、二审）",
     "year": None,
     "summary": "陈某入职北京某公司2年多，双方先后签5份3年期劳动合同、约定5次试用期并延长4次，后公司以不能胜任为由发试用期辞退通知",
     "disputed_clause": "多次重签合同并重复约定/延长试用期",
     "court_view": "同一用人单位与同一劳动者只能约定一次试用期；延长、重签、协商一致均不能突破次数限制，违法约定已履行的按试用期满月工资付赔偿金",
     "outcome": "一审判付违法约定试用期赔偿金42924.14元、违法解除赔偿金48000元，二审维持",
     "similarity": "与重复约定/延长试用期直接对应，协商一致也不能使二次试用合法",
     "source_url": "https://sfj.beijing.gov.cn/sfj/sfdt/jssp/543515238/index.html",
     "source_name": "北京市司法局官网以案释法", "anonymized": True},
    {"contract_type": "劳动合同", "risk_id": "L-03", "category": "主体与资质",
     "case_no": "未披露（官方典型案例）", "court": "审理法院未披露（经仲裁与法院审理）",
     "year": 2020,
     "summary": "李某2019年入职某公司做软件开发，多次要求签劳动合同被以无合同范本为由拒绝，2020年离职主张未签合同两倍工资差额",
     "disputed_clause": "无书面劳动合同（用人单位拒签）",
     "court_view": "用工超过1个月不满1年未订立书面合同的每月付两倍工资；满1年未签的差额最长支持11个月，此后视为无固定期限合同",
     "outcome": "法院判付2019年9月至2020年8月未签劳动合同两倍工资差额（金额来源未披露）",
     "similarity": "拒签/拖延签书面合同主张二倍工资，与风险点完全对应",
     "source_url": "https://rsj.beijing.gov.cn/xwsl/mtgz/202207/t20220706_2765050.html",
     "source_name": "北京市人力资源和社会保障局官网", "anonymized": True},
    {"contract_type": "劳动合同", "risk_id": "L-04", "category": "社会保险与假期",
     "case_no": "未披露（最高法典型案例六）", "court": "审理法院未披露",
     "year": 2025,
     "summary": "朱某2022年入职某保安公司，双方约定不缴社保、费用以补助形式直接发放，后朱某以约定违法解除合同并主张经济补偿",
     "disputed_clause": "不缴纳社会保险费、改发补助的约定",
     "court_view": "缴纳社保费是法定义务，不因双方约定免除，不缴社保的约定无效；以未依法缴社保解除合同的符合经济补偿法定情形",
     "outcome": "法院判保安公司支付解除劳动合同经济补偿（金额来源未披露）",
     "similarity": "与放弃社保/补贴代替社保完全对应，最高法典型案例",
     "source_url": "https://www.court.gov.cn/zixun/xiangqing/472681.html",
     "source_name": "最高人民法院官网典型案例（2025年发布）", "anonymized": True},
    {"contract_type": "劳动合同", "risk_id": "L-05", "category": "工作岗位与调岗",
     "case_no": "未披露（人社部函〔2025〕28号案例2）",
     "court": "劳动人事争议仲裁委员会（未具名）", "year": 2025,
     "summary": "工程师赵某月薪基本工资3000元加项目津贴14000元，告知怀孕后被公司未经协商宣布退出项目组并按3000元发薪",
     "disputed_clause": "合同区分参与项目/等待项目期间，等待期间仅发基本工资，公司据此主张未参与项目",
     "court_view": "退出项目不符合约定情形、未经同意，属变相调岗；因怀孕降低工资违法",
     "outcome": "仲裁裁决按17000元/月补齐孕期工资差额",
     "similarity": "未经协商单方调岗并借工资结构降薪；差异：本案含孕期特殊保护",
     "source_url": "https://www.court.gov.cn/zixun/xiangqing/462311.html",
     "source_name": "最高人民法院官网（人社部、最高法联合发布）", "anonymized": True},
    {"contract_type": "劳动合同", "risk_id": "L-06", "category": "付款与结算",
     "case_no": "未披露（官方典型案例）", "court": "仲裁委员会（未具名）",
     "year": 2019,
     "summary": "餐饮公司杂工黄某月工资3000元、每周休息日加班1天，公司按北京市最低工资而非3000元计算加班费",
     "disputed_clause": "约定月工资3000元，同时约定加班工资基数以最低工资标准计算",
     "court_view": "加班基数首先按合同约定的本人工资标准确定，最低工资只是下限，不能压低至最低工资作基数",
     "outcome": "仲裁裁决以月工资3000元为基数补付休息日加班工资差额（金额来源未载）",
     "similarity": "另行约定低基数压低加班费；差异：未涉及社保缴费基数",
     "source_url": "https://rsj.beijing.gov.cn/bm/ztzl/dxal/201912/t20191206_880179.html",
     "source_name": "北京市人力资源和社会保障局官网典型案例", "anonymized": True},
    {"contract_type": "劳动合同", "risk_id": "L-07", "category": "付款与结算",
     "case_no": "未披露（人社部函〔2021〕90号第二批案例2）",
     "court": "劳动人事争议仲裁委员会（未具名）", "year": 2021,
     "summary": "科技公司员工张某月工资20000元，入职被要求签署合同附件，离职索要加班费，公司承认加班但以自愿放弃拒付",
     "disputed_clause": "附件约定自愿加入奋斗者计划、放弃加班费",
     "court_view": "放弃加班费免除用人单位法定责任、排除劳动者权利且显失公平，应认定无效",
     "outcome": "仲裁裁决支付2020年6月至12月加班费24000元",
     "similarity": "以自愿奋斗/自愿放弃包装无偿加班，与风险点直接对应",
     "source_url": "http://www.court.gov.cn/zixun/xiangqing/319151.html",
     "source_name": "最高人民法院官网（人社部、最高法联合发布）", "anonymized": True},
    {"contract_type": "劳动合同", "risk_id": "L-09", "category": "违约责任",
     "case_no": "未披露（官方典型案例）", "court": "劳动争议仲裁委员会（未具名）",
     "year": 2019,
     "summary": "某科技公司市场开发部经理王某签学习培训承诺书约定赴英培训后服务不低于3年，离职后公司要求返还培训费用并付违约金，王某主张系出差非培训",
     "disputed_clause": "培训后服务期与未满年限补偿培训费用的承诺",
     "court_view": "服务期须以提供专项培训费用进行专业技术培训为前提，用人单位须举证培训事实；必要职业培训不能约定服务期，本案无培训事实承诺不具约束力",
     "outcome": "仲裁驳回公司要求返还培训费用及违约金的请求",
     "similarity": "无专项培训事实却绑服务期；入职/普通培训绑服务期同理",
     "source_url": "https://rsj.beijing.gov.cn/bm/ztzl/dxal/201912/t20191206_880187.html",
     "source_name": "北京市人力资源和社会保障局官网典型案例", "anonymized": True},
    {"contract_type": "劳动合同", "risk_id": "L-10", "category": "保密",
     "case_no": "未披露（最高人民法院公报案例）",
     "court": "江苏省南京市鼓楼区人民法院", "year": 2007,
     "summary": "某电气公司员工离职后入职同业公司，公司以违反竞业禁止索要违约金，员工起诉请求确认竞业条款无约束力",
     "disputed_clause": "离职后1年竞业禁止，补偿仅为离职前一个月基本工资，违约赔补偿费三倍",
     "court_view": "竞业限制须约定经济补偿；未约定或补偿过低不符合规定的，条款对劳动者不具约束力",
     "outcome": "竞业禁止条款无效，公司违约金主张不予支持",
     "similarity": "补偿过低直接对应；注意2007年裁判依据当时地方规定，现行口径已有变化，勿直接套用",
     "source_url": "http://gongbao.court.gov.cn/Details/484bcb5d9094d99447ec94c52bac75.html",
     "source_name": "最高人民法院公报", "anonymized": True},
    {"contract_type": "劳动合同", "risk_id": "L-11", "category": "解除与终止",
     "case_no": "未披露（官方典型案例，仲裁案件）",
     "court": "劳动人事争议仲裁委员会（未具名）", "year": 2019,
     "summary": "某科技公司销售经理业绩未达标，被要求签业绩改进计划约定3个月月业绩不低于5万元否则自行辞职，未达标后公司要求其离职",
     "disputed_clause": "未完成业绩指标即自行辞职、变相约定解除条件且不付经济补偿",
     "court_view": "不能约定法定情形之外的解除条件；不能胜任应先培训或调岗，仍不能胜任的提前30日通知或额外付1个月工资方可解除",
     "outcome": "构成违法解除，仲裁支持违法解除赔偿金请求（金额来源未载）",
     "similarity": "合同预设任意解除条件绕开法定事由与补偿，不能使解除合法化",
     "source_url": "https://rsj.beijing.gov.cn/bm/ztzl/dxal/201912/t20191206_880180.html",
     "source_name": "北京市人力资源和社会保障局官网典型案例", "anonymized": True},
    {"contract_type": "劳动合同", "risk_id": "L-12", "category": "解除与终止",
     "case_no": "未披露（官方典型案例，仲裁案件）",
     "court": "劳动人事争议仲裁委员会（未具名）", "year": 2019,
     "summary": "某公司员工参加集中培训签服务期协议，工作6个月辞职，公司以违反服务期扣发当月全月工资",
     "disputed_clause": "工作未满1年辞职赔培训费10000元且公司可从工资扣除",
     "court_view": "服务期违约金不超实际专项培训费用且不超未履行部分分摊额；公司仅能举证1700元票据，约定10000元无依据",
     "outcome": "劳动者应承担850元，公司支付工资2650元（当月3500元扣850元）",
     "similarity": "离职违约金过高被压减至实际费用分摊额；一般离职违约金（非服务期/竞业）未找到官方裁判，不充数",
     "source_url": "https://rsj.beijing.gov.cn/bm/ztzl/dxal/201912/t20191206_880149.html",
     "source_name": "北京市人力资源和社会保障局官网典型案例", "anonymized": True},
    {"contract_type": "劳动合同", "risk_id": "L-13", "category": "规章制度",
     "case_no": "未披露（江苏法院网案例）", "court": "昆山市人民法院一审，二审维持",
     "year": 2025,
     "summary": "某汽车销售公司售后顾问产假返岗后被以客户投诉扣款2000元、未执行轮流吃饭与迟到各扣200元，合计扣发工资2400元，后被口头开除",
     "disputed_clause": "绩效考核文件及微信群考核要求中的扣款规定",
     "court_view": "涉劳动纪律、劳动报酬的规章制度须经民主程序并公示；公司不能证明民主程序与违纪事实，单方考核表不足为据，扣款属无故扣减报酬，不得将罚款随意扣薪写入制度",
     "outcome": "返还扣款2400元并支付违法解除赔偿金40000元，二审维持",
     "similarity": "制度未经民主程序加无证据罚款式扣薪被全额返还",
     "source_url": "https://www.jsfy.gov.cn/article/108272.html",
     "source_name": "江苏法院网", "anonymized": True},
    {"contract_type": "劳动合同", "risk_id": "L-14", "category": "证件与收费",
     "case_no": "未披露（上海高院官网案例）", "court": "上海市嘉定区人民法院",
     "year": 2022,
     "summary": "某建筑公司项目经理承包两个工程项目被收取风险保证金合计12万元，离职后公司以项目亏损应抵扣处罚拒绝返还",
     "disputed_clause": "内部考核办法规定交纳风险保证金、未达标抵扣处罚",
     "court_view": "禁止扣押证件、要求担保或以其他名义收取财物，收取风险保证金违反强制性规定；造成损失可另行索赔，不得扣留保证金",
     "outcome": "公司返还风险保证金12万元",
     "similarity": "以保证金名义收取财物，内部制度规定加自愿交纳也不能合法化",
     "source_url": "https://www.hshfy.sh.cn/shfy/English/view.jsp?pa=aaWQ9MTAyMDM5NjExMyZ4aD0xJmxtZG09RU5fMDIPdcssz",
     "source_name": "上海市高级人民法院官网（英文版页，以中文网页为准）",
     "anonymized": True},
]

NO_CASE_TEXT = ("暂无已核实的相似裁判案例（查不到可靠来源不编造；"
                "法条依据见上，个案结果不保证同样判决）。")


def find_cases(contract_type="", category="", risk_id="", text=""):
    """按风险编号精确挂载优先；text 给定时先关键词匹配风险编号。"""
    risk_ids = [risk_id] if risk_id else legal_library.match_risk_ids(
        contract_type, category, text)
    return [c for c in CASES if c["risk_id"] in risk_ids
            and (not contract_type or c["contract_type"] == contract_type)]


def _region_of(case):
    """案例地域口径：地方规则/地方裁判须标地域，勿直接套用到其他地区。"""
    hay = case.get("court", "") + case.get("source_name", "") \
        + case.get("source_url", "")
    if "court.gov.cn" in hay or "gongbao" in hay:
        return "全国（最高法/人社部发布）"
    for name, keys in (("北京", ("北京", "rsj.beijing", "sfj.beijing")),
                       ("江苏", ("江苏", "昆山", "jsfy")),
                       ("上海", ("上海", "hshfy"))):
        if any(k in hay for k in keys):
            return name + "（地方口径，异地慎套用）"
    return "地域未披露"


def _year_text(case):
    return "%d年" % case["year"] if case.get("year") else "年份未披露"


def render_case_block(contract_type="", category="", risk_id="", text=""):
    """问题卡片案例栏：案情/观点/结果/来源/相似点/不保证同判。"""
    hits = find_cases(contract_type, category, risk_id, text)
    if not hits:
        return NO_CASE_TEXT
    lines = []
    for c in hits:
        lines.append(
            "【%s · %s · %s】%s。法院/仲裁观点：%s。结果：%s。相似点：%s。"
            "（案号：%s；%s；来源：%s %s）个案结果不保证你的案件同样判决，"
            "当事人已脱敏；地方规则与旧年份口径可能已变化。" % (
                c["risk_id"], _year_text(c), _region_of(c), c["summary"],
                c["court_view"], c["outcome"],
                c["similarity"], c["case_no"], c["court"],
                c["source_name"], c["source_url"]))
    return "\n".join(lines)


def case_hook(contract_type="", category="", risk_id="", text=""):
    """一页纸案例钩子：一句话结果+来源，无案例明示暂无。"""
    hits = find_cases(contract_type, category, risk_id, text)
    if not hits:
        return NO_CASE_TEXT
    c = hits[0]
    return "%s（%s · %s · %s，来源：%s %s；个案不保证同判）" % (
        c["outcome"], c["risk_id"], _year_text(c), _region_of(c),
        c["source_name"], c["source_url"])
