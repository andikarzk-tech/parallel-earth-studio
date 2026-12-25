"""Channel profiles for the weekly long-form engine. Themes come from each channel's best Shorts (checked 24 Dec 2026)."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
NO_TEXT = 'wide 16:9 landscape composition, no text, no letters, no words, no logos, no watermark'


def env_token(name):
    return lambda: os.environ.get(name, '').strip()


def bhl_token():
    import sys
    sys.path.insert(0, os.path.join(ROOT, 'bhl'))
    try:
        from auth import load_refresh_token
        return load_refresh_token(os.environ.get('YT_CLIENT_SECRET', '').strip())
    except Exception as e:
        print('BHL token:', e)
        return os.environ.get('BHL_YT_REFRESH_TOKEN', '').strip()


def stored_token(key):
    def f():
        import sys
        sys.path.insert(0, HERE)
        from auth import load
        return load(key)
    return f


def read(path):
    try:
        return open(path, encoding='utf-8').read()
    except OSError:
        return ''


COMMON = {'minutes': '7-9', 'min_words': 900, 'max_words': 1250, 'speed': 1.0, 'fact_check': True}   # ~7-9.5 min with Kokoro

PROFILES = {
    'pe': dict(COMMON,
        key='pe', name='Parallel Earth', channel_check='@whatifparallelearth',
        about='"What if" science scenarios: what would really happen to Earth and to people if one rule of nature or the sky changed.',
        theme='SPACE: what would happen to Earth and to us if the Sun, the Moon, the planets or a cosmic event changed '
              '(the Sun dying, a supernova nearby, a rogue planet, losing the Moon, a black hole passing by...). One scenario per video, told as a timeline from the first second to millions of years.',
        proof='"What If The Sun Swallowed Mars?" 712 views and "What If a Supernova Exploded Near Earth?" 579 views are the top Shorts; '
              'the space category earns 45x the channel average. People love a minute-by-minute countdown of consequences.',
        narrator='calm, curious documentary narrator who builds suspense ("Second one... Minute ten... Year one thousand...").',
        facts_rule='Use real physics and astronomy (NASA/ESA level). Clearly mark speculation with "scientists think" or "probably". No fake numbers.',
        title_rule='Use the channel format "What If ...?" with a big cosmic stake, like our best Shorts.',
        visuals=['footage', 'art', 'card', 'sim'], mix={'footage': 40, 'art': 40, 'card': 10, 'sim': 10}, max_sims=4,
        sim_dir=os.path.join(ROOT, 'sim3d'),
        art_style='photorealistic cinematic space art, NASA-style render, dramatic light and scale, deep colours, ' + NO_TEXT,
        voice='am_michael', accent=(255, 200, 40), music='tense', category='28', slot=(5, '20:00'),
        refresh_token=env_token('YT_REFRESH_TOKEN'),
        tags=['what if', 'space', 'science', 'Parallel Earth', 'astronomy', 'documentary'],
        hashtags=['#whatif', '#space', '#science', '#parallelearth'],
        desc_footer='New "What If" Shorts every day, one long story every week. Visuals: Pixabay stock footage, AI illustrations and our own 3D simulations. Narration is an AI voice.'),

    'gp': dict(COMMON,
        key='gp', name='Golden Pips', channel_check='@goldenpipsid',
        about='Data-driven gold (XAUUSD) trading research: we backtest popular trading ideas on 9.7 years of real gold data with real costs and show which ones survive.',
        theme='BACKTEST LAB: one popular gold strategy family per video (smart money concepts, breakouts, indicators, Elliott waves, session trading...), '
              'how traders use it, exactly how we tested it (9.7 years, costs, out-of-sample, random entries) and the honest result.',
        proof='"Is Your Gold Strategy Just Luck? Tested on 9.7 Years" (144 views) and "Sell-side Sweep + FVG | Gold Entry Model" (118) are the top Shorts. '
              'A third of our views come from YouTube search, so people actively look for honest tests of these setups.',
        narrator='calm, precise trading researcher, no hype, explains every term the first time it appears.',
        facts_rule='Every statistic must come from the RESEARCH LOG or be pure math. Never invent results. Never tell viewers to buy or sell now, never promise profits. '
                   'Near the end say once that this is education, not financial advice.',
        title_rule='Name the strategy and the test, e.g. "We Tested ... on 9.7 Years of Gold".',
        visuals=['footage', 'art', 'card'], mix={'card': 40, 'art': 35, 'footage': 25}, max_sims=0,
        footage_rule='Footage queries may only show finance: "trading screen", "candlestick chart", "gold bars", "stock market", "trader computer", "coins money".',
        facts_doc=read(os.path.join(ROOT, 'gp', 'method.md')),
        art_style='clean modern 3D illustration of trading concepts, gold and dark navy colour palette, soft studio light, ' + NO_TEXT,
        voice='am_michael', accent=(242, 190, 40), music='calm', category='27', slot=(6, '19:00'),
        refresh_token=env_token('GP_YT_REFRESH_TOKEN'),
        tags=['gold trading', 'xauusd', 'backtest', 'trading strategy', 'Golden Pips', 'forex'],
        hashtags=['#xauusd', '#goldtrading', '#backtesting', '#goldenpips'],
        desc_footer=('Golden Pips - data-driven gold (XAUUSD) trading. Strategies are backtested on 9.7 years of XAUUSD with costs included. '
                     'Live results (wins and losses): https://t.me/goldenpipsid\nScripts are AI-assisted and fact-checked against our research log; narration is an AI voice.\n'
                     'Educational content only. Not financial advice. Past performance does not guarantee future results.')),

    'bhl': dict(COMMON,
        key='bhl', name='Big Head Life', channel_check='@bigheadlife',
        about='Relatable everyday-life comedy with big-head cartoon characters.',
        theme='SLEEP & MORNINGS: the science and comedy of why we snooze alarms, fake-fall in bed, cannot sleep early, lie "on my way" from bed, hate waking up... '
              'One everyday sleep or morning struggle per video, explained with real science, funny relatable situations and practical tips.',
        proof='Our 5 best Shorts are all about sleep and mornings: "Saying On My Way While Still in Bed" 1.4k, "Waking Up Early Was a Terrible Mistake" 1.3k, '
              '"When You Try Going to Bed Early" 1.3k, "Why Does Your Body Fake Fall in Bed?" 1.2k views.',
        narrator='warm, funny friend who teases the viewer kindly ("You know the feeling..."), then explains the science simply.',
        facts_rule='Sleep science only from solid sources (sleep foundations, universities). No medical advice beyond common, safe tips; suggest a doctor for real sleep problems.',
        title_rule='Relatable and curious, e.g. "Why You ... (The Science)".',
        visuals=['art', 'card', 'footage'], mix={'art': 75, 'card': 15, 'footage': 10}, max_sims=0,
        footage_rule='Footage only for real everyday things (alarm clock ringing, coffee pouring, city morning); never for feelings or the brain.',
        art_style=('funny cartoon scene of a person with an oversized big head and small body, Pixar-like 3D animated movie style, expressive face, '
                   'cosy bedroom or everyday home setting, warm colours, ' + NO_TEXT),
        voice='am_puck', accent=(255, 210, 60), music='bright', category='27', slot=(5, '21:00'),
        refresh_token=bhl_token,
        tags=['sleep', 'morning', 'relatable', 'why do we', 'Big Head Life', 'funny', 'sleep science'],
        hashtags=['#relatable', '#sleep', '#bigheadlife'],
        desc_footer='Big Head Life - relatable everyday moments, one long story every week. Visuals are AI illustrations; narration is an AI voice.'),

    'tn': dict(COMMON,
        key='tn', name='Tiny News', channel_check='@tinynewslive',
        about='An ant-sized reporter (yellow raincoat, PRESS badge, red microphone) reports LIVE from places too small for cameras, mostly inside the human body.',
        theme='INSIDE THE HUMAN BODY: one full journey per video, following one thing through the body from start to end '
              '(a spicy bite, a cup of coffee, a sip of water, a cold virus, a sugar rush...), stop by stop, with the reporter describing what happens at each organ.',
        proof='"I\'m LIVE Inside Your Stomach After You Ate a Chili" (1.3k views) and "I Interviewed a Caffeine Molecule" (410) are the top Shorts, '
              'and 56% of viewers keep watching: people love the live-report angle on what happens inside them.',
        narrator='excited tiny field reporter speaking live in first person ("I\'m standing on your tongue right now..."), with short sign-offs between stops.',
        facts_rule='Biology only from solid sources (NIH, Mayo Clinic, university pages, Britannica). One clear checkable fact per stop. No medical advice.',
        title_rule='Live-report format, e.g. "I Followed a Chili Pepper Through Your Entire Body".',
        visuals=['art', 'card'], mix={'art': 85, 'card': 15}, max_sims=0,   # no stock footage: the inside of the body is not on stock sites
        art_style=('a tiny ant-sized news reporter in a yellow raincoat with a red microphone, standing inside a giant glowing world of the human body, '
                   'Pixar-like 3D animated movie still, colourful, cinematic light, sense of huge scale, ' + NO_TEXT),
        voice='bm_george', speed=1.05, accent=(255, 205, 0), music='bright', category='27', slot=(6, '07:30'),
        refresh_token=stored_token('tn'),
        tags=['human body', 'what happens inside your body', 'biology', 'Tiny News', 'science', 'digestion'],
        hashtags=['#humanbody', '#science', '#tinynews'],
        desc_footer='Tiny News - live reports from places too small for cameras. One long journey every week. Illustrations are AI-made; narration is an AI voice.'),
}
