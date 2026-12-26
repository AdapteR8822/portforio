// JavaScriptが動くことをCSSに伝える（動かない環境でも内容は表示される）
document.documentElement.classList.add("js");

const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/* ---------- スクロールで表示 ---------- */
const fadeTargets = document.querySelectorAll(".fade-in");

if ("IntersectionObserver" in window && !reduceMotion) {
  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("is-visible");
        observer.unobserve(entry.target);
      });
    },
    { rootMargin: "0px 0px -8% 0px" },
  );
  fadeTargets.forEach((target) => observer.observe(target));
} else {
  fadeTargets.forEach((target) => target.classList.add("is-visible"));
}

/* ---------- トップのスライドショー ---------- */
const slideshow = document.querySelector(".slideshow");

if (slideshow) {
  const INTERVAL = 5000;
  const slides = [...slideshow.querySelectorAll(".slideshow__slide")];
  const dots = [...slideshow.querySelectorAll(".slideshow__dots button")];
  let current = 0;
  let timer = null;

  const show = (index) => {
    current = (index + slides.length) % slides.length;
    slides.forEach((slide, i) => slide.classList.toggle("is-active", i === current));
    dots.forEach((dot, i) => dot.setAttribute("aria-current", String(i === current)));
  };

  const stop = () => {
    clearInterval(timer);
    timer = null;
  };

  const start = () => {
    if (reduceMotion || timer) return;
    timer = setInterval(() => show(current + 1), INTERVAL);
  };

  // 点を押したら、その画像で自動切り替えを止める
  let stoppedByUser = false;
  dots.forEach((dot, i) => {
    dot.addEventListener("click", () => {
      stoppedByUser = true;
      stop();
      show(i);
    });
  });

  // マウスやキーボードで触れている間は止める
  slideshow.addEventListener("mouseenter", stop);
  slideshow.addEventListener("focusin", stop);
  slideshow.addEventListener("mouseleave", () => !stoppedByUser && start());
  slideshow.addEventListener("focusout", () => !stoppedByUser && start());

  start();
}

/* ---------- 拡大表示（ライトボックス） ---------- */
const lightbox = document.querySelector(".lightbox");

if (lightbox) {
  const image = lightbox.querySelector(".lightbox__image");
  const title = lightbox.querySelector(".lightbox__title");
  const text = lightbox.querySelector(".lightbox__text");

  document.querySelectorAll("[data-lightbox]").forEach((link) => {
    link.addEventListener("click", (event) => {
      event.preventDefault();
      image.src = link.href;
      image.alt = link.dataset.title;
      title.textContent = link.dataset.title;
      text.textContent = link.dataset.text || "";
      lightbox.showModal();
    });
  });

  lightbox.querySelector(".lightbox__close").addEventListener("click", () => lightbox.close());

  // 画像の外側を押しても閉じる
  lightbox.addEventListener("click", (event) => {
    if (event.target === lightbox) lightbox.close();
  });
}
