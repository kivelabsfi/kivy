"""Markets by name: "open korean market" -> the trading page on that market (Section 20).

Moved verbatim out of site/server.py (server split 2, 2026-11-14); server.py imports every name back, so callers
and tests that use them through server.py (S.name, kivy.seam) are unchanged."""
# How it runs: imported by site/server.py inside kivy-site; nothing here runs on its own.
# market_switch is called by widget_reply and intent_ask (server.py).
# Imports: stdlib, settings, the earlier kivy modules and the leaf modules (config, patterns, intentwords) at the top;
# the other reader modules at the END (they call each other in a cycle — see the note there).
import re
from .closest import close_matches
from .config import K, disp
from .intentwords import COIN_NAMES, INTENT_FORMS, QUESTION_RE

market_overview = None     # server.py's (Section 21): set by server.py once it is defined (a module never imports server.py)


# ── Section 20: markets by name, sends, cross-account requests — market_switch, send_reply and xw_parse are all called
#    by widget_reply before the perps and chain readers ──
# ── Changing market by name (2026-10-21: "open korean market" got a vague answer) ──
# THE table of market names (2026-11-26, one table: "long dogecoin $10" was refused while "open dogecoin" worked — orders read only
# tickers and perps.CHART_ALIASES, "open …" read this table, and the two lists disagreed on 76 names). A ticker always works too.
# market_find ("open …") reads every name; an order reads them only in its market slot, the words right after long / short
# (kivy/marketslot.py); ANY_WORD names are also read as a ticker on any word (chart_symbol). Groups ask with choices; names that
# mean two things (AMBIGUOUS, CURRENCY_ONLY) make an order ask which.
MARKET_NAMES = {
    'bitcoin': 'BTC', 'btc': 'BTC', 'xbtc': 'BTC', 'ethereum': 'ETH', 'ether': 'ETH', 'solana': 'SOL', 'sui': 'SUI', 'near protocol': 'NEAR',
    'zcash': 'ZEC', 'monero': 'XMR', 'pump fun': 'PUMP', 'pumpfun': 'PUMP', 'uniswap': 'UNI', 'ripple': 'XRP', 'hyperliquid': 'HYPE',
    'monad': 'MON', 'quant': 'QNT', 'curve': 'CRV', 'curve dao': 'CRV', 'spx6900': 'SPX', 'worldcoin': 'WLD', 'world coin': 'WLD',
    'litecoin': 'LTC', 'basic attention token': 'BAT', 'binance coin': 'BNB', 'bnb chain': 'BNB',
    'korean won': 'USDKRW', 'won': 'USDKRW', 'usd krw': 'USDKRW', 'dollar won': 'USDKRW', 'krw': 'USDKRW',
    'brazilian real': 'USDBRL', 'usd brl': 'USDBRL', 'dollar real': 'USDBRL', 'brl': 'USDBRL',
    'google': 'GOOGL', 'alphabet': 'GOOGL', 'nvidia': 'NVDA', 'tesla': 'TSLA', 'sandisk': 'SNDK', 'sk hynix': 'SKHYNIX', 'hynix': 'SKHYNIX',
    'circle': 'CRCL', 'samsung': 'SAMSUNG', 'samsung electronics': 'SAMSUNG', 'micron': 'MU', 'intel': 'INTC', 'marvell': 'MRVL',
    'iovance': 'IOVA', 'byd': 'BYD', 'eli lilly': 'LLY', 'lilly': 'LLY', 'apple': 'AAPL', 'meta': 'META', 'facebook': 'META',
    'amc entertainment': 'AMC', 'xiaomi': 'XIAOMI', 'bank of china': 'BOC',
    'silver': 'XAG', 'xag': 'XAG', 'gold': 'XAUT', 'xau': 'XAUT', 'tether gold': 'XAUT', 'brent': 'BRENT', 'brent crude': 'BRENT', 'brent oil': 'BRENT',
    'wti': 'WTI', 'wti crude': 'WTI', 'wti oil': 'WTI', 'us oil': 'WTI',
    's&p 500': 'US500', 's&p': 'US500', 'sp500': 'US500', 'sp 500': 'US500', 'sandp 500': 'US500', 'us 500': 'US500',
    'nasdaq': 'US100', 'nasdaq 100': 'US100', 'ndx': 'US100', 'us 100': 'US100', 'us tech 100': 'US100',
    'nifty': 'INDIA50', 'nifty 50': 'INDIA50', 'india 50': 'INDIA50', 'kospi': 'KR200', 'kospi 200': 'KR200', 'korea 200': 'KR200',
    'nikkei': 'JP225', 'nikkei 225': 'JP225', 'japan 225': 'JP225',
    # from a reviewer list (2026-10-21)
    'micron technology': 'MU', 'marvell technology': 'MRVL', 'iovance biotherapeutics': 'IOVA', 'meta platforms': 'META', 'west texas intermediate': 'WTI',
    's&p500': 'US500', 's and p 500': 'US500', 'standard and poors 500': 'US500', 'nasdaq100': 'US100', 'nifty50': 'INDIA50', 'spx 6900': 'SPX',
    'pumpfun ': 'PUMP', 'pump.fun': 'PUMP', 'deepbook': 'DEEP', 'walrus': 'WAL',
    # listed since (2026-11-25): "open dogecoin" was refused while DOGE was live, "open dollar yen" opened the Korean won
    'dogecoin': 'DOGE', 'doge coin': 'DOGE', 'chainlink': 'LINK', 'stellar': 'XLM', 'stellar lumens': 'XLM', 'avalanche': 'AVAX', 'cloudflare': 'NET', 'nebius': 'NBIS', 'nebius group': 'NBIS', 'palantir': 'PLTR',
    'nintendo': 'NINTENDO', 'costco': 'COST', 'sofi': 'SOFI', 'ionq': 'IONQ', 'tsmc': 'TSM', 'taiwan semiconductor': 'TSM', 'cerebras': 'CBRS',
    'yen': 'USDJPY', 'japanese yen': 'USDJPY', 'dollar yen': 'USDJPY', 'usd jpy': 'USDJPY', 'jpy': 'USDJPY',
    # every listed market has a name (2026-11-26), taken from Aftermath's own description of it; 'oil' was perps.CHART_ALIASES' (WTI)
    'oil': 'WTI', 'advanced micro devices': 'AMD', 'anthropic': 'ANT', 'backpack': 'BP', 'collector crypto': 'CARDS', 'usd.ai': 'CHIP', 'usdai': 'CHIP',
    'cypherpunk': 'CYPH', 'cypherpunk technologies': 'CYPH', 'data network': 'DATA', 'roundhill memory etf': 'DRAM', 'memory etf': 'DRAM', 'fluid': 'FLUID',
    'toncoin': 'GRAM', 'ton coin': 'GRAM', 'open network': 'GRAM', 'kinetiq': 'KNTQ', 'lighter': 'LIT', 'orbio': 'ORBIO', 'pearl': 'PRL',
    'shuffle': 'SHFL', 'direxion semiconductor bull': 'SOXL', 'spacex': 'SPCX', 'space x': 'SPCX', 'cerebras systems': 'CBRS', 's and p': 'US500',
    # listed since (2026-12-02), from Aftermath's own description of each: FLNC = Fluence Energy shares, SOXS = Direxion's semiconductor bear 3X ETF
    'fluence': 'FLNC', 'fluence energy': 'FLNC', 'direxion semiconductor bear': 'SOXS',
    # listed since (first seen 2026-12-03), from Aftermath's own description: EUR = the EUR/USD spot rate, US dollars per 1 euro (it rises when the euro
    # strengthens, so a long on EUR gains when the euro rises: no "which way" question, unlike the yen and the won, which trade as USD/JPY, USD/KRW)
    'euro': 'EUR', 'eur usd': 'EUR',
    # listed since (first seen 2026-12-04; Aftermath gives no description, base asset STRKUSD): STRK = Starknet's token
    'starknet': 'STRK', 'stark net': 'STRK',
}
ANY_WORD = ('bitcoin', 'xbtc', 'ethereum', 'solana', 'gold', 'xau', 'silver', 'oil', 'sp500', 's&p', 'nasdaq', 'ndx', 'apple', 'tesla', 'nvidia', 'google')
CHART_ALIASES = {n.replace(' ', '').upper(): MARKET_NAMES[n] for n in ANY_WORD}   # chart_symbol reads these on any word (were perps.CHART_ALIASES)
# Names that mean two things (2026-11-26: an ambiguous market name ASKS which one, it is never traded silently): the markets to
# offer, and what Aftermath's market is. PLAIN: the word an order uses for that market once the user has picked it.
_SPX = (('SPX', 'US500'), "Aftermath's SPX is SPX6900, a memecoin — it doesn't track the S&P 500, which trades here as US500.")
_OIL = (('WTI', 'BRENT'), 'Aftermath lists two oil markets.')
AMBIGUOUS = {'spx': _SPX, 'spx 500': _SPX, 'spx500': _SPX, 'oil': _OIL, 'crude': _OIL, 'crude oil': _OIL,
             'bp': (('BP',), "Aftermath's BP is the token of Backpack, a crypto exchange — not shares of BP plc, which isn't listed here."),
             'chip': (('CHIP',), "Aftermath's CHIP is the token of USD.AI, a lending protocol — not a chip maker's stock.")}
PLAIN = {'SPX': 'spx6900', 'BP': 'backpack', 'CHIP': 'usdai'}
# Other coins whose name starts with a market's name, with no market here: an order on one is refused by its whole name, never
# built on the market its first word names ("long bitcoin cash $10 2x" was a BTC order).
NOT_A_MARKET = {'bitcoin cash', 'bitcoin sv', 'bitcoin gold', 'ethereum classic', 'ethereum pow', 'gold miners', 'silver miners'}
# A currency on its own: the market is the dollar against it, so a long on USDJPY gains when the yen FALLS — which way is asked.
CURRENCY_ONLY = {'yen': 'yen', 'japanese yen': 'yen', 'jpy': 'yen', 'won': 'won', 'korean won': 'won', 'krw': 'won', 'brazilian real': 'real', 'brl': 'real'}
_COINWORDS = set(COIN_NAMES) | {a.lower() for a in (K().get('assets') or [])} | {'btc', 'xbtc', 'sui', 'eth', 'sol', 'usdc', 'usd'}
INTENT_FORMS |= {w for k in MARKET_NAMES for w in k.split() if w not in _COINWORDS} | {'krw', 'brl', 'kospi', 'nikkei', 'nifty'}   # market names are never typos (coin words stay coins)
MARKET_WORDS = {w for k in MARKET_NAMES for w in k.split()}   # every word of a market's name: words Kivy knows (intent.other_unknown, 2026-11-27)
MARKET_DESC = {'KR200': 'Korea 200 index (KOSPI 200)', 'JP225': 'Japan 225 index (Nikkei)', 'INDIA50': 'India 50 index (Nifty)', 'US500': 'S&P 500 index',
               'US100': 'Nasdaq 100 index', 'USDKRW': 'US dollar / Korean won', 'USDBRL': 'US dollar / Brazilian real', 'SAMSUNG': 'Samsung Electronics',
               'SKHYNIX': 'SK Hynix', 'XAUT': 'Gold', 'XAG': 'Silver', 'WTI': 'WTI crude oil', 'BRENT': 'Brent crude oil', 'BYD': 'BYD',
               'XIAOMI': 'Xiaomi', 'BOC': 'Bank of China', 'NVDA': 'Nvidia', 'AAPL': 'Apple', 'TSLA': 'Tesla', 'GOOGL': 'Alphabet (Google)',
               'META': 'Meta', 'MU': 'Micron', 'INTC': 'Intel', 'MRVL': 'Marvell', 'SNDK': 'SanDisk', 'LLY': 'Eli Lilly', 'CRCL': 'Circle',
               'BTC': 'Bitcoin', 'ETH': 'Ethereum', 'SOL': 'Solana', 'SUI': 'Sui', 'XRP': 'XRP Ledger', 'BNB': 'BNB Chain', 'HYPE': 'Hyperliquid',
               'PUMP': 'Pump.fun', 'SPX': 'SPX6900 memecoin, not the S&P 500', 'LTC': 'Litecoin', 'XMR': 'Monero', 'ZEC': 'Zcash', 'UNI': 'Uniswap',
               'NEAR': 'NEAR Protocol',
               # the rest of the listed markets (2026-11-26: the order card names its market in words), from Aftermath's descriptions
               'AMC': 'AMC Entertainment', 'AMD': 'Advanced Micro Devices', 'ANT': 'Anthropic, a price index (private company)', 'AVAX': 'Avalanche',
               'BAT': 'Basic Attention Token', 'BP': 'Backpack token, not BP plc', 'CARDS': 'Collector Crypto token', 'CBRS': 'Cerebras Systems',
               'CHIP': 'USD.AI token', 'COST': 'Costco', 'CRV': 'Curve', 'CYPH': 'Cypherpunk Technologies', 'DATA': 'Data Network token',
               'DOGE': 'Dogecoin', 'DRAM': 'Roundhill Memory ETF', 'FLUID': 'Fluid', 'GRAM': 'Toncoin (The Open Network)', 'IONQ': 'IonQ',
               'IOVA': 'Iovance Biotherapeutics', 'KNTQ': 'Kinetiq token', 'LINK': 'Chainlink', 'LIT': 'Lighter token', 'MON': 'Monad', 'NET': 'Cloudflare',
               'NBIS': 'Nebius', 'NINTENDO': 'Nintendo', 'ORBIO': 'Orbio token', 'PLTR': 'Palantir', 'PRL': 'Pearl', 'QNT': 'Quant', 'SHFL': 'Shuffle token', 'SOFI': 'SoFi',
               'SOXL': 'Semiconductor Bull 3X ETF', 'SPCX': 'SpaceX', 'TSM': 'TSMC', 'USDJPY': 'US dollar / Japanese yen', 'WLD': 'World (Worldcoin)',
               'XLM': 'Stellar', 'FLNC': 'Fluence Energy', 'SOXS': 'Semiconductor Bear 3X ETF', 'EUR': 'Euro / US dollar', 'STRK': 'Starknet token'}


def market_words(sym):
    """What a market is, in words, for the order card ("Dogecoin", "SPX6900 memecoin, not the S&P 500"), so a misread market shows
    before signing (2026-11-26); '' when the words would only repeat the ticker (SUI, BYD) or the market has none."""
    w = MARKET_DESC.get(str(sym or '').upper()) or ''
    return '' if w.lower() == str(sym or '').lower() else w
MARKET_GROUPS = [   # (words, what it is, symbols — or a category to take the busiest from)
    (r'(?:us|u\.s\.|american)\s+ind(?:ex|exes|ices)', 'US index', ['US500', 'US100']),
    (r'asia\w*\s+ind(?:ex|exes|ices)', 'Asian index', ['KR200', 'JP225', 'INDIA50']),
    (r'asia\w*(?:\s+stocks?)?', 'Asian', ['KR200', 'JP225', 'INDIA50', 'SAMSUNG', 'SKHYNIX', 'BYD', 'XIAOMI', 'BOC']),
    (r'korea\w*|kr|kospi\s+market', 'Korea', ['KR200', 'SAMSUNG', 'SKHYNIX', 'USDKRW']),
    (r'japan\w*|jp', 'Japan', ['JP225']), (r'india\w*', 'India', ['INDIA50']),
    (r'chin\w*|hong\s*kong', 'China', ['BYD', 'XIAOMI', 'BOC']), (r'brazil\w*', 'Brazil', ['USDBRL']),
    (r'(?:us|u\.s\.|american|wall\s+street)(?:\s+stocks?)?', 'US', ['US500', 'US100', 'NVDA', 'AAPL', 'TSLA', 'GOOGL', 'META']),
    (r'chips?|semi\w*|memory|chip\s*makers?', 'chip makers', ['NVDA', 'SAMSUNG', 'SKHYNIX', 'MU', 'INTC', 'MRVL', 'SNDK']),
    (r'(?:precious\s+)?metals?|gold\s+(?:and|&)\s+silver', 'metals', ['XAUT', 'XAG']),
    (r'oil|crude|energy', 'oil', ['WTI', 'BRENT']), (r'forex|fx|currenc\w*', 'currencies', 'FX'),
    (r'(?:an?\s+)?ind(?:ex|exes|ices)', 'index', ['US500', 'US100', 'INDIA50', 'KR200', 'JP225']),
    (r'spot', 'spot', 'spot'),
    (r'commodit\w*', 'commodities', ['XAUT', 'XAG', 'WTI', 'BRENT']),
    (r'meme\s*(?:coins?)?|memecoins?', 'memecoins', ['PUMP', 'SPX']),
    (r'stocks?|equit\w*|shares', 'stocks', 'Stocks'), (r'crypto\w*|coins?|tokens?', 'crypto', 'Crypto'),
]
MARKET_NOT = re.compile(r'\b(?:wallet|lend\w*|chat|position|positions|orders?|history|account|settings?|swap|send|deposit|withdraw|long|short|earn|rewards?|activity|balance)\b', re.I)
MARKET_SWITCH_RE = re.compile(r"^\s*(?:kivy[,\s]+)?(?:(?:can|could)\s+you\s+)?(?:please\s+|pls\s+)?(?:i\s+(?:want|wanna|would\s+like)\s+(?:to\s+)?)?(?:let'?s\s+)?"
                              r"(?:open|show(?:\s+me)?|go\s+to|switch(?:\s+(?:the\s+)?market)?\s+to|change(?:\s+(?:the\s+)?market)?\s+to|change\s+to|move\s+to|take\s+me\s+to|jump\s+to|load|"
                              r"pull\s+up|bring\s+up|view|see|trade|look\s+at)\s+(.+?)\s*[?.!]*\s*$", re.I)
MARKET_FILLER = re.compile(r"\b(?:the|a|an|market|markets|chart|charts|perps?|perpetuals?|futures|page|terminal|please|pls|trading|price|index|stock|shares|share|now|instead|one)\b"
                           r"|[-/](?:usdc|usdt|usd|perp)\b|\b(?:usdc|usdt)\b", re.I)


def market_find(text, strict=False):
    """('one', SYMBOL) / ('group', label, [symbols]) / None, from what the user called the market."""
    raw = str(text or '').strip()
    t = re.sub(r'\s+', ' ', MARKET_FILLER.sub(' ', raw.lower().replace('-perp', ' ').replace('/', ' '))).strip()
    t = re.sub(r'\b(?:spot)\b', '', t).strip()
    if len(raw) > 60:
        return None
    g = re.sub(r'\s+', ' ', re.sub(r'\b(?:the|please|pls|perps?|perpetuals?|trading|page|show|me|all|some)\b|[?.!]', ' ', raw.lower())).strip()
    g = re.sub(r'\s+(?:market|markets|ones?)$', '', g)
    parts = [x for x in re.split(r'\s+or\s+|\s*,\s*', g) if x]
    if len(parts) > 1:                               # "apple or tesla": both, as choices
        found = [market_find(x) for x in parts]
        if all(x and x[0] == 'one' for x in found):
            return ('group', 'two', [x[1] for x in found])
    for words, label, syms in MARKET_GROUPS:
        if re.fullmatch(r'(?:%s)(?:\s+(?:market|markets|stocks?|ones?))?' % words, g, re.I) or re.fullmatch(r'(?:%s)' % words, t, re.I):
            if syms == 'spot':
                return ('spot', [a for a in (K().get('assets') or []) if a.upper() != 'USDC'])
            if isinstance(syms, str):
                rows = sorted([r for r in perp_market_list() if r.get('category') == syms], key=lambda r: -float(r.get('volume') or 0))
                lead = ['BTC', 'ETH', 'SOL', 'SUI'] if syms == 'Crypto' else []
                syms = (lead + [r['symbol'] for r in rows if r['symbol'] not in lead])[:8]
            return ('group', label, syms) if len(syms) > 1 else ('one', syms[0])
    key = re.sub(r'[^a-z0-9& ]', '', t)
    if not key:
        return None
    if key in MARKET_NAMES and not (strict and key in _COINWORDS):
        return ('one', MARKET_NAMES[key])
    if strict:
        return None                                  # a message with no verb: only full names ("kospi") and groups, never tickers or typos
    sym = chart_symbol(key.replace(' ', ''))
    if sym:
        return ('one', sym)
    if key.upper() in [a.upper() for a in (K().get('assets') or []) if a.upper() != 'USDC']:
        return ('one', key.upper())                  # a spot-only coin (DEEP, WAL)
    names = list(MARKET_NAMES) + [m.lower() for m in af_markets()]
    hit = close_matches(key, names, n=1, cutoff=0.8)
    if hit:
        return ('one', MARKET_NAMES.get(hit[0]) or hit[0].upper())
    return None


# A 'which one?' choice card for a group of markets (market_find's 'group' result) with live price and 24h move.
def market_choices(label, syms, address=None):
    rows = {r['symbol']: r for r in perp_market_list()}
    opts = []
    for sm in syms:
        r = rows.get(sm)
        if not r:
            continue
        ch = r.get('change')
        opts.append({'label': '%s — %s' % (sm, MARKET_DESC.get(sm, sm)), 'ask': 'open %s' % sm,
                     'sub': ('$%s' % ('{:,.6g}'.format(float(r['price']))) if r.get('price') else '') +
                            (' · %+.2f%% 24h' % float(ch) if ch is not None else '') + (' · up to %sx' % r['max_lev'] if r.get('max_lev') else '')})
    return {'text': 'Kivy has these %s markets. Which one should I open?' % label, 'widget': {'type': 'choose', 'options': opts}}


# ── No market named (2026-11-19: "show me the market" -> "The Market isn't one of Kivy's markets"; "take me back to the market" opened a
#    withdraw card): words that only say "market / page / list", behind a verb that opens something. The bare word "market" stays the
#    perps list (the app's own buttons send it). ──
_OPEN = re.compile(r"^\s*(?:(?:hey|hi|ok|okay|so|now|please|pls|kivy)[\s,]+)*(?:(?:can|could|would|will|may)\s+(?:you|u|i(?!\s+trade)|we(?!\s+trade))\s+(?:please\s+|pls\s+)?|i(?:'d|\s+would)\s+like\s+to\s+|"
                   r"i\s+(?:want|wanna|need)\s+(?:to\s+)?|let'?s\s+|let\s+me\s+|please\s+)*"
                   r"(?:open|show(?:\s+me)?|see|view|load|list|check|look\s+at|pull\s+up|bring\s+up|give\s+me|go\s+(?:back\s+)?to|(?:take|bring)\s+me\s+(?:back\s+)?to|jump\s+to|back\s+to|trade)\s+(.+?)\s*[?.!]*\s*$", re.I)
_FILL = set("the a an this that my your our same other another next previous current any some all live whole kivy kivys kivy's now again back here please pls for me thanks up to me's".split())
_SAYS = {'market': 'one', 'markets': 'list', 'list': 'list', 'page': '', 'pages': '', 'screen': '', 'price': '', 'trading': '',   # '' says nothing on its own
         'perps': 'perps', 'perp': 'perps', 'perpetuals': 'perps', 'futures': 'perps', 'aftermath': 'perps', 'lending': 'lend', 'lend': 'lend', 'spot': 'spot',
         'chart': 'chart', 'charts': 'chart', 'graph': 'chart', 'graphs': 'chart'}
_MKT_TURN = re.compile(r'\b(?:chart|graph|candles?|price|market|perps?|long|short|funding|open|trade|leverage)\b', re.I)   # their last turn was about a market
_IT_RE = re.compile(r"^\s*(?:(?:hey|ok|okay|now|please|pls|kivy)[\s,]+)*(?:(?:can|could)\s+you\s+)?(?:open|show(?:\s+me)?|trade)\s+it(?:\s+(?:please|pls|now))?\s*[?.!]*\s*$", re.I)


def which_market(history=None):
    """No market named: the one last named in the chat, or a list — asked, never guessed."""
    sym = chart_from_history(history)
    opts = [{'label': '%s market' % sym, 'ask': 'open %s' % sym}] if sym else []
    opts += [{'label': l, 'ask': a} for l, a in (('Perps markets', 'perps markets'), ('Lending markets', 'lending markets'), ('Spot markets', 'open spot markets'))]
    return {'text': 'Which market?', 'widget': {'type': 'choose', 'options': opts}}


def no_name(msg, history=None):
    """What an "open …" / "show me …" that names no market should show: a reply, {'_rewrite': a plain request}, or None (a market, or
    something else, is named)."""
    if _IT_RE.match(msg or ''):                      # "open it": a market the USER named in this chat — never a ticker that looks like it (LIT), never Kivy's words
        own = [h for h in history or [] if isinstance(h, dict) and h.get('role') == 'user' and not str(h.get('text') or h.get('content') or '').lstrip().startswith('[')][-1:]
        sym = chart_from_history(own) if own and _MKT_TURN.search(str(own[0].get('text') or own[0].get('content') or '')) else None
        return {'_rewrite': 'open %s' % sym} if sym else which_market() if not history else None
    m = _OPEN.match(msg or '')
    if not m:
        return None
    words = re.findall(r"[a-z0-9&']+", m.group(1).lower())
    of = re.match(r'(?i)^(?:the\s+)?market(?:\s+price)?\s+(?:for|of|on)\s+(.+)$', m.group(1))
    if of and not MARKET_NOT.search(of.group(1)):    # "open the market for sui", "show me the market on navi"
        what = of.group(1).strip().lower()
        if re.fullmatch(r'(?:my\s+|the\s+)?(?:perps?|perpetuals?|futures|aftermath)', what):
            return {'text': 'Aftermath perps markets right now. Tap one for its live chart.', 'widget': {'type': 'perpmarkets', 'rows': perp_market_list()}}
        one = re.sub(r'(?i)\s+(?:please|pls|now|today|right\s+now|rn)$', '', what)
        own = one in MARKET_NAMES or chart_symbol(one.upper()) or one.upper() in [a.upper() for a in (K().get('assets') or [])]   # one market, said whole: never a near miss ("lbtc" is not LTC)
        price = re.match(r'(?i)^(?:the\s+)?market\s+price\b', m.group(1))
        ask = 'lending markets' if re.fullmatch(r'(?:navi|suilend)(?:\s+(?:main|ember|prime|matrixdock))?|ember', one) and not price else 'lending markets for usdc' if one == 'usdc' and not price else \
            ('chart %s' if price else 'open %s') % one if own and one != 'usdc' else None   # a price: the live chart in the chat, as before
        return {'_rewrite': ask} if ask else None    # "the market price of sui and btc", "the market for today", "on a chart": read as before
    rest = [w for w in words if w not in _FILL]
    if not rest or any(w not in _SAYS for w in rest):
        if rest and set(rest) <= {'navi', 'suilend', 'ember', 'market', 'markets', 'page'} and 'market' in ' '.join(rest):
            return {'_rewrite': 'lending markets'}   # "show me the navi market"
        if rest and set(rest) <= {'usdc', 'market', 'markets', 'page'} and 'usdc' in rest and 'market' in ' '.join(rest):
            return {'_rewrite': 'lending markets for usdc'}
        return None
    says = {_SAYS[w] for w in rest} - {''}
    if not says or says == {'list'} and 'markets' not in rest and history:
        return None                                  # "open my page", "show me the live price": no market word; "show me the list" in a chat: the AI knows which
    if 'my' in words and says & {'lend', 'list', 'perps'}:
        return None                                  # "show my lends", "my list": what is theirs, not the markets
    for kind, ask in (('chart', 'show me the chart'), ('lend', 'lending markets'), ('spot', 'open spot markets')):
        if kind in says:
            return {'_rewrite': ask}
    if 'perps' in says or 'list' in says or says == {'one'} and re.match(r'(?i)\s*list\b', msg):
        if says == {'perps'} and not re.search(r'(?i)\btrade\b', msg):
            return {'_rewrite': 'perps'} if re.search(r'(?i)\bfutures\b', msg) else None   # "open perps" / "open futures": the perps account's own page
        return {'text': 'Aftermath perps markets right now. Tap one for its live chart.', 'widget': {'type': 'perpmarkets', 'rows': perp_market_list()}}
    return which_market(history)


COUNT_RE = re.compile(r"^\s*(?:(?:so|and|hey|hi|kivy|ok(?:ay)?)[,\s]+)*(?:(?:can|could)\s+you\s+)?(?:tell\s+me\s+)?(?:how\s+many|(?:what(?:'s|\s+is)\s+)?(?:the\s+)?(?:total\s+)?number\s+of)\s+(?:different\s+|total\s+)?"
                      r"(?P<kind>perps?|perpetuals?|futures|trading|aftermath|lending|crypto|stocks?|index|commodity|currency|forex|fx)?\s*"
                      r"(?P<what>markets?|(?<=crypto\s)|(?<=stocks\s)|(?<=stock\s)|currenc(?:y|ies)|stocks|commodities|indexes|indices)"
                      r"(?:\s+(?:do\s+you\s+(?:have|support|offer|list)|does\s+kivy\s+(?:have|support|offer|list|trade)|are\s+(?:there|listed|available|supported)(?:\s+(?:on|in)\s+kivy)?|"
                      r"can\s+(?:i|you|we)\s+(?:trade|use|open|(?P<lendq>lend\s+(?:on|in|to)))(?:\s+(?:on|in|with)\s+kivy)?|is\s+there|on\s+kivy|exist))?\s*[.!?]*\s*$"
                      r"|^\s*(?:what|which)\s+(?P<kind2>perps?|perpetuals?|futures|trading)?\s*markets?\s+(?:(?:do\s+you|does\s+kivy)\s+(?:support|offer|list|cover)|are\s+(?:supported|listed|offered))(?:\s+(?:on|in)\s+kivy)?\s*[.!?]*\s*$"
                      r"|^\s*(?:but\s+)?you\s+said\s+\d+\s+(?:perps\s+)?markets?(?:[\s,]*(?:is\s+(?:that|this|it)\s+(?:right|correct|true|still\s+(?:right|true))|right|correct|are\s+you\s+sure|(?:but|and)\s+i\s+(?:see|count)\s+\d+))?\s*[.!?]*\s*$", re.I)
_GROUPS = [('Crypto', 'crypto', r'crypto'), ('Stocks', 'stocks', r'stocks?'), ('Indexes', 'indexes', r'index\w*|indices'), ('Commodities', 'commodities', r'commodit\w+'),
           ('FX', 'currency pairs', r'currenc\w+|forex|fx')]


def _lend_count():
    """The lending markets one can lend on now: not the one its protocol paused, not a row that is only there for its rate."""
    return len({r['market'] for r in lend_rates_all() if not r.get('paused') and not r.get('rate_only')})


def market_count(msg):
    """"how many perps markets do you have", "how many stocks can i trade": counted now, never a number from a note. The whole message
    only: "how many markets is my usdc in", "… have negative funding" are other questions. None, a reply, or {'_rewrite', '_say'}."""
    m = COUNT_RE.match(msg or '')
    if not m:
        return None
    word = (m.group('kind') or m.group('kind2') or '').lower()
    if m.group('lendq'):
        word = 'lending'                             # "how many markets can i lend on"
    if word in ('', 'currency') and (m.group('what') or '').lower() not in ('', 'market', 'markets'):
        word = m.group('what').lower()               # "how many stocks can i trade"
    try:
        if word == 'lending':
            n = _lend_count()
            return {'_rewrite': 'lending markets', '_say': 'Kivy lends on %d markets of Suilend and NAVI right now.' % n}
        rows = perp_market_list()
        if not rows:
            raise ValueError('no rows')
    except Exception:
        return {'text': "I can't read the market list right now — try again in a moment."}
    n = {}
    for r in rows:
        n[r.get('category') or 'Other'] = n.get(r.get('category') or 'Other', 0) + 1
    w = {'type': 'perpmarkets', 'rows': rows}
    for cat, many, pat in _GROUPS:
        if word and re.fullmatch(pat, word):
            return {'text': 'Kivy trades %d %s on Aftermath perps right now.' % (n.get(cat, 0), 'crypto markets' if cat == 'Crypto' else many), 'widget': w}
    parts = ['%d %s' % (n.pop(cat), many) for cat, many, _ in _GROUPS if n.get(cat)]
    parts += ['%d other' % sum(n.values())] if n else []
    text = 'Kivy trades %d perps markets on Aftermath right now: %s.' % (len(rows), ' and '.join([', '.join(parts[:-1]), parts[-1]]) if len(parts) > 1 else parts[0])
    if not word:
        try:
            text += ' It lends on %d markets of Suilend and NAVI.' % _lend_count()
        except Exception:
            pass
    return {'text': text, 'widget': w}


def market_switch(msg, address, history=None):
    """"open korean market" / "switch to nvidia" / "change market to gold" / "BTC-PERP": open it, or offer the choices."""
    sp = re.match(r'^\s*(?:buy|sell)\s+([A-Za-z]{2,10})\s+(?:page|market|screen)\s*[?.!]*\s*$', msg, re.I)
    if sp:
        msg = 'open %s spot' % sp.group(1)
    nn = no_name(msg, history)                       # "show me the market": nothing named (also after a typo fix)
    if nn and '_rewrite' not in nn:
        return nn
    m = MARKET_SWITCH_RE.match(msg)
    target = m.group(1) if m else None
    if target and re.fullmatch(r'(?i)(?:it|that|this|them|one|(?:the\s+)?(?:list|next(?:\s+market)?))(?:\s+(?:please|pls|now|again))?', target.strip()):
        return None                                  # a pronoun is never a market's name ("open it", "show me the list" opened LIT, "the next market" NET)
    if not target:
        bare = re.sub(r'[?.!]+$', '', msg.strip())
        if len(bare.split()) > 4 or not re.search(r'[A-Za-z]', bare) or QUESTION_RE.search(msg) or '?' in msg:
            return None
        f = market_find(bare, strict=not re.search(r'\bperps?\b|-perp\b|^[A-Za-z0-9]{2,12}/usdc?$', bare, re.I))   # "btc perp", "BTC-PERP", "BTC/USDC"                        # bare: only names and groups ("kospi", "korean market"), never a bare ticker (other cards ask about those)
        if not f or (f[0] == 'one' and bare.lower() == f[1].lower()):
            return None
        target = bare
    if MARKET_NOT.search(target):
        return None                                  # "open my positions", "open a long": not a market
    f = market_find(target)
    if not f and re.search(r'\d', target):
        return None                                  # "open 10 sui": an amount, not a market name
    if not f:
        if not m or not re.search(r'\b(?:market|stock|coin|token|index|perps?|chart)\b|^[A-Za-z&]{2,12}$', target, re.I):
            return None
        return {'text': '%s isn\'t one of Kivy\'s markets. Kivy trades %d perps markets on Aftermath: crypto, US and Asian stocks, the S&P 500, '
                        'Nasdaq, KOSPI, Nikkei and Nifty indexes, gold, silver, oil and currencies. Pick a group:' % (target.strip().title(), len(perp_market_list())),
                'widget': {'type': 'choose', 'options': [{'label': l, 'ask': 'open %s markets' % w} for l, w in
                                                         (('Crypto', 'crypto'), ('Stocks', 'stocks'), ('Indexes', 'index'), ('Gold, silver & oil', 'commodities'), ('Currencies', 'forex'))]}}
    if f[0] == 'group':
        return market_choices(f[1], f[2], address) if f[1] != 'two' else dict(market_choices('', f[2], address), text='Which one should I open?')
    if f[0] == 'spot':
        return {'text': 'Spot markets swap real coins in your wallet. Which one should I open?',
                'widget': {'type': 'choose', 'options': [{'label': '%s — spot' % disp(c), 'sub': 'buy or sell against USDC', 'ask': 'open %s spot' % c} for c in f[1]]}}
    mv = market_overview(f[1], address)
    if not mv:
        return None
    if m and re.match(r'(?i)\s*(?:\S+\s+){0,6}?trade\b', msg) and mv['perp'] and mv['spot'] and not re.search(r'\b(?:spot|perps?|perpetuals?)\b', msg, re.I):
        return None                                  # "trade btc": perps or spot? the trade card asks
    mv['venue'] = 'spot' if (re.search(r'\bspot\b|\bbuy\b.*\bpage\b', msg, re.I) and mv['spot']) or not mv['perp'] else 'perp'
    return {'text': 'Opening the %s trading page.' % ((mv['spot_name'] + ' spot') if mv['venue'] == 'spot' else (mv['perp'] + ' perps')), 'widget': mv}


# ── Names from the other reader modules (server split 2). The readers call each other in a cycle, so these imports come
#    last: by the time any module reads this one, all of this module's own code is defined. Each name comes from the module
#    that defines it and is held here, in this module's namespace, so the tests' S.name = fake reaches it (kivy.seam). ──
from .perps import af_markets, chart_symbol, perp_market_list  # noqa: E402
from .situations import chart_from_history  # noqa: E402
from .lending import lend_rates_all  # noqa: E402
