/* VRA partner and campaign attribution.
   Saves a partner code (?fpr=) and utm_* parameters in a 90-day first-party
   cookie when a visitor lands with them, then:
   - rewrites /consult and calendly.com links so Calendly records the source
     on the booking (Calendly ignores ?fpr=, so a partner code is sent as
     utm_source=partner&utm_campaign=<code>),
   - adds hidden fpr_code and utm fields to every Formspree form,
   - tells FirstPromoter about a referred lead when a form with an email is sent.
   Internal links tagged utm_source=vra-site never overwrite a saved source. */
(function () {
  'use strict';
  var NAME = 'vra_attr', DAYS = 90;
  var KEYS = ['fpr', 'utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term'];

  function readCookie() {
    try {
      var m = document.cookie.match(/(?:^|; )vra_attr=([^;]*)/);
      return m ? JSON.parse(decodeURIComponent(m[1])) : null;
    } catch (e) { return null; }
  }
  function writeCookie(o) {
    try {
      var exp = new Date(Date.now() + DAYS * 864e5).toUTCString();
      document.cookie = NAME + '=' + encodeURIComponent(JSON.stringify(o)) +
        '; expires=' + exp + '; path=/; SameSite=Lax' +
        (location.protocol === 'https:' ? '; Secure' : '');
    } catch (e) {}
  }
  function capture() {
    var q;
    try { q = new URLSearchParams(location.search); } catch (e) { return readCookie(); }
    var src = q.get('utm_source');
    if (!q.get('fpr') && (!src || src === 'vra-site')) return readCookie();
    var o = {};
    for (var i = 0; i < KEYS.length; i++) {
      var v = q.get(KEYS[i]);
      if (v) o[KEYS[i]] = v.slice(0, 100);
    }
    if (o.fpr && !o.utm_source) {
      o.utm_source = 'partner';
      o.utm_medium = o.utm_medium || 'referral';
      o.utm_campaign = o.fpr;
    }
    writeCookie(o);
    return o;
  }
  var attr = capture();

  function decorateLinks() {
    if (!attr || !attr.utm_source) return;
    var links = document.querySelectorAll('a[href]');
    for (var i = 0; i < links.length; i++) {
      var a = links[i], h = a.getAttribute('href');
      if (!/^\/consult(\b|\?|$)|calendly\.com/.test(h)) continue;
      try {
        var u = new URL(h, location.origin);
        ['utm_source', 'utm_medium', 'utm_campaign', 'utm_term'].forEach(function (k) {
          if (attr[k]) u.searchParams.set(k, attr[k]); else u.searchParams.delete(k);
        });
        if (attr.utm_content && !u.searchParams.get('utm_content')) u.searchParams.set('utm_content', attr.utm_content);
        a.setAttribute('href', u.origin === location.origin ? u.pathname + u.search + u.hash : u.toString());
      } catch (e) {}
    }
  }
  function setHidden(form, name, value) {
    if (!value) return;
    var input = form.querySelector('input[name="' + name + '"]');
    if (!input) {
      input = document.createElement('input');
      input.type = 'hidden';
      input.name = name;
      form.appendChild(input);
    }
    input.value = value;
  }
  function stampForms() {
    if (!attr) return;
    var forms = document.querySelectorAll('form[action*="formspree.io"]');
    for (var i = 0; i < forms.length; i++) {
      setHidden(forms[i], 'fpr_code', attr.fpr);
      setHidden(forms[i], 'utm_source', attr.utm_source);
      setHidden(forms[i], 'utm_medium', attr.utm_medium);
      setHidden(forms[i], 'utm_campaign', attr.utm_campaign);
    }
  }
  /* Capture phase, so it runs before each page's own submit handler. */
  document.addEventListener('submit', function (e) {
    var f = e.target;
    if (!f || !f.getAttribute || (f.getAttribute('action') || '').indexOf('formspree.io') < 0) return;
    var em = f.querySelector('input[type="email"]');
    var v = em ? em.value.trim() : '';
    if (v && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v) && window.fpr) {
      try { window.fpr('referral', { email: v }); } catch (x) {}
    }
  }, true);

  function ready() { decorateLinks(); stampForms(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ready);
  else ready();
})();
