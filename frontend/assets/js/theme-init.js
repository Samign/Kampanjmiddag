// Blocking on purpose: sets a saved theme before anything is drawn, so dark mode never flashes white
try {
    const theme = localStorage.getItem('theme');
    if (theme === 'dark' || theme === 'light') document.documentElement.dataset.theme = theme;
} catch { /* storage blocked: follow the system */ }
