#!/usr/bin/env python3
"""Build a landing page for each approved partner at /partners/<slug>.

One template (scripts/partner-pages/template.html.tmpl) and five audience presets
(scripts/partner-pages/audiences.json) cover every partner. Each approved
partner gets one small JSON file in scripts/partner-pages/partners/, and this
script turns it into partners/<slug>.html, then runs build_nav.py so the page
carries the current header and footer.

Partner file (scripts/partner-pages/partners/<slug>.json):
  {
    "slug":         "real-estate-rookie",           # URL: /partners/real-estate-rookie
    "name":         "Real Estate Rookie",           # publisher or show name
    "audience":     "real-estate-first-hire",       # a key in audiences.json
    "audience_word":"Listeners",                    # Listeners, Readers, Members, Clients
    "welcome":      "One or two sentences written for this partner's audience.",
    "fpr":          "partner-referral-id"           # their FirstPromoter ref id
  }
Optional overrides, all falling back to the audience preset:
  headline, decision_heading, decision, tasks (list), link_href, link_text,
  title (<=55 chars), description (140-155 chars).

Files whose name starts with "_" are examples and are never built.
No logo or endorsement field exists on purpose: add one only for a partner
who has approved it.

  python3 scripts/build_partner_pages.py            # build every partner file
  python3 scripts/build_partner_pages.py --check    # validate only, write nothing

Pages are noindex, out of sitemap.xml, the site map, the nav and the footer.
"""
import io, os, re, sys, json, glob, html, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'scripts', 'partner-pages')
OUT = os.path.join(ROOT, 'partners')

# Copy rules that apply to every partner page.
BANNED = [r'free trial', r'\btrial\b', r'\bdiscount', r'\bdemo\b', r'coupon', r'promo code',
          r'24/7', r'\bbest\b', r'\btop\b', r'#1', r'\bleading\b', r'no contract', r'month-to-month',
          r'philippin', r'brazil', r'latin america', r'latam', r'offshore', r'overseas', r'colombia',
          r'mexic', r'argentin', r'south africa', r'endorse', r'recommended by', r'approved by', r';']

def esc(t):
    return html.escape(t, quote=True)

def load(path):
    return json.load(io.open(path, encoding='utf-8'))

def build_one(p, presets, template):
    errs = []
    for k in ('slug', 'name', 'audience', 'welcome'):
        if not p.get(k):
            errs.append('missing "%s"' % k)
    if errs:
        return None, errs
    if p['audience'] not in presets:
        return None, ['unknown audience "%s" (use one of: %s)' % (p['audience'], ', '.join(presets))]
    if not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', p['slug']):
        errs.append('slug must be lowercase words joined by hyphens')
    a = dict(presets[p['audience']]); a.update({k: v for k, v in p.items() if v})
    if len(a['title']) > 55:
        errs.append('title is %d characters (max 55)' % len(a['title']))
    if not 140 <= len(a['description']) <= 155:
        errs.append('description is %d characters (want 140-155)' % len(a['description']))
    if not a['link_href'].startswith('/') or not os.path.exists(os.path.join(ROOT, a['link_href'].strip('/') + '.html')):
        errs.append('link_href %s is not a page on the site' % a['link_href'])
    copy = ' '.join([a['headline'], a['decision_heading'], a['decision'], a['welcome'], a['title'],
                     a['description']] + list(a['tasks']))
    for pat in BANNED:
        m = re.search(pat, copy, re.I)
        if m:
            errs.append('copy contains "%s"' % m.group(0))
    if errs:
        return None, errs

    fpr = p.get('fpr', '').strip()
    fpr_js = ''
    if fpr:
        fpr_js = ('<script>(function(){try{var u=new URL(location.href);if(!u.searchParams.get("fpr")){'
                  'u.searchParams.set("fpr",%s);history.replaceState(null,"",u.toString());}}catch(e){}})();</script>\n'
                  % json.dumps(fpr))
    schema = json.dumps({
        "@context": "https://schema.org", "@type": "WebPage", "name": a['title'],
        "description": a['description'], "url": "https://vra.global/partners/" + p['slug'],
        "publisher": {"@type": "Organization", "@id": "https://vra.global/#organization",
                      "name": "Virtual Realty Assistants", "url": "https://vra.global/"}
    }, indent=2, ensure_ascii=False)
    word = p.get('audience_word') or 'Readers'
    vals = {
        'TITLE': esc(a['title']), 'DESCRIPTION': esc(a['description']), 'SLUG': p['slug'],
        'SCHEMA': schema, 'FPR_DEFAULT': fpr_js,
        'KICKER': esc('Welcome, %s %s' % (p['name'], word)),
        'HEADLINE': esc(a['headline']), 'WELCOME': esc(a['welcome']),
        'DECISION_HEADING': esc(a['decision_heading']), 'DECISION': esc(a['decision']),
        'LINK_HREF': esc(a['link_href']), 'LINK_TEXT': esc(a['link_text']),
        'TASKS': '\n'.join('        <li>%s</li>' % esc(t) for t in a['tasks']),
    }
    out = template
    for k, v in vals.items():
        out = out.replace('{{%s}}' % k, v)
    left = re.findall(r'\{\{[A-Z_]+\}\}', out)
    if left:
        return None, ['template placeholders left unfilled: %s' % ', '.join(sorted(set(left)))]
    return out, []

def main():
    check = '--check' in sys.argv
    presets = load(os.path.join(SRC, 'audiences.json'))
    template = io.open(os.path.join(SRC, 'template.html.tmpl'), encoding='utf-8').read()
    files = sorted(glob.glob(os.path.join(SRC, 'partners', '*.json')))
    if '--example' in sys.argv:
        files = sorted(glob.glob(os.path.join(SRC, 'partners', '_*.json')))
    else:
        files = [f for f in files if not os.path.basename(f).startswith('_')]
    if not files:
        print('No partner files yet. Add one to scripts/partner-pages/partners/.')
        return 0
    failed = 0
    built = []
    for f in files:
        page, errs = build_one(load(f), presets, template)
        name = os.path.basename(f)
        if errs:
            failed += 1
            for e in errs:
                print('%s: %s' % (name, e))
            continue
        if not check:
            os.makedirs(OUT, exist_ok=True)
            slug = load(f)['slug']
            io.open(os.path.join(OUT, slug + '.html'), 'w', encoding='utf-8').write(page)
            built.append('/partners/' + slug)
    if built:
        subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'build_nav.py')], cwd=ROOT, check=True)
        print('Built: ' + ', '.join(built))
    elif check and not failed:
        print('All partner files valid.')
    return 1 if failed else 0

if __name__ == '__main__':
    sys.exit(main())
