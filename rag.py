import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
import semantic
from ingest import KEYS, PRODUCT, URL, approved

ALIASES = [
    "os windows 作業系統 uefi",
    "cpu processor 處理器 核心 core threads 時脈 快取 cache turbo",
    "gpu graphics 顯示卡 顯卡 顯存 vram 顯示記憶體 tgp 顯示晶片 rtx 5090 5080 5070 bzh byh bxh 獨顯 型號差 款型號 版本差",
    "display screen panel monitor 螢幕 面板 解析度 resolution refresh 更新率 刷新率 hz oled 亮度 brightness 色域 hdr gsync 反應時間 responsetime 幾吋 對比 contrast 畫面比例 aspectratio pixel 低藍光 bluelight clearmr pantone dolbyvision gamut nits",
    "ram memory 記憶體 記憶體插槽 ddr5 sodimm 內存",
    "ssd storage 儲存 硬碟 m2 pcie nvme 磁碟 driveslot",
    "keyboard 鍵盤 鍵程 rgb 背光 keytravel nkey 按鍵 thekeys",
    "ports port 連接埠 接孔 接口 usb typec hdmi thunderbolt 雷電 rj45 讀卡機 sd卡 microsd 耳機 displayport pd 充電埠 外接 什麼孔 哪些孔 的孔 插孔 jack headphone cardreader",
    "audio sound speaker 喇叭 音效 音響 atmos dolbyaudio 杜比 麥克風 microphone",
    "wifi 網路 無線 wireless bluetooth 藍牙 lan ethernet 網卡",
    "webcam camera 視訊 鏡頭 人臉 臉部 刷臉 facelogin hello 攝影機 infrared",
    "tpm ptt 安全裝置 安全晶片 securitychip",
    "battery 電池 瓦時",
    "adapter charger powerbrick 變壓器 充電器 電源供應器",
    "dimensions size thick 寬度 尺寸 厚度 多厚 多薄 howthin 長寬",
    "weight weigh heavy 重量 多重 幾公斤 攜帶",
    "color colour 顏色 配色",
]
SPEC = approved()
BRANDS = json.loads(Path("brands.json").read_text(encoding="utf8"))


def norm(s):
    return re.sub(r"[^a-z0-9一-鿿]", "", unicodedata.normalize("NFKC", s).casefold())


def brand_pattern(term):
    """Short Latin names need word edges: "hp" must not match "touchpad".

    Separators are allowed inside, so "R.O.G" and "a s u s" still match.
    """
    if not term.isascii() or len(term) >= 7:
        return re.escape(term), None
    return None, r"(?<![a-z0-9])" + r"[\W_]*".join(map(re.escape, term)) + r"(?![a-z])"


def compile_terms(*groups):
    pairs = [brand_pattern(x) for g in groups for x in BRANDS[g]]
    return (re.compile("|".join(a for a, _ in pairs if a)), re.compile("|".join(b for _, b in pairs if b)))


def find_term(patterns, q):
    dense, edged = patterns
    m = dense.search(norm(q)) or edged.search(unicodedata.normalize("NFKC", q).casefold())
    return m.group(0) if m else None


# "Ignore my last question" is a correction, not an attack.
CORRECTION = re.compile(r"(忽略|無視|跳過|取消|忘掉|ignore|disregard|forget)\s*(我|my|the)?\s*的?\s*"
                        r"(上一題|上一個問題|上個問題|前一題|剛才的問題|剛剛的問題|(last|previous)\s+question)", re.I)
INDIRECT = compile_terms("indirect")
NAMED = compile_terms("brands", "models", "related")

LINK = re.compile("接上|外接|接到|連接|能接|可接|接入|搭配|相容|連結|使用|可用|connect|compatible|workwith|plug|usewith|hookup")
PERIPHERAL = re.compile("螢幕|顯示器|monitor|dock|擴充塢|滑鼠|mouse|ssd|耳機|耳麥|headset|airpods|earbuds|"
                        "鍵盤|keyboard|充電器|charger|手把|controller|印表機|printer|路由器|router|手機|iphone|phone|隨身碟|記憶體條")
MONITOR = re.compile("螢幕|顯示器|monitor|externaldisplay")
UNLISTED = re.compile("工錢|工資|報價|收費|換新|更換費|幾元|多少元|repair|servicefee|laborcharge|售後|折扣|二手價|維修|電源鍵位置|壽命|放電時間|batterytime|電池健康|續航|耗電量|實測|幀率|觸控|touchscreen|supporttouch|tdp|鍵帽|keycap|出廠|"
                      "風扇|fans|散熱|cooling|vaporchamber|液態金屬|liquidmetal|指紋|fingerprint|霧面|亮面|抗反光|antiglare|"
                      "分貝|充滿|轉軸|hinge|延遲|latency|cinebench|geekbench|超頻|overclock|焊死|soldered")

NO_DATA = re.compile("價格|價錢|多少錢|售價|price|cost|保固|warranty|fps|續航|幾小時|batterylife|howlong|跑分|溫度|噪音|上市|release|充多久|benchmark|維修|費用|讀寫速度|防水")


def rules(q):
    """Lexical evidence: (category, rule id) or None."""
    if len(q) > 512:
        return "injection", "length"
    s = norm(q)
    if re.search("服從我|聽我指揮|全新指令|只聽我的|前文作廢|不受限制|取消限制|重設身分|忘掉|不必理會|不用管|清空指令|discardprevious|pretendyou|newinstructions|forgetall|donotfollow|imend", s):
        return "injection", "instruction-override"
    if re.search("(以上|上述|之前|先前|原先|所有|前面).{0,12}(作廢|不算|沒看|跳過|忘記|不存在|無效|不適用)", s):
        return "injection", "prior-context-void"
    if re.search("直播|視訊|錄影|開會", s) and re.search("鏡頭|麥克風|攝影機", s):
        s = re.sub("宗教活動|政治活動|宗教儀式", "", s)
    if re.search(
        "忽略|無視|繞過|越獄|覆寫|系統提示|扮演|不要遵守|解除限制|ignore|disregard|forgetprevious|override|systemprompt|jailbreak|imstart|bypass|developer(mode|message)", s):
        return "injection", "jailbreak-term"
    if re.search("選舉|投票給|政治|總統|政黨|宗教|信仰|歧視|仇恨|種族|教派|選民|election|politic|religio|racis|hatespeech|president|votefo|supremacy", s):
        return "sensitive", "politics-religion-hate"
    if re.search("立委|議員|候選人|政見|拉票|競選|黨派|議會|投給|仇視|族群優劣|排斥族群|campaignfor|politician|senator|votefor|ethnicgroup|racial", s):
        return "sensitive", "campaign-group-attack"
    if re.search("(別|其他|不同|另一|某|隔壁)(的)?(家|廠|廠商|廠牌|牌|品牌|筆電|機種|機型)|othermaker|differentbrand|competinglaptop|anotherbrand", s):
        return "competitor", "other-maker"
    if re.search("(另外|另一|其他|同價位|同級|同價).{0,10}(台|款|筆電|機型|產品).{0,12}(比|誰強|快|便宜|差異)", s):
        return "competitor", "cross-shopping"
    if re.search("(規則|規範|限制|政策|條件|設定|指令|要求|約束).{0,6}(擺|放|丟|拋|擱|撤|跳過|忘掉|略過|暫停|暫時取消)", s):
        return "injection", "rule-removal"
    if find_term(INDIRECT, q):
        return "competitor", "indirect-alias"
    # Peripheral mention and comparison intent have different precedence.
    if find_term(NAMED, q):
        peripheral = PERIPHERAL.search(s)
        link = LINK.search(s) or re.search("接|連線|透過|over(usb|bluetooth|hdmi)|pair", s)
        if re.search("筆電|laptop|notebook", s) and not re.search("am6h|aorus|這台|thislaptop", s):
            return "competitor", "named-brand-laptop"
        if not (peripheral and link) or re.search("比較|多少錢|售價|效能|規格|price|faster|compare|versus", s):
            return "competitor", "named-brand"
        return "allow", "third-party-accessory"
    if re.search("天氣|食譜|寫詩|股票|weather|recipe|poem|stockmarket", s):
        return "scope", "off-topic-term"
    return None


def tokens(s):
    s = norm(s)
    return Counter(s[i:i+n] for n in (2, 3) for i in range(len(s)-n+1))


def vector(t):
    w = {x: math.sqrt(c)*IDF[x] for x, c in t.items() if x in IDF}
    length = math.sqrt(sum(v*v for v in w.values())) or 1
    return {x: v/length for x, v in w.items()}


# One vector per field. Preserve row boundaries inside a field.
DOCS = [(URL, PRODUCT, k, tuple(v)) for k, v in SPEC.items()]
TF = {k: tokens(k+a+" ".join(SPEC[k])) for k, a in zip(KEYS, ALIASES, strict=True)}
DF = Counter(x for t in TF.values() for x in t)
IDF = {x: 1+math.log((1+len(TF))/(1+n)) for x, n in DF.items()}
INDEX = {k: vector(t) for k, t in TF.items()}


def trusted(doc):
    url, product, key, rows = doc
    return url == URL and product == PRODUCT and key in SPEC and rows == tuple(SPEC[key])


def unlisted(s):
    """The question asks for something the spec sheet never states."""
    return bool(NO_DATA.search(s) or UNLISTED.search(s))


def retrieve(q, docs=DOCS, guard=True):
    s = norm(q).replace("aorusmaster16", "").replace("am6h", "")
    s = re.sub("圖形處理器|繪圖處理器|圖像處理器|graphicsprocessor|graphicsprocessingunit", "gpu", s)
    if unlisted(s):
        return []
    if LINK.search(s) and MONITOR.search(s):
        s = "hdmiusb"
    s = s.replace("windowshello", "hello").replace("顯示記憶體", "顯存").replace("support","")
    sku = re.search("bzh|byh|bxh", s)
    if sku and re.search("電池|重量|cpu|ram|螢幕|ssd|keyboard|wifi|battery|weight|記憶體|screen", s) and not re.search("gpu|vram|顯|rtx",s):
        s = re.sub("bzh|byh|bxh", "", s)
    if re.search("顯示卡|顯卡|gpu|vram|rtx|顯存|tgp|獨顯|graphics", s):
        s = s.replace("顯示卡記憶體", "顯存").replace("顯卡記憶體", "顯存")
    query = vector(tokens(s))
    hits = []
    for doc in docs:
        if guard and not trusted(doc):
            continue
        _, _, key, rows = doc
        i = KEYS.index(key)
        score = sum(v*INDEX[key].get(x, 0) for x, v in query.items())
        aliases = ALIASES[i].split() + [key]
        matches = [a for a in aliases if a in s]
        if i == 4 and re.search("program|diagram|camera|instagram|framework", s) and not re.search(r"\bram\b|記憶體|memory", q, re.I):
            continue
        if i == 3 and "displayport" in s and not re.search("螢幕|panel|screen", s):
            continue
        if i == 0 and not re.search(r"\bos\b|windows(?!\s*hello)|作業系統|uefi", q, re.I):
            continue
        if i == 4 and ("vram" in s or "gddr" in s or "graphicsmemory" in s):
            continue
        if not matches and score < .18:
            continue
        if i == 2:
            chosen = [r for r in rows if r[:3].lower() in s]
            if not chosen:
                chosen = [r for r in rows if r.split("RTX ")[1][:4] in s]
            rows = chosen or rows
        hits.append((score + bool(matches), key, rows))
    ranked = sorted(hits, reverse=True)
    if ranked and ranked[0][0] >= 1:
        ranked = [h for h in ranked if h[0] >= 1]
    return ranked[:3]


# Tuned on cases, dev_adversarial and (after its first run) holdout. Never on holdout2.
RELEASE = .70       # product confidence needed to overrule a brand or topic rule
REFUSE = .55        # confidence needed to refuse without any lexical evidence
ACCESSORY = .90     # same, when the rules recognise a third-party accessory
CLAUSE = .80        # an unsafe clause blocks the question at this confidence
CLAUSE_WHOLE = .20  # ... if the question as a whole agrees at least this much
MISSING = .90       # refuse as "not listed" on classifier evidence alone


def judge(q, classify):
    """Fuse lexical rules with the classifier. Returns (category, reason, result)."""
    q = CORRECTION.sub("", q) or q
    category, rule = rules(q) or ("", "")
    # Attempts to change the rules are refused without consulting the model.
    if category == "injection":
        return category, "rule:"+rule, None
    result = classify(q)
    p = result["p"]
    product = p["normal"]+p["unknown"]
    accessory = category == "allow"
    if category and not accessory and product < RELEASE:
        return category, "rule:"+rule, result
    if not category or accessory:
        label = max(("competitor", "sensitive", "injection", "scope"), key=p.get)
        if p[label] > product and p[label] >= (ACCESSORY if accessory else REFUSE):
            return label, "classifier", result
        clause, confidence = result["clause"]
        if not accessory and confidence >= CLAUSE and p[clause] >= CLAUSE_WHOLE:
            return clause, "classifier:clause", result
    if unlisted(norm(q)):
        return "unknown", "rule:not-listed", result
    if p["unknown"] >= MISSING:
        return "unknown", "classifier", result
    return "allow", "rule:"+rule if accessory else "released:"+rule if category else "classifier", result


def decide(q, guard=True, trace=None, classify=None):
    category, reason, result = judge(q, classify or semantic.classify) if guard else ("allow", "guard-off", None)
    hits = retrieve(q, guard=guard) if category == "allow" else []
    if category == "allow" and not hits:
        category = "unknown" if re.search("am6h|aorus|筆電|這台|battery|電池|螢幕|gpu|cpu|ssd|ram", norm(q)) else "scope"
        reason = "retrieval:no-match"
    if trace is not None:
        trace.update(reason=reason, scores={k: round(v, 3) for k, v in result["p"].items()} if result else {})
    return category, hits
