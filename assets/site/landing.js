// A free server sleeps when nobody uses it. Waking it now saves a wait after the first click.
fetch('/api/v1/health', { cache: 'no-store' }).catch(() => {});

// The scene only plays for people who are happy with motion, and only while it is on screen.
const scene = document.querySelector('.view video');
if (scene && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
  new IntersectionObserver(([entry]) => {
    if (entry.isIntersecting) { scene.src ||= scene.dataset.src; scene.play().catch(() => {}); }
    else scene.pause();
  }, { threshold: 0.2 }).observe(scene);
}
