"""
Фильтр для каналов Arki. Один и тот же файл в двух ботах: в 5k-50k (arki-5k-forwarder) это
filters.py, в мосте Arki (telegram-bot) — image_filter.py. Правится в обоих сразу.

Текст: полный стоп-лист моста Arki плюс фразы продажи мест, которые нашлись в канале
Crypto_Arki («Slots are open», «Pay only these addresses», «one time fee 49$», адреса
кошельков для оплаты), призывы к подписчикам (лайки, follow, вступить, оплата, личка) и
правила «наперёд» (FUTURE_REGEX: уведомления, ссылки, бонусы и UID биржи, розыгрыши, спонсоры,
пресейлы, казино, донаты). Маскировка не помогает: «t . me», «b1tunix», «jоin» с русской «о»,
«𝐣𝐨𝐢𝐧», невидимые символы — перед проверкой текст приводится к обычному (normalize_text).
Сигнал с рекламным хвостом не теряется: хвост вырезается, сигнал уходит (cut_ad_tail).

Картинки: текст на картинке читает OCR, дальше — классификация:
  карточка позиции / лимитный ордер / скрин баланса  → пропуск
  профиль копитрейдинга, баннер биржи, ссылки, призывы → блок
"""

import html
import re
import unicodedata
from typing import Optional

# ── Текст: стоп-лист моста Arki (без изменений) ──────────────────────────────

ARKI_BLOCKED_PHRASES = [
    "crypto arki", "arkii trades", "arkiitrades",
    "blofin copy trading username", "copy trading username",
    "copy trading", "copy-trading", "copytrade", "copy trade",
    "copy trader", "copy my trades", "you can copy my trades",
    "join copy trading", "1st trade running in copy",
    "blofin", "bybit referral", "okx referral",
    "profit sharing ratio", "strategy cycle",
    "sign up using", "signup & deposit", "sign up & deposit",
    "signup and deposit", "sign up and deposit",
    "how to join", "steps & conditions to follow",
    "steps and conditions to follow",
    "minimum $100", "deposit",
    "trade responsibly", "limited slots",
    # «same entries» / «same exits» поодиночке — обычная речь Zipsy («Entered again with same entries»,
    # 12.10–07.12 такие входы резались); слоган рекламы копитрейдинга целиком — в CALL_REGEX
    "full transparency",
    "paid group",
    "i will add them",
    "add them in my",
    "whoever joined",
    "hope still you believe",
    "1-2 trades per day",
    "interested people can join", "people can join",
    "i will take trades here", "not including 200-2k",
    "i'm using 300$ here", "im using 300$ here",
    "join fast my telegram channel", "join fast telegram channel",
    "join my telegram channel", "join our telegram channel",
    "join telegram channel", "join my telegram group", "join telegram group",
    "telegram channel in bio", "telegram in bio",
    "twitter in bio", "x in bio",
    "share live trades", "live trades no paid/free group",
    "no paid/free group", "never dm first", "dm first",
    "telegram",
    "https://", "http://",
    "bitunix", "binance", "bybit", "okx", "bitget", "kucoin", "mexc",
    "gate.io", "gateio", "htx", "huobi", "bingx", "phemex", "deribit",
    "coinex", "kraken", "coinbase", "bitmex", "bitfinex", "lbank",
    "pionex", "toobit", "weex", "bitrue", "whitebit", "hyperliquid",
    "bitmart", "poloniex", "bitstamp", "upbit", "bithumb",
    "platform", "exchange",
    "referral", "referal", "ref link", "ref code",
    "promo code", "promocode", "bonus code", "use code", "my code",
    "affiliate", "commission", "management fee",
    "profit share", "pnl share", "bonus",
    "vip signal", "vip group", "vip channel", "vip member",
    "premium group", "premium signal", "premium channel",
    "subscription", "subscribe",
    "mentorship", "webinar", "masterclass", "academy", "trading course",
    "lifetime access", "free access", "free signal", "free trial",
    "prop firm", "funded account",
    "dm me", "pm me", "inbox me", "message me", "text me", "contact me",
    "reach out", "link in bio", "check bio", "bio link", "in bio",
    "join now", "join us", "join here", "invite link", "invite you",
    "my channel", "my group", "our channel", "our group",
    "trade with me", "trade with us", "copy me", "follow my trades",
    "sign up", "signup", "register", "registration",
    "create account", "open account", "new account",
    "discord.gg", "whatsapp", "instagram", "youtube", "tiktok",
    "facebook", "snapchat",
    "guaranteed profit", "guaranteed return", "risk free",
    "slots left", "seats left", "spots left",
    "last chance to join", "limited time offer", "hurry up",
    "click here", "swipe up", "tap the link",
    "double your", "10x your",
]

# ── Текст: продажа мест / оплата — найдено в истории Crypto_Arki ─────────────

SALES_PHRASES = [
    "book slot", "book your slot", "book a slot",
    "be fast", "will be added", "everyone will be added",
    "run private", "private group", "private channel",
    "send screenshot", "after payment", "no other way to pay",
    "thanks for the support", "public challenges",
    "pull out", "copy my next",
]
# Просьбы лайков/ретвитов — не реклама, но и не сигнал
NOISE_PHRASES = ["retweet", "max like", "max support", "shared live on twitter",
                 "repost", "share this", "share with your friend", "tag your friend", "tag a friend",
                 "spread the word", "like button", "smash that", "giveaway", "give away"]
# Призывы к подписчикам — «острое», что не должно уйти: лайки и реакции, подписка на X, оплата и
# цены, вступить в группу / VIP, ссылки «ниже» и в закрепе, личка, бесплатная группа, скачать
# приложение биржи. Живая речь трейдера («Are you guys ready?», «How many of you following the
# trades?», «Next trade is coming») — проходит: так и задумано. Проверено прогоном истории канала
# (сентябрь–ноябрь 2026), X и апрельского архива 200-2k — ни один сигнал не задет.
CALL_REGEX = [
    (r"\b\d+\s*likes?\b", "просьба лайков"),
    # «4H chart looks like if $BTC close above…» (Zipsy, 17.10) — это не просьба лайков
    (r"(?<!\blook )(?<!\blooks )(?<!\blooked )(?<!\bseems )(?<!\bseem )(?<!\bfeels )(?<!\bfeel )(?<!\bsounds )"
     r"\blikes?\s+(?:please|pls|plz|for|if|needed|guys)\b", "просьба лайков"),
    (r"\b(?:drop|give|hit|smash|leave|send|need|want)\b(?:\s+\w+){0,2}\s+(?:likes|a\s+like)\b", "просьба лайков"),
    # Zipsy 05–06.12: «Take this likes to 100 till Tommorow», «Do maximum likes so that I can know…»
    # «likes» — только множественное: «Do you like Low cap signals?» (Arki 5k, 30.11) — не просьба лайков
    (r"\b(?:take|make|get|do|push|reach)\b(?:\s+\w+){0,2}\s+likes\b|\blikes?\s+(?:to|till|until)\s+\d+"
     r"|\b(?:max(?:imum)?|min(?:imum)?|more)\s+likes?\b", "просьба лайков"),
    (r"\b(?:drop|leave|give|send)\s+(?:a\s+|some\s+)?(?:reactions?|❤️|♥️|❤|🔥|👍)", "просьба реакций"),
    (r"\breact(?:ions?)?\s+(?:with|please|pls|if|for|below)\b", "просьба реакций"),
    (r"\bcomment\s+(?:below|done|yes|if)\b", "просьба комментариев"),
    # Zipsy 200-800, 07.12: опрос в канале и к нему «Please vote everyone», «57 members 20 votes?» — по всей
    # истории Arki и Zipsy «vote/poll» встречается только в рекламе
    (r"\b(?:vot(?:e|es|ed|ing)|polls?)\b", "просьба голосовать / опрос"),
    (r"\bfollow\s+(?:me|us|my|our|for|on|the\s+page)\b", "призыв подписаться (follow)"),
    (r"\bfollow\b.{0,25}\b(?:twitter|insta\w*|account|page|youtube|tiktok|x\.com)\b", "призыв подписаться (follow)"),
    (r"\bsub(?:s)?\s+to\b", "призыв подписаться"),
    (r"\bjoin\b.{0,30}\b(?:group|channel|community|discord|vip|premium|copy|link|team|squad|server|challenges?)\b",
     "призыв вступить"),
    (r"\bvip\b", "VIP"),
    (r"\bfree\s+(?:group|channel|signals?|trial|access|vip|entry|telegram|tg)\b", "бесплатная группа / доступ"),
    (r"\bdm\s+(?:me|us|for|to|now)\b|\binbox\b", "личка (dm)"),
    # «Details in Pinned comment» (28.11, канал 250-1000) — отсылка к закрепу, где реклама/условия
    (r"\blink\s+(?:below|in\s+(?:comments?|description|pinned|bio))\b|\bcheck\s+(?:the\s+)?pinned\b"
     r"|\bpinned\s+(?:posts?|comments?|messages?|msgs?)\b|\b(?:in|on|at)\s+(?:the\s+|my\s+|our\s+)?pinned\b",
     "ссылка «ниже» / в закрепе"),
    (r"\b(?:my|our|this)\s+link\b|\buse\s+(?:my|our)\b", "своя ссылка / код"),
    (r"(?:\$\s*\d+|\d+\s*\$)\s*(?:/|per|a)\s*(?:month|week|year|mo|lifetime)\b|\b(?:monthly|weekly|yearly)\s+"
     r"(?:plan|access|membership)\b|\bmembership\b|\bdiscount\b|\b\d+\s*%\s*off\b|\bpurchase\b|\bbuy\s+(?:my|our|the)\s+"
     r"(?:course|plan|access|membership|signals?)\b", "цена / оплата"),
    (r"\bmirror\s+(?:my|our)\b|\bauto[\s-]?trad", "копитрейдинг"),
    # слоган рекламы копитрейдинга BloFin (Zipsy, 10.06): «Same entries. Same exits. Full transparency.»
    (r"\bsame\s+entries\W{0,3}(?:(?:and|&)\s*)?same\s+exits\b|\bsame\s+exits\W{0,3}(?:(?:and|&)\s*)?same\s+entries\b",
     "копитрейдинг (same entries, same exits)"),
    # 11.12.2026 наперёд: ссылка «в профиле» («Check my profile for the link», «Link in my profile», «Check my bio»).
    # Голого «profile» нет: «volume profile» — термин анализа графика
    (r"\b(?:my|our)\s+(?:profile|bio)\b|\bprofile\s+link\b|\b(?:check|visit|open|see|tap|click)\s+(?:on\s+)?(?:the\s+)?"
     r"(?:profile|bio)\b|\blinks?\b.{0,20}\b(?:in|on|at)\s+(?:the\s+)?(?:profile|bio|description)\b", "ссылка в профиле"),
    (r"\bdownload\b.{0,20}\bapp\b|\bnon[\s-]?kyc\b|\bno[\s-]?kyc\b", "реклама приложения / биржи"),
    # 15.12.2026 Zipsy (200-800, конец челленджа): «Give some reviews on X»; в истории его канала — «Give some review
    # on X», «share your pnl & review on X», «Share reviews feedback on X», «show some love on X», «keep supporting
    # on X». Голого «on X» нет: «I think some error in X», «Late on X» — обычная речь
    (r"\b(?:give|drop|leave|write|post|share|send|need|want|put|do)\b(?:\s+\w+){0,2}\s+(?:reviews?|feedbacks?|testimonials?"
     r"|vouch(?:es)?)\b|\b(?:reviews?|feedbacks?|vouch(?:es)?)\s+(?:on|in|at|under|below|please|pls|plz)\b"
     r"|\bvouch(?:es|ed)?\s+for\s+(?:me|us)\b", "просьба отзывов"),
    (r"\b(?:show|give|send|drop|need)\s+(?:some\s+|your\s+|me\s+|us\s+|more\s+)?(?:love|support)\b|\bkeep\s+support(?:ing)?\b"
     r"|\b(?:support|supporting|love)\s+(?:me\s+|us\s+)?(?:here\s+(?:or\s+|and\s+))?(?:on|in|at)\s+(?:x|twitter|tg|telegram)\b",
     "просьба поддержки"),
]
SALES_REGEX = [
    (r"\bfees?\b", "плата (fee)"),
    (r"\bslots?\b", "продажа мест (slot)"),
    # «Patience paying off» — это про сделку, не про оплату
    (r"\bpay(?:s|ment|ments|ed)?\b|\bpaying\b(?!\s+off)", "оплата (pay)"),
    (r"\bcop(?:y|ies|ied|ying|iers?)\b", "копитрейдинг (copy)"),
    (r"\bscams?\b", "про оплату (scam)"),
    (r"\b(?:bep|trc|erc)-?20\b", "сеть для оплаты"),
    (r"\b0x[0-9a-f]{20,}\b", "адрес кошелька"),
    (r"\bt[1-9a-hj-np-z]{33}\b", "адрес кошелька TRON"),
]
# Наперёд (21.11.2026): такого у Arki ещё не было, но бывает у каналов с сигналами. Каждое правило
# прогнано по истории обоих каналов Arki (июль–ноябрь 2026), его X и апрельскому архиву 200-2k —
# ни один сигнал не задет.
FUTURE_REGEX = [
    (r"\b(?:turn|switch|keep|put)\s+(?:on\s+)?(?:the\s+|your\s+|ur\s+|post\s+)*notifications?\b"
     r"|\bnotifications?\s+on\b|\bbell\s+icon\b", "призыв включить уведомления"),
    (r"\b(?:share|sharing|send|check|click|use|via|through|thru|open)\s+(?:the\s+|my\s+|our\s+|this\s+)?link\b"
     r"|\blinks?\s+(?:is\s+)?(?:above|below|here|in\s+(?:the\s+)?(?:comments?|pinned|channel))\b", "ссылка"),
    (r"\b(?:new|welcome)\s+(?:user\s+)?(?:rewards?|bonus|gifts?)\b|\buser\s+rewards?\b|\bclaim\s+(?:your|the|free|now|rewards?)\b"
     r"|\bfree\s+usdt\b|\d[\d,.]*\+?\s*usdt\s+(?:rewards?|bonus|vouchers?|gifts?)\b", "бонусы биржи"),
    (r"\bvouchers?\b|\bcoupons?\b|\bcash\s*back\b|\brebates?\b|\bfee\s+discount\b|\bkyc\b", "бонусы / KYC биржи"),
    (r"\buid\b", "UID (рефералка биржи)"),
    (r"\bcontests?\b|\braffles?\b|\bprize\s*pool\b|\bprizes?\b|\blucky\s+draw\b|\b(?:claim|free)\s+airdrops?\b",
     "розыгрыш / конкурс"),
    (r"\bsponsor(?:ed|ship|s)?\b|\bpartner(?:ed|ship)?\s+(?:with|program)\b|\bcollab(?:oration)?\b|#ad\b"
     r"|\bpaid\s+promo|\badvertis", "реклама / партнёрство"),
    (r"\bpre[\s-]?sale\b|\bwhitelist\b|\bwl\s+spots?\b|\blaunchpad\b|\bstealth\s+launch\b|\bfair\s+launch\b",
     "пресейл / вайтлист"),
    (r"\bcasino\b|\bbetting\b|\brollbit\b|\bbc\.game\b", "казино / ставки"),
    (r"\b(?:my|our|free|vip|private|paid)\s+(?:tg|discord|whatsapp)\b|\btg\s+(?:group|channel|link)\b"
     r"|\b(?:my|our)\s+(?:twitter|x\s+(?:account|handle|page|profile))\b", "своя группа / соцсеть"),
    (r"\binvit(?:e|ation)\s+(?:code|link|friends?)\b", "инвайт"),
    # 11.12.2026: ссылка / «вступай» со стрелкой («Link 👇», «Join 👉», «👉 Join») — сама ссылка бывает отдельным постом
    (r"\b(?:links?|join)\b\s*[:\-–!]*\s*(?:👇|⬇|👉|➡|🔽|🔗)|(?:👇|⬇|👉|➡|🔽|🔗)️?\s*(?:links?|join)\b",
     "ссылка / призыв со стрелкой"),
    (r"\b(?:drop|comment|send|share|post)\s+(?:your|ur)\s+(?:uid|wallets?|address|id|emails?|numbers?|usernames?|details)\b",
     "просьба данных"),
    (r"\bdonat(?:e|ion|ions)\b|\bbuy\s+me\s+a\s+coffee\b|\btip\s+(?:me|jar)\b", "донаты"),
    (r"\b(?:trading|signal|signals|copy|auto)\s+bots?\b", "бот-копитрейдинг"),
]
# Речь о самой группе / канале и набор в следующий челлендж (27.11.2026 прошли: «In less than 12 hours
# this group will be closed», «The current Running group will be closed soon», «How many of you wants
# to join another challenge?», «Should I start onboard people for next Challenges?», «❤️ Over 100
# Reactions») — подписчикам наших каналов это не нужно ни в каком виде.
META_REGEX = [
    # 15.12.2026: «Whoever was in my 200-2000 group» — между «my» и «group» бывает размер челленджа («200-2000»,
    # «100$ to 1k», «4x»)
    (r"\b(?:this|the|our|my|current|running|paid|free|private|new|next|old|main|whole)\s+"
     r"(?:\d+(?:[.,]\d+)?\s*k?\s*\$?\s*(?:[-–—]+\s*>?|→|to)\s*\$?\s*\d+(?:[.,]\d+)?\s*k?\s*\$?\s+|\d+\s*x\s+)?"
     r"(?:running\s+|paid\s+|private\s+|free\s+|vip\s+)?(?:groups?|channels?|community|communities|chats?|servers?)\b",
     "речь о группе / канале"),
    (r"\bwho(?:ever)?\s+(?:all\s+)?(?:was|were|is|are)\s+(?:in|part\s+of)\s+(?:my|our|the|this)\b", "речь о группе / канале"),
    (r"\b(?:groups?|channels?|community)\s+(?:will|is|was|has|gets?|getting|closing|closed|ends?)\b",
     "речь о группе / канале"),
    (r"\b(?:next|another|new|upcoming|future)\s+(?:\d+\s*x\s+|\d+\s*\$?\s*-\s*\d+\s*\$?\s+)?challenges?\b",
     "набор в следующий челлендж"),
    (r"\bonboard", "набор людей"),
    (r"\b(?:who|whoever|anyone|anybody|everyone|those|people|how\s+many\s+of\s+you)\b.{0,25}\b(?:wants?|wanna|interested"
     r"|ready)\s+(?:to\s+)?join", "набор людей"),
    # «Still you all can join» (Zipsy) — вступить в группу. «You can join this trade», «can join at CMP», «waiting for
    # BTC to join the rally» — про сделку и рынок, не режем
    (r"\b(?:can|could|may|should|wanna|want\s+to|wants\s+to)\s+join\b(?!\s+(?:(?:in\s+)?(?:this|the|that|my|our)\s+)?"
     r"(?:trades?|longs?|shorts?|positions?|entry|entries|rally|move|pump|dump|run|party|trend|now\s+at|at|@|\$))"
     r"|\bjoin\s+(?:fast|today|asap|soon|before)\b", "набор людей"),
    (r"\breactions?\b|\b\d+\s*\+?\s*(?:hearts?|comments?|retweets?|rts?)\b", "просьба реакций"),
    # Zipsy 05–06.12: «I am deleting this challenge last 24hrs to join 200 - 800$ challenge for free»,
    # «I will add you without fee», «Just completed paid challenge», «…for getting paid members»
    (r"\b(?:delet\w*|remov\w*|clos(?:e|ing)|end(?:ing)?|stop(?:ping)?)\s+(?:this|the|our|my|current)\s+"
     r"(?:challenge|group|channel)\b", "речь о группе / челлендже"),
    # «Deleting group after this trade», «group deleted» — удаление и без «this/the» (06.12, «предвидеть»)
    (r"\b(?:delet\w*|remov\w*)\s+(?:\w+\s+)?(?:groups?|channels?|challenges?|community)\b"
     r"|\b(?:groups?|channels?|challenges?|community)\s+(?:\w+\s+)?(?:deleted|removed)\b", "удаление группы / канала"),
    (r"\bfor\s+free\b|\bwithout\s+(?:any\s+)?fees?\b|\bfree\s+of\s+(?:cost|charge)\b", "бесплатно (набор людей)"),
    (r"\bpaid\s+(?:challenges?|members?|subscribers?|users?|version|plans?|access)\b", "платный челлендж / участники"),
    # «57 members 20 votes?» (Zipsy 07.12), «60+ members paid…», «11k followers completed» — речь об участниках
    # группы; в истории Arki и Zipsy слово встречается только в таких постах
    (r"\b(?:members?|subscribers?|followers?)\b", "речь об участниках / подписчиках"),
]
# Ещё на шаг вперёд (27.11.2026, по просьбе пользователя «предвидеть»): чем обычно торгуют каналы с
# сигналами, когда челлендж кончается, — обучение, управление чужими деньгами, оплата по-индийски (UPI),
# стримы, «доказательства» и отзывы, раздачи токенов, пампы, прощания, «последнее предложение».
# Каждое правило — фразой, а не голым словом: «of course», «only 5$ loss», «Apologies, wrong entry»,
# «BTC taking a break», «this setup offers good RR», «next 100x gem», «proof of my trade» — обычная речь
# трейдера, такие посты не режутся (проверено отдельным списком, см. HISTORY 27.11).
AHEAD_REGEX = [
    (r"(?<!of )\b(?:(?:trading|crypto|my|our|paid|full|online)\s+courses?|coaching|mentorship|tutorials?|e-?books?"
     r"|pdf\s+guide|trading\s+class\w*|teach\s+you|learn\s+(?:to\s+)?trad\w*|1\s*:\s*1\s+(?:session|call)s?"
     r"|one[\s-]on[\s-]one\s+(?:session|call|coaching|mentorship)s?)\b", "обучение / курсы"),
    (r"\b(?:fund|funds|account|portfolio|capital)\s+(?:management|manager|handling)\b|\bmanag\w*\s+(?:your|ur|client)\s+"
     r"(?:funds?|capital|money|accounts?)\b|\bsend\s+(?:me\s+)?your\s+(?:funds?|money|capital)\b|\binvestment\s+plans?\b"
     r"|\bpassive\s+income\b|\b\d+\s*%\s*(?:daily|weekly|monthly)\s+(?:returns?|profits?|roi|income)\b",
     "управление чужими деньгами"),
    (r"\b(?:upi|paytm|phonepe|gpay|google\s+pay|paypal|bank\s+transfer|ifsc|account\s+number|invoice)\b", "оплата"),
    (r"\b(?:last|special|limited|exclusive|today'?s|discount|festive|launch|joining)\s+offers?\b|\boffers?\s+(?:ends?|valid|price)\b"
     r"|\bearly\s+bird\b|\b(?:for|at)\s+(?:just|only)\s+\d+\s*\$|\bprice\s+will\s+increase\b", "предложение / цена"),
    (r"\blive\s*stream\w*|\bgoing\s+live\b|\b(?:x|twitter)\s+spaces?\b|\bama\b|\bpodcast\b|\b(?:new|my|latest)\s+(?:video|reel|stream)\b"
     r"|\bwatch\s+(?:my|the\s+full|full)\s+(?:video|stream)\b", "стрим / видео"),
    (r"\b(?:hit\s+me\s+up|ping\s+me|dms?\s+(?:are\s+)?open|inbox\s+open|contact\s+(?:on|at|via)|message\s+(?:on|at)\s+"
     r"(?:tg|telegram|whatsapp|insta\w*))\b", "личка"),
    # 15.12.2026 наперёд: «Write me on X», «Reach me», «Add me», «Send me a message», «Message on X for details»
    (r"\b(?:write|reach|add)\s+(?:to\s+)?(?:me|us)\b|\bsend\s+(?:me|us)\s+(?:a\s+|your\s+)?(?:dms?|messages?|msgs?|texts?"
     r"|screenshots?|ss|proofs?)\b|\b(?:dm|message|msg|text|write|ping|contact|reach)\s+(?:me\s+|us\s+)?(?:on|in|at|via)\s+"
     r"(?:x|twitter|tg|telegram|insta\w*|ig|discord|whatsapp)\b", "личка"),
    (r"\btestimonials?\b|\b(?:payment|members?|students?|clients?)\s+proofs?\b|\bproofs?\s+of\s+(?:payment|members?|students?"
     r"|clients?|profits?\s+of)\b|\b\d+\s*%\s*(?:win\s*rate|accuracy|success\s+rate)\b"
     r"|\b(?:members?|students?|clients?)\s*'?s?\s+(?:profits?|pnl|results?|gains?)\b", "реклама результатов"),
    (r"\bconnect\s+(?:your\s+)?wallets?\b|\bfree\s+(?:tokens?|coins?|money|crypto)\b|\bmint\s+(?:now|is\s+live|live)\b"
     r"|\bpump\s+(?:group|signals?|channel)\b", "раздача / памп"),
    (r"\b(?:good\s*bye|farewell|good\s+life\s+ahead|signing\s+off|(?:i\s*'?\s*a?m|i\s+will\s+be|we\s+are)\s+taking\s+a\s+break"
     r"|i\s*'?\s*a?m\s+on\s+(?:a\s+)?(?:vacation|holiday)|last\s+(?:message|post)\s+(?:here|in\s+this))\b", "прощание"),
    (r"\btag\s+\d+\s+friends?\b|\b(?:auto[\s-]?follow|smart\s+copy|lead\s+trader|portfolio\s+link)\b", "призыв"),
    # адрес кошелька или контракта Solana (base58, 32–44 знака, цифры и буквы вперемешку)
    (r"\b(?=[a-z0-9]{32,44}\b)(?=[a-z0-9]*\d)(?=[a-z0-9]*[a-z])[a-z0-9]{32,44}\b", "адрес кошелька / контракта"),
]
# Реклама по-русски (11.12.2026, наперёд). Трейдеры пишут по-английски: в истории Arki и Zipsy русского нет,
# кроме шапки «🚀 Новый твит от …» старого зеркала X. Поэтому русские слова про рекламу, ссылки, оплату,
# группы и соцсети режем широко. Проверяется отдельный текст с русскими буквами (normalize_text переводит
# русские «а», «о», «р»… в латиницу), латинские двойники внутри русских слов («pеклама») — обратно в русские.
RU_REGEX = [
    (r"партнер|рефер|рефк|реф\.?\s*ссылк|промо-?код|бонус|кэшб[эе]к|кешб[эе]к|розыгр|разыгр|конкурс|приз[аыо]|эйрдроп"
     r"|аирдроп|халяв|бесплатн|скидк|реклам|спонсор", "реклама / бонусы"),
    (r"подпис|подпиш|вступ|присоедин|переход(?:и|ите)\b|ссылк|регистр|регай|зарегай|личк|\bв\s+лс\b|личные\s+сообщ|директ"
     r"|пиш(?:и|ите)\s+мне|лайк|реакци|репост|ретвит|поделит|поделис|колокольчик|уведомлен|закреп|профил|описани", "призыв"),
    (r"оплат|платн|заплат|стоимост|кошел[её]к|перевед|переведи|донат|чаевы|приватн|\bвип|випк|мест[ао]?\s+ограничен"
     r"|осталось\s+\d+\s+мест|набор\s+(?:в|открыт|на)", "оплата / платная группа"),
    (r"курс\w*\s+(?:по\s+)?трейд|обучени|наставни|ментор|вебинар|марафон|доверительн|управлени\w*\s+(?:капитал|деньг|средств"
     r"|сч[её]т)|копи-?трейд|копир\w*\s+(?:мо|наш|сделк|трейд|позици)", "обучение / управление / копитрейдинг"),
    (r"бирж|байбит|бинанс|битгет|битюникс|бингикс|кукоин|блофин", "биржа"),
    (r"телеграм|телег[аиу]|\bтг\b|ютуб|инстаграм|\bинст[аеуы]|тикток|ватсап|вотсап|дискорд|твиттер|канал|групп|\bчат"
     r"|сообществ|участник|подписчик", "соцсеть / группа"),
]
_LAT2CYR = str.maketrans("aeopcyxkmtbh", "аеорсухкмтвн")


def _ru_reason(raw_text: str) -> Optional[str]:
    """Реклама по-русски: причина или None. Текст без русских букв — None сразу."""
    text = unicodedata.normalize("NFKC", html.unescape(raw_text or ""))
    text = _ZERO_WIDTH.sub("", text).lower().replace("ё", "е")
    if not re.search(r"[а-я]", text):
        return None
    text = re.sub(r"\w+", lambda m: m.group(0).translate(_LAT2CYR) if re.search(r"[а-я]", m.group(0)) else m.group(0),
                  text)
    # шапка старого зеркала X («🚀 Новый твит от crypto_zipsy») — служебная строка, не реклама
    text = re.sub(r"новый\s+твит\s+от\s+\S+", " ", text)
    text = re.sub(r"\s+", " ", text)
    for pattern, why in RU_REGEX:
        m = re.search(pattern, text)
        if m:
            return f"по-русски: {why} «{m.group(0).strip()}»"
    return None


# биржи, которых нет в стоп-листе Arki (не тикеры: ASTER, APEX, DRIFT сюда не попадают)
MORE_EXCHANGES = ["zoomex", "margex", "primexbt", "btcc", "coinw", "ourbit", "deepcoin", "bydfi",
                  "fameex", "bitvenus", "ascendex", "probit"]

# Маскировка: «t . me», «bitunix[.]com», «𝐣𝐨𝐢𝐧», «ᴊᴏɪɴ», «jоin» с русской «о», невидимые символы
_ZERO_WIDTH = re.compile(r"[​-‏⁠-⁤﻿­͏]")
_LOOKALIKE = str.maketrans("аеорсухкіјѕԁοαερτνικᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘʀꜱᴛᴜᴠᴡʏᴢ",
                           "aeopcyxkijsdoaeptvikabcdefghijklmnoprstuvwyz")
_FAKE_DOT = re.compile(r"\s*(?:\[\s*\.\s*\]|\(\s*\.\s*\)|\{\s*\.\s*\}|\[\s*dot\s*\]|\(\s*dot\s*\))\s*"
                       r"|\s+dot\s+(?=(?:com|io|net|org|gg|xyz|link|ly|ee)\b)"
                       r"|(?<=[a-z0-9])\s+\.\s*(?=(?:com|io|net|org|gg|xyz|link|ly|ee)\b)"
                       r"|(?<=\bt)\s+\.\s*(?=me\b)")
_LEET = str.maketrans("013457@$", "oieastas")


def normalize_text(raw_text: str) -> str:
    """Текст для проверки (не для отправки): без маскировки, строчными, пробелы схлопнуты."""
    text = unicodedata.normalize("NFKC", html.unescape(raw_text or ""))
    # «Join for 🆓» (Zipsy, X 29.11): эмодзи-слова читаем словами
    text = text.replace("🆓", " free ").replace("🆕", " new ")
    text = _ZERO_WIDTH.sub("", text).lower().translate(_LOOKALIKE)
    text = re.sub(r"\bhxxp", "http", _FAKE_DOT.sub(".", text))
    # «j o i n», «t.e.l.e.g.r.a.m», «j-o-i-n» — буквы через пробел, точку или дефис склеиваем
    text = re.sub(r"\b(?:[a-z][ .\-_*]){2,}[a-z]\b", lambda m: re.sub(r"[ .\-_*]", "", m.group(0)), text)
    return re.sub(r"\s+", " ", text).strip()


def _one_typo(a: str, b: str) -> bool:
    """a и b отличаются ровно одной буквой: заменой, лишней или пропущенной."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    s, l = (a, b) if len(a) < len(b) else (b, a)
    return any(l[:i] + l[i + 1:] == s for i in range(len(l)))


REAL_WORDS = {"finance"}           # настоящее слово в одну букву от биржи («binance») — не биржа


def _exchange_in_text(text: str) -> Optional[str]:
    """Биржа, в том числе замаскированная: «b1tun1x», «bl0fin» (цифры вместо букв) и опечатка в
    длинном названии — «bitunlx», «bitunx». Опечатку ищем только в названиях от 7 букв: короткие
    совпадают с обычными словами («probit» — «profit», 14.09 так резался итог сделки)."""
    for name in MORE_EXCHANGES:
        if re.search(rf"\b{re.escape(name)}\b", text):
            return name
    brands = [b for b in IMAGE_BRANDS + MORE_EXCHANGES if len(b) >= 5 and "." not in b]
    for tok in set(re.findall(r"[a-z0-9@$]{5,}", text)):
        if re.search(r"[a-z]", tok) and re.search(r"[0-9@$]", tok):
            tok = tok.translate(_LEET)                 # «b1tun1x» → «bitunix»
        if tok in REAL_WORDS:
            continue
        for brand in brands:
            if tok == brand or (len(brand) >= 7 and _one_typo(tok, brand)):
                return brand
    return None


def text_block_reason(raw_text: str) -> Optional[str]:
    """Причина блокировки поста целиком. None — пост проходит."""
    if not raw_text or len(raw_text.strip()) < 3:
        return None
    text = normalize_text(raw_text)

    for phrase in ARKI_BLOCKED_PHRASES:
        if phrase in text:
            return f"стоп-фраза «{phrase}»"
    for phrase in SALES_PHRASES:
        if phrase in text:
            return f"продажа мест «{phrase}»"
    for phrase in NOISE_PHRASES:
        if phrase in text:
            return f"просьба лайков «{phrase}»"
    for pattern, why in CALL_REGEX:
        m = re.search(pattern, text)
        if m:
            return f"{why} «{m.group(0).strip()}»"
    for pattern, why in SALES_REGEX:
        if re.search(pattern, text):
            return why
    for pattern, why in FUTURE_REGEX + META_REGEX + AHEAD_REGEX:
        m = re.search(pattern, text)
        if m:
            return f"{why} «{m.group(0).strip()}»"
    brand = _exchange_in_text(text)
    if brand:
        return f"биржа «{brand}»"
    ru = _ru_reason(raw_text)
    if ru:
        return ru

    if re.search(r"t\.me/\S+", text):
        return "ссылка t.me"
    if re.search(r"@[a-z_]{4,}", text):
        return "упоминание @username"
    if re.search(
        r"\b[a-z0-9][a-z0-9-]*\.(com|net|org|io|me|co|xyz|app|link|gg|top|vip|pro|site|online|club|finance"
        r"|ly|ee|gl|sh|cc|tv|ai|fi|ru|info|biz|page|store|bio|exchange|trade|cash|money|bet|uk|de|eu|asia"
        r"|cloud|tech|network|global|social|chat)\b",
        text,
    ):
        return "домен без http"
    if re.search(r"[🎉🎊🥳]{2,}", raw_text):
        return "эмодзи-спам"
    if re.search(r"[💰💵💸🤑]{2,}", raw_text):
        return "денежный эмодзи-спам"
    if re.search(r"\baum\b", text) and (
        "usdt" in text or "copy" in text or "strategy" in text or "trading" in text
    ):
        return "AUM + копитрейд"
    if "username" in text and (
        "copy" in text or "trading" in text or "blofin" in text or "arki" in text
    ):
        return "username + копитрейд"
    return None


# ── Текст: сигнал + рекламный хвост → вырезаем хвост ─────────────────────────
# Типичный пост: «Long $btc / 2nd entry 86.3k / Sl 83.5k / you can copy my trades
# now. Signup & Deposit…». Реклама всегда в конце — режем с первой рекламной
# строки до конца, сигнал сверху оставляем. Если в начале поста реклама или
# остаток не похож на сделку — пост блокируется целиком, как раньше.

AD_TAIL_RE = re.compile(
    r"cop(?:y|ies|ied|ying|iers?)\b|sign\s*-?\s*up|trade\s+with\s+me|i\s+trade\s+on|"
    r"all\s+(?:my\s+)?(?:the\s+)?(?:challenge\s+)?trades\s+(?:are|will)|partner\.|"
    r"blofin|bingx|bitunix|referr?al|deposit|steps?\s*(?:&|and)\s*conditions|"
    r"join\s+(?:here|now|us)|use\s+my|https?://|t\.me/|register|bonus",
    re.IGNORECASE,
)
TRADE_RE = re.compile(
    r"\b(?:long|short|entry|entries|dca|sl|stops?|tp|targets?|limit|closed?|"
    r"balance|profit|gained|loss|wallet)\b|\$[a-z]{2,}",
    re.IGNORECASE,
)


def _is_call(line: str) -> bool:
    """Строка — призыв к подписчикам (лайки, follow, оплата… — CALL_REGEX, NOISE_PHRASES, FUTURE_REGEX)."""
    low = normalize_text(line)
    return (any(p in low for p in NOISE_PHRASES)
            or any(re.search(p, low) for p, _ in CALL_REGEX + FUTURE_REGEX + META_REGEX + AHEAD_REGEX)
            or _ru_reason(line) is not None)


def cut_ad_tail(raw_text: str) -> Optional[str]:
    """Сигнал без рекламного хвоста или None, если так спасти пост нельзя."""
    lines = (raw_text or "").splitlines()
    # «Long $btc / Stops 61k / 100 likes please ♥️» — призыв в конце тоже хвост: сигнал уходит
    cut = next((i for i, ln in enumerate(lines) if AD_TAIL_RE.search(ln) or _is_call(ln)), None)
    if not cut:                      # None — хвоста нет; 0 — реклама с первой строки
        return None
    head = "\n".join(lines[:cut]).strip()
    if not head or not TRADE_RE.search(head) or text_block_reason(head):
        return None
    return head


# ── Картинки: классификация по тексту OCR ────────────────────────────────────

# Промо-признаки на картинке. Голого «copy» здесь нет: на скрине баланса
# биржи есть вкладка «Copy Trading» — это интерфейс, а не реклама.
IMAGE_AD_MARKERS = [
    ("follower", "профиль копитрейдинга (followers)"),
    ("aum", "профиль копитрейдинга (AUM)"),
    ("lead trader", "профиль копитрейдинга"),
    ("copiers", "профиль копитрейдинга"),
    ("my trades", "профиль копитрейдинга"),
    ("trading days", "профиль копитрейдинга"),
    ("profit sharing", "профиль копитрейдинга (profit sharing)"),
    ("profit shared", "профиль копитрейдинга (profit shared)"),
    ("win rate", "статистика копитрейдинга (win rate)"),
    ("win ratio", "статистика копитрейдинга (win ratio)"),
    ("winning positions", "статистика копитрейдинга"),
    ("winning trades", "статистика копитрейдинга"),
    ("losing positions", "статистика копитрейдинга"),
    ("maximum drawdown", "статистика копитрейдинга (drawdown)"),
    ("max drawdown", "статистика копитрейдинга (drawdown)"),
    ("copy immediately", "настройки копитрейдинга"),
    ("start to copy", "настройки копитрейдинга"),
    ("copy ratio", "настройки копитрейдинга"),
    ("crypto arki", "подпись Crypto Arki"),
    ("arkiitrades", "подпись ArkiiTrades"),
    ("arkii trades", "подпись ArkiiTrades"),
    ("better liquidity", "рекламный баннер биржи"),
    ("sign up", "призыв зарегистрироваться"),
    ("signup", "призыв зарегистрироваться"),
    ("register", "призыв зарегистрироваться"),
    ("invite", "инвайт / рефералка"),
    ("referral", "рефералка"),
    ("promo", "промокод"),
    ("bonus", "бонус"),
    ("join", "призыв вступить"),
    ("scan", "QR / призыв"),
    ("http", "ссылка"),
    ("www.", "ссылка"),
    ("t.me", "ссылка t.me"),
]
IMAGE_BRANDS = [
    "bitunix", "binance", "bybit", "blofin", "okx", "bitget", "kucoin", "mexc",
    "bingx", "phemex", "weex", "toobit", "lbank", "htx", "gate.io",
]
CARD_KEYWORDS = [
    "entry", "margin", "liq", "markprice", "mark price", "pnl", "roi",
    "qty", "size", "amount", "orderprice", "order price", "filled",
    "totalvalue", "total value", "balance", "equity",
    "futuresvalue", "futures value", "totalassets", "total assets",   # скрин счёта Bitunix «Futures Value (USDT)»
]


# Скрин чужого Telegram-канала/чата. OCR у нас англо-китайский: русский текст он читает
# латиницей-двойником — «Закреплённое» → «3aKpenneHHoe», «подписчиков» → «noAncKoB»,
# «Промо-код» → «MpoMo-koA». Поэтому ищем и так, и так.
TG_UI_RE = [
    (r"pinned\s*message|3akpen|закреп", "скрин Telegram-канала (закреплённое сообщение)"),
    (r"subscribers|(?<![a-z])members(?![a-z])|подписчик|\dno[aд]n\w{0,3}c\w{0,3}ko[bв]",
     "скрин Telegram-канала (подписчики)"),
    (r"forwarded\s*from|переслано\s*из", "пересланное из другого канала"),
    (r"leave\s*a\s*comment|комментари", "скрин Telegram-канала (комментарии)"),
    # 08.12.2026: русский интерфейс и 24-часовое время — по тому, как OCR прочитал HD-макеты телефона
    # («Переслано из» → «epecnaHo W3», «изменено 19:05» → «W3MeHeHo 19:05», «345 участников» → «345y4aCTHMKOB»,
    # «Сообщение» → «Coo6weHne», «Включить звук» → «BKIO4NTb 3ByK», «Вчера в 20:12» → «Buepa B 20:12»)
    (r"epec[nh]aho", "пересланное из другого канала"),
    (r"edited\s?\d{1,2}[:.]\d{2}|3[mм][eе][hн][eе][hн][oо]\s?\d{1,2}[:.]\d{2}", "скрин Telegram (изменённый пост)"),
    (r"kommeht", "скрин Telegram-канала (комментарии)"),
    (r"y[4чu]ac[tт]h|o[aд]n[nиu]?c[4чu][иun]?k", "скрин Telegram-канала (подписчики)"),
    (r"coo6[wщ]e[hн]|write\s?a\s?message|(?<![a-z])broadcast|(?<![a-z])(?:un)?mute(?![a-z])|(?<![a-z])discuss(?![a-z])"
     r"|3byk|[0o]6cy[aд]|bc[tr]yn[uиa]?[tт]b|o[aд]n[nиu]{1,2}ca[tт]b|ha[nmuи]{1,2}ca[tт]b",
     "скрин Telegram (поле сообщения / кнопки канала)"),
    (r"(?:b[uч4]epa|ce[rг]o[aд]h[aя])\s?b\s?\d{1,2}[:.]\d{2}|hea[aд]bho|ne[uч4]atae[tт]|o[tт]be[tт][nhvиu][tт]b",
     "скрин Telegram-чата"),
]
PROMO_RE = [
    (r"(?<![a-z])(?:[nm]pomo|промо)", "промокод"),
    (r"invite\s*code|referral\s*code|ref\s*code", "реферальный код"),
    (r"(?:gmail|yahoo|outlook|hotmail|icloud|proton|yandex)\.(?:com|ru|me)|mail\.ru",
     "почта на картинке (реферальная карточка)"),
]
# Наперёд (21.11.2026): баннеры бирж и акций, конкурсы, призывы. Не взяты, хоть и похожи на
# рекламу: «deposit» (кнопка на скрине баланса), «link» (график LINK/USDT), «vip», «uid» (бывают
# в интерфейсе счёта). Каждый признак прогнан по картинкам обоих каналов с июля — 0 срабатываний
# на обычных карточках, балансах и графиках.
FUTURE_IMAGE_RE = [
    (r"(?<![a-z])(?:vouchers?|coupons?|cash\s?back|rebates?)(?![a-z])", "бонусы биржи"),
    (r"(?<![a-z])giveaway|prize\s?pool|(?<![a-z])prizes?(?![a-z])|lucky\s?draw|(?<![a-z])raffle", "розыгрыш"),
    (r"new\s?users?(?![a-z])|welcome\s?(?:bonus|gift|reward)|claim\s?(?:now|your|rewards?)|(?<![a-z])airdrop"
     r"|(?<![a-z])rewards?(?![a-z])|earn\s?up\s?to|get\s?up\s?to|up\s?to\s?\d[\d,]*\s?usdt", "акция биржи"),
    (r"app\s?store|google\s?play|download\s?(?:the\s?)?app|get\s?it\s?on", "реклама приложения"),
    (r"trading\s?(?:competition|contest|tournament)|leaderboard|limited\s?time|campaign", "конкурс / акция"),
    (r"(?<![a-z])subscribe|(?<![a-z])follow\s?(?:us|me|for)|retweet|comment\s?below|like\s?(?:and|&)\s?share",
     "призыв подписаться"),
    (r"(?<![a-z])kyc(?![a-z])|telegram", "реклама (KYC / Telegram)"),
    # 27.11: оплата по QR/UPI, скрины оплаты, соцсети и мессенджеры, отзывы
    (r"(?<![a-z])(?:upi|paytm|phonepe|gpay)(?![a-z])|google\s?pay|scan\s?(?:to|&)\s?pay|payment\s?(?:successful|done|received)"
     r"|paid\s?to(?![a-z])", "скрин оплаты / реквизиты"),
    (r"youtube|instagram|tiktok|whatsapp|last\s?seen|typing\.\.\.", "скрин соцсети / мессенджера"),
    (r"testimonial|win\s?rate", "реклама результатов"),
    # рекламный макет биржи: на промо-картинках iPhone всегда показывает 9:41, внизу — значки партнёров
    # (баннер BloFin «Where whales are made» в канале — экран BTCUSDT с «Last Price» и QR)
    (r"(?<![\d:.])9:41(?![\d:])|fireblocks|chainalysis|where\s?whales", "рекламный баннер биржи"),
]
# Скрины других соцсетей — каждый признак проверен на 922 обычных картинках истории: 0 срабатываний
SOCIAL_RE = [
    (r"(?<![a-z])(?:reposts?|retweets?|bookmarks?|likes)(?![a-z])|translate\s?post|show\s?(?:more|replies)"
     r"|(?<![a-z])(?:x|twitter)\.com", "скрин X/Twitter"),
    (r"today\s?at\s?\d{1,2}:\d{2}", "скрин Discord"),
    # 08.12.2026: страница поста X и Discord с телефона («Yesterday at 20:12», «Message #200-2k», «25 Online» —
    # настоящий скрин канала Bee прошёл как карточка)
    (r"\d\s?quotes?(?![a-z])|post\s?your\s?reply|replying\s?to|show\s?this\s?thread", "скрин X/Twitter"),
    (r"\d[km]?\s?views(?![a-z])", "скрин соцсети (просмотры)"),
    (r"yesterday\s?at\s?\d{1,2}[:.]\d{2}|message\s?#", "скрин Discord"),
    (r"\d\s?online(?![a-z])", "скрин чата (кто онлайн)"),
]
# 08.12.2026: лента Telegram в 24-часовом формате — отдельная строка «1.2K 19:05» / «382 19:05» (просмотры и время)
# (просмотры и время разделены пробелом или K/M — иначе под шаблон попала бы голая метка «02:37» с оси графика)
TG_FOOTER24_RE = re.compile(r"\s*\d{1,3}(?:[.,]\d{1,2})?(?:\s?[km]\s?|\s)\d{1,2}:\d{2}\s*")
# Лента Telegram: под каждым постом «просмотры время» («382 2:55 PM»), между днями — «September 13».
# 20.11.2026 трейдер выложил скрин своего же поста в канале с карточкой — такие не пересылаем
# вовсе, хватает одной подписи. OCR читает её по-разному: «O1027:03AM» (глаз — как «O»),
# «66 7:05.AM9» (точка вместо пробела).
TG_FOOTER_RE = r"\d{1,6}\s?\d{1,2}[:.]\d{2}[\s.]?(?:am|pm)(?![a-z])"
# время в 12-часовом формате («7:03 AM») — интерфейс Telegram или X; на карточках бирж и
# графиках его нет (проверено на картинках канала и X за сентябрь–ноябрь 2026)
AMPM_RE = r"(?<![\d:])\d{1,2}[:.]\d{2}\s?\.?\s?(?:am|pm)(?![a-z])"
# бренды, которые ищем и «почти точно» — OCR теряет буквы («Bitunx» вместо «Bitunix»)
FUZZY_BRANDS = [b for b in IMAGE_BRANDS if len(b) >= 6 and "." not in b]


def _fuzzy_brand(low: str):
    from difflib import SequenceMatcher
    for tok in set(re.findall(r"[a-z0-9]{5,}", low)):
        for brand in FUZZY_BRANDS:
            # 0.9: «bitunx»→bitunix проходит, «finance»→binance (0.86) — нет
            if tok != brand and SequenceMatcher(None, tok, brand).ratio() >= 0.9:
                return brand
    return None


def qr_text(data: bytes) -> str:
    """Текст QR-кода на картинке ('' — нет). Засчитываем только РАСШИФРОВАННЫЙ QR:
    просто «похоже на QR» срабатывает на квадратиках интерфейса бирж (18 карточек из 935),
    а расшифровка — ни на одной обычной карточке из истории канала."""
    try:
        import cv2
        import numpy as np
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return ""
        txt, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
        return txt or ""
    except Exception:
        return ""


def image_verdict(ocr_lines: list[str], qr: str = "") -> tuple[bool, str]:
    """(пропустить?, пояснение). Причины собираются все сразу — чтобы было видно,
    что картинка не просто «с логотипом биржи», а, например, чужой канал с промокодом."""
    joined = " ".join(ocr_lines)
    # «Crypto_Arki»: подчёркивание для регулярок — часть слова, «arki» отдельным словом не
    # находилось (20.11 так прошёл скрин его канала) — считаем его пробелом
    low = joined.lower().replace("_", " ")
    compact = low.replace(" ", "")
    # причины группируем: «профиль копитрейдинга (followers, AUM, profit sharing)», без повторов
    reasons: dict = {}

    def add(why):
        base, _, detail = why.partition(" (")
        details = reasons.setdefault(base, [])
        detail = detail.rstrip(")")
        if detail and detail not in details:
            details.append(detail)

    for marker, why in IMAGE_AD_MARKERS:
        if " " in marker:
            # фразы: OCR часто склеивает слова — ищем и со склейкой
            found = marker in low or marker.replace(" ", "") in compact
        elif marker[0].isalpha():
            # одно слово — только как отдельное слово: «pairs cancel» не должно давать «scan»,
            # «FuturesBonus» в интерфейсе биржи — не «bonus»
            found = re.search(rf"(?<![a-z]){re.escape(marker)}", low) is not None
        else:
            found = marker in low
        if found:
            add(why)
    # график TradingView («Bitcoin/U.S.Dollar · 4h · Binance») — это анализ, а не реклама биржи
    chart = re.search(r"/\s*(?:u\.?s\.?\s*dollar|tetherus)", low) is not None
    if not chart:
        brand = next((b for b in IMAGE_BRANDS if b in low), None) or _fuzzy_brand(low)
        if brand:
            add(f"бренд биржи «{brand}»")
    # @username — но не почта «…@gmail.com» (её ловит отдельное правило ниже); с 08.12 и с цифрой в начале
    # («@0xZipsy»), но не цена «@64000» / «@120k»
    if re.search(r"@(?:[a-z_]{4,}|\d+[a-z]{2,}[a-z0-9]*)(?![a-z0-9_]*\.[a-z]{2,})", low):
        add("упоминание @username")
    # имя трейдера (скрин его канала, профиль) — такие картинки не пересылаем вовсе
    if re.search(r"\barkii?\b", low):
        add("имя трейдера на картинке")
    for pattern, why in TG_UI_RE + PROMO_RE + SOCIAL_RE + FUTURE_IMAGE_RE:
        if re.search(pattern, low) or re.search(pattern, compact):
            add(why)
    if (re.search(TG_FOOTER_RE, low) or re.search(TG_FOOTER_RE, compact)
            or any(TG_FOOTER24_RE.fullmatch(line.lower()) for line in ocr_lines)):
        add("скрин Telegram-канала (просмотры и время поста)")
    elif re.search(AMPM_RE, low) or re.search(AMPM_RE, compact):
        add("скрин ленты соцсети (время поста)")
    if qr:
        add("QR-код со ссылкой")
    if reasons:
        return False, " · ".join(f"{b} ({', '.join(d)})" if d else b for b, d in reasons.items())

    hits = sum(1 for k in CARD_KEYWORDS if k.replace(" ", "") in compact)
    if re.search(r"[a-z0-9]{2,12}usdt", compact) and hits >= 2:
        return True, "карточка позиции / ордера"
    if hits >= 1 and re.search(r"usdt|usd", compact):
        return True, "скрин баланса / счёта"
    if not joined.strip():
        return True, "картинка без текста"
    return True, "картинка без промо-признаков"


# ── Строгая проверка картинки (была только в мосте Arki; с 27.11 — у обоих ботов) ──
# Дальше уходят только карточки сделок/ордеров, балансы, графики и сигнал, написанный на картинке.
# Остальное (мем, фото, чужой скрин без рекламных слов, картинка без текста) — админу на проверку
# с кнопкой «Всё равно переслать»: вслепую не шлём.

# график: пара TradingView («Bitcoin / TetherUS», «… / U.S. Dollar») или экран сделки на бирже
# («Last Price», «24h High», «Funding Rate») — в истории канала это всегда сетап сделки
CHART_RE = re.compile(r"/\s*(?:u\.?s\.?\s*dollar|tetherus)|24h\s*(?:high|low)|last\s*price|funding\s*rate"
                      # подпись TradingView «BTCUSDT.P · 1h · BINANCE», «ETHUSDT SPOT · 1D · Bybit»
                      r"|[a-z0-9]{2,12}usdt(?:\.p|\s?spot|\s?perp)?\s*[·•|.,\-]?\s*\d{1,3}\s?[mhdw](?![a-z])"
                      # строка свечи TradingView «O2,687.88 H2,743.21 L2,667.04 C2,742.05»
                      r"|(?<![a-z])o\s?[\d,.]{3,}\s*h\s?[\d,.]{3,}\s*l\s?[\d,.]{3,}\s*c\s?[\d,.]{3,}"
                      # водяной знак TradingView, графики Coinglass, карта ликвидаций (Zipsy, 04.12: «Created with
                      # TradingView.com … ·1h-Binance», «BTC Exchange Liquidation Map · Binance OKX Bybit»)
                      r"|created\s*with\s*tradingview|tradingview\.com|coinglass|liquidation\s*(?:heat\s*)?map")
# оси графика без подписей (тепловая карта ликвидаций и т. п.): цены по оси и метки времени
AXIS_PRICE_RE = re.compile(r"(?<![\d.,])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d,])|(?<![\d.,])\d{4,6}(?:\.\d+)?(?![\d,])")
AXIS_TIME_RE = re.compile(r"\d{2}-\d{2}\s?\d{1,2}:\d{2}|(?<!\d)\d{1,2}:\d{2}(?!\d)")
# сигнал, написанный на картинке: направление и уровни («Long BTC / Entry 64k / SL 62k»)
SIGNAL_SIDE_RE = re.compile(r"(?<![a-z])(?:long|short|longed|shorted)(?![a-z])")
SIGNAL_LEVEL_RE = re.compile(r"(?<![a-z])(?:entry|entries|sl|stop|stops|tp|take\s*profit|dca|target)(?![a-z])")


def card_like(low: str) -> bool:
    """Карточка позиции/ордера: пара …USDT и поля сделки."""
    compact = low.replace(" ", "")
    hits = sum(1 for k in CARD_KEYWORDS if k.replace(" ", "") in compact)
    return bool(re.search(r"[a-z0-9]{2,12}usdt", compact)) and hits >= 2


def image_decision(ocr_lines: list[str], qr: str = "", strict: bool = True) -> tuple[str, str]:
    """(решение, пояснение): pass — уходит; block — реклама / чужой скрин; review — не похоже на
    карточку или график: решает админ. strict=False — уходит всё, где нет рекламы (режим «ads»)."""
    ok, why = image_verdict(ocr_lines, qr)
    low = " ".join(ocr_lines).lower()
    if not ok:
        # единственная причина — название биржи, а на картинке карточка сделки или график
        # («Bitget Futures» в шапке карточки, «BTCUSDT.P · 1h · BINANCE» на TradingView) — это сигнал
        if re.fullmatch(r"бренд биржи «[^»]+»", why) and (card_like(low) or CHART_RE.search(low)):
            return "pass", f"карточка / график с названием биржи ({why})"
        return "block", why
    if strict and why not in ("карточка позиции / ордера", "скрин баланса / счёта"):
        if why == "картинка без промо-признаков":
            prices, times = len(AXIS_PRICE_RE.findall(low)), len(AXIS_TIME_RE.findall(low))
            if CHART_RE.search(low) or (prices >= 5 and times >= 1) or prices >= 8:
                return "pass", "график / экран сделки"
            if SIGNAL_SIDE_RE.search(low) and SIGNAL_LEVEL_RE.search(low):
                return "pass", "сигнал на картинке (направление и уровни)"
        return "review", f"не похоже на карточку сделки ({why})"
    return "pass", why
