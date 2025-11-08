$(document).ready(function () {
    function checkNewOrders() {
        $.ajax({
            url: '/delivery_agent/check_new_orders',
            method: 'GET',
            success: function (res) {
                if (res.success && res.orders.length > 0) {
                    // Example: show a toast notification for new orders
                    res.orders.forEach(order => {
                        console.log("New order assigned:", order.tracking_id);

                        showOrderNotification(order)
                    });
                }
            },
            error: function (err) {
                console.error("Error checking orders:", err);
            }
        });
    }

    // Check immediately on page load
    checkNewOrders();

    // Poll every 30 seconds
    setInterval(checkNewOrders, 30000);

    let notificationVisible = false;

    function showOrderNotification(orderData) {
        const card = $('#orderNotification');
        if (notificationVisible) return;

        // Build dynamic card HTML
        const html = `
        <div class="d-flex justify-content-between align-items-center mb-3">
            <h5 class="fw-bold text-dark mb-0">
                <i class="fa-solid fa-bell text-primary me-2"></i> New Order Request
            </h5>
            <button class="btn-close" id="closeOrderBtn"></button>
        </div>

        <div class="order-details">
            <div class="d-flex align-items-center mb-2">
                <i class="fa-solid fa-user text-secondary me-2"></i>
                <span><strong>Customer:</strong> <span id="orderCustomer">${orderData.receiver_name}</span></span>
            </div>
            <div class="d-flex align-items-center mb-2">
                <i class="fa-solid fa-location-crosshairs text-primary me-2"></i>
                <span><strong>Pickup:</strong> <span id="orderLocationPickup">${orderData.sender_address}</span></span>
            </div>
            <div class="d-flex align-items-center mb-2">
                <i class="fa-solid fa-location-dot text-danger me-2"></i>
                <span><strong>Delivery:</strong> <span id="orderLocationDrop">${orderData.receiver_address}</span></span>
            </div>
            <div class="d-flex align-items-center mb-2">
                <i class="fa-solid fa-route text-success me-2"></i>
                <span><strong>Distance:</strong> <span id="orderDistance">${orderData.distance_km || '—'}</span></span>
            </div>
            <div class="d-flex align-items-center mb-2">
                <i class="fa-solid fa-indian-rupee-sign text-warning me-2"></i>
                <span><strong>Expected Earning:</strong> ₹<span id="orderAmount">${orderData.earning || '—'}</span></span>
            </div>
        </div>

        <div class="d-flex justify-content-between mt-4">
            <button class="btn btn-outline-danger w-50 me-2" id="skipOrderBtn">
                <i class="fa-solid fa-xmark me-1"></i> Skip
            </button>
            <button class="btn btn-success w-50" id="acceptOrderBtn">
                <i class="fa-solid fa-check me-1"></i> Accept
            </button>
        </div>
    `;

        // Inject into card
        card.html(html).addClass("show");
        notificationVisible = true;

        // Attach event listeners
        $('#closeOrderBtn').on('click', () => closeOrderNotification(orderData.orderAssignId));
        $('#skipOrderBtn').on('click', () => skipOrder(orderData.orderAssignId));
        $('#acceptOrderBtn').on('click', () => acceptOrder(orderData.orderAssignId, orderData.order_id));
    }

    function closeOrderNotification(id) {
        $('#orderNotification').removeClass("show"); // jQuery way

        setTimeout(() => {
            notificationVisible = false;
        }, 400);
    }

    function acceptOrder(id, orderId) {
        $.ajax({
            url: "/delivery_agent/update_order_status",
            method: "POST",
            contentType: "application/json",
            data: JSON.stringify({ orderAssignId: id, status: "accepted" }),
            success: function (res) {
                if (res.success) {
                    closeOrderNotification();

                     // Redirect after 1.5s
                    setTimeout(() => {
                        window.location.href = `/delivery_agent/courier/${orderId}`;
                    }, 1500);
                } else {
                    alert("Error: " + res.message);
                }
            },
            error: function (err) {
                console.error("Error accepting order:", err);
                alert("Failed to accept order.");
            }
        });
    }


    function skipOrder(id) {
    $.ajax({
        url: "/delivery_agent/update_order_status",
        method: "POST",
        contentType: "application/json",
        data: JSON.stringify({ orderAssignId: id, status: "rejected" }),
        success: function (res) {
            if (res.success) {
                closeOrderNotification();
            } else {
                alert("Error: " + res.message);
            }
        },
        error: function (err) {
            console.error("Error skipping order:", err);
            alert("Failed to skip order.");
        }
    });
}

});