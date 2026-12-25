// CertifyPro Web App Client Logic

document.addEventListener("DOMContentLoaded", () => {
    fetchStats();
});

function switchTab(tabName) {
    // Hide all screens
    document.querySelectorAll('.screen-view').forEach(el => el.classList.add('hidden'));

    // Reset tab links active state
    const tabs = ['dashboard', 'templates', 'batches', 'verify'];
    tabs.forEach(t => {
        const link = document.getElementById(`tab-${t}`);
        if (link) {
            link.className = 'text-on-surface-variant hover:text-primary transition-colors pb-1 cursor-pointer';
        }
    });

    // Show selected screen
    const targetScreen = document.getElementById(`screen-${tabName}`);
    if (targetScreen) {
        targetScreen.classList.remove('hidden');
    }

    // Highlight active tab
    const activeLink = document.getElementById(`tab-${tabName}`);
    if (activeLink) {
        activeLink.className = 'text-primary font-bold border-b-2 border-primary pb-1 transition-colors cursor-pointer';
    }
}

async function fetchStats() {
    try {
        const res = await fetch('/api/stats');
        if (!res.ok) return;
        const data = await res.json();

        if (data.total_issued) {
            document.getElementById('stat-total-issued').textContent = data.total_issued;
        }
        if (data.active_batches !== undefined) {
            document.getElementById('stat-active-batches').textContent = data.active_batches;
        }
        if (data.verification_rate) {
            document.getElementById('stat-verification-rate').textContent = data.verification_rate;
        }
    } catch (err) {
        console.warn("Could not fetch API stats:", err);
    }
}

function createNewBatch() {
    switchTab('batches');
}
