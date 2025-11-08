$(document).ready(function() {
    const notificationCountBadge = $('#notification-count');

    function checkNotifications() {
        $.ajax({
            url: "/customer/notifications/check",
            type: 'GET',
            success: function(response) {
                if (response.unread_count > 0) {
                    notificationCountBadge.text(response.unread_count).show();
                } else {
                    notificationCountBadge.hide();
                }
            },
            error: function() {
                console.error("Failed to check for notifications.");
            }
        });
    }

    // Check immediately on page load
    checkNotifications();
    
    // Then check every 30 seconds
    setInterval(checkNotifications, 30000); 
});