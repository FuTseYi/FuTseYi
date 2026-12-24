(() => {
  const syncPointerType = (event) => {
    document.documentElement.classList.toggle('touch-input', event.pointerType === 'touch');
  };
  document.addEventListener('pointerdown', syncPointerType, { passive: true });
  document.addEventListener('pointermove', syncPointerType, { passive: true });
  const root = document.documentElement;
  const siteName = document.querySelector('meta[property="og:site_name"]')?.content;
  const sourceUrl = document.querySelector('.footer-brand')?.href;
  if (siteName && sourceUrl) {
    const styles = getComputedStyle(root);
    const accent = styles.getPropertyValue('--accent').trim();
    console.info(`%c ${siteName} %c ${sourceUrl}`,
      `background:${accent};color:${styles.getPropertyValue('--bg').trim()};font-weight:700;padding:5px 8px;border-radius:6px 0 0 6px`,
      `background:${styles.getPropertyValue('--accent-soft').trim()};color:${accent};padding:5px 8px;border-radius:0 6px 6px 0`);
  }
  const themeControl = document.querySelector('.theme-control');
  const themes = ['system', 'light', 'dark'];
  const syncTheme = () => {
    const theme = root.dataset.theme || 'system';
    const next = themes[(themes.indexOf(theme) + 1) % themes.length];
    if (themeControl) {
      themeControl.dataset.mode = theme;
      themeControl.setAttribute('aria-label', `Color theme: ${theme}. Switch to ${next}`);
      themeControl.title = `${theme[0].toUpperCase() + theme.slice(1)} theme. Click for ${next}`;
    }
  };
  themeControl?.addEventListener('click', () => {
    const theme = themes[(themes.indexOf(root.dataset.theme || 'system') + 1) % themes.length];
    if (theme === 'system') delete root.dataset.theme;
    else root.dataset.theme = theme;
    try { localStorage.setItem('site-theme', theme); } catch {}
    syncTheme();
  });
  window.addEventListener('storage', (event) => {
    if (event.key !== 'site-theme' && event.key !== null) return;
    if (event.newValue === 'light' || event.newValue === 'dark') root.dataset.theme = event.newValue;
    else delete root.dataset.theme;
    syncTheme();
  });
  syncTheme();
  const hashTargetId = () => {
    try { return decodeURIComponent(location.hash.slice(1)); }
    catch { return ''; }
  };
  const currentYear = String(new Date().getFullYear());
  document.querySelectorAll('[data-current-year]').forEach((element) => {
    element.dateTime = currentYear;
    element.textContent = currentYear;
  });
  const header = document.getElementById('site-header');
  if (!header) return;
  history.scrollRestoration = 'manual';
  const readingPositions = new Map();
  let readingEntry = history.state?.index ?? 1;
  const rememberReadingPosition = (persist = true) => {
    const position = { left: window.scrollX, top: window.scrollY };
    readingPositions.set(readingEntry, position);
    if (persist) history.replaceState({ ...history.state, readingPosition: position }, '');
  };
  document.addEventListener('scrollend', () => {
    if (root.classList.contains('is-ready') && !root.classList.contains('is-navigating')) rememberReadingPosition();
  });
  header.classList.toggle('is-scrolled', window.scrollY > 6);
  const navigationProgress = document.createElement('div');
  navigationProgress.className = 'navigation-progress';
  navigationProgress.setAttribute('aria-hidden', 'true');
  document.body.prepend(navigationProgress);
  document.addEventListener('click', (event) => {
    const link = event.target.closest('a[href]');
    if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || link.hasAttribute('download') || (link.target && link.target !== '_self')) return;
    if (link.origin === location.origin && (link.pathname !== location.pathname || link.search !== location.search)) {
      navigationProgress.classList.add('is-loading');
      // Swup owns menu closure for persistent visits; native navigation keeps its fallback.
      if (!window.Swup && header.classList.contains('menu-open')) {
        header.classList.add('nav-reset');
        setOpen(false);
      }
    }
  }, true);
  window.addEventListener('pageshow', (event) => {
    navigationProgress.classList.remove('is-loading');
    const returning = performance.getEntriesByType('navigation')[0]?.type !== 'navigate';
    const position = !event.persisted && returning && history.state?.readingPosition;
    document.fonts.ready.then(() => requestAnimationFrame(() => {
      if (position) window.scrollTo({ ...position, behavior: 'instant' });
      else if (!event.persisted && location.hash) document.getElementById(hashTargetId())?.scrollIntoView({ behavior: 'instant' });
      header.classList.toggle('is-scrolled', window.scrollY > 6);
      header.classList.remove('nav-reset');
      requestAnimationFrame(() => document.documentElement.classList.add('is-ready'));
    }));
  });
  const toggle = header.querySelector('.nav-toggle');
  const nav = document.getElementById('primary-navigation');
  const compactNav = matchMedia('(max-width: 860px)');
  const setOpen = (open) => {
    header.classList.toggle('menu-open', open);
    toggle?.setAttribute('aria-expanded', String(open));
    toggle?.setAttribute('aria-label', open ? 'Close navigation menu' : 'Open navigation menu');
    if (nav) nav.inert = compactNav.matches && !open;
  };
  setOpen(false);
  toggle?.addEventListener('click', () => setOpen(!header.classList.contains('menu-open')));
  header.querySelector('.brand')?.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (location.pathname === '/' || location.pathname === '/index.html') {
      event.preventDefault();
      header.classList.add('nav-reset');
      setOpen(false);
      if (location.hash) history.replaceState(history.state, '', location.pathname + location.search);
      window.scrollTo({ top: 0, behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
      requestAnimationFrame(() => header.classList.remove('nav-reset'));
    }
  });
  nav?.addEventListener('click', (event) => {
    const link = event.target.closest('a[href]');
    if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || (link.target && link.target !== '_self')) return;
    if (link.origin !== location.origin || link.pathname !== location.pathname || link.search !== location.search) return;
    setOpen(false);
    if (link.hash || window.scrollY < 1) return;
    event.preventDefault();
    window.scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
  });
  window.addEventListener('pagehide', () => {
    rememberReadingPosition();
    header.classList.add('nav-reset');
    setOpen(false);
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && header.classList.contains('menu-open')) {
      setOpen(false);
      toggle?.focus();
    }
  });
  document.addEventListener('click', (event) => {
    if (header.classList.contains('menu-open') && !header.contains(event.target)) setOpen(false);
  });
  compactNav.addEventListener('change', () => setOpen(false));

  let engine;
  const loadSearch = () => engine ??= import('/pagefind/pagefind.js').then(async pagefind => {
    await pagefind.options({ excerptLength: 18, excerptEllipsis: '…' });
    return pagefind;
  });

  const initPage = () => {
    const controller = new AbortController();
    const observers = [];
    const timers = new Set();
    const listen = (target, type, callback, options = {}) =>
      target.addEventListener(type, callback, { ...options, signal: controller.signal });
    const polaroid = document.querySelector('.intro-portrait[data-film]');
    if (polaroid) {
      const films = ['classic', 'cny', 'xmas'];
      const seasonalFilm = (now = new Date()) => {
        const m = now.getMonth() + 1, d = now.getDate();
        if (m === 12 && d >= 23 && d <= 26) return 'xmas';
        try {
          const parts = new Intl.DateTimeFormat('en-u-ca-chinese', { month: 'numeric', day: 'numeric' }).formatToParts(now);
          const lm = parts.find(p => p.type === 'month')?.value;
          const ld = Number(parts.find(p => p.type === 'day')?.value);
          if (lm === '1' && ld >= 1 && ld <= 15) return 'cny';
        } catch {}
        return 'classic';
      };
      let saved = '';
      try { saved = sessionStorage.getItem('portrait-film') || ''; } catch {}
      polaroid.dataset.film = films.includes(saved) ? saved : seasonalFilm();
      let peelSwapTimer = 0;
      let peelEndTimer = 0;
      let pendingFilm = '';
      const applyFilm = (film) => {
        polaroid.dataset.film = film;
        try { sessionStorage.setItem('portrait-film', film); } catch {}
      };
      const schedulePeel = (prev, fn, ms) => {
        if (prev) { clearTimeout(prev); timers.delete(prev); }
        const id = setTimeout(() => { timers.delete(id); fn(); }, ms);
        timers.add(id);
        return id;
      };
      const cycleFilm = () => {
        const current = pendingFilm || polaroid.dataset.film;
        const next = films[(films.indexOf(current) + 1) % films.length];
        if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
          applyFilm(next);
          return;
        }
        pendingFilm = next;
        polaroid.classList.remove('is-peeling');
        void polaroid.offsetWidth;
        polaroid.classList.add('is-peeling');
        peelSwapTimer = schedulePeel(peelSwapTimer, () => {
          peelSwapTimer = 0;
          applyFilm(next);
          pendingFilm = '';
        }, 205);
        peelEndTimer = schedulePeel(peelEndTimer, () => {
          peelEndTimer = 0;
          polaroid.classList.remove('is-peeling');
        }, 480);
      };
      listen(polaroid, 'click', cycleFilm);
    }
    const article = document.querySelector('.article');
    const readingProgress = article && document.createElement('div');
    if (readingProgress) {
      readingProgress.className = 'reading-progress';
      readingProgress.setAttribute('aria-hidden', 'true');
      document.body.prepend(readingProgress);
    }

    const addScrollHint = (content, container) => {
      const hint = document.createElement('div');
      hint.className = 'scroll-hint';
      hint.setAttribute('aria-hidden', 'true');
      container.append(hint);
      const syncHint = () => {
        hint.classList.toggle('is-visible', content.scrollHeight - content.clientHeight - content.scrollTop > 2);
      };
      listen(content, 'scroll', syncHint, { passive: true });
      const observer = new ResizeObserver(syncHint);
      observer.observe(content);
      observers.push(observer);
      return syncHint;
    };
    const setupDisclosure = (container, toggleSelector, panelSelector, onChange) => {
      if (!container) return;
      const button = container.querySelector(toggleSelector);
      const panel = container.querySelector(panelSelector);
      const setOpen = (open) => {
        container.classList.toggle('is-open', open);
        button.setAttribute('aria-expanded', String(open));
        panel.inert = !open;
        onChange?.();
      };
      setOpen(false);
      listen(button, 'click', () => setOpen(!container.classList.contains('is-open')));
    };
    const addScrollFade = (content) => {
      const sync = () => {
        content.classList.toggle('can-scroll-up', content.scrollTop > 2);
        content.classList.toggle('can-scroll-down', content.scrollHeight - content.clientHeight - content.scrollTop > 2);
      };
      content.classList.add('scroll-fade');
      listen(content, 'scroll', sync, { passive: true });
      const observer = new ResizeObserver(sync);
      observer.observe(content);
      observers.push(observer);
      return sync;
    };
    const inlineToc = document.querySelector('.article-toc-inline');
    if (inlineToc) {
      const syncInlineFade = addScrollFade(inlineToc.querySelector('nav'));
      setupDisclosure(inlineToc, '.article-toc-toggle', '.article-toc-panel', syncInlineFade);
    }
    setupDisclosure(document.querySelector('.web-evolution'), '.web-evolution-toggle', '.web-evolution-panel');
    const toc = document.querySelector('.page-toc');
    const tocContent = toc && document.createElement('div');
    if (toc) {
      tocContent.className = 'toc-content';
      tocContent.append(...toc.childNodes);
      toc.append(tocContent);
      if (toc.classList.contains('article-toc')) addScrollFade(tocContent);
      else addScrollHint(tocContent, toc);
    }
    if (toc?.classList.contains('article-toc')) {
      const observer = new ResizeObserver(() => toc.style.setProperty('--toc-height', `${toc.offsetHeight}px`));
      observer.observe(toc);
      observers.push(observer);
    }
    const tocLinks = [...document.querySelectorAll('.page-toc a[href^="#"]')];
    const links = toc?.classList.contains('archive-toc') ? tocLinks : [...document.querySelectorAll('.nav-links a[href^="#"]'), ...tocLinks];
    const targets = [...new Set(links
      .map((link) => document.getElementById(decodeURIComponent(link.hash.slice(1))))
      .filter(Boolean))];
    const archiveDates = toc?.classList.contains('archive-toc')
      ? document.querySelectorAll('.blog-entry .post-date') : [];
    let clickedTarget = null;
    const selectTarget = (id) => {
      const target = document.getElementById(id);
      if (!targets.includes(target)) {
        clickedTarget = null;
        schedule();
        return;
      }
      const offset = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0;
      const top = target.getBoundingClientRect().top + window.scrollY - offset;
      clickedTarget = { id, top: Math.max(0, Math.min(top, document.documentElement.scrollHeight - window.innerHeight)), settled: false };
      schedule();
    };
    links.forEach((link) => listen(link, 'click', () => selectTarget(decodeURIComponent(link.hash.slice(1)))));
    const releaseTarget = () => { clickedTarget = null; schedule(); };
    listen(window, 'wheel', releaseTarget, { passive: true });
    listen(window, 'touchstart', releaseTarget, { passive: true });
    listen(document, 'keydown', (event) => {
      if (['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '].includes(event.key)) releaseTarget();
    });
    let scheduled = false;
    const sync = () => {
      scheduled = false;
      if (controller.signal.aborted) return;
      if (readingProgress) {
        const remaining = document.documentElement.scrollHeight - window.innerHeight;
        readingProgress.style.transform = `scaleX(${remaining > 0 ? Math.max(0, Math.min(1, window.scrollY / remaining)) : 1})`;
      }
      header.classList.toggle('is-scrolled', window.scrollY > 6);
      if (!targets.length) return;
      const navHeight = header.getBoundingClientRect().height;
      const probe = window.scrollY + navHeight + 28;
      let active = targets[0].id;
      let activeTop = -Infinity;
      let lastTarget = targets[0];
      let lastTop = -Infinity;
      for (const target of targets) {
        const top = target.getBoundingClientRect().top + window.scrollY;
        if (top <= probe && top >= activeTop) {
          active = target.id;
          activeTop = top;
        }
        if (top >= lastTop) {
          lastTarget = target;
          lastTop = top;
        }
      }
      if (window.innerHeight + window.scrollY >= root.scrollHeight - 6) active = lastTarget.id;
      // Keep the clicked section selected through smooth scrolling and bottom clamping.
      if (clickedTarget) {
        if (Math.abs(window.scrollY - clickedTarget.top) <= 2) clickedTarget.settled = true;
        else if (clickedTarget.settled) clickedTarget = null;
        if (clickedTarget) active = clickedTarget.id;
      }
      if (toc) {
        const visible = toc.classList.contains('article-toc') || (toc.classList.contains('archive-toc')
          ? targets[0].getBoundingClientRect().top <= navHeight + 28
          : targets[0].getBoundingClientRect().bottom <= navHeight + 28);
        toc.classList.toggle('is-visible', visible);
        toc.setAttribute('aria-hidden', String(!visible));
        toc.inert = !visible;
      }
      if (archiveDates.length) {
        const period = clickedTarget?.id.replace(/^(year|month)-/, '');
        archiveDates.forEach((date) => {
          date.classList.toggle('is-active', Boolean(period && date.dateTime.startsWith(`${period}-`)));
        });
      }
      tocLinks.forEach((link) => {
        const current = decodeURIComponent(link.hash.slice(1)) === active;
        const changed = current && !link.classList.contains('is-active');
        link.classList.toggle('is-active', current);
        if (current) link.setAttribute('aria-current', 'location');
        else link.removeAttribute('aria-current');
        if (changed && tocContent.clientHeight) {
          const item = link.getBoundingClientRect();
          const bounds = tocContent.getBoundingClientRect();
          if (item.top < bounds.top || item.bottom > bounds.bottom) {
            tocContent.scrollTop += item.top - bounds.top - (tocContent.clientHeight - item.height) / 2;
          }
        }
      });
    };
    const schedule = () => {
      if (!scheduled && !controller.signal.aborted) {
        scheduled = true;
        window.requestAnimationFrame(sync);
      }
    };
    listen(window, 'scroll', schedule, { passive: true });
    listen(window, 'resize', releaseTarget, { passive: true });
    listen(window, 'hashchange', () => selectTarget(hashTargetId()));
    listen(window, 'pageshow', releaseTarget);
    if (article) {
      const observer = new ResizeObserver(schedule);
      observer.observe(article);
      observers.push(observer);
    }
    schedule();
    document.querySelectorAll('[data-expandable]').forEach((list) => {
      const extra = [...list.querySelectorAll(`:scope > ${list.dataset.expandable}`)].slice(3);
      if (!extra.length) return;
      const dated = list.id === 'contribution-list';
      const yearOf = (item) => dated ? item.querySelector('time[datetime]').getAttribute('datetime').slice(0, 4) : 'all';
      const years = [...new Set(extra.map(yearOf))];
      const panel = document.createElement('div');
      panel.className = 'expandable-panel';
      panel.id = `${list.id}-extra`;
      const clip = document.createElement('div');
      clip.className = 'expandable-clip';
      clip.append(...extra);
      panel.append(clip);
      list.insertBefore(panel, list.querySelector(':scope > .activity-note'));
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'list-toggle';
      button.setAttribute('aria-controls', panel.id);
      let revealed = 0;
      const sync = () => {
        const expanded = revealed > 0;
        list.classList.toggle('is-open', expanded);
        panel.inert = !expanded;
        extra.forEach((item) => { item.hidden = years.indexOf(yearOf(item)) >= revealed; });
        button.setAttribute('aria-expanded', String(expanded));
        button.dataset.hasMore = String(revealed < years.length);
        button.textContent = revealed === years.length ? 'Show less' : dated ? `Show more · ${years[revealed]}` : 'Show more';
      };
      sync();
      listen(button, 'click', () => {
        revealed = revealed === years.length ? 0 : revealed + 1;
        sync();
        releaseTarget();
      });
      list.after(button);
    });
    const tagGroups = [...document.querySelectorAll('.tag-group')];
    if (tagGroups.length) {
      tagGroups.forEach((group) => { group.open = false; });
      const openTag = () => {
        const group = document.getElementById(hashTargetId());
        if (!tagGroups.includes(group)) return;
        group.open = true;
        requestAnimationFrame(() => group.scrollIntoView({ behavior: 'instant', block: 'start' }));
      };
      listen(window, 'hashchange', openTag);
      listen(window, 'pageshow', openTag);
      openTag();
    }
    const searchInput = document.getElementById('blog-search');
    if (searchInput) {
      const dialog = document.getElementById('search-dialog');
      dialog.autofocus = true;
      const openButton = document.querySelector('.search-open');
      const results = document.getElementById('search-results');
      const syncScrollHint = addScrollHint(results, dialog);
      let sequence = 0;
      const openSearch = () => {
        dialog.showModal();
        searchInput.focus({ preventScroll: true });
        syncScrollHint();
      };
      listen(openButton, 'click', openSearch);
      listen(dialog, 'close', () => {
        ++sequence;
        searchInput.value = '';
        results.replaceChildren();
        syncScrollHint();
        openButton.focus({ preventScroll: true });
      });
      listen(dialog.querySelector('.search-close'), 'click', () => dialog.close());
      listen(dialog, 'click', (event) => { if (event.target === dialog) dialog.close(); });
      listen(document, 'keydown', (event) => {
        if (event.key === 'Escape' && dialog.open) {
          event.preventDefault();
          dialog.close();
        } else if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
          event.preventDefault();
          if (dialog.open) dialog.close(); else openSearch();
        }
      });
      listen(searchInput, 'input', async () => {
        const query = searchInput.value.trim();
        const request = ++sequence;
        results.replaceChildren();
        results.scrollTop = 0;
        syncScrollHint();
        if (!query) return;
        results.textContent = 'Searching…';
        try {
          const pagefind = await loadSearch();
          if (controller.signal.aborted || request !== sequence) return;
          const found = await pagefind.debouncedSearch(query);
          if (controller.signal.aborted || request !== sequence || !found) return;
          results.replaceChildren();
          if (!found.results.length) { results.textContent = 'No articles found.'; return; }
          const items = await Promise.all(found.results.map((item) => item.data()));
          if (controller.signal.aborted || request !== sequence) return;
          const titleQuery = query.normalize('NFKC').toLowerCase();
          const titleMatch = (item) => item.meta.title.normalize('NFKC').toLowerCase().includes(titleQuery);
          items.sort((a, b) => Number(titleMatch(b)) - Number(titleMatch(a)));
          const terms = [...new Set(query.split(/\s+/))].sort((a, b) => b.length - a.length);
          const pattern = new RegExp(terms.map(term => term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'giu');
          const list = document.createElement('ul');
          items.forEach((item) => {
            const row = document.createElement('li');
            const link = document.createElement('a');
            link.href = item.url;
            const label = document.createElement('span');
            label.className = 'link-label';
            const title = item.meta.title;
            let end = 0;
            for (const match of title.matchAll(pattern)) {
              label.append(title.slice(end, match.index));
              const mark = document.createElement('mark');
              mark.textContent = match[0];
              label.append(mark);
              end = match.index + match[0].length;
            }
            label.append(title.slice(end));
            link.append(label);
            if (item.excerpt?.includes('<mark>')) {
              const excerpt = document.createElement('span');
              excerpt.className = 'search-match';
              excerpt.innerHTML = item.excerpt;
              link.append(excerpt);
            }
            row.append(link);
            list.append(row);
          });
          const summary = document.createElement('p');
          summary.className = 'search-summary';
          summary.textContent = `${items.length} ${items.length === 1 ? 'article' : 'articles'} found`;
          results.append(summary, list);
          syncScrollHint();
        } catch (error) {
          if (!controller.signal.aborted && request === sequence) results.textContent = 'Search is unavailable. Please refresh and try again.';
        }
      });
    }
    const after = (prev, ms, fn) => {
      clearTimeout(prev);
      timers.delete(prev);
      const id = setTimeout(() => {
        timers.delete(id);
        if (!controller.signal.aborted) fn();
      }, ms);
      timers.add(id);
      return id;
    };
    const copyText = async (text) => {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch {
        return false;
      }
    };
    let codeToast;
    const articleRoot = document.querySelector('.article');
    if (articleRoot) {
      articleRoot.querySelectorAll('pre').forEach((pre) => {
        pre.tabIndex = 0;
        pre.setAttribute('aria-label', 'Code block');
        const original = (pre.querySelector('code') || pre).textContent;
        const highlighted = pre.parentElement.classList.contains('codehilite') ? pre.parentElement : pre;
        const language = highlighted.dataset.lang?.trim() || '';
        const container = document.createElement('div');
        container.className = language ? 'article-code' : 'article-code article-code--plain';
        highlighted.before(container);
        container.append(highlighted);
        const copy = document.createElement('button');
        copy.type = 'button';
        copy.className = 'code-copy';
        copy.textContent = 'Copy';
        copy.setAttribute('aria-label', 'Copy code');
        let resetTimer;
        let copyRequest = 0;
        listen(copy, 'click', async () => {
          const request = ++copyRequest;
          const copied = await copyText(original);
          if (controller.signal.aborted || request !== copyRequest) return;
          const label = copied ? 'Copied' : 'Copy failed';
          copy.textContent = label;
          copy.setAttribute('aria-label', label);
          copy.toggleAttribute('data-copied', copied);
          resetTimer = after(resetTimer, 2000, () => {
            copy.textContent = 'Copy';
            copy.setAttribute('aria-label', 'Copy code');
            copy.removeAttribute('data-copied');
          });
        });
        if (language) {
          const toolbar = document.createElement('div');
          toolbar.className = 'article-code-header';
          const badge = document.createElement('span');
          badge.className = 'code-lang';
          badge.textContent = language;
          toolbar.append(badge, copy);
          container.prepend(toolbar);
        } else {
          container.prepend(copy);
        }
      });
      articleRoot.querySelectorAll('pre, .article-table').forEach((scroller) => {
        const host = scroller.closest('.article-code') || scroller;
        let hovered = false;
        let active = false;
        let hideTimer;
        const canScroll = () => scroller.scrollWidth > scroller.clientWidth + 1 || scroller.scrollHeight > scroller.clientHeight + 1;
        const sync = () => scroller.classList.toggle('show-scrollbar', (hovered || active) && canScroll());
        const pulse = (ms) => {
          if (!canScroll()) return;
          active = true;
          sync();
          hideTimer = after(hideTimer, ms, () => { active = false; sync(); });
        };
        listen(host, 'pointerenter', (e) => { if (e.pointerType === 'mouse') { hovered = true; sync(); } });
        listen(host, 'pointerleave', (e) => { if (e.pointerType === 'mouse') { hovered = false; sync(); } });
        listen(scroller, 'scroll', () => pulse(900), { passive: true });
        listen(host, 'pointerdown', (e) => { if (e.pointerType !== 'mouse') pulse(1200); }, { passive: true });
      });
      let toastTimer;
      let activeCopiedCode;
      let copiedCodeTimer;
      articleRoot.querySelectorAll('code').forEach((code) => {
        if (!code.closest('pre, a') && code.textContent.trim()) code.classList.add('copyable-code');
      });
      listen(articleRoot, 'click', async (event) => {
        const code = event.target.closest?.('code.copyable-code');
        if (!code || window.getSelection?.().toString()) return;
        const ok = await copyText(code.textContent);
        if (controller.signal.aborted) return;
        if (ok) {
          activeCopiedCode?.removeAttribute('data-copied');
          activeCopiedCode = code;
          code.setAttribute('data-copied', '');
          copiedCodeTimer = after(copiedCodeTimer, 1100, () => code.removeAttribute('data-copied'));
        }
        if (!codeToast) {
          codeToast = document.createElement('span');
          codeToast.className = 'code-toast';
          codeToast.setAttribute('role', 'status');
          codeToast.setAttribute('aria-live', 'polite');
          document.body.append(codeToast);
        }
        const rect = code.getBoundingClientRect();
        codeToast.textContent = ok ? 'Copied' : 'Copy failed';
        codeToast.style.left = `${Math.min(Math.max(rect.left + rect.width / 2, 44), window.innerWidth - 44) + window.scrollX}px`;
        codeToast.style.top = `${rect.top + window.scrollY}px`;
        codeToast.classList.add('is-visible');
        toastTimer = after(toastTimer, 1100, () => codeToast?.classList.remove('is-visible'));
      });
    }
    return () => {
      controller.abort();
      observers.forEach(observer => observer.disconnect());
      timers.forEach(clearTimeout);
      const dialog = document.getElementById('search-dialog');
      if (dialog?.open) dialog.close();
      codeToast?.remove();
      readingProgress?.remove();
    };
  };
  let cleanupPage = initPage();
  let pendingPage = false;
  const syncNavigation = () => {
    const home = location.pathname === '/' || location.pathname === '/index.html';
    header.querySelector('.brand')?.toggleAttribute('data-no-swup', home);
    header.querySelectorAll('.nav-links a').forEach(link => {
      const active = link.pathname === '/blog/' && !home;
      link.classList.toggle('is-active', active);
      if (active) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });
  };
  syncNavigation();
  if (window.Swup) {
    const swup = new Swup({ containers: ['#main'] });
    // Swup's cross-page reset must never inherit the site's in-page smooth-scroll rule.
    swup.hooks.replace('scroll:top', () => {
      window.scrollTo({ top: 0, behavior: 'instant' });
      return true;
    });
    swup.hooks.on('visit:start', async (visit) => {
      rememberReadingPosition(!visit.history.popstate);
      root.classList.add('is-navigating');
      visit.animation.animate = false;
      visit.scroll.animate = false;
      header.classList.remove('nav-reset');
      if (!header.classList.contains('menu-open')) return;
      const bar = header.querySelector('.header-inner');
      setOpen(false);
      if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
      await new Promise(resolve => {
        const done = (event) => {
          if (event && (event.target !== bar || event.propertyName !== 'grid-template-rows')) return;
          bar.removeEventListener('transitionend', done);
          clearTimeout(timeout);
          resolve();
        };
        const timeout = setTimeout(() => done(), 320);
        bar.addEventListener('transitionend', done);
      });
    });
    const finishVisit = () => {
      root.classList.remove('is-navigating');
      navigationProgress.classList.remove('is-loading');
      header.classList.toggle('is-scrolled', window.scrollY > 6);
    };
    swup.hooks.on('visit:abort', finishVisit);
    swup.hooks.on('content:scroll', () => {
      // Keep cross-page scrolling instant until the browser has applied Swup's target.
      requestAnimationFrame(() => requestAnimationFrame(finishVisit));
    }, { after: true });
    swup.hooks.on('content:replace', (visit) => {
      cleanupPage();
      pendingPage = true;
      const incoming = visit.to.document;
      if (incoming) {
        document.body.className = incoming.body.className;
        document.documentElement.lang = incoming.documentElement.lang;
        for (const selector of ['link[rel="canonical"]', 'meta[name="description"]']) {
          const current = document.head.querySelector(selector);
          const next = incoming.head.querySelector(selector);
          if (current && next) current.replaceWith(next.cloneNode(true));
        }
        const socialMeta = 'meta[property^="og:"], meta[property^="article:"], meta[name^="twitter:"]';
        document.head.querySelectorAll(socialMeta).forEach(meta => meta.remove());
        incoming.head.querySelectorAll(socialMeta).forEach(meta => document.head.append(meta.cloneNode(true)));
      }
    }, { before: true });
    swup.hooks.on('page:view', (visit) => {
      if (!pendingPage) return;
      pendingPage = false;
      cleanupPage = initPage();
      syncNavigation();
      readingEntry = history.state?.index ?? 1;
      const position = visit.history.popstate && (readingPositions.get(readingEntry) ?? history.state?.readingPosition);
      if (position) window.scrollTo({ ...position, behavior: 'instant' });
      rememberReadingPosition();
      header.classList.toggle('is-scrolled', window.scrollY > 6);
    });
  }
})();
