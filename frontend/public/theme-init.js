// Applies the saved theme before first paint (no flash). Loaded as an external file so the site can use a
// strict Content-Security-Policy with no inline scripts. Theme preference is the only thing stored locally.
try {
  var t = localStorage.getItem('sv-theme')
  if (!t) t = window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
  document.documentElement.classList.toggle('dark', t === 'dark')
} catch (e) {}
