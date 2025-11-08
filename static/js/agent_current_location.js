if (typeof window.locationUpdater === "undefined") {
    function updateAgentLocation() {
        if (navigator.geolocation) {
            navigator.geolocation.getCurrentPosition(function(position) {
                let lat = position.coords.latitude;
                let lng = position.coords.longitude;

                $.ajax({
                    url: "/delivery_agent/update_location",
                    type: "POST",
                    contentType: "application/json",
                    data: JSON.stringify({ lat: lat, lng: lng }),
                    success: function(response) {
                        console.log("Location updated:", response);
                    },
                    error: function(err) {
                        console.error("Error updating location:", err);
                    }
                });
            });
        }
    }

    // Run immediately
    updateAgentLocation();

    // Store interval ID so we don’t create it again
    window.locationUpdater = setInterval(updateAgentLocation, 30000);
}
