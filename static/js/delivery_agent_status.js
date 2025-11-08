$(document).ready(function() {
    $('#statusToggle').on('change', function() {
        // Determine the new status based on whether the switch is checked
        const isChecked = $(this).is(':checked');
        const newStatus = isChecked ? 'online' : 'offline';
        
        const statusLabel = $('#statusLabel');

        $.ajax({
            url: "/delivery_agent/toggle_status", // The new backend endpoint
            type: 'POST',
            contentType: 'application/json',
            data: JSON.stringify({ status: newStatus }),
            success: function(response) {
                if(response.success) {
                    // Update the label text and color on success
                    if(response.new_status === 'online') {
                        statusLabel.text('Online').removeClass('bg-danger').addClass('bg-success');
                    } else {
                        statusLabel.text('Offline').removeClass('bg-success').addClass('bg-danger');
                    }
                    console.log('Status updated to:', response.new_status);
                } else {
                    alert('Error updating status: ' + response.message);
                    // Revert the toggle switch if the update failed
                    $('#statusToggle').prop('checked', !isChecked);
                }
            },
            error: function() {
                alert('A server error occurred. Please try again.');
                // Revert the toggle switch on error
                $('#statusToggle').prop('checked', !isChecked);
            }
        });
    });
});