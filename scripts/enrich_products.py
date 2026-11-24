"""
10.6 万商品属性治理脚本（品牌抽取 + 15 维功效/属性标签打标）：
1. 扩充 130+ 常见美妆/个护品牌词典（单词 O(1) 哈希匹配 + 多词/特殊品牌正则 + 英文品牌前缀兜底）。
2. 基于英文标题、中文标题与商品描述匹配 15 个美妆功效/属性标签。
3. 通过 PostgreSQL 临时表 + CSV COPY + 批量 UPDATE 高效回填全量 products.brand 与 products.tags。
"""
import csv
import io
import os
import re
import sys
import time
from collections import Counter

import psycopg2

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import config

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ----------------------------------------------------------------------------
# 1. 常见美妆与个护品牌词典
# ----------------------------------------------------------------------------
# 1A. 含空格、撇号、连字符或需上下文消歧/大小写敏感的品牌（优先匹配）
MULTI_OR_SPECIAL_BRANDS = [
    (r"\bl['’]?or[eé]al(?:\s+paris)?\b", "L'Oreal", False),
    (r"\bmaybelline(?:\s+new\s+york)?\b", "Maybelline", False),
    (r"\bnyx(?:\s+professional\s+makeup)?\b", "NYX", False),
    (r"\best[eé]e\s+lauder\b", "Estee Lauder", False),
    (r"\blanc[oô]me\b", "Lancome", False),
    (r"\bM\.?A\.?C\.?(?:\s+(?:Cosmetics|Lipstick|Eyeshadow|Pro|Studio|Prep|Blush|Foundation|Powder))?\b", "MAC", True),
    (r"\bNARS\b", "NARS", True),
    (r"\bO\.?P\.?I\.?\b", "OPI", True),
    (r"\bsally\s+hansen\b", "Sally Hansen", False),
    (r"\bburt['’]?s\s+bees\b", "Burt's Bees", False),
    (r"\btresemm[eé]\b", "TRESemme", False),
    (r"\bherbal\s+essences\b", "Herbal Essences", False),
    (r"\bphill?ips(?:\s+norelco|\s+sonicare)?\b", "Philips", False),
    (r"\bbath\s*(?:&|and)\s*body\s+works\b", "Bath & Body Works", False),
    (r"\be\.?l\.?f\.?(?:\s+cosmetics)?\b", "e.l.f.", False),
    (r"\bwet\s*n\s*wild\b", "Wet n Wild", False),
    (r"\bcorn\s+huskers?\b", "Corn Huskers", False),
    (r"\bmary\s+kay\b", "Mary Kay", False),
    (r"\bvictoria['’]?s\s+secret\b", "Victoria's Secret", False),
    (r"\bthe\s+body\s+shop\b", "The Body Shop", False),
    (r"\bl['’]?occitane\b", "L'Occitane", False),
    (r"\bkiehl['’]?s\b", "Kiehl's", False),
    (r"\bla\s+roche[- ]posay\b", "La Roche-Posay", False),
    (r"\bav[eè]ne\b", "Avene", False),
    (r"\bpaula['’]?s\s+choice\b", "Paula's Choice", False),
    (r"\bthe\s+ordinary\b", "The Ordinary", False),
    (r"\bmario\s+badescu\b", "Mario Badescu", False),
    (r"\bpalmer['’]?s\b", "Palmer's", False),
    (r"\bgold\s+bond\b", "Gold Bond", False),
    (r"\bold\s+spice\b", "Old Spice", False),
    (r"\bhead\s*(?:&|and)\s*shoulders\b", "Head & Shoulders", False),
    (r"\birish\s+spring\b", "Irish Spring", False),
    (r"\bdr\.?\s*bronner['’]?s\b", "Dr. Bronner's", False),
    (r"\bjohn\s+frieda\b", "John Frieda", False),
    (r"\bpaul\s+mitchell\b", "Paul Mitchell", False),
    (r"\bCHI\b", "CHI", True),
    (r"\bbabyliss(?:\s*pro)?\b", "BaByliss", False),
    (r"\bhot\s+tools\b", "Hot Tools", False),
    (r"\bBIC\b", "BIC", True),
    (r"\boral[- ]b\b", "Oral-B", False),
    (r"\btom['’]?s\s+of\s+maine\b", "Tom's of Maine", False),
    (r"\bdolce\s*(?:&|and)\s*gabbana\b", "Dolce & Gabbana", False),
    (r"\bgiorgio\s+armani\b", "Giorgio Armani", False),
    (r"\byves\s+saint\s+laurent\b|\bYSL\b", "YSL", True),
    (r"\bcalvin\s+klein\b", "Calvin Klein", False),
    (r"\bralph\s+lauren\b", "Ralph Lauren", False),
    (r"\bmarc\s+jacobs\b", "Marc Jacobs", False),
    (r"\bjimmy\s+choo\b", "Jimmy Choo", False),
    (r"\bKISS\b|^Kiss\b", "KISS", True),
    (r"\breal\s+techniques\b", "Real Techniques", False),
    (r"\burban\s+decay\b", "Urban Decay", False),
    (r"\btoo\s+faced\b", "Too Faced", False),
    (r"\banastasia\s+beverly\s+hills\b", "Anastasia Beverly Hills", False),
    (r"\bbobbi\s+brown\b", "Bobbi Brown", False),
    (r"\blaura\s+mercier\b", "Laura Mercier", False),
    (r"\bcharlotte\s+tilbury\b", "Charlotte Tilbury", False),
    (r"\bfenty\s+beauty\b", "Fenty Beauty", False),
    (r"\bphysicians\s+formula\b", "Physicians Formula", False),
    (r"\bl\.?a\.?\s*girl\b", "L.A. Girl", False),
    (r"\bsk[- ]?ii\b", "SK-II", False),
    (r"\belizabeth\s+arden\b", "Elizabeth Arden", False),
    (r"\bla\s+mer\b", "La Mer", False),
    (r"\bjo\s+malone\b", "Jo Malone", False),
    (r"\btom\s+ford\b", "Tom Ford", False),
    (r"\bk[eé]rastase\b", "Kerastase", False),
    (r"\bbumble\s+and\s+bumble\b", "Bumble and bumble", False),
    (r"\bliving\s+proof\b", "Living Proof", False),
    (r"\bsol\s+de\s+janeiro\b", "Sol de Janeiro", False),
    (r"\bfirst\s+aid\s+beauty\b", "First Aid Beauty", False),
    (r"\bdrunk\s+elephant\b", "Drunk Elephant", False),
    (r"\bpeter\s+thomas\s+roth\b", "Peter Thomas Roth", False),
    (r"\bpond['’]?s\b", "Pond's", False),
    (r"\bclean\s*(?:&|and)\s*clear\b", "Clean & Clear", False),
    (r"\bbior[eé]\b", "Biore", False),
    (r"\bbanana\s+boat\b", "Banana Boat", False),
    (r"\bhawaiian\s+tropic\b", "Hawaiian Tropic", False),
    (r"\bsun\s+bum\b", "Sun Bum", False),
    (r"\bEOS\b", "EOS", True),
    (r"\bjack\s+black\b", "Jack Black", False),
    (r"\bevery\s+man\s+jack\b", "Every Man Jack", False),
    (r"\bchina\s+glaze\b", "China Glaze", False),
    (r"\bjosie\s+maran\b", "Josie Maran", False),
    (r"\bthe\s+saem\b", "The Saem", False),
    (r"\bT3\b", "T3", True),
    # 易歧义普通英文词品牌：仅当位于标题开头或紧跟经典产品线时才识别
    (r"^secret\b|\bby\s+secret\b|\bsecret\s+(?:original|invisible|clinical|outlast|fresh|aluminum|deodorant|antiperspirant)\b", "Secret", False),
    (r"^degree\b|\bdegree\s+(?:men|women|motionsense|clinical|dry|deodorant|antiperspirant)\b", "Degree", False),
    (r"^dial\b|\bdial\s+(?:soap|body|hand|antibacterial|complete|liquid|for\s+men)\b", "Dial", False),
    (r"^matrix\b|\bmatrix\s+(?:biolage|total\s+results|socolor|brass|oil\s+wonders)\b", "Matrix", False),
    (r"^coach\b|\bcoach\s+(?:perfume|eau\s+de|poppy|floral|new\s+york|for\s+men|for\s+women)\b", "Coach", False),
    (r"^origins\b|\borigins\s+(?:ginzing|checks|clear\s+improvement|mega|drink\s+up)\b", "Origins", False),
]


def _compile_special_batches(rules_raw, batch_size: int = 35):
    batches = []
    idx = 0
    while idx < len(rules_raw):
        cs = rules_raw[idx][2]
        chunk = []
        while idx < len(rules_raw) and rules_raw[idx][2] == cs and len(chunk) < batch_size:
            chunk.append((idx, rules_raw[idx][0], rules_raw[idx][1]))
            idx += 1
        parts = []
        mapping = {}
        for g_idx, pat, name in chunk:
            gname = f"b_{g_idx}"
            parts.append(f"(?P<{gname}>{pat})")
            mapping[gname] = name[:64]
        batches.append((re.compile("|".join(parts), 0 if cs else re.I), mapping))
    return batches


SPECIAL_BRAND_BATCHES = _compile_special_batches(MULTI_OR_SPECIAL_BRANDS)

# 1B. 单纯英文单词品牌（O(1) 字典查找，毫秒级匹配 10 万条）
SINGLE_WORD_BRANDS = {
    "cerave": "CeraVe",
    "neutrogena": "Neutrogena",
    "olay": "Olay",
    "revlon": "Revlon",
    "covergirl": "CoverGirl",
    "clinique": "Clinique",
    "garnier": "Garnier",
    "dove": "Dove",
    "aveeno": "Aveeno",
    "cetaphil": "Cetaphil",
    "essie": "Essie",
    "pantene": "Pantene",
    "conair": "Conair",
    "remington": "Remington",
    "braun": "Braun",
    "shiseido": "Shiseido",
    "eucerin": "Eucerin",
    "aquaphor": "Aquaphor",
    "nivea": "Nivea",
    "vaseline": "Vaseline",
    "schwarzkopf": "Schwarzkopf",
    "moroccanoil": "Moroccanoil",
    "olaplex": "Olaplex",
    "tigi": "TIGI",
    "hempz": "Hempz",
    "hibiclens": "Hibiclens",
    "avon": "Avon",
    "vichy": "Vichy",
    "bioderma": "Bioderma",
    "jergens": "Jergens",
    "suave": "Suave",
    "softsoap": "Softsoap",
    "sheamoisture": "SheaMoisture",
    "cantu": "Cantu",
    "mielle": "Mielle",
    "aussie": "Aussie",
    "redken": "Redken",
    "biolage": "Biolage",
    "joico": "Joico",
    "kenra": "Kenra",
    "biosilk": "BioSilk",
    "wahl": "Wahl",
    "andis": "Andis",
    "oster": "Oster",
    "panasonic": "Panasonic",
    "gillette": "Gillette",
    "schick": "Schick",
    "nair": "Nair",
    "veet": "Veet",
    "colgate": "Colgate",
    "crest": "Crest",
    "sensodyne": "Sensodyne",
    "listerine": "Listerine",
    "waterpik": "Waterpik",
    "chanel": "Chanel",
    "dior": "Dior",
    "gucci": "Gucci",
    "versace": "Versace",
    "burberry": "Burberry",
    "montblanc": "Montblanc",
    "davidoff": "Davidoff",
    "nautica": "Nautica",
    "adidas": "Adidas",
    "ardell": "Ardell",
    "tweezerman": "Tweezerman",
    "ecotools": "EcoTools",
    "benefit": "Benefit",
    "tarte": "Tarte",
    "glossier": "Glossier",
    "milani": "Milani",
    "rimmel": "Rimmel",
    "almay": "Almay",
    "colourpop": "ColourPop",
    "morphe": "Morphe",
    "sephora": "Sephora",
    "laneige": "Laneige",
    "innisfree": "Innisfree",
    "cosrx": "COSRX",
    "clarins": "Clarins",
    "guerlain": "Guerlain",
    "givenchy": "Givenchy",
    "nexxus": "Nexxus",
    "aveda": "Aveda",
    "oribe": "Oribe",
    "ouai": "Ouai",
    "briogeo": "Briogeo",
    "kitsch": "Kitsch",
    "tatcha": "Tatcha",
    "murad": "Murad",
    "dermalogica": "Dermalogica",
    "strivectin": "StriVectin",
    "differin": "Differin",
    "panoxyl": "PanOxyl",
    "lubriderm": "Lubriderm",
    "curel": "Curel",
    "vanicream": "Vanicream",
    "coppertone": "Coppertone",
    "eltamd": "EltaMD",
    "supergoop": "Supergoop",
    "carmex": "Carmex",
    "blistex": "Blistex",
    "chapstick": "ChapStick",
    "dyson": "Dyson",
    "ghd": "ghd",
    "dnd": "DND",
    "kanebo": "Kanebo",
}

WORD_SCAN_RE = re.compile(r"[a-z]+")

# 兜底英文品牌前缀停用词表（避免把形容词/颜色/数量/品类词/代词误识别为品牌）
STOPWORDS_BRAND = {
    "the", "a", "an", "new", "for", "and", "or", "with", "of", "in", "on", "to", "by", "from",
    "you", "are", "my", "your", "our", "his", "her", "their", "this", "that", "these", "those",
    "it", "its", "we", "they", "i", "me", "us", "is", "be", "just", "only", "all",
    "pack", "packs", "set", "sets", "lot", "lots", "pcs", "piece", "pieces", "pair", "pairs",
    "count", "ct", "box", "boxes", "kit", "kits", "combo", "bundle", "value", "jumbo",
    "pro", "natural", "organic", "pure", "real", "original", "classic", "authentic",
    "false", "fake", "artificial", "heatless", "glueless", "seamless", "invisible",
    "pre", "stretched", "pre-stretched", "unprocessed", "blackhead", "pimple", "acne",
    "mini", "travel", "portable", "compact", "pocket", "foldable", "refill", "refillable",
    "replacement", "compatible", "universal", "adjustable", "reusable", "disposable",
    "washable", "handmade", "vintage", "luxury", "premium", "professional", "salon", "spa",
    "women", "womens", "woman", "female", "ladies", "men", "mens", "man", "male", "guys",
    "kids", "kid", "child", "children", "toddler", "toddlers", "girls", "girl", "boys", "boy",
    "baby", "babies", "infant", "adult", "adults", "unisex", "teen", "teens", "bridal",
    "large", "small", "medium", "big", "huge", "giant", "tiny", "tall", "wide", "narrow",
    "long", "short", "thick", "thin", "heavy", "light", "ultra", "super", "extra", "mega",
    "high", "low", "fast", "quick", "easy", "soft", "hard", "smooth", "fine", "good", "great",
    "best", "top", "perfect", "ideal", "daily", "night", "day", "morning", "home", "diy",
    "black", "white", "pink", "blue", "red", "gold", "golden", "silver", "clear", "transparent",
    "brown", "blonde", "blond", "purple", "violet", "green", "yellow", "orange", "grey", "gray",
    "beige", "ivory", "nude", "rose", "coral", "peach", "bronze", "copper", "dark", "deep",
    "bright", "neon", "pastel", "multi", "multicolor", "assorted", "mixed", "color", "colors",
    "ombre", "balayage", "highlight", "highlights", "jade", "quartz", "marble", "opal",
    "inch", "inches", "oz", "fl", "ml", "size", "style", "type", "grade", "oz.", "pcs.",
    "curly", "straight", "wavy", "kinky", "coily", "afro", "braided", "braiding", "twisted",
    "loose", "bohemian", "goddess", "passion", "butterfly", "faux", "french", "dutch",
    "human", "synthetic", "virgin", "brazilian", "peruvian", "malaysian", "indian", "remy",
    "korean", "japanese", "chinese", "italian", "american", "european",
    "silk", "satin", "cotton", "linen", "velvet", "lace", "mesh", "nylon", "plastic", "metal",
    "steel", "stainless", "aluminum", "alloy", "brass", "wood", "wooden", "bamboo", "glass",
    "ceramic", "porcelain", "silicone", "rubber", "foam", "sponge", "acrylic", "crystal",
    "rhinestone", "rhinestones", "glitter", "shimmer", "matte", "glossy", "shiny", "pearl",
    "electric", "cordless", "rechargeable", "battery", "powered", "manual", "automatic",
    "ultrasonic", "ionic", "magnetic", "self", "adhesive", "waterproof", "water", "heat",
    "thermal", "double", "single", "triple", "dual", "twin", "one", "two", "three", "four",
    "five", "six", "seven", "eight", "nine", "ten", "twelve", "hundred", "dozen",
    "hair", "hairs", "skin", "face", "facial", "body", "eye", "eyes", "eyelash", "eyelashes",
    "lash", "lashes", "eyebrow", "eyebrows", "brow", "brows", "lip", "lips", "nail", "nails",
    "hand", "hands", "foot", "feet", "heel", "heels", "toe", "toenail", "neck", "scalp",
    "beard", "mustache", "moustache", "tooth", "teeth", "oral", "dental", "ear", "ears", "nose",
    "makeup", "cosmetic", "cosmetics", "beauty", "skincare", "haircare", "care", "grooming",
    "shaving", "shave", "razor", "razors", "trimmer", "trimmers", "clipper", "clippers",
    "shaver", "epilator", "wax", "waxing", "tweezer", "tweezers", "scissors", "shears",
    "brush", "brushes", "comb", "combs", "hairbrush", "clip", "clips", "pin", "pins",
    "hairpin", "hairpins", "bobby", "barrette", "barrettes", "scrunchie", "scrunchies",
    "headband", "headbands", "bonnet", "bonnets", "durag", "headwrap", "wig", "wigs",
    "toupee", "hairpiece", "extension", "extensions", "ponytail", "bun", "bangs", "topper",
    "cream", "creams", "lotion", "lotions", "serum", "serums", "oil", "oils", "gel", "gels",
    "spray", "sprays", "mist", "mists", "mask", "masks", "soap", "soaps", "wash", "cleanser",
    "toner", "scrub", "balm", "balms", "ointment", "salve", "butter", "moisturizer",
    "sunscreen", "sunblock", "primer", "foundation", "concealer", "powder", "blush", "bronzer",
    "highlighter", "contour", "eyeshadow", "eyeliner", "mascara", "lipstick", "gloss", "liner",
    "polish", "lacquer", "remover", "shampoo", "conditioner", "hairspray", "mousse", "pomade",
    "perfume", "parfum", "cologne", "fragrance", "deodorant", "antiperspirant", "toothpaste",
    "toothbrush", "mouthwash", "floss", "loofah", "sponge", "puff", "puffs", "pad", "pads",
    "swab", "swabs", "wipe", "wipes", "strip", "strips", "patch", "patches", "roll", "rolls",
    "sheet", "sheets", "tape", "glue", "bag", "bags", "pouch", "case", "cases", "box", "holder",
    "organizer", "rack", "stand", "mirror", "mirrors", "bottle", "bottles", "jar", "jars",
    "pump", "dropper", "atomizer", "sprayer", "container", "containers", "tool", "tools",
    "accessory", "accessories", "supply", "supplies", "product", "products", "item", "items",
    "dryer", "straightener", "curler", "curling", "flat", "iron", "wand", "roller", "rollers",
    "manicure", "pedicure", "cuticle", "file", "files", "buffer", "lamp", "drill", "tattoo",
    "temporary", "henna", "piercing", "sleep", "sleeping", "shower", "bath", "bathing",
    "anti", "free", "non", "all-in-one", "3d", "4d", "5d", "6d", "100%", "generic", "unbranded",
    "unknown", "oem", "odm", "brand", "gift", "present", "holiday", "christmas", "birthday",
    "wedding", "party", "summer", "winter", "spring", "fall", "autumn",
}

PREFIX_TOKEN_RE = re.compile(r"^[A-Za-z][A-Za-z0-9'&.-]{1,22}$")
PREFIX_STRIP_RE = re.compile(r"^[^A-Za-z0-9]+")


def extract_brand(title: str) -> str:
    """优先匹配已知美妆品牌词典，未命中时抽取明确的英文品牌前缀兜底。"""
    if not title:
        return ""
    for batch_re, mapping in SPECIAL_BRAND_BATCHES:
        m = batch_re.search(title)
        if m:
            return mapping[m.lastgroup]

    for w in WORD_SCAN_RE.findall(title.lower()):
        hit = SINGLE_WORD_BRANDS.get(w)
        if hit:
            return hit

    cleaned = PREFIX_STRIP_RE.sub("", title.strip())
    if not cleaned or cleaned[0].isdigit():
        return ""
    raw_tokens = cleaned.split()
    kept = []
    for idx, raw_tok in enumerate(raw_tokens[:2]):
        tok = raw_tok.strip(",:|/\\()[]{}!?\"'")
        if not tok or not PREFIX_TOKEN_RE.match(tok):
            break
        if idx == 0 and tok.islower():
            break
        low = tok.lower().strip("'&.-")
        if not low or low in STOPWORDS_BRAND:
            break
        if any(ch.isdigit() for ch in tok) and len(tok) <= 4 and idx == 0:
            if re.match(r"^\d", tok) or low.endswith(("oz", "ml", "pc", "pk", "ct")):
                break
        if idx == 1 and not (tok[0].isupper() or tok == "&"):
            break
        kept.append(tok)
    if not kept:
        return ""
    brand = " ".join(kept)
    return brand[:64] if len(brand) >= 2 else ""


# ----------------------------------------------------------------------------
# 2. 15 维功效/属性标签正则字典（单遍 finditer 联合扫描，提速 5 倍+）
# ----------------------------------------------------------------------------
TAG_RULES_RAW = [
    (
        "保湿补水",
        r"\b(?:moisturiz\w*|hydrat\w*|moisture|hyaluronic|glycerin|ceramide\w*|aloe(?:\s+vera)?|"
        r"shea\s+butter|humectant|quench\w*|dehydrat\w*|dry\s+skin)\b|保湿|补水|滋润|锁水",
    ),
    (
        "抗老紧致",
        r"\b(?:anti[- ]?ag\w*|anti[- ]?wrinkle|wrinkle\w*|retinol|collagen|peptide\w*|firming|"
        r"lifting|elastin|age[- ]?defy\w*|fine\s+lines?|rejuvenat\w*)\b|抗老|抗皱|紧致|淡纹|提拉|视黄醇|胶原蛋白",
    ),
    (
        "美白提亮",
        r"\b(?:whiten\w*|brighten\w*|illuminat\w*|radiance|radiant|glow\w*|vitamin\s*c|"
        r"niacinamide|kojic|arbutin|dark\s+spot\w*|even\s+tone|luminous|hyperpigmentation)\b|"
        r"美白|提亮|焕白|亮肤|淡斑|烟酰胺|维C",
    ),
    (
        "控油祛痘",
        r"\b(?:acne|pimple\w*|blemish\w*|oil[- ]?control|oil[- ]?free|mattify\w*|matte|"
        r"salicylic|benzoyl|blackhead\w*|pore\w*|sebum|clarify\w*|tea\s+tree|charcoal|breakout\w*)\b|"
        r"控油|祛痘|净孔|水杨酸|黑头|竹炭|哑光",
    ),
    (
        "修护舒缓",
        r"\b(?:repair\w*|sooth\w*|calm\w*|heal\w*|restor\w*|recovery|relief|reliev\w*|"
        r"barrier|cica|centella|panthenol|chamomile|oatmeal|allantoin|aftercare|damaged|nourish\w*)\b|"
        r"修护|舒缓|维稳|镇静|滋养|神经酰胺",
    ),
    (
        "防晒隔离",
        r"\b(?:sunscreen|sunblock|sun\s+protection|spf\s*\d+|uv[ab]?\s+protection|"
        r"broad\s+spectrum|sun\s+lotion|tinted\s+moisturizer|primer|bb\s+cream|cc\s+cream)\b|"
        r"防晒|隔离|妆前",
    ),
    (
        "持久防水",
        r"\b(?:waterproof|water[- ]?resistant|sweat[- ]?proof|long[- ]?lasting|long[- ]?wear|"
        r"all[- ]?day|smudge[- ]?proof|24[- ]?(?:hr|hour)s?|12[- ]?(?:hr|hour)s?|transfer[- ]?proof)\b|"
        r"防水|持久|不脱妆|防晕染|长效",
    ),
    (
        "有机天然",
        r"\b(?:organic|all[- ]?natural|natural|botanical|herbal|plant[- ]?based|vegan|"
        r"cruelty[- ]?free|essential\s+oil\w*|eco[- ]?friendly)\b|天然|有机|植萃|草本|纯素",
    ),
    (
        "无香精温和",
        r"\b(?:fragrance[- ]?free|unscented|hypoallergenic|sensitive\s+skin|gentle|mild|"
        r"paraben[- ]?free|sulfate[- ]?free|alcohol[- ]?free|soap[- ]?free|dermatologist|"
        r"non[- ]?comedogenic|non[- ]?irritating|tear[- ]?free)\b|无香|温和|敏感肌|低敏|无酒精|无硫酸盐",
    ),
    (
        "礼盒套装",
        r"\b(?:gift\s+set|gift\s+box|value\s+set|starter\s+kit|combo\s+set|collection\s+set|"
        r"pack\s+of\s*\d+|\d+[- ]?pack|\d+[- ]?pcs|\d+[- ]?pieces?|set\s+of\s*\d+|bundle)\b|"
        r"礼盒|套装|件套|组合装|件装|瓶装",
    ),
    (
        "专业沙龙",
        r"\b(?:professional|salon|barber|pro[- ]?grade|salon[- ]?grade|stylist|"
        r"spa[- ]?grade|clinical|medical[- ]?grade)\b|专业|沙龙|理发店|美容院",
    ),
    (
        "蓬松柔顺",
        r"\b(?:volumiz\w*|volume|thicken\w*|smooth\w*|silky|frizz[- ]?control|anti[- ]?frizz|"
        r"detangl\w*|keratin|argan|sleek|curl[- ]?defining)\b|蓬松|柔顺|防毛躁|顺滑|丰盈|角蛋白",
    ),
    (
        "滋润护唇",
        r"\b(?:lip\s+balm|lip\s+gloss|lip\s+oil|lip\s+mask|lip\s+butter|lip\s+care|"
        r"lip\s+treatment|chapstick|lip\s+scrub|lip\s+plumper)\b|护唇|润唇|唇膜|唇油|唇膏|唇蜜",
    ),
    (
        "遮瑕持妆",
        r"\b(?:conceal\w*|full[- ]?coverage|foundation|setting\s+powder|setting\s+spray|"
        r"fixing\s+spray|blemish\s+cover|flawless|airbrush)\b|遮瑕|持妆|定妆|粉底|无瑕",
    ),
    (
        "便携旅行",
        r"\b(?:travel\s+size|travel[- ]?friendly|portable|mini|pocket|compact|"
        r"tsa[- ]?approved|on[- ]?the[- ]?go|refillable|foldable|trial\s+size|purse\s+size)\b|"
        r"便携|旅行|随身|迷你|分装",
    ),
]

TAG_GROUP_TO_NAME = {f"t_{i}": tag for i, (tag, _) in enumerate(TAG_RULES_RAW)}
TAG_MASTER_RE = re.compile(
    "|".join(f"(?P<t_{i}>{pat})" for i, (_, pat) in enumerate(TAG_RULES_RAW)),
    re.I,
)


def extract_tags(title: str, title_zh: str, description: str) -> list[str]:
    """结合英文标题、中文标题和商品描述单遍扫描匹配功效/属性标签。"""
    text = f"{title or ''} {title_zh or ''}"
    if description:
        text = f"{text} {description[:500]}"
    seen = set()
    ordered = []
    for m in TAG_MASTER_RE.finditer(text):
        tname = TAG_GROUP_TO_NAME[m.lastgroup]
        if tname not in seen:
            seen.add(tname)
            ordered.append(tname)
    return ordered


def format_pg_text_array(items: list[str]) -> str:
    """将 Python 字符串列表格式化为 PostgreSQL TEXT[] COPY 字面量。"""
    if not items:
        return "{}"
    return "{" + ",".join(items) + "}"


def main():
    t0 = time.time()
    conn = psycopg2.connect(**config.get_db_params())
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT item_id, title, title_zh, description FROM products;")
            rows = cur.fetchall()
        total = len(rows)
        print(f"[{time.strftime('%H:%M:%S')}] 已读取 {total:,} 件商品，开始抽取品牌与功效标签...", flush=True)

        t_extract = time.time()
        buf = io.StringIO()
        writer = csv.writer(buf)
        brand_hit = 0
        tags_hit = 0
        brand_counter: Counter = Counter()
        tag_counter: Counter = Counter()

        for item_id, title, title_zh, description in rows:
            brand = extract_brand(title or "")
            tags = extract_tags(title or "", title_zh or "", description or "")
            if brand:
                brand_hit += 1
                brand_counter[brand] += 1
            if tags:
                tags_hit += 1
                for t in tags:
                    tag_counter[t] += 1
            writer.writerow([item_id, brand, format_pg_text_array(tags)])

        print(
            f"[{time.strftime('%H:%M:%S')}] 属性抽取完成，耗时 {time.time() - t_extract:.2f}s | "
            f"brand 覆盖: {brand_hit:,}/{total:,} ({brand_hit / total * 100:.2f}%) | "
            f"tags 覆盖: {tags_hit:,}/{total:,} ({tags_hit / total * 100:.2f}%)",
            flush=True,
        )

        t_db = time.time()
        buf.seek(0)
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TEMP TABLE tmp_product_enrich (
                    item_id VARCHAR(32) PRIMARY KEY,
                    brand VARCHAR(64) DEFAULT '',
                    tags TEXT[] NOT NULL DEFAULT '{}'
                ) ON COMMIT DROP;
                """
            )
            cur.copy_expert(
                "COPY tmp_product_enrich (item_id, brand, tags) FROM STDIN WITH (FORMAT csv, NULL '\\N')",
                buf,
            )
            cur.execute(
                """
                UPDATE products AS p
                SET brand = COALESCE(t.brand, ''),
                    tags = t.tags
                FROM tmp_product_enrich AS t
                WHERE p.item_id = t.item_id;
                """
            )
        conn.commit()
        print(f"[{time.strftime('%H:%M:%S')}] 临时表 COPY + 批量 UPDATE 完成，耗时 {time.time() - t_db:.2f}s", flush=True)

        old_autocommit = conn.autocommit
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("ANALYZE products;")
        conn.autocommit = old_autocommit

        print(f"[{time.strftime('%H:%M:%S')}] 全流程完成，总耗时 {time.time() - t0:.2f}s")
        print("Top 25 品牌:", brand_counter.most_common(25))
        print("15 维标签分布:", tag_counter.most_common())
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
