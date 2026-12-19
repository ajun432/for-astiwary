(() => {
  const $ = (id) => document.getElementById(id);
  const stage = $('stage'), video = $('bg'), cover = $('cover'), letter = $('letter');
  const openBtn = $('open'), musicBtn = $('music');
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- Video latar: putar intro sekali, lalu ulang dari awal loop ---------- */
  const loopStart = parseFloat(video.dataset.loopStart) || 0;
  let watching = false;
  const watch = () => {
    if (video.duration && video.currentTime >= video.duration - 0.06) video.currentTime = loopStart;
    requestAnimationFrame(watch);
  };
  video.addEventListener('playing', () => { if (!watching) { watching = true; requestAnimationFrame(watch); } });
  video.addEventListener('ended', () => { video.currentTime = loopStart; video.play().catch(() => {}); });
  video.play().catch(() => {});          // autoplay (muted) bisa ditolak; dicoba lagi saat tombol ditekan

  /* ---------- Musik latar (HTML Audio) ---------- */
  const audio = new Audio('assets/audio/stuck.mp3');
  audio.loop = true;
  audio.preload = 'auto';
  const syncMusic = () => {
    const playing = !audio.paused;
    musicBtn.classList.toggle('is-playing', playing);
    musicBtn.setAttribute('aria-pressed', String(playing));
    musicBtn.setAttribute('aria-label', playing ? 'Jeda musik' : 'Putar musik');
  };
  audio.addEventListener('play', syncMusic);
  audio.addEventListener('pause', syncMusic);
  musicBtn.addEventListener('click', () => { audio.paused ? audio.play().catch(() => {}) : audio.pause(); });

  /* ---------- Surat: muncul bertahap, bisa digulir ---------- */
  const items = [...letter.querySelectorAll('.reveal, .ln')];
  let follow = true;

  const show = (el) => {
    const para = el.closest('.para');
    if (para) para.classList.add('shown');
    el.classList.add('shown');
    void el.offsetWidth;                 // paksa reflow supaya transisi berjalan
    el.classList.add('on');
  };

  const startReveal = () => {
    if (reduceMotion) { items.forEach(show); return; }
    let t = 700;
    items.forEach((el) => {
      setTimeout(() => show(el), t);
      t += 650 + (Number(el.dataset.len) || 0) * 9;   // baris lebih panjang -> jeda lebih lama
    });
  };

  const atBottom = () => letter.scrollHeight - letter.clientHeight - letter.scrollTop < 8;
  const stopFollowing = () => { follow = false; };
  ['wheel', 'touchstart', 'pointerdown'].forEach((e) => letter.addEventListener(e, stopFollowing, { passive: true }));
  letter.addEventListener('keydown', (e) => {
    if (['ArrowUp', 'PageUp', 'Home'].includes(e.key)) stopFollowing();
    if (['End'].includes(e.key)) follow = true;
  });
  letter.addEventListener('scroll', () => { if (!follow && atBottom()) follow = true; }, { passive: true });

  const tick = () => {
    if (follow && !letter.hidden) {
      const diff = letter.scrollHeight - letter.clientHeight - letter.scrollTop;
      if (diff > 1) letter.scrollTop += Math.max(0.6, diff * 0.05);
    }
    requestAnimationFrame(tick);
  };

  /* ---------- Tombol "Buka Surat" ---------- */
  openBtn.addEventListener('click', () => {
    audio.play().catch(() => {});        // dipicu klik pengunjung, jadi boleh bersuara
    video.play().catch(() => {});
    stage.classList.add('is-open');
    cover.classList.add('is-gone');
    letter.hidden = false;
    musicBtn.hidden = false;
    setTimeout(() => { cover.hidden = true; }, 950);
    requestAnimationFrame(() => letter.focus({ preventScroll: true }));
    startReveal();
    requestAnimationFrame(tick);
  }, { once: true });
})();
