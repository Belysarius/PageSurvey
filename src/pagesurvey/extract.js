({textLimit}) => {
  const excluded = 'script,style,noscript,template,iframe,form,input,textarea,select,[hidden],[aria-hidden="true"]';
  const visible = element => {
    if (!element || element.closest(excluded)) return false;
    const style = getComputedStyle(element);
    return style.display !== 'none' && style.visibility !== 'hidden' && element.getClientRects().length > 0;
  };
  const clean = (value, limit = 2000) => (value || '').replace(/\s+/g, ' ').trim().slice(0, limit);
  const text = [];
  let length = 0, scanned = 0;
  if (document.body) {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode()) && length < textLimit && scanned++ < 20000) {
      if (!visible(node.parentElement)) continue;
      const chunk = clean(node.textContent, textLimit - length);
      if (chunk) { text.push(chunk); length += chunk.length + 1; }
    }
  }
  return {
    title: clean(document.title),
    description: clean(document.querySelector('meta[name="description"]')?.content),
    language: clean(document.documentElement.lang, 100),
    text: text.join(' ').slice(0, textLimit),
    headings: [...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].filter(visible).slice(0, 100).map(h => ({level: Number(h.tagName[1]), text: clean(h.innerText)})),
    links: [...document.querySelectorAll('a[href]')].filter(visible).slice(0, 200).map(a => ({url: a.href, text: clean(a.innerText, 500)})),
    images: [...document.images].filter(visible).slice(0, 100).map(i => ({url: i.currentSrc || i.src, alt: clean(i.alt, 500), width: i.naturalWidth, height: i.naturalHeight})),
    text_truncated: length >= textLimit || scanned >= 20000
  };
}
