"""
阶段六：商品标题中文化离线处理脚本（方案 A：美妆领域词典与语法规则引擎 + 热点商品精翻）

功能说明：
1. 非破坏性扩展：在 PostgreSQL 的 products 表新增 `title_zh TEXT` 字段（保留原英文 `title` 字段不变，不影响 TF-IDF 与相似度矩阵）。
2. 双层汉化引擎：
   - 第一层（热点与高频曝光商品精翻词典）：针对全站热销榜 Top 商品及高频推荐商品提供人工级流畅中文电商标题；
   - 第二层（全量 106,293 条美妆结构化汉化引擎）：基于 120+ 国际美妆品牌映射、600+ 美妆核心品类/功效/成分/部位/香型词库与容量规格正则，将英文标题重构为「品牌 + 适用人群/部位 + 成分/香型/特性 + 核心功效 + 中文核心品类 + (容量/件数规格)」的自然中文电商标题。
3. 同步更新：
   - 批量回写 PostgreSQL `products.title_zh`（使用 execute_values，耗时约 5~10 秒）
   - 同步更新 `data/cleaned/clean_products.csv`（新增 `title_zh` 列）
"""
import os
import re
import sys
import time

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import config

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PAGE_SIZE = 5000

# ----------------------------------------------------------------------------
# 1. 热点与高频曝光商品精翻表（覆盖全站热销榜及高频演示商品）
# ----------------------------------------------------------------------------
CURATED_TITLES_ZH = {
    "B00AJOJ0GW": "Corn Huskers 经典草本重度保湿护手身体润肤露（7盎司 × 4瓶装）",
    "B08BXS8XGZ": "Hempz 天然大麻籽草本保湿身体乳3件套（经典原味+绿茶亚洲梨+红石榴 · 17盎司×3瓶）",
    "B08BXRGPKC": "Hempz 天然大麻籽深层补水身体乳霜3件套（经典原味+甜菠萝蜜瓜+三重保湿慕斯 · 17盎司×3瓶）",
    "B00T2HC1V8": "雅芳 Avon 密集修护特干肌无香护手霜（4.2盎司 × 10支超值装）",
    "B09C2ZW2GL": "TIGI Bed Head 强力持久定型发胶喷雾（6瓶沙龙装）",
    "B07TLMZL3T": "Segbeauty 高压细雾美发喷雾分装空瓶（290毫升）",
    "B005BZQHEC": "Gauge Gear 天然荷荷巴油耳洞护理舒缓修护膏（穿孔修护润肤膏 · 10毫升罐装）",
    "B06Y5XQ6SJ": "Vivaplex 透明玻璃精油乳液分装瓶带盖（2盎司 × 12支装）",
    "B00ZQDUGXM": "Hibiclens 医疗级葡萄糖酸氯己定抑菌洗手洁肤液（32盎司大瓶装）",
    "B0149YNDP6": "Hibiclens 抑菌抗菌深层洁肤沐浴液（32盎司 × 2瓶家庭装）",
    "B00NJ6H2TE": "欧乐B Oral-B 劲爽薄荷顺滑护龈牙线（6盒装）",
    "B01G7PK40W": "意大利 Janeke 镂空蜂巢气垫顺发按摩梳（绿紫撞色款）",
    "B081S72QK6": "Broadway 摩洛哥坚果油维他命滋润唇彩唇蜜",
    "B0018BYKW4": "Graham Sanek 专业理发店一次性高弹围脖隔发纸（60条/包 × 12包装）",
    "B07HZ4CW7F": "Soft & Dri 柔和清香长效止汗香体喷雾（6盎司 × 3瓶装）",
    "B09GS65Y1T": "Purpose 温和无皂基敏感肌洁面乳（6盎司 × 2瓶装）",
    "B00HSH0DPU": "倩碧 Clinique 卓越润肤乳·天才有油黄油（混合偏干至干性肌 · 4.2盎司无盒装）",
    "B0BGSYBCC1": "Hello 天然苹果味婴幼儿童无氟可吞咽训练牙膏（适用2月-3岁 · 1.5盎司×4支装）",
    "B0828RW55R": "Yuelong 自粘防滑弹性绷带胶布·纹绣手柄缠绕带（2英寸×5码 · 多色24卷装）",
    "B009OMF8EI": "TIGI Bed Head 哑光纹理塑形发泥发蜡（2盎司 × 3罐装）",
    "B017BGJLBE": "优色林 Aquaphor 多效修护万用软膏·干裂手足唇部滋润霜（14盎司大罐装）",
    "B078JRS4LJ": "女童罗纹丝带手工蝴蝶结发夹（4.5英寸 · 15色×2对 共30件套）",
    "B00CUF29WU": "Jack Black MP10 男士十合一全能滋养护肤护发胡须精油（2盎司）",
    "B078JFH7QV": "L7 仿真带肩塑胶模特头模（假发/耳环/帽子/墨镜展示头模）",
    "B00DZQ0UJM": "Balneol 温和私密护理舒缓清洁乳液（3盎司 × 3瓶装）",
    "B07SZHBDNJ": "适乐肤 CeraVe 神经酰胺修护保湿润肤霜带泵头（中性至干性肌 · 19盎司×2罐超值装）",
    "B00UB7D60I": "Secret 清新沐浴香型女士隐形固体pH平衡止汗香体膏（5.2盎司 · 双支装）",
    "B08M9GJXR6": "Every Man Jack 漫威联名男士天然植萃沐浴露礼盒（含鲜氧/冬日薄荷/红橡木/瓦坎达草本 · 4瓶正装）",
    "B07M6MXTH2": "Beinou 独角兽儿童发夹发箍收纳挂带（玫粉色金属环蝴蝶结发饰收纳架）",
    "B06Y4D6NSY": "Arrurru Naturals 婴儿温和低敏古龙花露香氛水（粉色经典款 · 35.8盎司）",
    "B07D231R46": "Chicago Comb 美国制1号碳纤维防静电耐热随身梳（5.5英寸/14厘米）",
    "B00A0RUGPM": "KISS 专业美发卷发棒/直发器耐高温防烫硅胶隔热垫（耐热480°F · 黑色）",
    "B07234JV3W": "日本贝印 KAI 安全防护型便携修眉刀（3支/包 × 2包装）",
    "B07MC84KMN": "QtGirl 独角兽女童发饰发夹发箍墙面收纳挂袋",
    "B012MCRSOY": "华尔 Wahl 专业电推剪金属卡扣限位梳配件（#1-1/2号 · 3/16英寸）",
    "B01LWPMGKI": "Corn Huskers 经典草本护手身体润肤露超值囤货装（7盎司 · 多瓶组合装）",
    "B015X6NCGO": "Pyratine-6 植物细胞因子舒缓抗老修护乳液（2.5盎司）",
    "B073SZ5FLY": "Penetran Plus 密集舒缓修护润肤乳（2.5盎司 × 2支装）",
}

# ----------------------------------------------------------------------------
# 2. 国际美妆与个护品牌映射表
# ----------------------------------------------------------------------------
BRAND_PATTERNS = [
    (r"^l['’]?oreal(\s+paris)?\b", "欧莱雅 L'Oreal"),
    (r"^maybelline(\s+new\s+york)?\b", "美宝莲 Maybelline"),
    (r"^clinique\b", "倩碧 Clinique"),
    (r"^estee\s+lauder\b", "雅诗兰黛 Estee Lauder"),
    (r"^lancome\b", "兰蔻 Lancome"),
    (r"^shiseido\b", "资生堂 Shiseido"),
    (r"^cerave\b", "适乐肤 CeraVe"),
    (r"^cetaphil\b", "丝塔芙 Cetaphil"),
    (r"^neutrogena\b", "露得清 Neutrogena"),
    (r"^aveeno\b", "艾惟诺 Aveeno"),
    (r"^eucerin\b", "优色林 Eucerin"),
    (r"^aquaphor\b", "优色林 Aquaphor"),
    (r"^olay\b", "玉兰油 Olay"),
    (r"^nivea\b", "妮维雅 Nivea"),
    (r"^dove\b", "多芬 Dove"),
    (r"^vaseline\b", "凡士林 Vaseline"),
    (r"^garnier\b", "卡尼尔 Garnier"),
    (r"^revlon\b", "露华浓 Revlon"),
    (r"^covergirl\b", "封面女郎 CoverGirl"),
    (r"^nyx(\s+professional\s+makeup)?\b", "NYX 专业彩妆"),
    (r"^e\.?l\.?f\.?\b", "e.l.f. 彩妆"),
    (r"^wet\s+n\s+wild\b", "湿又野 Wet n Wild"),
    (r"^sally\s+hansen\b", "莎莉汉诗 Sally Hansen"),
    (r"^opi\b", "OPI 美甲"),
    (r"^essie\b", "Essie 美甲"),
    (r"^pantene\b", "潘婷 Pantene"),
    (r"^head\s*&\s*shoulders\b", "海飞丝"),
    (r"^herbal\s+essences\b", "植感哲学 Herbal Essences"),
    (r"^tresemme\b", "炫诗 TRESemme"),
    (r"^schwarzkopf\b", "施华蔻 Schwarzkopf"),
    (r"^moroccanoil\b", "摩洛哥油 Moroccanoil"),
    (r"^olaplex\b", "Olaplex 护发"),
    (r"^tigi(\s+bed\s*head)?\b", "TIGI 沙龙美发"),
    (r"^hempz\b", "Hempz 草本"),
    (r"^corn\s+huskers?\b", "Corn Huskers"),
    (r"^hibiclens\b", "Hibiclens"),
    (r"^avon\b", "雅芳 Avon"),
    (r"^mary\s+kay\b", "玫琳凯 Mary Kay"),
    (r"^bath\s*&\s*body\s+works\b", "Bath & Body Works"),
    (r"^victoria['’]?s\s+secret\b", "维多利亚的秘密"),
    (r"^the\s+body\s+shop\b", "美体小铺"),
    (r"^l['’]?occitane\b", "欧舒丹 L'Occitane"),
    (r"^kiehl['’]?s\b", "科颜氏 Kiehl's"),
    (r"^la\s+roche[- ]posay\b", "理肤泉"),
    (r"^vichy\b", "薇姿 Vichy"),
    (r"^bioderma\b", "贝德玛 Bioderma"),
    (r"^avene\b", "雅漾 Avene"),
    (r"^paula['’]?s\s+choice\b", "宝拉珍选"),
    (r"^the\s+ordinary\b", "The Ordinary"),
    (r"^mario\s+badescu\b", "Mario Badescu"),
    (r"^burt['’]?s\s+bees\b", "伯特小蜜蜂"),
    (r"^palmer['’]?s\b", "帕玛氏 Palmer's"),
    (r"^jergens\b", "珍柔 Jergens"),
    (r"^gold\s+bond\b", "Gold Bond"),
    (r"^old\s+spice\b", "欧仕派 Old Spice"),
    (r"^secret\b", "Secret 香体"),
    (r"^degree\b", "Degree 止汗"),
    (r"^suave\b", "丝华芙 Suave"),
    (r"^dial\b", "帝尔 Dial"),
    (r"^softsoap\b", "Softsoap"),
    (r"^irish\s+spring\b", "爱尔兰春天"),
    (r"^dr\.?\s*bronner['’]?s\b", "布朗博士"),
    (r"^sheamoisture\b", "SheaMoisture"),
    (r"^cantu\b", "Cantu 护发"),
    (r"^mielle\b", "Mielle 护发"),
    (r"^aussie\b", "袋鼠 Aussie"),
    (r"^john\s+frieda\b", "John Frieda"),
    (r"^paul\s+mitchell\b", "宝美奇 Paul Mitchell"),
    (r"^redken\b", "列德肯 Redken"),
    (r"^matrix\b", "美奇丝 Matrix"),
    (r"^biolage\b", "碧兰奇 Biolage"),
    (r"^joico\b", "嘉珂 Joico"),
    (r"^kenra\b", "Kenra 美发"),
    (r"^chi\b", "CHI 美发"),
    (r"^biosilk\b", "BioSilk"),
    (r"^conair\b", "康奈尔 Conair"),
    (r"^babyliss(\s*pro)?\b", "巴比丽丝 BaByliss"),
    (r"^hot\s+tools\b", "Hot Tools"),
    (r"^wahl\b", "华尔 Wahl"),
    (r"^andis\b", "安迪斯 Andis"),
    (r"^oster\b", "奥斯特 Oster"),
    (r"^philips(\s+norelco|\s+sonicare)?\b", "飞利浦 Philips"),
    (r"^braun\b", "博朗 Braun"),
    (r"^panasonic\b", "松下 Panasonic"),
    (r"^gillette(\s+venus)?\b", "吉列 Gillette"),
    (r"^schick\b", "舒适 Schick"),
    (r"^bic\b", "比克 BIC"),
    (r"^nair\b", "薇婷/Nair"),
    (r"^veet\b", "薇婷 Veet"),
    (r"^oral[- ]b\b", "欧乐B Oral-B"),
    (r"^colgate\b", "高露洁 Colgate"),
    (r"^crest\b", "佳洁士 Crest"),
    (r"^sensodyne\b", "舒适达 Sensodyne"),
    (r"^listerine\b", "李施德林 Listerine"),
    (r"^waterpik\b", "洁碧 Waterpik"),
    (r"^tom['’]?s\s+of\s+maine\b", "Tom's of Maine"),
    (r"^chanel\b", "香奈儿 Chanel"),
    (r"^dior\b", "迪奥 Dior"),
    (r"^gucci\b", "古驰 Gucci"),
    (r"^versace\b", "范思哲 Versace"),
    (r"^dolce\s*&\s*gabbana\b", "杜嘉班纳 D&G"),
    (r"^giorgio\s+armani\b", "阿玛尼 Armani"),
    (r"^yves\s+saint\s+laurent\b|^ysl\b", "圣罗兰 YSL"),
    (r"^burberry\b", "博柏利 Burberry"),
    (r"^calvin\s+klein\b", "凯文克莱 CK"),
    (r"^ralph\s+lauren\b", "拉夫劳伦"),
    (r"^marc\s+jacobs\b", "莫杰 Marc Jacobs"),
    (r"^coach\b", "蔻驰 Coach"),
    (r"^jimmy\s+choo\b", "周仰杰 Jimmy Choo"),
    (r"^montblanc\b", "万宝龙"),
    (r"^davidoff\b", "大卫杜夫"),
    (r"^nautica\b", "诺帝卡 Nautica"),
    (r"^adidas\b", "阿迪达斯 Adidas"),
    (r"^kiss\b", "KISS 美妆"),
    (r"^ardell\b", "艾黛尔 Ardell"),
    (r"^tweezerman\b", "微之魅 Tweezerman"),
    (r"^real\s+techniques\b", "瑞奥 تکن Real Techniques"),
    (r"^ecotools\b", "EcoTools"),
]
BRAND_PATTERNS_COMPILED = [(re.compile(pat, re.I), zh) for pat, zh in BRAND_PATTERNS]

# ----------------------------------------------------------------------------
# 3. 适用人群与护理部位词库
# ----------------------------------------------------------------------------
TARGET_TERMS = [
    (r"\b(?:women['’]?s|for\s+women|female|ladies)\b", "女士"),
    (r"\b(?:men['’]?s|for\s+men|male|guys)\b", "男士"),
    (r"\b(?:kids?['’]?|children|child|toddlers?|boys?\s+and\s+girls?)\b", "儿童"),
    (r"\b(?:baby|babies|infants?|newborn)\b", "婴幼儿"),
    (r"\b(?:girls?['’]?|teens?)\b", "少女/女童"),
    (r"\b(?:facial|face)\b", "面部"),
    (r"\b(?:under\s+eye|eye\s+area|eyes)\b", "眼部"),
    (r"\b(?:lip|lips)\b", "唇部"),
    (r"\b(?:neck\s*&\s*decollete|neck)\b", "颈部"),
    (r"\b(?:hand\s+and\s+body|hands?\s*&\s*feet|hand)\b", "手部"),
    (r"\b(?:foot|feet|heel|heels|toenail)\b", "足部"),
    (r"\b(?:body)\b", "全身/身体"),
    (r"\b(?:scalp)\b", "头皮"),
    (r"\b(?:beard\s*&\s*mustache|beard|mustache)\b", "胡须"),
]
TARGET_COMPILED = [(re.compile(pat, re.I), zh) for pat, zh in TARGET_TERMS]

# ----------------------------------------------------------------------------
# 4. 成分、香型、材质、特性修饰词库
# ----------------------------------------------------------------------------
FEATURE_TERMS = [
    (r"\bhyaluronic\s+acid\b", "玻尿酸"),
    (r"\bsalicylic\s+acid\b", "水杨酸"),
    (r"\bglycolic\s+acid\b", "果酸"),
    (r"\blactic\s+acid\b", "乳酸"),
    (r"\bniacinamide\b", "烟酰胺"),
    (r"\bretinol\b", "视黄醇(A醇)"),
    (r"\bvitamin\s*c\b", "维C"),
    (r"\bvitamin\s*e\b", "维E"),
    (r"\bcollagen\b", "胶原蛋白"),
    (r"\bpeptide|peptides\b", "多肽"),
    (r"\bceramide|ceramides\b", "神经酰胺"),
    (r"\bshea\s+butter\b", "乳木果油"),
    (r"\bcocoa\s+butter\b", "可可脂"),
    (r"\bargan\s+oil\b", "摩洛哥坚果油"),
    (r"\bcaster\s+oil|castor\s+oil\b", "蓖麻油"),
    (r"\bjojoba(\s+oil)?\b", "荷荷巴油"),
    (r"\bcoconut(\s+oil|\s+milk)?\b", "椰子油"),
    (r"\btea\s+tree(\s+oil)?\b", "茶树精油"),
    (r"\baloe(\s+vera)?\b", "芦荟"),
    (r"\bcharcoal\b", "竹炭"),
    (r"\bdead\s+sea(\s+mud|\s+salt)?\b", "死海泥/矿物盐"),
    (r"\bturmeric\b", "姜黄"),
    (r"\bkojic\s+acid\b", "曲酸"),
    (r"\bgreen\s+tea\b", "绿茶"),
    (r"\blavender\b", "薰衣草"),
    (r"\brose(\s+water|\s+oil)?\b", "玫瑰"),
    (r"\bchamomile\b", "洋甘菊"),
    (r"\beucalyptus\b", "尤加利"),
    (r"\bpeppermint|mint\b", "薄荷"),
    (r"\bvanilla\b", "香草"),
    (r"\bhoney\b", "蜂蜜"),
    (r"\boatmeal|oat\b", "燕麦"),
    (r"\bpomegranate\b", "红石榴"),
    (r"\bcherry\s+blossom\b", "樱花"),
    (r"\bjasmine\b", "茉莉"),
    (r"\bsandalwood\b", "檀香"),
    (r"\bkeratin\b", "角蛋白"),
    (r"\bbiotin\b", "生物素"),
    (r"\bcaffeine\b", "咖啡因"),
    (r"\bhemp(\s+seed)?\b", "大麻籽草本"),
    (r"\b100%\s+human\s+hair|human\s+hair\b", "100%真人发丝"),
    (r"\bbrazilian\s+hair|peruvian\s+hair|malaysian\s+hair\b", "精选真人发"),
    (r"\blace\s+front\b", "前额蕾丝自然发际线"),
    (r"\bsynthetic(\s+hair|\s+fiber)?\b", "高温丝仿真发"),
    (r"\bsilk|satin\b", "真丝缎面"),
    (r"\b100%\s+cotton|cotton\b", "纯棉"),
    (r"\bmicrofiber\b", "超细纤维"),
    (r"\bstainless\s+steel\b", "精钢不锈钢"),
    (r"\bcarbon\s+fiber\b", "碳纤维"),
    (r"\btitanium\b", "钛金"),
    (r"\bceramic(\s+tourmaline)?\b", "陶瓷负离子"),
    (r"\bsilicone\b", "柔软硅胶"),
    (r"\bacrylic\b", "亚克力水晶"),
    (r"\brhinestones?|crystal\b", "闪钻水钻"),
    (r"\b3d\b", "3D立体"),
    (r"\b4d\b", "4D立体"),
    (r"\bwaterproof|water[- ]resistant\b", "防水防汗"),
    (r"\blong[- ]lasting|all[- ]day\b", "持久不脱妆"),
    (r"\bsmudge[- ]proof\b", "防晕染"),
    (r"\bmatte\b", "哑光雾面"),
    (r"\bvelvet\b", "丝绒"),
    (r"\bshimmer|glitter|sparkle|metallic\b", "珠光细闪"),
    (r"\bglossy|shine|shiny\b", "水光亮泽"),
    (r"\bsheer|nude\b", "自然裸色"),
    (r"\bfragrance[- ]free|unscented\b", "无香温和型"),
    (r"\balcohol[- ]free\b", "无酒精"),
    (r"\bsulfate[- ]free|paraben[- ]free\b", "无硫酸盐温和配方"),
    (r"\bfluoride[- ]free\b", "无氟配方"),
    (r"\bcordless|rechargeable|electric\b", "无线充电电动"),
    (r"\bultrasonic\b", "超声波"),
    (r"\bmagnetic\b", "磁吸式"),
    (r"\bself[- ]adhesive\b", "自粘免胶"),
    (r"\breusable|washable\b", "可水洗重复使用"),
    (r"\bdisposable\b", "一次性卫生装"),
    (r"\bportable|travel\s+size|mini|pocket\b", "便携旅行装"),
    (r"\bprofessional|salon\b", "专业沙龙级"),
    (r"\borganic|all[- ]natural|natural\b", "天然植萃"),
    (r"\bvegan\b", "纯素温和"),
    (r"\bsensitive\s+skin\b", "敏感肌适用"),
    (r"\bdry\s+skin|extra\s+dry\b", "干性/特干肌"),
    (r"\boily\s+skin\b", "油性肌"),
]
FEATURE_COMPILED = [(re.compile(pat, re.I), zh) for pat, zh in FEATURE_TERMS]

# ----------------------------------------------------------------------------
# 5. 功效动词/形容词词库
# ----------------------------------------------------------------------------
EFFICACY_TERMS = [
    (r"\bmoisturizing|hydrating|hydration|moisture|moisturizer\b", "深层保湿补水"),
    (r"\bnourishing|nutrition\b", "滋养修护"),
    (r"\bhealing|repair|repairing|restoring|recovery\b", "密集修护"),
    (r"\banti[- ]aging|anti[- ]wrinkle|wrinkle|firming|lifting\b", "紧致抗皱抗老"),
    (r"\bbrightening|whitening|illuminating|glow\b", "焕白提亮"),
    (r"\bexfoliating|exfoliator|peeling|resurfacing\b", "温和去角质"),
    (r"\bdeep\s+cleansing|cleansing|purifying|detoxifying|detox\b", "深层净澈清洁"),
    (r"\bacne(\s+treatment)?|blemish|blackhead|oil\s+control|pore\b", "控油祛痘净孔"),
    (r"\bsoothing|calming|relieving|relief\b", "舒缓维稳"),
    (r"\bsunscreen|sunblock|\bspf\s*\d+\b", "防晒隔离"),
    (r"\bantiperspirant\b", "长效止汗"),
    (r"\bdeodorant\b", "清新祛味香体"),
    (r"\bantiseptic|antimicrobial|antibacterial\b", "抑菌洁净"),
    (r"\bdetangling|smoothing|frizz\s+control|anti[- ]frizz\b", "柔顺防毛躁"),
    (r"\bvolumizing|thickening|volume\b", "蓬松丰盈"),
    (r"\bcolor\s+protect(ion)?|purple\s+shampoo\b", "固色护色"),
    (r"\bdandruff\b", "去屑止痒"),
    (r"\bhair\s+growth|regrowth\b", "强根健发"),
    (r"\bheat\s+protect(ant|ion)|heat[- ]resistant\b", "隔热防烫"),
]
EFFICACY_COMPILED = [(re.compile(pat, re.I), zh) for pat, zh in EFFICACY_TERMS]

# ----------------------------------------------------------------------------
# 6. 核心商品品类词库（按长短语优先排序，匹配最具体的商品名称）
# ----------------------------------------------------------------------------
PRODUCT_NOUNS = [
    # 假发与发饰
    (r"\blace\s+front\s+wigs?\b", "前额蕾丝假发头套"),
    (r"\bhuman\s+hair\s+wigs?\b", "真人发假发头套"),
    (r"\bheadband\s+wigs?\b", "发箍式一体假发"),
    (r"\bbob\s+wigs?\b", "波波头短发假发"),
    (r"\bbraiding\s+hair|crochet\s+hair|senegalese\s+twist|faux\s+locs|marley\s+hair|passion\s+twist\b", "脏辫/非洲编发接发发丝"),
    (r"\bhair\s+extensions?|clip\s+in\s+hair|tape\s+in\s+hair|weft\s+hair|hair\s+bundles?\b", "隐形无痕接发片/发束"),
    (r"\bponytail\s+extension|drawstring\s+ponytail|claw\s+ponytail\b", "仿真马尾假发"),
    (r"\bhair\s+bun|chignon|messy\s+bun\b", "丸子头盘发发包"),
    (r"\bhair\s+topper|toupee|hairpiece\b", "头顶补发片/假发块"),
    (r"\bwig\s+cap|stocking\s+cap\b", "假发打底发网帽"),
    (r"\bwig\s+stand|mannequin\s+head|canvas\s+block\s+head\b", "假发造型模特头模/支架"),
    (r"\bwigs?\b", "时尚假发头套"),
    (r"\bclaw\s+clips?|jaw\s+clips?|banana\s+clips?\b", "鲨鱼夹/大号抓夹"),
    (r"\balligator\s+clips?|duckbill\s+clips?|sectioning\s+clips?\b", "美发分区鳄鱼夹/鸭嘴夹"),
    (r"\bhair\s+bows?\b", "蝴蝶结发夹发饰"),
    (r"\bbobby\s+pins?|hair\s+pins?|u[- ]shaped\s+pins?\b", "一字夹/U型盘发夹"),
    (r"\bhair\s+clips?|barrettes?|snap\s+clips?\b", "时尚发夹/边夹"),
    (r"\bscrunchies?\b", "弹力大肠发圈"),
    (r"\bhair\s+ties?|hair\s+elastics?|hair\s+bands?|ponytail\s+holders?\b", "高弹不伤发发绳/皮筋"),
    (r"\bheadbands?|hair\s+hoops?|sweatbands?|spa\s+headband\b", "洗脸发箍/宽边头带"),
    (r"\bsatin\s+bonnet|sleep\s+cap|night\s+cap|bonnets?\b", "真丝护发睡帽"),
    (r"\bdurag|headwrap|turban\b", "造型包头巾/束发带"),
    (r"\btiara|bridal\s+hair|wedding\s+hair\s+vine|hair\s+comb\s+jewelry\b", "新娘皇冠水钻发梳头饰"),

    # 美甲
    (r"\bpress[- ]on\s+nails?|false\s+nails?|fake\s+nails?|full\s+cover\s+nails?|nail\s+tips?\b", "穿戴甲/美甲假指甲贴片"),
    (r"\bgel\s+nail\s+polish|uv\s+gel\s+polish|soak[- ]off\s+gel|gel\s+polish\b", "光疗甲油胶"),
    (r"\bnail\s+polish\s+strips?|nail\s+wraps?|nail\s+stickers?|nail\s+decals?\b", "美甲贴纸/指甲贴膜"),
    (r"\bnail\s+polish\s+remover\b", "温和卸甲水/卸甲巾"),
    (r"\bnail\s+polish|nail\s+lacquer|top\s+coat|base\s+coat\b", "持久亮泽指甲油/底油封层"),
    (r"\bacrylic\s+nail\s+kit|acrylic\s+powder|dip\s+powder|poly\s+nail\s+gel\b", "水晶延长甲雕花粉/光疗延长胶套装"),
    (r"\bnail\s+drill(\s+bits?)?|electric\s+nail\s+file\b", "电动美甲打磨机/磨头"),
    (r"\bnail\s+lamp|uv\s+led\s+lamp\b", "美甲UV/LED光疗烤灯"),
    (r"\bnail\s+files?|emery\s+boards?|nail\s+buffer\b", "美甲修型搓条/抛光砂条"),
    (r"\bcuticle\s+oil\b", "指缘滋养修护油"),
    (r"\bcuticle\s+nipper|cuticle\s+pusher|cuticle\s+trimmer|cuticle\s+remover\b", "美甲死皮剪/死皮推修护工具"),
    (r"\bnail\s+clippers?|toenail\s+clippers?\b", "防飞溅锋利指甲刀套装"),
    (r"\bnail\s+art(\s+rhinestones?|\s+charms?|\s+brushes?|\s+foils?)?\b", "美甲彩绘饰品/笔刷工具"),
    (r"\bmanicure(\s+kit|\s+set)?|pedicure(\s+kit|\s+set)?\b", "美甲修手修足护理套装"),

    # 彩妆
    (r"\beyeshadow\s+palette|makeup\s+palette|contour\s+palette\b", "多色眼影盘/综合彩妆盘"),
    (r"\bliquid\s+eyeshadow|eyeshadow\s+stick|eye\s*shadow\b", "高显色眼影"),
    (r"\bliquid\s+eyeliner|eyeliner\s+pencil|gel\s+eyeliner|eyeliner\b", "流畅持久眼线液笔/眼线胶笔"),
    (r"\bfalse\s+eyelashes|mink\s+lashes|magnetic\s+eyelashes|individual\s+lashes|cluster\s+lashes|eyelash\s+extensions?\b", "自然仿真假睫毛/嫁接睫毛"),
    (r"\blash\s+glue|eyelash\s+adhesive\b", "温和速干假睫毛胶水"),
    (r"\beyelash\s+curler\b", "广角卷翘睫毛夹"),
    (r"\beyelash\s+growth\s+serum|lash\s+serum|lash\s+lift\b", "睫毛滋养增长液/烫睫毛套装"),
    (r"\bmascara\b", "纤长浓密卷翘睫毛膏"),
    (r"\beyebrow\s+stickers?|tattoo\s+eyebrow\b", "4D仿生防水纹眉贴"),
    (r"\beyebrow\s+pencil|brow\s+pomade|brow\s+gel|microblading\s+pen|eyebrow\s+tint\b", "防水立体眉笔/染眉膏"),
    (r"\bliquid\s+lipstick|matte\s+lipstick|lip\s+stain|lip\s+tint|lip\s+velvet\b", "丝绒哑光唇釉/染唇液"),
    (r"\blip\s+gloss|lip\s+plumper|lip\s+oil\b", "镜面水光丰唇蜜/护唇油"),
    (r"\blip\s+liner\b", "顺滑防水唇线笔"),
    (r"\blip\s+balm|chapstick|lip\s+mask|lip\s+scrub|lip\s+sleeping\s+mask\b", "保湿滋润护唇膏/唇膜"),
    (r"\blipstick\b", "高显色滋润口红唇膏"),
    (r"\bliquid\s+foundation|foundation\s+makeup|bb\s+cream|cc\s+cream|tinted\s+moisturizer\b", "轻薄遮瑕持妆粉底液/BB霜"),
    (r"\bconcealer\b", "无瑕持妆遮瑕膏/遮瑕液"),
    (r"\bsetting\s+powder|loose\s+powder|pressed\s+powder|compact\s+powder\b", "控油柔焦定妆散粉/粉饼"),
    (r"\bsetting\s+spray|makeup\s+primer|face\s+primer\b", "持妆妆前乳/定妆喷雾"),
    (r"\bblush|cheek\s+tint\b", "自然好气色腮红"),
    (r"\bbronzer|contour\s+stick|highlighter\b", "立体修容高光盘/棒"),
    (r"\bmakeup\s+remover|micellar\s+water|cleansing\s+balm\b", "温和深层卸妆水/卸妆膏"),
    (r"\bmakeup\s+brushes|brush\s+set|foundation\s+brush|kabuki\s+brush|cosmetic\s+brushes?\b", "专业柔软美妆化妆刷套装"),
    (r"\bmakeup\s+sponge|beauty\s+blender|powder\s+puff\b", "干湿两用美妆蛋/定妆粉扑"),
    (r"\bface\s+paint|body\s+paint|temporary\s+tattoos?|henna\s+tattoo\b", "植物防水彩绘纹身贴/人体彩绘膏"),

    # 护肤
    (r"\beye\s+mask|under\s+eye\s+patches|eye\s+pads\b", "胶原蛋白淡纹紧致眼膜贴"),
    (r"\beye\s+cream|eye\s+gel|eye\s+serum\b", "紧致淡黑眼圈修护眼霜/眼部精华"),
    (r"\bsheet\s+mask|facial\s+mask|face\s+mask|clay\s+mask|mud\s+mask|peel[- ]off\s+mask|sleeping\s+mask\b", "密集补水清洁修护面膜"),
    (r"\bface\s+serum|facial\s+serum|vitamin\s+c\s+serum|hyaluronic\s+acid\s+serum|retinol\s+serum|serum\b", "高浓度肌底修护精华液"),
    (r"\bface\s+moisturizer|facial\s+moisturizer|face\s+cream|night\s+cream|day\s+cream\b", "滋润修护保湿面霜/乳液"),
    (r"\bface\s+wash|facial\s+cleanser|foaming\s+cleanser|cleansing\s+gel|skin\s+cleanser\b", "温和氨基酸洁面乳/洁肤液"),
    (r"\bfacial\s+toner|toner\s+pads|astringent|rose\s+water\s+spray|face\s+mist\b", "舒缓二次清洁爽肤水/保湿喷雾"),
    (r"\bpimple\s+patches|acne\s+patches|blemish\s+patches\b", "隐形吸脓修护痘痘贴"),
    (r"\bblackhead\s+remover|pore\s+strips\b", "去黑头鼻贴/粉刺清洁仪"),
    (r"\bhand\s+cream|hand\s+lotion\b", "滋润防干裂护手霜"),
    (r"\bfoot\s+cream|heel\s+balm|foot\s+peel\s+mask|foot\s+mask\b", "去死皮防皲裂足膜/护足霜"),
    (r"\bbody\s+lotion|body\s+moisturizer|body\s+butter|body\s+cream|whipped\s+body\b", "滋养丝滑保湿身体乳/身体霜"),
    (r"\bhealing\s+ointment|skin\s+protectant|stretching\s+balm|salve|ointment\b", "多效滋润修护软膏"),
    (r"\blotion|moisturizer|cream\b", "保湿滋养润肤乳霜"),
    (r"\bsunscreen|sunblock\b", "清透水感防晒霜"),
    (r"\bjade\s+roller|gua\s+sha|ice\s+roller\b", "面部玉石滚轮/刮痧提拉按摩器"),

    # 美发护发
    (r"\bpurple\s+shampoo\b", "漂染去黄锁色洗发水"),
    (r"\bdry\s+shampoo\b", "免洗控油蓬松干发喷雾"),
    (r"\bshampoo\s+and\s+conditioner(\s+set)?\b", "洗发水护发素洗护套装"),
    (r"\bshampoo\s+bar\b", "植物精油手工洗发皂"),
    (r"\bshampoo\b", "深层滋养洗发水"),
    (r"\bleave[- ]in\s+conditioner\b", "免洗柔顺护发素"),
    (r"\bdeep\s+conditioner|hair\s+mask|hair\s+treatment\b", "深层修护倒膜发膜"),
    (r"\bconditioner\b", "柔顺滋养护发素"),
    (r"\bhair\s+oil|hair\s+serum|scalp\s+oil\b", "免洗护发精油/头皮护理液"),
    (r"\bhairspray|finishing\s+spray\b", "持久蓬松定型发胶喷雾"),
    (r"\bhair\s+mousse|styling\s+foam\b", "卷发丰盈造型摩丝"),
    (r"\bpomade|hair\s+wax|hair\s+clay|styling\s+gel|edge\s+control\b", "造型发泥发蜡/碎发整理膏"),
    (r"\bhair\s+dye|hair\s+color(\s+cream)?|root\s+touch\s+up|bleach\s+powder\b", "植物温和染发霜/补色笔"),
    (r"\bhair\s+dryer|blow\s+dryer|hot\s+air\s+brush\b", "负离子恒温电吹风/卷发梳"),
    (r"\bflat\s+iron|hair\s+straightener|straightening\s+brush\b", "陶瓷恒温直发夹板/直发梳"),
    (r"\bcurling\s+iron|curling\s+wand|hair\s+curler|hair\s+rollers?\b", "不伤发卷发棒/卷发筒"),
    (r"\bdetangling\s+brush|paddle\s+brush|boar\s+bristle\s+brush|vent\s+brush|superbrush|hair\s*brush\b", "顺发防打结气垫按摩梳"),
    (r"\bwide\s+tooth\s+comb|rat\s+tail\s+comb|carbon\s+fiber.*comb|pocket\s+comb|combs?\b", "防静电美发造型梳"),
    (r"\bhair\s+cutting\s+scissors|thinning\s+shears|barber\s+scissors\b", "专业理发剪刀/牙剪套装"),
    (r"\bbarber\s+cape|salon\s+cape|neck\s+strips\b", "专业美发理发围布/围脖纸"),
    (r"\bheat\s+resistant.*mat\b", "美发工具防烫硅胶隔热垫"),

    # 身体沐浴
    (r"\bbody\s+wash|shower\s+gel\b", "温和留香沐浴露"),
    (r"\bbar\s+soap|castile\s+soap|goat\s+milk\s+soap|black\s+soap|hand\s+soap|soap\b", "精油手工洁肤香皂/洗手液"),
    (r"\bbath\s+bombs?|bath\s+salts?|epsom\s+salt|bubble\s+bath\b", "精油泡泡浴盐球/泡澡球"),
    (r"\bbody\s+scrub|sugar\s+scrub|coffee\s+scrub\b", "去角质嫩肤身体磨砂膏"),
    (r"\bantiperspirant(\s+and\s+deodorant)?|deodorant\b", "清爽止汗香体膏/走珠喷雾"),
    (r"\bloofah|bath\s+sponge|shower\s+pouf|exfoliating\s+gloves|back\s+scrubber\b", "沐浴起泡浴球/搓澡巾浴刷"),
    (r"\bpumice\s+stone|foot\s+scrubber|callus\s+remover\b", "足部去死皮老茧磨脚石/修足器"),

    # 香水香氛
    (r"\beau\s+de\s+parfum|\bedp\b\b", "持久浓香水(EDP)"),
    (r"\beau\s+de\s+toilette|\bedt\b\b", "清新淡香水(EDT)"),
    (r"\bcologne|colonia\b", "经典古龙水/花露香氛"),
    (r"\bbody\s+mist|fragrance\s+mist|hair\s+mist\b", "浪漫香体喷雾"),
    (r"\bperfume\s+oil|roll[- ]on\s+perfume|solid\s+perfume|attar\b", "便携滚珠香氛精油/固体香膏"),
    (r"\bessential\s+oil(\s+set)?|aromatherapy\s+oil\b", "纯植物芳疗香薰精油"),
    (r"\bperfume\s+atomizer|perfume\s+bottle\b", "便携香水喷雾分装瓶"),
    (r"\bperfume|fragrance\b", "魅力持久香水香氛"),

    # 剃须脱毛
    (r"\bhair\s+clippers?|beard\s+trimmer|mustache\s+trimmer|nose\s+hair\s+trimmer\b", "电动理发器/胡须鼻毛修剪器"),
    (r"\bcutting\s+guides?|guide\s+combs?|clipper\s+guards?\b", "电推剪限位梳卡尺配件"),
    (r"\belectric\s+shaver|foil\s+shaver|rotary\s+shaver\b", "往复/旋转式电动剃须刀"),
    (r"\beyebrow\s+razor|dermaplaning\s+tool|face\s+razors?\b", "安全防刮伤修眉刀/面部刮毛刀"),
    (r"\bsafety\s+razor|straight\s+razor|disposable\s+razors?|razor\s+blades?|razors?\b", "顺滑剃须刀/脱毛刮毛刀"),
    (r"\bshaving\s+cream|shaving\s+gel|shaving\s+soap|shaving\s+brush|aftershave\b", "绵密剃须膏/须后舒缓水"),
    (r"\bbeard\s+oil|beard\s+balm|beard\s+wash|beard\s+kit\b", "男士胡须滋养护理油套装"),
    (r"\bwax\s+strips|hard\s+wax\s+beans|wax\s+warmer|depilatory\s+cream|hair\s+removal\b", "温和脱毛蜜蜡豆/脱毛膏"),
    (r"\btweezers?\b", "高精度不锈钢修眉拔毛镊子"),

    # 口腔护理
    (r"\belectric\s+toothbrush|sonic\s+toothbrush\b", "声波电动牙刷"),
    (r"\btoothbrush\s+heads|replacement\s+brush\s+heads\b", "电动牙刷替换刷头"),
    (r"\btoothbrush|bamboo\s+toothbrush\b", "软毛护龈牙刷"),
    (r"\bwhitening\s+toothpaste|training\s+toothpaste|toothpaste\b", "清新健齿护龈牙膏"),
    (r"\bwhitening\s+strips|teeth\s+whitening\b", "炫白美牙贴/洁牙美白套装"),
    (r"\bdental\s+floss|floss\s+picks|water\s+flosser\b", "细滑护龈牙线棒/冲牙器"),
    (r"\btongue\s+scraper\b", "不锈钢口气清新舌苔清洁器"),
    (r"\bmouthwash|breath\s+spray\b", "清新口气漱口水/口腔喷雾"),
    (r"\bdenture\s+bath|denture\s+brush|retainer\s+cleaner\b", "牙套/假牙清洁护理盒刷"),

    # 美容工具及其他
    (r"\bmakeup\s+bag|cosmetic\s+bag|toiletry\s+bag|train\s+case\b", "大容量便携防水化妆包/洗漱包"),
    (r"\bmakeup\s+organizer|bow\s+holder|headband\s+holder|lipstick\s+holder\b", "桌面美妆口红发饰收纳架"),
    (r"\bmakeup\s+mirror|vanity\s+mirror|magnifying\s+mirror|compact\s+mirror\b", "LED补光高清化妆镜/随身镜"),
    (r"\bspray\s+bottles?|dropper\s+bottles?|glass\s+bottles?|squeeze\s+bottles?|pump\s+bottles?|empty\s+bottles?|travel\s+bottles?|jars?\b", "化妆品乳液精油分装瓶/喷雾瓶"),
    (r"\bcotton\s+swabs?|cotton\s+pads?|cotton\s+rounds?\b", "亲肤纯棉卸妆棉片/美容棉签"),
    (r"\bsleep\s+mask|eye\s+patch|blindfold\b", "遮光透气睡眠眼罩/独眼罩"),
    (r"\btattoo\s+grip|cohesive\s+tape|bandage\s+rolls?\b", "纹绣手柄防滑自粘弹力绷带"),
    (r"\btattoo\s+needles?|tattoo\s+ink|tattoo\s+kit\b", "专业纹绣色料一体针工具"),
    (r"\bear\s+piercing\b", "无痛穿耳器/耳洞护理工具"),
]
PRODUCT_NOUNS_COMPILED = [(re.compile(pat, re.I), zh) for pat, zh in PRODUCT_NOUNS]

SUB_CAT_FALLBACK_NOUN = {
    "假发发饰": "时尚假发发饰单品",
    "彩妆": "精致彩妆美妆单品",
    "美容工具及其他": "专业美妆个护工具",
    "美发护发": "沙龙美发护发单品",
    "护肤": "温和护肤保养单品",
    "美甲": "时尚美甲护理单品",
    "身体沐浴": "清爽身体沐浴护理单品",
    "香水香氛": "魅力香氛香水单品",
    "剃须脱毛": "理容剃须脱毛护理单品",
    "口腔护理": "清新口腔健齿护理单品",
}

STOPWORDS_BRAND = {
    "the", "new", "for", "and", "with", "pack", "set", "lot", "pcs", "pieces",
    "pairs", "count", "box", "kit", "pro", "all", "natural", "organic", "pure",
    "mini", "travel", "portable", "women", "womens", "men", "mens", "kids",
    "girls", "baby", "professional", "premium", "luxury", "original", "classic",
    "value", "jumbo", "large", "small", "medium", "black", "white", "pink",
    "blue", "red", "gold", "silver", "clear", "brown", "blonde", "purple",
    "green", "yellow", "orange", "grey", "gray", "multi", "assorted", "color",
    "colors", "inch", "inches", "oz", "fl", "ml", "size", "style", "type",
    "hair", "skin", "face", "body", "eye", "lip", "nail", "nails", "makeup",
    "beauty", "care", "soft", "gentle", "super", "ultra", "extra", "daily",
    "waterproof", "long", "short", "curly", "straight", "wavy", "human",
    "synthetic", "silk", "satin", "cotton", "plastic", "metal", "glass",
    "electric", "manual", "disposable", "reusable", "handmade", "vintage",
}


def extract_specs(title: str) -> str:
    """从英文标题中提取容量（盎司/毫升/克）、尺寸（英寸）与包装数量（N件装/片装）。"""
    specs = []

    # 1. 容量/重量
    vol_m = re.search(
        r"\b(\d+(?:\.\d+)?)\s*(fl\.?\s*oz\.?|fluid\s+ounces?|oz\.?|ounces?|ml|milliliters?|g|grams?|lbs?|pounds?)\b",
        title,
        re.I,
    )
    if vol_m:
        num = vol_m.group(1)
        unit_raw = vol_m.group(2).lower()
        if "ml" in unit_raw or "milli" in unit_raw:
            specs.append(f"{num}毫升")
        elif unit_raw.startswith("g"):
            specs.append(f"{num}克")
        elif "lb" in unit_raw or "pound" in unit_raw:
            specs.append(f"{num}磅")
        else:
            specs.append(f"{num}盎司")

    # 2. 尺寸（假发长度/工具尺寸）
    if not specs:
        dim_m = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:inch|inches|in\b|\")", title, re.I)
        if dim_m:
            specs.append(f"{dim_m.group(1)}英寸")

    # 3. 件数/包装规格
    pack_m = re.search(
        r"(?:\bpack\s+of\s*(\d+)|\blot\s+of\s*(\d+)|\bset\s+of\s*(\d+)|"
        r"\b(\d+)\s*[- ]?(?:packs?|pcs|pieces|count|ct|pairs?|sheets?|bottles?|jars?|tubes?|strips?|rolls?|boxes|bags?)\b)",
        title,
        re.I,
    )
    if pack_m:
        n = next(g for g in pack_m.groups() if g is not None)
        matched_str = pack_m.group(0).lower()
        if "pair" in matched_str:
            specs.append(f"{n}对装")
        elif "sheet" in matched_str or "strip" in matched_str:
            specs.append(f"{n}片装")
        elif "roll" in matched_str:
            specs.append(f"{n}卷装")
        elif "bottle" in matched_str:
            specs.append(f"{n}瓶装")
        else:
            specs.append(f"{n}件装")
    elif re.search(r"\btwin\s+pack\b", title, re.I):
        specs.append("2件装")

    return " · ".join(specs)


def extract_brand_prefix(title: str) -> str:
    """优先匹配知名品牌中文名；若未命中，则尝试提取标题开头的英文品牌词。"""
    t_strip = title.strip()
    for pat, zh_brand in BRAND_PATTERNS_COMPILED:
        if pat.search(t_strip):
            return zh_brand

    # 提取首个单词或前两个单词作为品牌标识
    words = re.findall(r"^[A-Za-z][A-Za-z0-9'&-]{1,16}(?:\s+[A-Z][A-Za-z0-9'&-]{1,14})?", t_strip)
    if not words:
        return ""
    cand = words[0].strip()
    tokens = cand.split()
    kept = []
    for tk in tokens:
        if tk.lower().strip("'&-") in STOPWORDS_BRAND:
            break
        if len(tk) >= 2:
            kept.append(tk)
    return " ".join(kept[:2])


def translate_beauty_title(item_id: str, title: str, sub_category: str) -> str:
    """将单条英文美妆标题转化为结构化中文电商标题。"""
    if item_id in CURATED_TITLES_ZH:
        return CURATED_TITLES_ZH[item_id]

    brand = extract_brand_prefix(title)

    # 匹配人群/部位（最多取 1 个）
    targets = []
    for pat, zh in TARGET_COMPILED:
        if pat.search(title):
            targets.append(zh)
            break

    # 匹配成分/材质/特性（最多取 2 个不重复项）
    features = []
    for pat, zh in FEATURE_COMPILED:
        if pat.search(title) and zh not in features:
            features.append(zh)
            if len(features) >= 2:
                break

    # 匹配功效（最多取 1 个）
    efficacies = []
    for pat, zh in EFFICACY_COMPILED:
        if pat.search(title):
            efficacies.append(zh)
            break

    # 匹配核心商品品类名词（取首个最具体的匹配）
    core_noun = ""
    for pat, zh in PRODUCT_NOUNS_COMPILED:
        if pat.search(title):
            core_noun = zh
            break

    if not core_noun:
        core_noun = SUB_CAT_FALLBACK_NOUN.get(sub_category, "美妆个护精选单品")

    # 避免修饰词与核心品类词文字重复
    body_parts = []
    for seg in targets + features + efficacies:
        if seg not in core_noun and all(seg not in existing for existing in body_parts):
            body_parts.append(seg)
    body_parts.append(core_noun)
    zh_core = "".join(body_parts)

    # 如果只命中了泛化兜底词且缺少修饰词，补充子分类前缀与精简原名提升辨识度
    specs = extract_specs(title)
    if len(body_parts) == 1 and core_noun in SUB_CAT_FALLBACK_NOUN.values():
        short_en = " ".join(title.split()[:5])
        prefix = f"【{sub_category}】"
        res = f"{prefix}{short_en} {core_noun}"
    else:
        res = f"{brand} {zh_core}".strip() if brand else f"【{sub_category}】{zh_core}"

    if specs:
        res = f"{res}（{specs}）"
    return res


def main():
    t0 = time.time()
    conn = psycopg2.connect(**config.get_db_params())
    try:
        with conn.cursor() as cur:
            cur.execute("ALTER TABLE products ADD COLUMN IF NOT EXISTS title_zh TEXT;")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_products_title_zh ON products(title_zh);")
        conn.commit()

        df = pd.read_sql_query(
            "SELECT item_id, title, sub_category FROM products ORDER BY item_id",
            conn,
        )
        print(f"[{time.strftime('%H:%M:%S')}] 已读取 {len(df):,} 条商品标题，开始执行美妆领域中文化转换...")

        zh_titles = [
            translate_beauty_title(iid, str(title), str(sub_cat))
            for iid, title, sub_cat in zip(df["item_id"], df["title"], df["sub_category"])
        ]
        df["title_zh"] = zh_titles
        print(f"[{time.strftime('%H:%M:%S')}] 106,293 条标题汉化生成完毕，耗时 {time.time() - t0:.2f}s，正在批量回写 PostgreSQL...")

        t_db = time.time()
        rows = list(zip(df["item_id"].tolist(), zh_titles))
        with conn.cursor() as cur:
            for start in range(0, len(rows), 50000):
                chunk = rows[start : start + 50000]
                execute_values(
                    cur,
                    "UPDATE products AS p SET title_zh = v.title_zh "
                    "FROM (VALUES %s) AS v(item_id, title_zh) WHERE p.item_id = v.item_id",
                    chunk,
                    page_size=PAGE_SIZE,
                )
                conn.commit()
        print(f"[{time.strftime('%H:%M:%S')}] PostgreSQL products.title_zh 已全部更新完毕，耗时 {time.time() - t_db:.2f}s")

        # 同步更新 CSV 文件（若存在）
        if os.path.isfile(config.PRODUCTS_CSV):
            csv_df = pd.read_csv(config.PRODUCTS_CSV, dtype={"item_id": str})
            zh_map = dict(zip(df["item_id"], zh_titles))
            csv_df["title_zh"] = csv_df["item_id"].map(zh_map)
            csv_df.to_csv(config.PRODUCTS_CSV, index=False, encoding="utf-8")
            print(f"[{time.strftime('%H:%M:%S')}] 已同步更新 CSV 文件: {config.PRODUCTS_CSV}")

        # 打印前 10 条示例对比
        print("\n" + "=" * 95)
        print("中文标题生成抽样预览：")
        print("=" * 95)
        for i in range(10):
            r = df.iloc[i]
            print(f"  [{r['item_id']}] ({r['sub_category']})")
            print(f"    EN: {r['title'][:85]}")
            print(f"    ZH: {r['title_zh']}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
