// in static/js/sidebar.js

document.addEventListener("DOMContentLoaded", function () {
    const toggleBtn = document.getElementById("sidebarToggle");
    const closeBtn = document.getElementById("sidebarClose");
    const sidebar = document.getElementById("sidebar");
    const overlay = document.getElementById("sidebarOverlay");

    function closeSidebar() {
        sidebar.classList.remove("active");
        overlay.style.display = "none";
    }

    function openSidebar() {
        sidebar.classList.add("active");
        overlay.style.display = "block";
    }

    if (toggleBtn) {
        toggleBtn.addEventListener("click", function () {
            if (sidebar.classList.contains("active")) {
                closeSidebar();
            } else {
                openSidebar();
            }
        });
    }

    if (closeBtn) closeBtn.addEventListener("click", closeSidebar);
    if (overlay) overlay.addEventListener("click", closeSidebar);

    // --- Swipe Gesture Detection (Corrected) ---
    let touchStartX = 0;
    let touchEndX = 0;
    const edgeThreshold = 40; // Pixels from the left edge to start an "open" swipe

    document.addEventListener("touchstart", function (e) {
        // --- THIS IS THE CORRECTED LOGIC ---

        // If the sidebar is already open, track any touch to detect a "close" swipe.
        if (sidebar.classList.contains("active")) {
            touchStartX = e.changedTouches[0].screenX;
            return; // Exit to avoid the next check
        }

        // If the sidebar is closed, ONLY track touches that start from the left edge.
        const startX = e.changedTouches[0].screenX;
        if (startX < edgeThreshold) {
            touchStartX = startX;
        }
    });

    document.addEventListener("touchend", function (e) {
        if (touchStartX === 0) return; // A swipe wasn't being tracked
        
        touchEndX = e.changedTouches[0].screenX;
        handleSwipe();

        touchStartX = 0; // Reset for the next touch
    });

    function handleSwipe() {
        const swipeDistance = touchEndX - touchStartX;
        
        // A significant swipe to the RIGHT should OPEN the sidebar
        if (swipeDistance > 80 && !sidebar.classList.contains("active")) {
            openSidebar();
        }

        // A significant swipe to the LEFT should CLOSE the sidebar
        if (swipeDistance < -80 && sidebar.classList.contains("active")) {
            closeSidebar();
        }
    }
});