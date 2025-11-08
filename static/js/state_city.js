// All states and sample cities
const stateCities = {
    "Andhra Pradesh": ["Vijayawada", "Visakhapatnam", "Guntur"],
    "Arunachal Pradesh": ["Itanagar", "Tawang", "Pasighat"],
    "Assam": ["Guwahati", "Jorhat", "Dibrugarh"],
    "Bihar": ["Patna", "Gaya", "Bhagalpur"],
    "Chhattisgarh": ["Raipur", "Bilaspur", "Durg"],
    "Goa": ["Panaji", "Margao", "Vasco da Gama"],
    "Gujarat": ["Ahmedabad", "Surat", "Vadodara"],
    "Haryana": ["Chandigarh", "Gurgaon", "Faridabad"],
    "Himachal Pradesh": ["Shimla", "Manali", "Dharamshala"],
    "Jharkhand": ["Ranchi", "Jamshedpur", "Dhanbad"],
    "Karnataka": ["Bangalore", "Mysore", "Mangalore"],
    "Kerala": ["Thiruvananthapuram", "Kochi", "Kozhikode"],
    "Madhya Pradesh": ["Bhopal", "Indore", "Gwalior"],
    "Maharashtra": ["Mumbai", "Pune", "Nagpur", "Nashik"],
    "Manipur": ["Imphal", "Thoubal", "Churachandpur"],
    "Meghalaya": ["Shillong", "Tura", "Nongpoh"],
    "Mizoram": ["Aizawl", "Lunglei", "Champhai"],
    "Nagaland": ["Kohima", "Dimapur", "Mokokchung"],
    "Odisha": ["Bhubaneswar", "Cuttack", "Rourkela"],
    "Punjab": ["Chandigarh", "Amritsar", "Ludhiana"],
    "Rajasthan": ["Jaipur", "Udaipur", "Jodhpur"],
    "Sikkim": ["Gangtok", "Namchi", "Gyalshing"],
    "Tamil Nadu": ["Chennai", "Coimbatore", "Madurai"],
    "Telangana": ["Hyderabad", "Warangal", "Nizamabad"],
    "Tripura": ["Agartala", "Udaipur", "Dharmanagar"],
    "Uttar Pradesh": ["Lucknow", "Kanpur", "Varanasi"],
    "Uttarakhand": ["Dehradun", "Haridwar", "Nainital"],
    "West Bengal": ["Kolkata", "Darjeeling", "Durgapur"],
    "Delhi": ["New Delhi", "Dwarka", "Rohini"],
    "Jammu & Kashmir": ["Srinagar", "Jammu", "Anantnag"],
    "Ladakh": ["Leh", "Kargil"]
};

// Populate states dynamically
function populateStates(stateDropdownId, cityDropdownId) {
    const stateDropdown = document.getElementById(stateDropdownId);
    const cityDropdown = document.getElementById(cityDropdownId);

    // Populate states
    Object.keys(stateCities).forEach(state => {
        const option = document.createElement('option');
        option.value = state;
        option.text = state;
        stateDropdown.appendChild(option);
    });

    // Populate cities when state changes
    stateDropdown.addEventListener('change', function () {
        const selectedState = this.value;
        cityDropdown.innerHTML = '<option value="">Select City</option>';

        if (stateCities[selectedState]) {
            stateCities[selectedState].forEach(city => {
                const option = document.createElement('option');
                option.value = city;
                option.text = city;
                cityDropdown.appendChild(option);
            });
        }
    });
}

document.getElementById('state').addEventListener('change', function() {
    const selectedState = this.value;
    const cityDropdown = document.getElementById('city');
    cityDropdown.innerHTML = '<option value="">Select City</option>'; // Reset cities

    if (stateCities[selectedState]) {
        stateCities[selectedState].forEach(city => {
            const option = document.createElement('option');
            option.value = city;
            option.text = city;
            cityDropdown.appendChild(option);
        });
    }
});


