/* =====================================================
   SmartHomeAI — Main JavaScript
   ===================================================== */

/* ---- Navigation Toggle ---- */
function toggleNav() {
    const navLinks = document.getElementById('navLinks');
    if (navLinks) navLinks.classList.toggle('open');
}

/* ---- User Dropdown ---- */
function toggleUserMenu() {
    const dropdown = document.getElementById('userDropdown');
    if (dropdown) dropdown.classList.toggle('show');
}

// Close dropdown when clicking outside
document.addEventListener('click', function (e) {
    const dropdown = document.getElementById('userDropdown');
    const btn = document.querySelector('.nav-user-btn');
    if (dropdown && btn && !btn.contains(e.target) && !dropdown.contains(e.target)) {
        dropdown.classList.remove('show');
    }
});

/* ---- Toast Notification System ---- */
function showToast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    if (!container) return;
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
        toast.style.animation = 'slide-out 0.35s ease forwards';
        setTimeout(() => toast.remove(), 350);
    }, 3500);
}

/* ---- Loading State (for diagnose form) ---- */
function showLoading() {
    const btn = document.getElementById('submitBtn');
    if (!btn) return;
    const textEl = btn.querySelector('.btn-text');
    const loadEl = btn.querySelector('.btn-loading');
    if (textEl) textEl.classList.add('hidden');
    if (loadEl) loadEl.classList.remove('hidden');
    btn.disabled = true;
}

/* ---- Intersection Observer for animations ---- */
function initAnimations() {
    const observer = new IntersectionObserver(
        (entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    entry.target.style.opacity = '1';
                    entry.target.style.transform = 'translateY(0)';
                }
            });
        },
        { threshold: 0.1, rootMargin: '0px 0px -50px 0px' }
    );

    document.querySelectorAll(
        '.glass-card, .stat-card, .step-card, .category-card, .worker-card, .result-card, .booking-card, .faq-item, .help-card'
    ).forEach((el) => {
        el.style.opacity = '0';
        el.style.transform = 'translateY(20px)';
        el.style.transition = 'opacity 0.6s ease, transform 0.6s ease';
        observer.observe(el);
    });
}

/* ---- Notification Polling (every 60s if logged in) ---- */
function pollNotifications() {
    const badge = document.querySelector('.notif-badge');
    fetch('/api/notifications/count')
        .then(r => { if (r.ok) return r.json(); throw new Error(); })
        .then(data => {
            if (badge) {
                if (data.count > 0) {
                    badge.textContent = data.count;
                    badge.style.display = 'flex';
                } else {
                    badge.style.display = 'none';
                }
            } else if (data.count > 0) {
                const link = document.querySelector('.nav-notif-link');
                if (link) {
                    const newBadge = document.createElement('span');
                    newBadge.className = 'notif-badge';
                    newBadge.textContent = data.count;
                    link.appendChild(newBadge);
                }
            }
        })
        .catch(() => { /* silently fail */ });
}

/* ---- Init on DOM Ready ---- */
document.addEventListener('DOMContentLoaded', function () {
    initAnimations();

    // Poll notifications if logged in (check for notif link)
    if (document.querySelector('.nav-notif-link')) {
        setInterval(pollNotifications, 60000);
    }

    // Auto-dismiss flash messages after 5s
    document.querySelectorAll('.flash').forEach(flash => {
        setTimeout(() => {
            flash.style.animation = 'slide-out 0.35s ease forwards';
            setTimeout(() => flash.remove(), 350);
        }, 5000);
    });

    // Smooth scroll to results if present
    const results = document.getElementById('resultsSection');
    if (results) {
        setTimeout(() => {
            results.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }, 300);
    }
});
