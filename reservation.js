const API_URL = "https://chez-nany.onrender.com";

document.addEventListener("DOMContentLoaded", () => {
    const reservationForm = document.getElementById("reservationForm");
    const statusMessage = document.getElementById("message");
    const dateInput = document.getElementById("date");
    const timeSelect = document.getElementById("time");

    dateInput.addEventListener("change", () => {
        const dateStr = dateInput.value; // Format YYYY-MM-DD
        if (!dateStr) return;

        // Création de la date en local (évite les décalages de fuseau horaire UTC)
        const [year, month, day] = dateStr.split("-").map(Number);
        const dateSelected = new Date(year, month - 1, day);
        const dayOfWeek = dateSelected.getDay(); // 0 = Dimanche, 3 = Mercredi
        
        timeSelect.innerHTML = "";

        // 1. Fermeture exceptionnelle du 20 au 27 décembre 2026 inclus
        if (year === 2026 && month === 12 && day >= 20 && day <= 27) {
            statusMessage.style.color = "red";
            statusMessage.textContent = "❌ Le restaurant est fermé pour les fêtes du 19 décembre au soir au 27 décembre inclus.";
            dateInput.value = "";
            timeSelect.innerHTML = '<option value="" disabled selected>Restaurant fermé (Congés)</option>';
            return;
        }

        // 2. Fermeture hebdomadaire : Mercredi uniquement
        if (dayOfWeek === 3) {
            statusMessage.style.color = "red";
            statusMessage.textContent = "❌ Le restaurant est fermé le mercredi.";
            dateInput.value = "";
            timeSelect.innerHTML = '<option value="" disabled selected>Restaurant fermé</option>';
            return;
        }

        statusMessage.textContent = "";

        const midiSlots = ["12:00", "12:15", "12:30", "12:45", "13:00", "13:15", "13:30"];
        const soirSlots = ["19:00", "19:15", "19:30", "19:45", "20:00", "20:15", "20:30", "20:45", "21:00", "21:15", "21:30"];
        if (dayOfWeek === 5 || dayOfWeek === 6) {
            soirSlots.push("21:45", "22:00");
        }

        let slots = [];

        // 3. Dimanche (0) OU Samedi 19 décembre 2026 : Midi uniquement
        if (dayOfWeek === 0 || (year === 2026 && month === 12 && day === 19)) {
            slots = [...midiSlots];
        } else {
            slots = [...midiSlots, ...soirSlots];
        }

        timeSelect.innerHTML = slots.map(slot => `<option value="${slot}:00">${slot.replace(":", "h")}</option>`).join("");
    });

    if (!reservationForm) return;

    reservationForm.addEventListener("submit", async (e) => {
        e.preventDefault();

        const formData = {
            client_firstname: document.getElementById("firstname").value.trim(),
            client_lastname: document.getElementById("lastname").value.trim(),
            client_email: document.getElementById("email").value.trim(),
            client_phone: document.getElementById("phone").value.trim(),
            reservation_date: dateInput.value,
            reservation_time: timeSelect.value,
            people_count: parseInt(document.getElementById("people").value, 10),
            is_terrace: document.getElementById("terrace").checked,
            notes: document.getElementById("notes").value.trim() || null
        };

        statusMessage.style.color = "#f39c12";
        statusMessage.textContent = "⏳ Traitement de votre réservation en cours...";

        try {
            const response = await fetch(`${API_URL}/api/reservations`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(formData)
            });

            const data = await response.json();

            if (response.ok) {
                statusMessage.style.color = "#2ecc71";
                statusMessage.textContent = "🎉 " + data.message;
                reservationForm.reset();
                timeSelect.innerHTML = '<option value="" disabled selected>Choisissez d\'abord une date</option>';
            } else {
                let errorMsg = data.detail || "Une erreur est survenue.";
                if (Array.isArray(data.detail)) errorMsg = data.detail[0].msg;
                statusMessage.style.color = "#e74c3c";
                statusMessage.textContent = "❌ " + errorMsg;
            }
        } catch (error) {
            statusMessage.style.color = "#e74c3c";
            statusMessage.textContent = "❌ Serveur injoignable. Veuillez réessayer plus tard.";
        }
    });
});